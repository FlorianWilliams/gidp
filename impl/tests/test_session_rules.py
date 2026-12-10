"""Session rules the reference broke, each stated as a property and checked
against an oracle written from the text (review of the 0.2 draft).

- R-06, Section 14.7: a recipient closes `unsupported` exactly the Handoffs
  no `handoff` consent it granted in the session covers.
- R-07, Section 14.6: the initiator emits no Opportunity unless the
  responder's most recent CompatibilityResponse reported
  `potentially_compatible`.
- R-08 (consent), Sections 14.1 and 16.3: a `granted_scope` holds only
  attributes the audience, surface and depth rows let through; when none
  passes, the consent is declined and nothing is put to the Principal.
- R-08 (ledger), Section 24.3: one ledger per Standing Interest, whatever
  the profile a question arrives under.
- R-09, Section 14.3: every result is a member of `allowed_results`, or
  `declined`, and still truthful (15.5).
- R-14, Section 19.1: a claim on `provides`, `requires` or `conditional_on`
  is not evaluated where `dependency_primitives` is not in force.
"""

from __future__ import annotations

import copy
import itertools
import json
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from gidp.agent import Agent  # noqa: E402
from gidp.auditing import BudgetDomainError  # noqa: E402
from gidp.objects import (  # noqa: E402
    AuthoritySpec,
    Claim,
    ConditionalInterest,
    DisclosureClass,
    DisclosurePolicy,
    Handoff,
    HandoffTarget,
    StandingInterest,
)
from gidp.policy import TRUSTED_NETWORK_MEMBER  # noqa: E402
from gidp.session import Phase  # noqa: E402
from gidp.vocab import (  # noqa: E402
    Authority,
    AuthorityValue,
    ClaimOperator,
    ClaimResult,
    CloseReason,
    ConsentAction,
    ConsentStatus,
    Feature,
    Gate,
    HandoffKind,
    SessionStatus,
    Surface,
)

PROFILES = ROOT.parent / "profiles"


def _soon():
    return datetime.now(UTC) + timedelta(minutes=5)


def _interest(conditions, policy=None, **extra) -> StandingInterest:
    return StandingInterest(
        id="local:si",
        principal_ref="local:principal",
        interest=ConditionalInterest(action="consider", conditions=conditions, **extra),
        disclosure_policy=DisclosurePolicy(attributes=policy or {}),
        authority=AuthoritySpec(
            levels={
                Authority.PROBE: AuthorityValue.TRUE,
                Authority.DISCLOSE: AuthorityValue.TRUE,
                Authority.INTRODUCE: AuthorityValue.TRUE,
            }
        ),
    )


def _pair(a_si, b_si, depth=Surface.SESSION, features=(), trusted=False):
    a = Agent(ref="agent:a", standing_interest=a_si)
    b = Agent(ref="agent:b", standing_interest=b_si,
              trust_properties={TRUSTED_NETWORK_MEMBER} if trusted else set())
    a.confirm_accept(b.handle_session_open(
        a.open_session("s-1", purpose="t", max_depth=depth, features=list(features))))
    return a, b


def _exchange(asker, answerer, claims):
    request = asker.ask(claims)
    response = answerer.handle_compatibility_request(request)
    asker.receive_compatibility_response(response, request)
    return response


OPEN = {"k": DisclosureClass(surface=Surface.SESSION)}


# -- R-06: a Handoff needs a handoff consent the recipient granted -----------

TARGETS = [
    HandoffTarget(kind=HandoffKind.PROTOCOL, protocol_ref="urn:a"),
    HandoffTarget(kind=HandoffKind.PROTOCOL, protocol_ref="urn:b"),
    HandoffTarget(kind=HandoffKind.HUMAN),
]
REFERENCES = ["urn:a", "urn:b", "binding:human"]


def _qualified():
    a, b = _pair(_interest({"k": "v"}, OPEN), _interest({"k": "v"}, OPEN))
    _exchange(a, b, [Claim(key="k", operator=ClaimOperator.EQUALS, value="v")])
    _exchange(b, a, [Claim(key="k", operator=ClaimOperator.EQUALS, value="v")])
    assert a.session.qualify() and b.session.qualify()
    return a, b


@pytest.mark.parametrize("granted", [
    set(c) for n in range(len(REFERENCES) + 1)
    for c in itertools.combinations(REFERENCES, n)
], ids=repr)
@pytest.mark.parametrize("target", range(len(TARGETS)))
def test_a_handoff_no_granted_consent_covers_is_closed_unsupported(granted, target):
    a, b = _qualified()
    if granted:
        request = a.request_consent(ConsentAction.HANDOFF, sorted(granted))
        response = b.handle_consent_request(request)
        assert response.status is ConsentStatus.GRANTED
        b.session.record_consent(response, discharge=False)
        a.record_consent(response)
    message = Handoff(
        session_id=b.session.session_id,
        target=TARGETS[target],
        authorized_scope=[],
        expires_at=_soon(),
    )
    signal = b.receive_handoff(message)
    covered = REFERENCES[target] in granted
    if covered:
        assert signal is None
        assert b.session.phase is not Phase.CLOSED
    else:
        assert signal is not None and signal.reason is CloseReason.UNSUPPORTED
        assert b.session.phase is Phase.CLOSED


