"""The two disclosure controls, tested against what they promise.

Each test states a guarantee and checks it exhaustively on a small domain,
against an oracle that does not share the control's code: it rebuilds a
responder holding each candidate value and replays the same claims through
the real Agent. A control that is wrong about what an answer reveals, for
whatever reason, disagrees with the oracle. Tests of reported cases are in
`test_release_review.py`; these are the properties those cases violated
(see `VERIFICATION.md`).

Shapes covered: integers, decimals, thresholds, ranges, labels, lists, and
the four dependency primitives; operators: all four core operators.
"""

from __future__ import annotations

import random
import sys
from math import log2
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_conformance import _interest  # noqa: E402

from gidp.agent import Agent  # noqa: E402
from gidp.auditing import (  # noqa: E402
    BitBudget,
    GranularityLattice,
    LatticeDomainError,
)
from gidp.evaluation import DEPENDENCY_KEYS  # noqa: E402
from gidp.objects import (  # noqa: E402
    AuthoritySpec,
    Claim,
    CompatibilityResponse,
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
    ConsentAction,
    Feature,
    Surface,
)

OPERATORS = tuple(ClaimOperator)
KEY = "x"


def _holding(key: str, value: Any) -> StandingInterest:
    if key in DEPENDENCY_KEYS:
        interest = ConditionalInterest(action="consider", **{key: list(value)})
    else:
        interest = ConditionalInterest(action="consider", conditions={key: value})
    return StandingInterest(
        id="local:si",
        principal_ref="local:p",
        interest=interest,
        disclosure_policy=DisclosurePolicy(
            attributes={key: DisclosureClass(surface=Surface.LOCAL)}
        ),
        authority=AuthoritySpec(
            levels={Authority.PROBE: AuthorityValue.TRUE}, evidence_ref="urn:demo"
        ),
    )


def _transcript(key: str, value: Any, audit, claims: list[Claim]) -> tuple:
    """Every answer a responder holding `value` gives to `claims`, in order."""
    a = Agent(ref="agent:a", standing_interest=_interest())
    b = Agent(ref="agent:b", standing_interest=_holding(key, value),
              disclosure_audit=audit, query_budget=1_000_000)
    out = []
    for n, claim in enumerate(claims):
        if b.session is None or b.session.phase is Phase.CLOSED:
            # An `incompatible` closes the session (Section 17.2, E-19). The
            # audit belongs to the responder's Standing Interest and spans
            # sessions, so the next question opens a new one.
            opened = a.open_session(
                f"s-{n}", purpose="test", features=[Feature.DEPENDENCY_PRIMITIVES]
            )
            a.confirm_accept(b.handle_session_open(opened))
        response = b.handle_compatibility_request(a.ask([claim.model_copy()]))
        assert isinstance(response, CompatibilityResponse)
        out.append(response.results[0].result)
    return tuple(out)


def _shapes(top: int) -> list[Any]:
    """Every question shape over 0..top-1: bands, open bands, points,
    lists, and a decimal point."""
    shapes: list[Any] = [{"min": lo, "max": hi} for lo in range(top) for hi in range(lo, top)]
    shapes += [{"min": v} for v in range(top)] + [{"max": v} for v in range(top)]
    shapes += list(range(top)) + [[v] for v in range(top)] + [top / 2 + 0.5]
    return shapes


# -- the lattice: resolution is one cell, for every shape the value can take ---


WIDTH, TOP = 4, 12


def _cell(v: int) -> int:
    return v // WIDTH


LATTICE_VALUES = {
    "scalar": ([v for v in range(TOP)], lambda v: (_cell(v),)),
    "threshold": ([{"min": v} for v in range(TOP)], lambda v: (_cell(v["min"]),)),
    "range": (
        [{"min": lo, "max": hi} for lo in range(TOP) for hi in range(lo, TOP)],
        lambda v: (_cell(v["min"]), _cell(v["max"])),
    ),
}


