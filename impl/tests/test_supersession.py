"""A superseding version of a Standing Interest inherits its budget's ledger.

Section 24.3 keeps the budget per Standing Interest and forbids any event to
restore spent budget; Section 17.1 lets a Principal supersede an interest
by a new version. The draft did not say whether the new version keeps the
ledger (review of the 0.2 draft, R-22). The rule adopted, per budgeted
attribute:

- the new version continues the ledger of the version it supersedes;
- where its value is one the answers given so far are still true of (it
  lies in the surviving set), the surviving set is kept: those answers are
  exactly as informative about the new value as about the old;
- where its value is not, those answers are about a value no longer held:
  the surviving set restarts from the whole space, and what they revealed
  stays spent, so the new value has only what remains of the budget.

The guarantee checked: across any supersession, nothing is ever raised
mid-session (a configuration error there would tell the querent that the
value moved), every answer is true of the value held when it is given, and
the bits revealed, summed over the stretches the oracle delimits, never
exceed the budget. The oracle computes the surviving sets itself, by brute
force over the declared space, from a truthful answer function written
here; it reads nothing of the ledger. The TypeScript engine's ledger is
played through the same sequences and checked against the same oracle.
"""

from __future__ import annotations

import itertools
import json
import shutil
import subprocess
import sys
from math import log2
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from gidp.agent import Agent  # noqa: E402
from gidp.objects import (  # noqa: E402
    AuthoritySpec,
    Claim,
    ConditionalInterest,
    DisclosureClass,
    DisclosurePolicy,
    StandingInterest,
)
from gidp.vocab import (  # noqa: E402
    Authority,
    AuthorityValue,
    ClaimOperator,
    ClaimResult,
    Surface,
)

PROFILE = "test.profile.supersession"
EDGES = [0, 10, 20, 30, 40, 50]
SPACE = EDGES[:-1]  # a point is modelled by the lower edge of its cell
BITS = 1.5
MANIFEST = {
    "manifest": "gidp-profile/0.1",
    "profile": {
        "id": PROFILE,
        "version": "0.1",
        "wire": "gidp/0.2",
        "title": "Test",
        "description": "One budgeted attribute",
    },
    "attributes": {
        "n": {
            "subject": "preference",
            "type": "integer",
            "operators": ["overlaps"],
            "absent_means": "unknown",
            "shape": "point",
            "description": "test attribute",
        }
    },
    "qualification": {"required_dimensions": [], "opportunity_meaning": "test"},
    "budget": {
        "granularity": {"n": {"edges": EDGES}},
        "prior": "uniform",
        "bits_per_attribute": {"n": BITS},
        "scope": "per_standing_interest",
    },
}

#: Bands of whole cells: one cell, two cells, a prefix, a suffix.
QUESTIONS = [
    {"min": 0, "max": 9},
    {"min": 20, "max": 29},
    {"min": 0, "max": 19},
    {"min": 0, "max": 29},
    {"min": 10, "max": 29},
    {"min": 30, "max": 49},
]


def truth(held: int, band: dict) -> ClaimResult:
    inside = band["min"] <= held <= band["max"]
    return ClaimResult.COMPATIBLE if inside else ClaimResult.INCOMPATIBLE


def _interest(value: int, version: int) -> StandingInterest:
    return StandingInterest(
        id="local:si",
        version=version,
        principal_ref="local:principal",
        interest=ConditionalInterest(action="consider", conditions={"n": value}),
        disclosure_policy=DisclosurePolicy(
            attributes={"n": DisclosureClass(surface=Surface.SESSION)}
        ),
        authority=AuthoritySpec(
            levels={
                Authority.PROBE: AuthorityValue.TRUE,
                Authority.DISCLOSE: AuthorityValue.TRUE,
            }
        ),
    )