# -- R-07: the initiator waits for the responder's report --------------------

@pytest.mark.parametrize("initiator_asks", [False, True])
@pytest.mark.parametrize("responder_asks", [False, True])
@pytest.mark.parametrize("responder_holds", ["v", None])
def test_the_initiator_emits_only_on_the_responders_qualifying_report(
    initiator_asks, responder_asks, responder_holds
):
    b_conditions = {"k": responder_holds} if responder_holds else {}
    a, b = _pair(_interest({"k": "v"}, OPEN), _interest(b_conditions, OPEN))
    claim = Claim(key="k", operator=ClaimOperator.EQUALS, value="v")
    last_report = None
    if responder_asks:
        _exchange(b, a, [claim])
    if initiator_asks:
        last_report = _exchange(a, b, [claim]).session_status
    emitted = a.session.qualify()
    if last_report is not SessionStatus.POTENTIALLY_COMPATIBLE:
        assert not emitted
        assert not a.session.opportunity_emitted


# -- R-08: a consent grants only what the rows let through -------------------

EXPOSURE = ["public", "discovery", "network", "session", "local"]


@pytest.mark.parametrize("surface,gate,depth,trusted", list(itertools.product(
    EXPOSURE, ["none", "consent", "principal_approval"],
    ["network", "session"], [False, True],
)))
def test_a_consent_grants_only_what_audience_surface_and_depth_permit(
    surface, gate, depth, trusted
):
    policy = {
        "x": DisclosureClass(surface=Surface(surface), gate=Gate(gate)),
        "y": DisclosureClass(surface=Surface.PUBLIC),
    }
    a, b = _pair(_interest({}), _interest({"x": 1, "y": 2}, policy),
                 depth=Surface(depth), trusted=trusted)
    passes = not (
        surface == "local"
        or (surface == "network" and not trusted)
        or EXPOSURE.index(surface) > EXPOSURE.index(depth)
    )
    for scope in (["x"], ["x", "y"], ["x", "unknown_attribute"]):
        b.session.pending_requests.clear()
        a.session.pending_requests.clear()
        request = a.request_consent(ConsentAction.DISCLOSE_ATTRIBUTES, scope)
        response = b.handle_consent_request(request)
        if response.status is ConsentStatus.PENDING_PRINCIPAL_APPROVAL:
            assert passes and gate == "principal_approval"
            response = b.principal_answers_consent(request, granted=True)
        allowed = {"x"} if passes else set()
        allowed |= {"y"} & set(scope)
        if allowed:
            assert response.status is ConsentStatus.GRANTED, (scope, response)
            assert set(response.granted_scope) == allowed, scope
        else:
            assert response.status is ConsentStatus.DECLINED, scope
            assert response.granted_scope == []


# -- R-08: one ledger per Standing Interest ----------------------------------

def _manifest(profile_id=None, bits=None):
    manifest = json.loads((PROFILES / "co-investment-0.1.profile.json").read_text())
    manifest = copy.deepcopy(manifest)
    if profile_id:
        manifest["profile"]["id"] = profile_id
    if bits is not None:
        manifest["budget"]["bits_per_attribute"]["ticket_eur"] = bits
    return manifest


def _answers(responder, profiles, claims):
    from test_profiles import _agent_from_manifest

    answers = []
    for n, (claim, manifest) in enumerate(zip(claims, profiles, strict=True)):
        profile_id = manifest["profile"]["id"]
        asker = _agent_from_manifest(f"Q{n}", _manifest())
        asker.profiles[profile_id] = manifest
        asker.profile_roles[profile_id] = "round"
        responder.session = None
        asker.confirm_accept(responder.handle_session_open(
            asker.open_session(f"s-{n}", purpose="t", profile=profile_id)))
        answers.append(responder.handle_compatibility_request(
            asker.ask([claim.model_copy()])).results[0].result)
    return answers


def _responder(manifests):
    from test_profiles import _agent_from_manifest

    responder = _agent_from_manifest("R", manifests[0])
    for manifest in manifests[1:]:
        responder.profiles[manifest["profile"]["id"]] = manifest
        responder.profile_roles[manifest["profile"]["id"]] = "follower"
    return responder


TICKET_QUESTIONS = [
    Claim(key="ticket_eur", operator=ClaimOperator.COMPATIBLE_WITH, value=v)
    for v in (250000, 100000, 500000)
]