@pytest.mark.parametrize("shape", sorted(LATTICE_VALUES))
def test_no_question_distinguishes_values_in_the_same_cells(shape):
    """Guarantee: under a lattice, two values whose bounds fall in the same
    cells receive identical answers to every question, under every
    operator. The lattice decides what is admissible; nothing is filtered
    by the test."""
    values, cells_of = LATTICE_VALUES[shape]
    claims = [Claim(key=KEY, operator=op, value=s) for op in OPERATORS for s in _shapes(TOP)]
    seen: dict[tuple, set[tuple]] = {}
    for value in values:
        lattice = GranularityLattice(widths={KEY: WIDTH})
        seen.setdefault(cells_of(value), set()).add(_transcript(KEY, value, lattice, claims))
    assert all(len(t) == 1 for t in seen.values())


@pytest.mark.parametrize("value", [39.5, {"min": 39.5}, {"min": 20, "max": 39.5}, [1.5], True])
def test_a_value_the_lattice_cannot_cover_raises_on_every_question(value):
    """Guarantee: a value outside the lattice's integer domain is a
    configuration error, raised whatever is asked, never answered."""
    lattice = GranularityLattice(widths={KEY: WIDTH})
    for operator in OPERATORS:
        for shape in _shapes(TOP)[::7]:
            with pytest.raises(LatticeDomainError):
                _transcript(KEY, value, lattice,
                            [Claim(key=KEY, operator=operator, value=shape)])


# -- the budget: what is revealed never exceeds it, and is what it records ----


def _sequences(claims: list[Claim], n: int, seed: int) -> list[list[Claim]]:
    rng = random.Random(seed)
    out = [list(claims)]
    for _ in range(n):
        order = list(claims)
        rng.shuffle(order)
        out.append(order)
    return out


BUDGET_CASES = {
    "threshold": (KEY, [{"min": v} for v in range(8)],
                  [s for s in _shapes(8) if isinstance(s, dict)]),
    "scalar": (KEY, list(range(8)), _shapes(8)),
    "label": (KEY, ["a", "b", "c", "d"], ["a", "b", "c", "d", ["a", "b"], ["c"]]),
    "list": (KEY, [["a"], ["b"], ["a", "b"], ["c"]],
             [["a"], ["b"], ["c"], ["a", "c"], "a"]),
    **{
        key: (key, [["cap-1"], ["cap-2"], ["cap-3"], ["cap-1", "cap-2"]],
              [["cap-1"], ["cap-2"], ["cap-3"], ["cap-1", "cap-3"]])
        for key in DEPENDENCY_KEYS
    },
}


@pytest.mark.parametrize("case", sorted(BUDGET_CASES))
@pytest.mark.parametrize("bits", [0.0, 1.0, 2.0])
def test_the_budget_holds_and_records_what_is_revealed(case, bits):
    """Guarantee: whatever sequence of claims is asked, what the answers
    reveal about the value, computed by the oracle, never exceeds the
    budget, and equals what the budget records as disclosed."""
    key, prior, shapes = BUDGET_CASES[case]
    claims = [Claim(key=key, operator=op, value=s) for op in OPERATORS for s in shapes]
    total = log2(len(prior))
    for sequence in _sequences(claims, n=3, seed=len(case)):
        budgets = {i: BitBudget(priors={key: tuple(prior)}, budget_bits=bits)
                   for i in range(len(prior))}
        transcripts = {i: _transcript(key, prior[i], budgets[i], sequence)
                       for i in range(len(prior))}
        for i in range(len(prior)):
            consistent = [j for j in transcripts if transcripts[j] == transcripts[i]]
            revealed = total - log2(len(consistent))
            assert revealed <= bits + 1e-9, (case, prior[i], revealed)
            assert budgets[i].disclosed(key) == pytest.approx(revealed), (case, prior[i])


# -- consent: nothing a session grants reaches another session ---------------


def _blank_peer() -> Agent:
    """A peer holding nothing private, so that any value it names is a
    question and never its own (Section 14.3)."""
    return Agent(ref="agent:c", standing_interest=_interest(
        interest=ConditionalInterest(action="consider",
                                     conditions={"domain": ["enterprise_software"]}),
        disclosure_policy=DisclosurePolicy(
            attributes={"domain": DisclosureClass(surface=Surface.DISCOVERY)}),
    ))