def _ask(responder: Agent, n: int, band: dict) -> ClaimResult:
    asker = Agent(
        ref=f"agent:q{n}",
        standing_interest=StandingInterest(
            id=f"local:q{n}",
            principal_ref="local:q",
            # Every interest served under the profile holds a modelled
            # value of the budgeted attribute (Section 21.1).
            interest=ConditionalInterest(action="consider", conditions={"n": 0}),
            disclosure_policy=DisclosurePolicy(
                attributes={"n": DisclosureClass(surface=Surface.SESSION)}
            ),
            authority=AuthoritySpec(levels={Authority.PROBE: AuthorityValue.TRUE}),
        ),
        profiles={PROFILE: MANIFEST},
    )
    responder.session = None
    asker.confirm_accept(
        responder.handle_session_open(
            asker.open_session(f"s-{n}", purpose="t", profile=PROFILE)
        )
    )
    request = asker.ask([Claim(key="n", operator=ClaimOperator.OVERLAPS, value=band)])
    return responder.handle_compatibility_request(request).results[0].result


CASES = [
    (v0, q1, q2, v1, q3)
    for v0, v1 in itertools.product(range(len(SPACE)), repeat=2)
    for q1, q2, q3 in itertools.product(range(len(QUESTIONS)), repeat=3)
]


@pytest.mark.parametrize("case", CASES, ids=repr)
def test_a_superseding_version_never_restores_the_budget(case):
    v0, q1, q2, v1, q3 = case
    responder = Agent(
        ref="agent:r",
        standing_interest=_interest(SPACE[v0], 1),
        profiles={PROFILE: MANIFEST},
    )
    prior = log2(len(SPACE))
    spent = 0.0
    surviving = set(SPACE)
    held = SPACE[v0]
    steps = [("ask", q1), ("ask", q2), ("supersede", v1), ("ask", q3)]
    for n, (kind, arg) in enumerate(steps):
        if kind == "supersede":
            held = SPACE[arg]
            responder.standing_interest = _interest(held, 2)
            if held not in surviving:
                # The answers so far are not true of the new value: what
                # they revealed stays spent, and the new value is unknown.
                spent += prior - log2(len(surviving))
                surviving = set(SPACE)
            continue
        band = QUESTIONS[arg]
        result = _ask(responder, n, band)
        if result is ClaimResult.DECLINED:
            continue
        assert result is truth(held, band), (case, n, result)
        surviving = {h for h in surviving if truth(h, band) is result}
        assert spent + prior - log2(len(surviving)) <= BITS + 1e-9, (case, n, surviving)


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_the_typescript_ledger_never_restores_the_budget(tmp_path):
    cases = [
        [{"held": SPACE[v0]}, {"band": QUESTIONS[q1]}, {"band": QUESTIONS[q2]},
         {"held": SPACE[v1]}, {"band": QUESTIONS[q3]}]
        for v0, q1, q2, v1, q3 in CASES
    ]
    done = subprocess.run(
        ["node", "--experimental-strip-types", "--no-warnings",
         str(ROOT / "tests" / "support" / "ts_supersession.ts")],
        input=json.dumps({"space": SPACE, "bits": BITS, "dir": str(tmp_path),
                          "cases": cases}),
        capture_output=True, text=True, check=True,
    )
    failures = []
    for case, results in zip(CASES, json.loads(done.stdout), strict=True):
        v0, q1, q2, v1, q3 = case
        prior, spent, surviving, held = log2(len(SPACE)), 0.0, set(SPACE), SPACE[v0]
        given = iter(results)
        for kind, arg in [("ask", q1), ("ask", q2), ("supersede", v1), ("ask", q3)]:
            if kind == "supersede":
                held = SPACE[arg]
                if held not in surviving:
                    spent += prior - log2(len(surviving))
                    surviving = set(SPACE)
                continue
            result = next(given)
            if result == "error":
                failures.append((case, "raised"))
                break
            if result == ClaimResult.DECLINED.value:
                continue
            band = QUESTIONS[arg]
            if result != truth(held, band).value:
                failures.append((case, "untruthful"))
                break
            surviving = {h for h in surviving if truth(h, band).value == result}
            if spent + prior - log2(len(surviving)) > BITS + 1e-9:
                failures.append((case, "over budget"))
                break
    assert not failures, (len(failures), failures[:3])
