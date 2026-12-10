"""The `incompatible` row of Section 17.2, taken by the Agent (E-19).

"session_status reaches incompatible -> CLOSED", from any stage, and the
requester sends the SessionClose. Before E-19 the reference modelled the
transition (`Session.fail_incompatible`) and left taking it to its caller.
"""

from __future__ import annotations

import json
from itertools import product

import pytest
from test_profiles import PROFILES, ROLE_VALUES, _agent_from_manifest

from gidp.objects import Claim, SessionClose
from gidp.session import Phase, ProtocolError
from gidp.vocab import ClaimOperator, ClaimResult, CloseReason, SessionStatus, Surface

SKILLS = ("python", "sql", "go")


def _session(held_by_answerer, initiator_asks):
    manifest = json.loads((PROFILES / "recruiting-0.1.profile.json").read_text())
    profile_id = manifest["profile"]["id"]
    a = _agent_from_manifest("A", manifest)
    b = _agent_from_manifest("B", manifest)
    for agent, role in ((a, "candidate"), (b, "employer")):
        agent.profile_roles[profile_id] = role
        agent.standing_interest.interest.conditions.update(ROLE_VALUES[profile_id][role])
    asker, answerer = (a, b) if initiator_asks else (b, a)
    asker.standing_interest.interest.conditions["skills"] = ["kubernetes"]
    answerer.standing_interest.interest.conditions["skills"] = list(held_by_answerer)
    from gidp.objects import DisclosureClass

    answerer.standing_interest.disclosure_policy.attributes["skills"] = DisclosureClass(
        surface=Surface.DISCOVERY)
    a.confirm_accept(b.handle_session_open(
        a.open_session("s-e19", purpose="t", profile=profile_id)))
    return asker, answerer


@pytest.mark.parametrize("initiator_asks", [True, False], ids=["initiator", "responder"])
def test_an_incompatible_closes_both_sides_and_the_requester_sends_the_close(
    initiator_asks,
):
    """Property: for every set of three skills the answerer may hold, asked
    in one batch by either side, the session closes on both sides with
    reason `incompatible` exactly when one skill is missing; the requester,
    and only it, produces the SessionClose; and a closed side refuses any
    further question. Oracle: set membership, without the library."""
    for mask in product([False, True], repeat=len(SKILLS)):
        held = [s for s, h in zip(SKILLS, mask, strict=True) if h]
        asker, answerer = _session(held, initiator_asks)
        request = asker.ask([Claim(key="skills", operator=ClaimOperator.INTERSECTS,
                                   value=[s]) for s in SKILLS])
        response = answerer.handle_compatibility_request(request)
        close = asker.receive_compatibility_response(response, request)
        expected = [ClaimResult.COMPATIBLE if s in held else ClaimResult.INCOMPATIBLE
                    for s in SKILLS]
        assert [o.result for o in response.results] == expected, held
        if all(mask):
            assert close is None, held
            for side in (asker, answerer):
                assert side.session.phase is not Phase.CLOSED, held
            continue
        assert response.session_status is SessionStatus.INCOMPATIBLE, held
        assert isinstance(close, SessionClose), held
        assert close.reason is CloseReason.INCOMPATIBLE, held
        for side in (asker, answerer):
            assert side.session.phase is Phase.CLOSED, held
            assert side.session.close_reason is CloseReason.INCOMPATIBLE, held
            assert side.session.status() is SessionStatus.INCOMPATIBLE, held
            with pytest.raises(ProtocolError):
                side.ask([Claim(key="skills", operator=ClaimOperator.INTERSECTS,
                                value=["rust"])])
        # The close reaches a side that is already closed: closes may cross,
        # and the arrival is not an error.
        answerer.session.record_close(close)
        assert answerer.session.close_reason is CloseReason.INCOMPATIBLE