def _probe_new_session(b: Agent, attributes: list[str]) -> tuple:
    """What brand-new peers obtain from `b`: one disclosure request and one
    claim naming the held value, per attribute."""
    out = []
    for n, attribute in enumerate(attributes):
        # A session per attribute: a provisional answer would otherwise hold
        # the direction's slot (Section 17.2) and block the next request.
        c = _blank_peer()
        c.confirm_accept(b.handle_session_open(c.open_session(f"s-new-{n}", purpose="test")))
        response = b.handle_disclosure_request(c.request_disclosure(attribute, purpose="q"))
        out.append((attribute, response.status, response.value))
        c.session.record_disclosure(response)
        held = b.standing_interest.interest.conditions[attribute]
        answer = b.handle_compatibility_request(
            c.ask([Claim(key=attribute, operator=ClaimOperator.EQUALS, value=held)])
        )
        out.append((attribute, answer.results[0].result))
    return tuple(out)


def test_a_new_session_obtains_exactly_what_a_fresh_agent_would_give():
    """Guarantee (Section 14.5): consent is scoped to a session. After a
    session in which consents were granted, identity included, a new peer
    obtains from the same Agent instance exactly what it would obtain from
    an Agent that never held a session."""
    from test_review_findings import _identity_revealed_pair

    a, b = _identity_revealed_pair()
    response = b.handle_consent_request(
        a.request_consent(ConsentAction.DISCLOSE_ATTRIBUTES, ["open_attribute", "identity"])
    )
    a.record_consent(response)
    b.session.record_consent(response, discharge=False)
    attributes = sorted(b.standing_interest.interest.conditions)
    fresh = Agent(ref="agent:b", standing_interest=b.standing_interest.model_copy(deep=True))
    assert _probe_new_session(b, attributes) == _probe_new_session(fresh, attributes)


# -- PROBE approval: nothing is answered before the Principal decides --------


def test_nothing_is_answered_while_probe_awaits_approval():
    """Guarantee (Section 16.3): with PROBE `approval_required`, no claim of
    any shape, on any attribute, receives an answer before the Principal
    decides; the request is held and nothing is emitted."""
    held = _holding(KEY, 5).model_copy(deep=True)
    held.authority.levels[Authority.PROBE] = AuthorityValue.APPROVAL_REQUIRED
    a = Agent(ref="agent:a", standing_interest=_interest())
    b = Agent(ref="agent:b", standing_interest=held)
    a.confirm_accept(b.handle_session_open(a.open_session("s-p", purpose="test")))
    for operator in OPERATORS:
        for shape in _shapes(8):
            request = a.ask([Claim(key=KEY, operator=operator, value=shape)])
            assert b.handle_compatibility_request(request) is None
    assert not any(entry.event == "claim_answered" for entry in b.audit)


# -- request_id: unique within the session, whoever sends ---------------------

#: One request per letter: A or B asks a claim, or asks for a disclosure.
_REQUESTS = ("A?", "B?", "A!", "B!")


def _request_ids(sequence: tuple[str, ...]) -> list[str]:
    """Every request_id emitted in a session where the two sides send the
    requests of `sequence` in order, each answered before the next."""
    a = Agent(ref="agent:a", standing_interest=_interest())
    b = Agent(ref="agent:b", standing_interest=_interest())
    opened = a.open_session("s-ids", purpose="test")
    a.confirm_accept(b.handle_session_open(opened))
    ids = [opened.request_id]
    claim = Claim(key="domain", operator=ClaimOperator.INTERSECTS, value=["enterprise_software"])
    for n, step in enumerate(sequence):
        asker, answerer = (a, b) if step[0] == "A" else (b, a)
        if step[1] == "?":
            request = asker.ask([claim.model_copy(update={"claim_id": f"c{n}"})])
            asker.receive_compatibility_response(
                answerer.handle_compatibility_request(request), request
            )
        else:
            request = asker.request_disclosure("open_attribute", purpose="q")
            asker.session.record_disclosure(answerer.handle_disclosure_request(request))
        ids.append(request.request_id)
    return ids


@pytest.mark.parametrize("length", [1, 2, 3, 4])
def test_request_ids_are_unique_within_the_session(length):
    """Guarantee (Section 14): every request-type object carries a
    request_id unique within the session. The oracle is the list of
    request_ids that crossed the wire, whichever side sent them; every
    interleaving of claims and disclosure requests up to four requests is
    played."""
    from itertools import product

    for sequence in product(_REQUESTS, repeat=length):
        ids = _request_ids(sequence)
        assert len(ids) == len(set(ids)), (sequence, ids)