@pytest.mark.parametrize("order", list(itertools.product([0, 1], repeat=3)))
def test_two_profiles_share_the_ledger_of_one_standing_interest(order):
    one, two = _manifest(), _manifest("gidp.profile.co-investment-copy")
    shared = _answers(_responder([one, two]), [(one, two)[i] for i in order],
                      TICKET_QUESTIONS)
    single = _answers(_responder([one]), [one] * 3, TICKET_QUESTIONS)
    assert shared == single


def test_a_second_model_for_the_same_ledger_is_a_configuration_error():
    one, other = _manifest(), _manifest("gidp.profile.co-investment-copy", bits=6)
    responder = _responder([one, other])
    _answers(responder, [one], TICKET_QUESTIONS[:1])
    from test_profiles import _agent_from_manifest

    asker = _agent_from_manifest("Q", _manifest())
    asker.profiles[other["profile"]["id"]] = other
    asker.profile_roles[other["profile"]["id"]] = "round"
    opening = asker.open_session("s-x", purpose="t", profile=other["profile"]["id"])
    responder.session = None
    # Raised on the SessionOpen, before the responder sends anything (24.3).
    with pytest.raises(BudgetDomainError):
        responder.handle_session_open(opening)


# -- R-09: allowed_results ---------------------------------------------------

RESULTS = [r for r in ClaimResult if r is not ClaimResult.DECLINED]
SUBSETS = [
    {ClaimResult.DECLINED, *c}
    for n in range(len(RESULTS) + 1)
    for c in itertools.combinations(RESULTS, n)
]
#: (surface, held, asked): a truthful compatible, a coarsened one, a truthful
#: incompatible, an undetermined one.
ANSWERS = [
    (Surface.SESSION, "v", "v"),
    (Surface.LOCAL, "v", "v"),
    (Surface.SESSION, "v", "w"),
    (Surface.SESSION, None, "v"),
]


@pytest.mark.parametrize("allowed", SUBSETS, ids=lambda s: ",".join(sorted(r.value for r in s)))
@pytest.mark.parametrize("surface,held,asked", ANSWERS)
def test_every_result_is_allowed_or_declined_and_truthful(allowed, surface, held, asked):
    conditions = {"k": held} if held is not None else {}
    a, b = _pair(_interest({}), _interest(conditions, {"k": DisclosureClass(surface=surface)}))
    request = a.ask([Claim(key="k", operator=ClaimOperator.EQUALS, value=asked)])
    request = request.model_copy(update={"allowed_results": sorted(allowed, key=lambda r: r.value)})
    result = b.handle_compatibility_request(request).results[0].result
    assert result in allowed
    truth = None if held is None else held == asked
    if truth is False:
        assert result not in (ClaimResult.COMPATIBLE, ClaimResult.CONDITIONALLY_COMPATIBLE)
    if truth is True:
        assert result is not ClaimResult.INCOMPATIBLE


# -- R-14: dependency primitives without the feature -------------------------

@pytest.mark.parametrize("key", ["provides", "requires", "conditional_on", "excludes"])
@pytest.mark.parametrize("feature", [False, True])
def test_a_dependency_claim_without_the_feature_is_not_evaluated(key, feature):
    held = {key: ["cap"]}
    policy = {key: DisclosureClass(surface=Surface.SESSION)}
    features = [Feature.DEPENDENCY_PRIMITIVES] if feature else []
    a, b = _pair(_interest({}), _interest({}, policy, **held), features=features)
    result = b.handle_compatibility_request(a.ask([
        Claim(key=key, operator=ClaimOperator.INTERSECTS, value=["cap"])
    ])).results[0].result
    if feature or key == "excludes":
        assert result is ClaimResult.COMPATIBLE
    else:
        assert result is ClaimResult.UNKNOWN


# -- R-11: "before qualification" is read in each side's own view -------------

@pytest.mark.parametrize("action", list(ConsentAction))
@pytest.mark.parametrize("requester_qualified", [False, True])
@pytest.mark.parametrize("responder_qualified", [False, True])
def test_identity_contact_and_handoff_follow_each_sides_own_qualification(
    action, requester_qualified, responder_qualified
):
    from gidp.session import ProtocolError

    a, b = _pair(_interest({"k": "v"}, OPEN), _interest({"k": "v"}, OPEN))
    if requester_qualified:
        a.session.phase = Phase.QUALIFIED
    if responder_qualified:
        b.session.phase = Phase.QUALIFIED
    behind = action is not ConsentAction.DISCLOSE_ATTRIBUTES
    scope = ["k"] if action in (
        ConsentAction.DISCLOSE_ATTRIBUTES, ConsentAction.REVEAL_IDENTITY
    ) else (["urn:a"] if action is ConsentAction.HANDOFF else [])
    if behind and not requester_qualified:
        with pytest.raises(ProtocolError):
            a.request_consent(action, scope)
        return
    request = a.request_consent(action, scope)
    response = b.handle_consent_request(request)
    if behind and not responder_qualified:
        assert response.status is ConsentStatus.DECLINED
    else:
        assert response.status is not ConsentStatus.DECLINED or not scope
