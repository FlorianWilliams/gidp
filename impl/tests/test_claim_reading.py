"""Three readings the 0.2 draft fixes, checked on both implementations
against oracles written from the text (review of the 0.2 draft).

- R-15, Section 14.3: a request MUST NOT contain the requester's own private
  values. A claim on an attribute the requester holds as `local` or gated may
  not name a value it holds for that attribute, as the whole value or as one
  of the exact values it pins: a scalar, an element of a list, a degenerate
  range. Other attributes, and values the requester does not hold, pass.
- R-12, Section 10.6: in the core, `principal_identity`, `principal_name` and
  `organisation_name` are identifying.
- R-13, Section 14.2: `equals` compares two scalars. Equal values are
  `compatible`; unequal scalars are `incompatible` unless one lies above the
  other in the holder's hierarchy; anything else is `unknown`.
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
from gidp.session import ProtocolError  # noqa: E402
from gidp.vocab import (  # noqa: E402
    Authority,
    AuthorityValue,
    ClaimOperator,
    ClaimResult,
    ConsentAction,
    ConsentStatus,
    Gate,
    Surface,
)

NODE = shutil.which("node")


def _ts(cases):
    done = subprocess.run(
        [NODE, "--experimental-strip-types", "--no-warnings",
         str(ROOT / "tests" / "support" / "ts_reading.ts")],
        input=json.dumps(cases), capture_output=True, text=True, check=True,
    )
    return json.loads(done.stdout)


def _class(name: str) -> DisclosureClass:
    if name == "evaluation_only":
        return DisclosureClass(surface=Surface.LOCAL)
    surface, _, gate = name.partition("/")
    return DisclosureClass(surface=Surface(surface), gate=Gate(gate or "none"))


def _interest(conditions, policy, **extra) -> StandingInterest:
    return StandingInterest(
        id="local:si",
        principal_ref="local:principal",
        interest=ConditionalInterest(action="consider", conditions=conditions, **extra),
        disclosure_policy=DisclosurePolicy(
            attributes={k: _class(v) for k, v in policy.items()}
        ),
        authority=AuthoritySpec(levels={
            Authority.PROBE: AuthorityValue.TRUE,
            Authority.DISCLOSE: AuthorityValue.TRUE,
            Authority.INTRODUCE: AuthorityValue.TRUE,
        }),
    )


# -- R-15 --------------------------------------------------------------------

CLASSES = ["session", "evaluation_only", "session/consent", "discovery"]
HELD = [5, [5, 6], {"min": 1, "max": 9}, {"min": 5, "max": 5}, "x"]
ASKED = [5, 6, 7, [5], [7], [6, 7], {"min": 5, "max": 5}, {"min": 1, "max": 9},
         {"min": 4, "max": 6}, "x", ["x"]]


def _pins(value):
    if isinstance(value, list):
        return [p for item in value for p in _pins(item)]
    if isinstance(value, dict):
        return [value["min"]] if value.get("min") == value.get("max") else []
    return [value]


def oracle_private(cls, held, asked, same_key):
    if not same_key or cls in ("session", "discovery"):
        return False
    return asked == held or bool(set(map(repr, _pins(asked))) & set(map(repr, _pins(held))))


PRIVATE = list(itertools.product(CLASSES, HELD, ASKED, [True, False]))


def _python_refuses(cls, held, asked, same_key):
    a = Agent(ref="agent:a", standing_interest=_interest({"k": held}, {"k": cls}))
    b = Agent(ref="agent:b", standing_interest=_interest({}, {}))
    a.confirm_accept(b.handle_session_open(a.open_session("s", purpose="t")))
    try:
        a.ask([Claim(key="k" if same_key else "other",
                     operator=ClaimOperator.INTERSECTS, value=asked)])
    except ProtocolError:
        return True
    return False


@pytest.mark.parametrize("cls,held,asked,same_key", PRIVATE, ids=repr)
def test_python_refuses_exactly_the_requests_that_carry_its_own_values(
    cls, held, asked, same_key
):
    assert _python_refuses(cls, held, asked, same_key) == oracle_private(
        cls, held, asked, same_key)


@pytest.mark.skipif(NODE is None, reason="node is not installed")
def test_typescript_refuses_exactly_the_requests_that_carry_its_own_values():
    got = _ts([
        {"kind": "private", "interest": {"conditions": {"k": h}, "policy": {"k": c}},
         "key": "k" if same else "other", "value": v}
        for c, h, v, same in PRIVATE
    ])
    wrong = [(case, g) for case, g in zip(PRIVATE, got, strict=True)
             if g != oracle_private(*case)]
    assert not wrong, f"{len(wrong)} differ, e.g. {wrong[:3]}"


# -- R-12 --------------------------------------------------------------------

KEYS = ["principal_identity", "principal_name", "organisation_name", "domain"]


@pytest.mark.parametrize("key", KEYS)
def test_the_core_identity_attributes_travel_only_under_reveal_identity(key):
    identifying = key != "domain"
    a = Agent(ref="agent:a", standing_interest=_interest({}, {}))
    b = Agent(ref="agent:b",
              standing_interest=_interest({key: "Acme GmbH"}, {key: "session/consent"}))
    a.confirm_accept(b.handle_session_open(a.open_session("s", purpose="t")))
    consent = b.handle_consent_request(
        a.request_consent(ConsentAction.DISCLOSE_ATTRIBUTES, [key]))
    b.session.record_consent(consent, discharge=False)
    a.record_consent(consent)
    assert (consent.status is ConsentStatus.DECLINED) == identifying


@pytest.mark.skipif(NODE is None, reason="node is not installed")
def test_typescript_marks_the_same_core_identity_attributes():
    assert _ts([{"kind": "identity", "key": k} for k in KEYS]) == [
        k != "domain" for k in KEYS]


# -- R-13 --------------------------------------------------------------------

HIERARCHY = {"munich": "germany", "berlin": "germany", "germany": "europe"}
PLACES = ["munich", "berlin", "germany", "europe", "madrid"]
EQUALS_HELD = [*PLACES, 5, ["munich", "berlin"], {"min": 1, "max": 9}]
EQUALS_ASKED = [*PLACES, 5, 6, ["munich"], {"min": 1, "max": 9}]


def _above(x, y):
    while x in HIERARCHY:
        x = HIERARCHY[x]
        if x == y:
            return True
    return False


def oracle_equals(held, asked):
    if held == asked:
        return ClaimResult.COMPATIBLE.value
    if isinstance(held, (list, dict)) or isinstance(asked, (list, dict)):
        return ClaimResult.UNKNOWN.value
    if isinstance(held, str) and isinstance(asked, str) and (
        _above(held, asked) or _above(asked, held)
    ):
        return ClaimResult.UNKNOWN.value
    return ClaimResult.INCOMPATIBLE.value


EQUALS = list(itertools.product(EQUALS_HELD, EQUALS_ASKED))


@pytest.mark.parametrize("held,asked", EQUALS, ids=repr)
def test_python_answers_equals_as_the_text_defines_it(held, asked):
    a = Agent(ref="agent:a", standing_interest=_interest({}, {}))
    b = Agent(ref="agent:b", standing_interest=_interest(
        {"k": held}, {"k": "session"}, taxonomies={"k": HIERARCHY}))
    a.confirm_accept(b.handle_session_open(a.open_session("s", purpose="t")))
    result = b.handle_compatibility_request(
        a.ask([Claim(key="k", operator=ClaimOperator.EQUALS, value=asked)]))
    assert result.results[0].result.value == oracle_equals(held, asked)


@pytest.mark.skipif(NODE is None, reason="node is not installed")
def test_typescript_answers_equals_as_the_text_defines_it():
    got = _ts([{"kind": "equals", "held": h, "value": v, "hierarchy": HIERARCHY}
               for h, v in EQUALS])
    wrong = [(case, g) for case, g in zip(EQUALS, got, strict=True)
             if g != oracle_equals(*case)]
    assert not wrong, f"{len(wrong)} differ, e.g. {wrong[:3]}"