# -- a profile's budget: no questioner learns more than the manifest allows --
#
# E-18. The oracle does not use the library: it computes, by interval
# arithmetic over the hypothesis space the manifest declares, which
# hypotheses are consistent with the answers that crossed the wire, and
# checks that their number never falls below the prior over 2^bits. It also
# checks that a refusal depends only on the questions and answers so far.

PROFILES = Path(__file__).resolve().parents[2] / "profiles"


def _budget_manifest() -> dict[str, Any]:
    import json

    return json.loads((PROFILES / "co-investment-0.1.profile.json").read_text())


def _oracle_space(manifest: dict[str, Any], key: str) -> list[tuple[int, int]]:
    spec = manifest["budget"]["granularity"][key]
    edges = spec["edges"]
    return [
        (edges[i], edges[j + 1] - 1)
        for i in range(len(edges) - 1)
        for j in range(i, len(edges) - 1)
    ]


def _oracle_yes(band: tuple[int, int], claim: Claim) -> bool:
    low, high = band
    if claim.operator is ClaimOperator.COMPATIBLE_WITH:
        return low <= claim.value <= high
    return low <= claim.value["max"] and high >= claim.value["min"]


def _budget_claims(manifest: dict[str, Any]) -> list[Claim]:
    edges = manifest["budget"]["granularity"]["ticket_eur"]["edges"]
    points = [
        Claim(key="ticket_eur", operator=ClaimOperator.COMPATIBLE_WITH, value=edges[k])
        for k in (0, 4, 8)
    ]
    bands = [
        Claim(
            key="ticket_eur",
            operator=ClaimOperator.OVERLAPS,
            value={"min": edges[a], "max": edges[b] - 1},
        )
        for a, b in ((0, 3), (3, 6))
    ]
    return points + bands


def _ask_across_sessions(manifest, value, claims, ceiling=None) -> list[ClaimResult]:
    """One responder holding `value`, asked `claims` one per session, by a
    new counterparty each time: the budget is per Standing Interest, so a
    new session or a new questioner does not reset it."""
    from test_profiles import SAMPLE_VALUES, _agent_from_manifest

    profile_id = manifest["profile"]["id"]
    sample = dict(SAMPLE_VALUES[profile_id])
    sample["ticket_eur"] = {"min": value[0], "max": value[1]}
    responder = _agent_from_manifest("R", manifest)
    responder.standing_interest.interest.conditions.update(sample)
    if ceiling is not None:
        responder.standing_interest.disclosure_policy.budget_bits["ticket_eur"] = ceiling
    answers = []
    for n, claim in enumerate(claims):
        asker = _agent_from_manifest(f"Q{n}", manifest)
        asker.confirm_accept(
            responder.handle_session_open(
                asker.open_session(f"s-{n}", purpose="probe", profile=profile_id)
            )
        )
        request = asker.ask([claim.model_copy()])
        response = responder.handle_compatibility_request(request)
        answers.append(response.results[0].result)
    return answers


@pytest.mark.parametrize(
    "length, ceiling", [(1, None), (2, None), (3, None), (1, 1), (2, 1)]
)
def test_a_profile_budget_bounds_what_any_sequence_of_questions_reveals(
    length, ceiling
):
    """With a Principal's own lower budget (`ceiling`), the lower one binds."""
    import itertools

    manifest = _budget_manifest()
    space = _oracle_space(manifest, "ticket_eur")
    bits = manifest["budget"]["bits_per_attribute"]["ticket_eur"]
    if ceiling is not None:
        bits = min(bits, ceiling)
    claims = _budget_claims(manifest)
    decisions: dict[tuple, set[bool]] = {}
    for sequence in itertools.product(claims, repeat=length):
        for value in space:
            answers = _ask_across_sessions(manifest, value, sequence, ceiling)
            consistent = [
                band
                for band in space
                if all(
                    answer is ClaimResult.DECLINED
                    or (answer is not ClaimResult.INCOMPATIBLE)
                    == _oracle_yes(band, claim)
                    for claim, answer in zip(sequence, answers, strict=True)
                )
            ]
            assert value in consistent
            revealed = log2(len(space)) - log2(len(consistent))
            assert revealed <= bits + 1e-9, (sequence, value, answers, revealed)
            for n in range(length):
                history = tuple(
                    (id(c), a) for c, a in zip(sequence[:n], answers[:n], strict=True)
                ) + (id(sequence[n]),)
                decisions.setdefault(history, set()).add(
                    answers[n] is ClaimResult.DECLINED
                )
    for history, refused in decisions.items():
        assert len(refused) == 1, ("a refusal depended on the value", history)


