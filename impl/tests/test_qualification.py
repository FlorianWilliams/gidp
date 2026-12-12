"""Each side qualifies by itself, before its next message (Section 17.3).

After every event that changes the evaluation or empties a pending slot,
and before emitting any further message, a side re-evaluates the entry
conditions of Section 15.2 over the propositions standing at that moment.
A responder's transition follows its own conditions alone; the initiator's
transition and its Opportunity are one event, conditioned also on the
responder's last reported status (Section 14.6). The reference left the
transition to its caller (review of the 0.2 draft, R-23).

Nothing below calls ``qualify()``. Every exchange of up to three questions,
from either side, over values that answer `compatible`,
`conditionally_compatible`, `unknown` or `incompatible`, is played; after
every call the oracle reads the results that crossed the wire and says
whether each side is qualified, closed or still exploring, and whether the
initiator has emitted exactly one Opportunity.
"""

from __future__ import annotations

import itertools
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
from gidp.session import Phase  # noqa: E402
from gidp.vocab import (  # noqa: E402
    Authority,
    AuthorityValue,
    ClaimOperator,
    ClaimResult,
    SessionStatus,
    Surface,
)

QUALIFYING = {ClaimResult.COMPATIBLE, ClaimResult.CONDITIONALLY_COMPATIBLE}

#: What the asked side holds for a question, by the outcome wanted: the same
#: value at a session surface (compatible), the same value kept local
#: (coarsened), no value (unknown), another value (incompatible).
OUTCOMES = ("match", "local", "absent", "other")


def _interest(ref: str, held: dict[str, tuple[str, Surface]]) -> StandingInterest:
    return StandingInterest(
        id=f"local:{ref}",
        principal_ref=f"local:{ref}",
        interest=ConditionalInterest(
            action="consider",
            conditions={key: value for key, (value, _) in held.items()},
        ),
        disclosure_policy=DisclosurePolicy(
            attributes={
                key: DisclosureClass(surface=surface)
                for key, (_, surface) in held.items()
            }
        ),
        authority=AuthoritySpec(
            levels={
                Authority.PROBE: AuthorityValue.TRUE,
                Authority.DISCLOSE: AuthorityValue.TRUE,
                Authority.INTRODUCE: AuthorityValue.TRUE,
            }
        ),
    )


def _held(questions, side):
    held = {}
    for n, (asker, outcome) in enumerate(questions):
        if asker == side or outcome == "absent":
            continue
        value = "v" if outcome != "other" else "w"
        surface = Surface.LOCAL if outcome == "local" else Surface.SESSION
        held[f"k{n}"] = (value, surface)
    return held


def _oracle(known, pending, closed, report):
    """The phase a side must be in, from what crossed the wire alone: the
    results it knows, whether a request of its own is unanswered, and, for
    the initiator, whether the responder last reported
    `potentially_compatible` (None for the responder, which needs no
    report)."""
    if closed:
        return "closed"
    if (
        not pending
        and known
        and all(r in QUALIFYING for r in known)
        and ClaimResult.COMPATIBLE in known
        and report is not False
    ):
        return "qualified"
    return "exploring"


SEQUENCES = [
    tuple(zip(askers, outcomes, strict=True))
    for n in (1, 2, 3)
    for askers in itertools.product("ab", repeat=n)
    for outcomes in itertools.product(OUTCOMES, repeat=n)
]


@pytest.mark.parametrize("questions", SEQUENCES, ids=repr)
def test_each_side_qualifies_by_itself_before_its_next_message(questions):
    a = Agent(ref="agent:a", standing_interest=_interest("a", _held(questions, "a")))
    b = Agent(ref="agent:b", standing_interest=_interest("b", _held(questions, "b")))
    a.confirm_accept(b.handle_session_open(a.open_session("s", purpose="test")))
    sides = {"a": a, "b": b}
    known = {"a": [], "b": []}
    pending = {"a": False, "b": False}
    report = False  # the responder's last reported status, as a has seen it
    closed = {"a": False, "b": False}

    def check():
        for name, agent in sides.items():
            expected = _oracle(
                known[name], pending[name], closed[name],
                report if name == "a" else None
            )
            phase = agent.session.phase
            got = (
                "closed" if phase is Phase.CLOSED
                else "qualified" if phase is Phase.QUALIFIED
                else "exploring"
            )
            # Once taken, the transition is kept (15.2): a later result or
            # question does not undo it.
            kept = got == "qualified" and agent.session.opportunity_emitted
            assert got == expected or (kept and expected == "exploring"), (
                name, questions, known[name], got, expected)
        emitted = getattr(a, "opportunity", None)
        assert (emitted is not None) == a.session.opportunity_emitted
        assert getattr(b, "opportunity", None) is None, "only the initiator emits"

    for n, (asker, _) in enumerate(questions):
        if closed["a"] or closed["b"]:
            break
        answerer = "b" if asker == "a" else "a"
        asking, answering = sides[asker], sides[answerer]
        request = asking.ask(
            [Claim(key=f"k{n}", operator=ClaimOperator.EQUALS, value="v")]
        )
        pending[asker] = True
        response = answering.handle_compatibility_request(request)
        result = response.results[0].result
        known[answerer].append(result)
        # The responder closes on the incompatible it sends (17.2).
        closed[answerer] = response.session_status is SessionStatus.INCOMPATIBLE
        check()
        close = asking.receive_compatibility_response(response, request)
        known[asker].append(result)
        pending[asker] = False
        if asker == "a":
            report = response.session_status is SessionStatus.POTENTIALLY_COMPATIBLE
        closed[asker] = close is not None
        check()


def test_a_pending_wait_that_empties_is_the_event_that_qualifies():
    """A responder whose conditions hold while a consent it answered is
    still outstanding qualifies on the event that empties the slot (17.3),
    without a further message to trigger it."""
    from gidp.vocab import ConsentAction

    held = {"k0": ("v", Surface.SESSION)}
    a = Agent(ref="agent:a", standing_interest=_interest("a", {}))
    b = Agent(ref="agent:b", standing_interest=_interest("b", held))
    a.confirm_accept(b.handle_session_open(a.open_session("s", purpose="test")))
    consent = a.request_consent(ConsentAction.DISCLOSE_ATTRIBUTES, ["k0"])
    answer = b.handle_consent_request(consent)
    request = a.ask([Claim(key="k0", operator=ClaimOperator.EQUALS, value="v")])
    response = b.handle_compatibility_request(request)
    assert response.results[0].result is ClaimResult.COMPATIBLE
    assert b.session.phase is Phase.EXPLORING, "the consent slot is still occupied"
    b.session.record_consent(answer, discharge=False)
    assert b.session.phase is Phase.QUALIFIED
