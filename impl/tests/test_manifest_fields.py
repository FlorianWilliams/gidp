"""Both implementations answer a claim under a profile as the manifest's
attribute fields say, and therefore answer it alike.

Section 21.1: an implementation MUST take from the manifest everything the
section lists, and two implementations that read the same manifest MUST give
the same answer. The oracle is written below from `profiles/FORMAT.md`
(`shape`, `operators`, `absent_means`, `bounds_exclusive`) without calling
either evaluator: a claim is answered against the set of values the holder
holds or accepts; an operator the attribute does not admit cannot be
evaluated over it; a holder with no value answers what `absent_means` says;
under `bounds_exclusive` a band's bounds do not belong to it, while a held
point, and the floor or ceiling a shape makes of it, keep that point.

Every combination is played through the Python Agent on the wire and
through the TypeScript evaluator (review of the 0.2 draft, R-02, R-03).
`identifying` is checked separately: an attribute the profile marks
identifying travels only under `reveal_identity` (Section 10.6).
"""

from __future__ import annotations

import itertools
import json
import shutil
import subprocess
import sys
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
    ConsentAction,
    DisclosureStatus,
    Gate,
    Surface,
)

PROFILE_ID = "test.profile.fields"
COMPATIBLE = ClaimResult.COMPATIBLE.value
INCOMPATIBLE = ClaimResult.INCOMPATIBLE.value
UNKNOWN = ClaimResult.UNKNOWN.value
DECLINED = ClaimResult.DECLINED.value
INF = float("inf")


def manifest(shape, operators, exclusive, absent_means, identifying=False):
    attribute = {
        "subject": "preference",
        "type": "integer",
        "operators": list(operators),
        "absent_means": absent_means,
        "shape": shape,
        "description": "test attribute",
    }
    if exclusive:
        attribute["bounds_exclusive"] = True
    if identifying:
        attribute["identifying"] = True
    return {
        "manifest": "gidp-profile/0.1",
        "profile": {
            "id": PROFILE_ID,
            "version": "0.1",
            "wire": "gidp/0.2",
            "title": "Test",
            "description": "One attribute",
        },
        "attributes": {"n": attribute},
        "qualification": {
            "required_dimensions": [],
            "opportunity_meaning": "test",
        },
    }


def _meet(a, b):
    """Two intervals (low, high, low_closed, high_closed) share a point."""
    (al, ah, alc, ahc), (bl, bh, blc, bhc) = a, b
    for low, high, lc, hc in (a, b):
        if low > high or (low == high and not (lc and hc)):
            return False
    low, lc = max((al, alc), (bl, blc), key=lambda t: (t[0], not t[1]))
    high, hc = min((ah, ahc), (bh, bhc), key=lambda t: (t[0], t[1]))
    return low < high or (low == high and lc and hc)


def oracle(shape, operators, exclusive, absent_means, held, operator, asked):
    if held is None:
        return absent_means
    if operator not in operators:
        return UNKNOWN
    if operator == "equals":
        return COMPATIBLE if asked == held else INCOMPATIBLE
    accepted = {
        "point": (held, held, True, True),
        "floor": (held, INF, True, False),
        "ceiling": (-INF, held, False, True),
    }[shape]
    closed = not exclusive
    band = (asked["min"], asked["max"], closed, closed)
    return COMPATIBLE if _meet(accepted, band) else INCOMPATIBLE


VALUES = range(4)
CLAIMS = [("equals", v) for v in VALUES] + [
    ("overlaps", {"min": lo, "max": hi}) for lo in VALUES for hi in VALUES if lo <= hi
]
CASES = [
    (shape, operators, exclusive, absent, held, operator, asked)
    for shape, operators, exclusive, absent in itertools.product(
        ["point", "floor", "ceiling"],
        [("equals",), ("overlaps",), ("equals", "overlaps")],
        [False, True],
        [UNKNOWN, DECLINED],
    )
    # `equals` over a floor or a ceiling has no definition to test (R-13).
    if shape == "point" or "equals" not in operators
    for held in [None, *VALUES]
    for operator, asked in CLAIMS
]