# -- a shaped value: the answer is about the set the holder accepts ---------
#
# E-20. A floor accepts its value and more, a ceiling its value and less, a
# point only itself. The oracle reads the shape from the test's own table
# and answers by set intersection, without the library.

ORACLE_SETS = {
    "point": lambda v: (v, v),
    "floor": lambda v: (v, float("inf")),
    "ceiling": lambda v: (float("-inf"), v),
}


def _shaped_manifest(shape: Any) -> dict[str, Any]:
    manifest = _budget_manifest()
    manifest.pop("budget")
    manifest["attributes"]["lead_commitment_eur"]["shape"] = shape
    return manifest


def _lead_answer(manifest, role, value, band) -> ClaimResult:
    from test_profiles import SAMPLE_VALUES, _agent_from_manifest

    profile_id = manifest["profile"]["id"]
    asker = _agent_from_manifest("Q", manifest)
    responder = _agent_from_manifest("R", manifest)
    if role is not None:
        responder.profile_roles[profile_id] = role
        asker.profile_roles[profile_id] = "follower" if role == "round" else "round"
    else:
        responder.profile_roles.pop(profile_id, None)
    responder.standing_interest.interest.conditions.update(
        dict(SAMPLE_VALUES[profile_id], lead_commitment_eur=value)
    )
    asker.confirm_accept(
        responder.handle_session_open(
            asker.open_session("s-shape", purpose="probe", profile=profile_id)
        )
    )
    request = asker.ask([
        Claim(key="lead_commitment_eur", operator=ClaimOperator.OVERLAPS,
              value={"min": band[0], "max": band[1]})
    ])
    return responder.handle_compatibility_request(request).results[0].result


SHAPE_EDGES = [0, 1000000, 2500000, 5000000, 10000000]


@pytest.mark.parametrize(
    "shape, role, held",
    [
        ("point", None, "point"),
        ("floor", None, "floor"),
        ("ceiling", None, "ceiling"),
        ({"follower": "floor", "round": "point"}, "follower", "floor"),
        ({"follower": "floor", "round": "point"}, "round", "point"),
    ],
)
def test_an_overlap_is_answered_against_the_set_the_holder_accepts(shape, role, held):
    manifest = _shaped_manifest(shape)
    values = SHAPE_EDGES
    bands = [
        (SHAPE_EDGES[a], SHAPE_EDGES[b] - 1)
        for a in range(len(SHAPE_EDGES))
        for b in range(a + 1, len(SHAPE_EDGES))
    ]
    for value in values:
        low, high = ORACLE_SETS[held](value)
        for band in bands:
            meets = low <= band[1] and high >= band[0]
            result = _lead_answer(manifest, role, value, band)
            assert (result is not ClaimResult.INCOMPATIBLE) == meets, (
                held, value, band, result
            )
            assert result is not ClaimResult.DECLINED


def test_a_shape_that_depends_on_the_role_raises_without_one():
    from gidp.profile import ProfileRoleError

    manifest = _shaped_manifest({"follower": "floor", "round": "point"})
    with pytest.raises(ProfileRoleError):
        _lead_answer(manifest, None, 1000000, (0, 2499999))


# -- E-16: an unevidenced authority level in a Handoff --------------------

#: The levels a Handoff may carry (Section 14.7 excludes COMMIT).
_HANDOFF_LEVELS = [level for level in Authority if level is not Authority.COMMIT]
#: Per level: not carried; carried without evidence; carried with evidence
#: the recipient rejects; carried with evidence the recipient accepts.
_LEVEL_STATES = ("absent", "unevidenced", "rejected", "verified")


