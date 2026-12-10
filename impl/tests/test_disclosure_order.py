"""A disclosure request is answered in the order of Section 16.3, and a
provisional `pending_principal_approval` is followed by exactly one terminal
response, whatever the Principal decides.

The oracle is the table of Section 16.3, written out below from the text
without calling the policy engine: the surfaces are ordered as Section 10.1
lists them, and each row is applied in turn. Every combination of the DISCLOSE
authority, the attribute's surface and gate, the session's depth, whether the
recipient is known to belong to the trust domain, whether the gate's consent
was granted, whether a value is held, and the Principal's decision is played
through the real Agent (review of the 0.2 draft, R-01, R-04, R-05).
"""

from __future__ import annotations

import itertools
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from gidp.agent import Agent  # noqa: E402
from gidp.objects import (  # noqa: E402
    AuthoritySpec,
    ConditionalInterest,
    DisclosureClass,
    DisclosurePolicy,
    StandingInterest,
)
from gidp.policy import TRUSTED_NETWORK_MEMBER  # noqa: E402
from gidp.session import ProtocolError  # noqa: E402
from gidp.vocab import (  # noqa: E402
    Authority,
    AuthorityValue,
    DisclosureStatus,
    Gate,
    Surface,
)

#: Section 10.1, from most to least exposed.
EXPOSURE = ["public", "discovery", "network", "session", "local"]

DECLINED = DisclosureStatus.DECLINED.value
PENDING = DisclosureStatus.PENDING_PRINCIPAL_APPROVAL.value
GRANTED = DisclosureStatus.GRANTED.value


def oracle(authority, surface, gate, depth, trusted, consented, held, approved):
    """Section 16.3, first row that applies. `approved` is None before the
    Principal decides, then True or False."""
    if authority == "false":
        return DECLINED
    if surface == "network" and not trusted:
        return DECLINED  # audience row (10.1; 16.3, last paragraph)
    if surface == "local" or EXPOSURE.index(surface) > EXPOSURE.index(depth):
        return DECLINED  # depth row: never pending
    if not held:
        return DECLINED  # 14.4: absence is reported as a refusal
    if authority == "approval_required" or gate == "principal_approval":
        if approved is None:
            return PENDING
        if not approved:
            return DECLINED
    if gate == "consent" and not consented:
        return DECLINED  # the consent path of 14.5; an approval is no consent
    return GRANTED


def _interest(authority, surface, gate, held) -> StandingInterest:
    conditions = {"x": "value-x"} if held else {}
    return StandingInterest(
        id="local:si",
        principal_ref="local:principal",
        interest=ConditionalInterest(action="consider", conditions=conditions),
        disclosure_policy=DisclosurePolicy(
            attributes={"x": DisclosureClass(surface=Surface(surface), gate=Gate(gate))}
        ),
        authority=AuthoritySpec(
            levels={
                Authority.PROBE: AuthorityValue.TRUE,
                Authority.DISCLOSE: AuthorityValue(authority),
                Authority.INTRODUCE: AuthorityValue.TRUE,
            }
        ),
    )


def _pair(authority, surface, gate, depth, trusted, consented, held):
    a = Agent(ref="agent:a", standing_interest=_interest("true", "session", "none", False))
    b = Agent(
        ref="agent:b",
        standing_interest=_interest(authority, surface, gate, held),
        trust_properties={TRUSTED_NETWORK_MEMBER} if trusted else set(),
    )
    accept = b.handle_session_open(
        a.open_session("s-1", purpose="test", max_depth=Surface(depth))
    )
    a.confirm_accept(accept)
    if consented:
        b.consents.granted_attributes.add("x")
    return a, b


CASES = list(
    itertools.product(
        ["true", "false", "approval_required"],
        EXPOSURE,
        ["none", "consent", "principal_approval"],
        ["network", "session"],
        [False, True],
        [False, True],
        [False, True],
    )
)


@pytest.mark.parametrize("decision", [True, False])
@pytest.mark.parametrize(
    "authority,surface,gate,depth,trusted,consented,held",
    CASES,
)
def test_a_disclosure_is_answered_in_the_order_of_16_3(
    authority, surface, gate, depth, trusted, consented, held, decision
):
    case = (authority, surface, gate, depth, trusted, consented, held)
    a, b = _pair(*case)
    request = a.request_disclosure("x", purpose="test")
    first = b.handle_disclosure_request(request)
    assert first.status.value == oracle(*case, approved=None)

    if first.status is not DisclosureStatus.PENDING_PRINCIPAL_APPROVAL:
        # Terminal at once: there is nothing for the Principal to answer.
        with pytest.raises(ProtocolError):
            b.principal_answers_disclosure(request, granted=decision)
        return

    a.session.record_disclosure(first)
    terminal = b.principal_answers_disclosure(request, granted=decision)
    assert terminal.status.value == oracle(*case, approved=decision)
    assert terminal.status is not DisclosureStatus.PENDING_PRINCIPAL_APPROVAL
    if terminal.status is DisclosureStatus.GRANTED:
        assert terminal.value == "value-x"
    else:
        assert terminal.value is None
    a.session.record_disclosure(terminal)
    # Exactly one terminal response: the request is discharged on both sides.
    with pytest.raises(ProtocolError):
        b.principal_answers_disclosure(request, granted=decision)
    assert not a.session.pending_requests
    assert not b.session.pending_requests


def test_an_approval_is_rechecked_against_the_policy_in_force():
    """16.3: an approval cannot resurrect what the current policy refuses."""
    case = ("approval_required", "session", "none", "session", False, False, True)
    a, b = _pair(*case)
    request = a.request_disclosure("x", purpose="test")
    assert b.handle_disclosure_request(request).status.value == PENDING
    b.standing_interest.disclosure_policy.attributes["x"] = DisclosureClass(
        surface=Surface.LOCAL
    )
    assert b.principal_answers_disclosure(request, granted=True).status.value == DECLINED