def _interest(conditions, surface=Surface.SESSION, gate=Gate.NONE) -> StandingInterest:
    return StandingInterest(
        id="local:si",
        principal_ref="local:principal",
        interest=ConditionalInterest(action="consider", conditions=conditions),
        disclosure_policy=DisclosurePolicy(
            attributes={"n": DisclosureClass(surface=surface, gate=gate)}
        ),
        authority=AuthoritySpec(
            levels={
                Authority.PROBE: AuthorityValue.TRUE,
                Authority.DISCLOSE: AuthorityValue.TRUE,
                Authority.INTRODUCE: AuthorityValue.TRUE,
            }
        ),
    )


def _pair(profile, b_conditions, **policy):
    a = Agent(ref="agent:a", standing_interest=_interest({}),
              profiles={PROFILE_ID: profile})
    b = Agent(ref="agent:b", standing_interest=_interest(b_conditions, **policy),
              profiles={PROFILE_ID: profile})
    a.confirm_accept(b.handle_session_open(
        a.open_session("s-1", purpose="t", profile=PROFILE_ID)))
    return a, b


def _python_answer(case):
    shape, operators, exclusive, absent, held, operator, asked = case
    profile = manifest(shape, operators, exclusive, absent)
    a, b = _pair(profile, {} if held is None else {"n": held})
    request = a.ask([Claim(key="n", operator=ClaimOperator(operator), value=asked)])
    return b.handle_compatibility_request(request).results[0].result.value


@pytest.mark.parametrize("case", CASES, ids=lambda c: repr(c))
def test_python_answers_as_the_manifest_says(case):
    assert _python_answer(case) == oracle(*case)


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_typescript_answers_as_the_manifest_says():
    payload = [
        {
            "profile": manifest(shape, operators, exclusive, absent),
            "key": "n",
            "value": held,
            "claim": {"key": "n", "operator": operator, "value": asked},
        }
        for shape, operators, exclusive, absent, held, operator, asked in CASES
    ]
    done = subprocess.run(
        ["node", "--experimental-strip-types", "--no-warnings",
         str(ROOT / "tests" / "support" / "ts_truthful.ts")],
        input=json.dumps(payload), capture_output=True, text=True, check=True,
    )
    answers = json.loads(done.stdout)
    wrong = [
        (case, got, oracle(*case))
        for case, got in zip(CASES, answers, strict=True)
        if got != oracle(*case)
    ]
    assert not wrong, f"{len(wrong)} of {len(CASES)} differ, e.g. {wrong[:3]}"


@pytest.mark.parametrize("identifying", [False, True])
def test_an_identifying_attribute_travels_only_under_reveal_identity(identifying):
    """Section 10.6 and FORMAT.md `identifying`: a disclosure of a marked
    attribute, consented under `disclose_attributes` before qualification,
    is declined; an unmarked one is granted."""
    profile = manifest("point", ("equals",), False, UNKNOWN, identifying=identifying)
    a, b = _pair(profile, {"n": 1}, gate=Gate.CONSENT)
    consent = b.handle_consent_request(
        a.request_consent(ConsentAction.DISCLOSE_ATTRIBUTES, ["n"]))
    b.session.record_consent(consent, discharge=False)
    a.record_consent(consent)
    response = b.handle_disclosure_request(a.request_disclosure("n", purpose="t"))
    expected = DisclosureStatus.DECLINED if identifying else DisclosureStatus.GRANTED
    assert response.status is expected



@pytest.mark.parametrize("absent", [None, UNKNOWN, DECLINED])
@pytest.mark.parametrize("operator,asked", CLAIMS)
def test_a_never_attribute_is_answered_as_an_attribute_not_held(absent, operator, asked):
    """Section 10.3: no object may reflect a `never` attribute, not even as
    the bare fact that something is withheld. Its answer is therefore the
    one an attribute not held receives, under the core (absent is None) and
    under each `absent_means` (review of the 0.2 draft, R-10)."""
    from gidp.objects import NEVER

    def answer(conditions, never):
        if absent is None:
            a = Agent(ref="agent:a", standing_interest=_interest({}))
            b = Agent(ref="agent:b", standing_interest=_interest(conditions))
            a.confirm_accept(b.handle_session_open(a.open_session("s", purpose="t")))
        else:
            profile = manifest("point", ("equals", "overlaps"), False, absent)
            a, b = _pair(profile, conditions)
        if never:
            b.standing_interest.disclosure_policy.attributes["n"] = NEVER
        claim = Claim(key="n", operator=ClaimOperator(operator), value=asked)
        return b.handle_compatibility_request(a.ask([claim])).results[0].result

    assert answer({"n": 2}, never=True) == answer({}, never=False)