@pytest.mark.parametrize("first", _LEVEL_STATES)
def test_an_unevidenced_level_is_treated_as_absent_and_signalled(first):
    """Section 16.2, as the 0.2 draft states it (E-16).

    Property: for every assignment of the four states to the five levels,
    the recipient keeps the Handoff (it does not close `unsupported`), the
    scope it puts in force is exactly the verified levels, and when any
    carried level is not verified it closes the handed-off session with
    reason `completed` and lists exactly those levels. Oracle: the
    assignment itself, read level by level.
    """
    from itertools import product

    from test_conformance import _pair, _soon

    from gidp.objects import Handoff, HandoffTarget, SessionClose
    from gidp.session import ProtocolError
    from gidp.vocab import CloseReason, HandoffKind, SessionState

    rest = len(_HANDOFF_LEVELS) - 1
    for tail in product(_LEVEL_STATES, repeat=rest):
        states = dict(zip(_HANDOFF_LEVELS, (first, *tail), strict=True))
        scope = [lv for lv, st in states.items() if st != "absent"]
        evidence = {
            lv: f"mandate:{st}:{lv.value}"
            for lv, st in states.items()
            if st in ("rejected", "verified")
        }
        expected_in_force = {lv for lv, st in states.items() if st == "verified"}
        expected_ignored = {
            lv for lv, st in states.items() if st in ("unevidenced", "rejected")
        }

        a, b = _pair()
        b.session.results["domain"] = ClaimResult.COMPATIBLE
        b.session.qualify()
        b.evidence_verifier = lambda level, ref: ref.startswith("mandate:verified:")
        b.granted_handoff_targets.add("urn:x")  # the consent 14.7 requires
        message = Handoff(
            session_id=b.session.session_id,
            target=HandoffTarget(kind=HandoffKind.PROTOCOL, protocol_ref="urn:x"),
            authorized_scope=scope,
            evidence=evidence,
            expires_at=_soon(),
        )
        try:
            signal = b.receive_handoff(message)
        except ProtocolError as refused:  # pragma: no cover - the defect
            raise AssertionError((states, f"refused: {refused}")) from None
        assert set(b.session.handoff_scope) == expected_in_force, states
        if expected_ignored:
            assert isinstance(signal, SessionClose), states
            assert signal.reason is CloseReason.COMPLETED, states
            assert set(signal.ignored_scope) == expected_ignored, states
            assert b.session.state is SessionState.CLOSED, states
        else:
            assert signal is None, states
            assert b.session.state is SessionState.HANDED_OFF, states


@pytest.mark.parametrize("ref", [None, "mandate:1"])
def test_a_handoff_carries_the_emitters_evidence_for_each_level(ref):
    """Section 16.2: a level with an artefact travels with its reference;
    one without travels unevidenced, with no entry (E-16)."""
    from test_conformance import _grant_handoff, _pair

    a, b = _pair()
    a.standing_interest.authority.evidence_ref = ref
    for side in (a, b):
        side.session.results["domain"] = ClaimResult.COMPATIBLE
        side.session.qualify()
    _grant_handoff(a, b, "urn:x")
    message = a.handoff("urn:x")
    assert message.authorized_scope == [Authority.NEGOTIATE_NONBINDING]
    expected = {Authority.NEGOTIATE_NONBINDING: ref} if ref else {}
    assert message.evidence == expected


def test_a_request_expires_before_the_session_it_belongs_to():
    """E-21. 0.1 names the expiry of a session (Section 17.2) and gives it
    no field; the TypeScript engine reads it as the earlier of the
    SessionOpen and SessionAccept deadlines. Under that reading every
    request the reference sends must expire before its session, or no
    request can expire while the session survives (the 0.2 deadline
    semantics). Checked for each request type, on both sides."""
    from gidp.vocab import ConsentAction

    a = Agent(ref="agent:a", standing_interest=_interest())
    b = Agent(ref="agent:b", standing_interest=_interest())
    opened = a.open_session("s-1", purpose="test")
    accept = b.handle_session_open(opened)
    a.confirm_accept(accept)
    session_ends = min(opened.expires_at, accept.expires_at)
    requests = [
        a.ask([Claim(key="domain", operator=ClaimOperator.INTERSECTS,
                     value=["enterprise_software"])]),
        b.ask([Claim(key="domain", operator=ClaimOperator.INTERSECTS,
                     value=["enterprise_software"])]),
        a.request_disclosure("open_attribute", purpose="test"),
        b.request_consent(ConsentAction.DISCLOSE_ATTRIBUTES, ["open_attribute"]),
    ]
    for request in requests:
        assert request.expires_at < session_ends, (type(request).__name__,
                                                  request.expires_at, session_ends)
