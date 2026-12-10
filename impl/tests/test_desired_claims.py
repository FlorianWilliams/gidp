"""Desired claims (0.2 session-model draft, E-25).

A desired claim is answered like any other and counts for nothing in the
entry conditions: an `incompatible` on it neither closes the session nor
prevents qualification, and the Opportunity reports how many desired
claims each role asked and how many were answered `compatible`.
"""

from __future__ import annotations

import json
from itertools import chain, combinations, product

import pytest
from test_profiles import (
    OPERATORS,
    PROBE_CLAIMS,
    PROFILES,
    ROLE_VALUES,
    _agent_from_manifest,
    _exchange,
    _predicate_claim,
)

from gidp.objects import Claim, DisclosureClass
from gidp.session import ProtocolError
from gidp.vocab import ClaimOperator, ClaimResult, Feature, SessionStatus, Surface

SKILLS = ("python", "sql", "go", "rust")
#: How the candidate's policy classes skills: answered at the session
#: surface, or evaluation-only and so coarsened (Section 15.5).
SURFACES = (Surface.DISCOVERY, None)


def _subsets(items):
    return chain.from_iterable(combinations(items, n) for n in range(len(items) + 1))


def _recruiting():
    return json.loads((PROFILES / "recruiting-0.1.profile.json").read_text())


def _session(manifest, held_skills, features=(Feature.DESIRED_CLAIMS,), surface=None):
    """A, the candidate, opens; B is the employer."""
    profile_id = manifest["profile"]["id"]
    a = _agent_from_manifest("A", manifest)
    b = _agent_from_manifest("B", manifest)
    for agent in (a, b):
        agent.supported_features = set(features) | {Feature.DEPENDENCY_PRIMITIVES}
    for agent, role in ((a, "candidate"), (b, "employer")):
        agent.profile_roles[profile_id] = role
        agent.standing_interest.interest.conditions.update(
            ROLE_VALUES[profile_id][role]
        )
    a.standing_interest.interest.conditions["skills"] = list(held_skills)
    if surface is not None:
        a.standing_interest.disclosure_policy.attributes["skills"] = DisclosureClass(
            surface=surface)
    a.confirm_accept(b.handle_session_open(a.open_session(
        "s-desired", purpose="t", profile=profile_id, features=list(features))))
    return a, b


def _skill(name, desired):
    return Claim(key="skills", operator=ClaimOperator.INTERSECTS, value=[name],
                 desired=desired)


@pytest.mark.parametrize("held", list(_subsets(SKILLS)), ids=lambda s: "+".join(s) or "none")
def test_a_desired_claim_counts_for_nothing_but_its_tally(held):
    """Property: for every set of skills the candidate holds and every split
    of four asked skills into required and desired, the session closes on
    an `incompatible` exactly when a required skill is missing, qualifies
    exactly when none is (the desired answers, whatever they are, change
    nothing), and the Opportunity's tally for the employer is the number of
    desired skills asked and the number the candidate holds, counted as
    `compatible` or `conditionally_compatible` by how the candidate's policy
    classes skills. Oracle: set inclusion and intersection, computed
    without the library."""
    manifest = _recruiting()
    profile_id = manifest["profile"]["id"]
    for surface, desired in product(SURFACES, _subsets(SKILLS)):
        held_result = (ClaimResult.COMPATIBLE if surface is Surface.DISCOVERY
                       else ClaimResult.CONDITIONALLY_COMPATIBLE)
        required = [s for s in SKILLS if s not in desired]
        a, b = _session(manifest, held, surface=surface)
        for key, operator, value in PROBE_CLAIMS[profile_id]:
            _exchange(a, b, Claim(key=key, operator=OPERATORS[operator], value=value))
        request = b.ask([_skill(s, s in desired) for s in SKILLS])
        response = a.handle_compatibility_request(request)
        b.receive_compatibility_response(response, request)
        expected = {s: (held_result if s in held else ClaimResult.INCOMPATIBLE)
                    for s in SKILLS}
        assert [o.result for o in response.results] == [expected[s] for s in SKILLS]
        missing = [s for s in required if s not in held]
        case = (surface, held, desired)
        if missing:
            assert a.session.status() is SessionStatus.INCOMPATIBLE, case
            assert b.session.status() is SessionStatus.INCOMPATIBLE, case
            continue
        assert a.session.status() is SessionStatus.OPEN, case
        assert b.session.status() is SessionStatus.OPEN, case
        predicate = _predicate_claim(manifest)
        _exchange(b, a, predicate)
        response = _exchange(a, b, predicate)
        assert response.session_status is SessionStatus.POTENTIALLY_COMPATIBLE, case
        assert b.session.qualify() is True, case
        assert a.session.qualify() is True, case
        opportunity = a.session.build_opportunity(
            structure="t", expires_at=__import__("test_review_findings")._soon(),
            identity_status={},
        )
        tally = {role: (t.asked, t.compatible, t.conditionally_compatible)
                 for role, t in (opportunity.desired or {}).items()}
        met = len([s for s in desired if s in held])
        counts = (met, 0) if held_result is ClaimResult.COMPATIBLE else (0, met)
        assert tally == ({"responder": (len(desired), *counts)} if desired else {}), case
        # The dimension counts describe the entry conditions only: skills
        # count once when a required skill was asked, never for a desired one.
        dimensions = set(manifest["qualification"]["required_dimensions"])
        if required:
            dimensions.add("skills")
        assert opportunity.evaluated_dimensions == len(dimensions), case


def test_a_desired_claim_needs_the_feature():
    """Section 14.1: a field a peer has not agreed to is not sent, and a
    responder refuses one it receives."""
    manifest = _recruiting()
    a, b = _session(manifest, ["python"], features=())
    with pytest.raises(ProtocolError):
        b.ask([_skill("go", True)])
    request = b.ask([_skill("go", False)])
    smuggled = request.model_copy(update={"claims": [
        request.claims[0].model_copy(update={"desired": True})]})
    with pytest.raises(ProtocolError):
        a.handle_compatibility_request(smuggled)


def test_an_incompatible_desired_result_is_not_withdrawn():
    """The supersession rule is unchanged: withdrawing a desired
    `incompatible` and asking a neighbouring value would open the bisection
    path a condition closes (Section 24.3)."""
    manifest = _recruiting()
    a, b = _session(manifest, ["python"])
    request = b.ask([_skill("go", True)])
    response = a.handle_compatibility_request(request)
    b.receive_compatibility_response(response, request)
    assert response.results[0].result is ClaimResult.INCOMPATIBLE
    assert b.session.status() is SessionStatus.OPEN
    with pytest.raises(ProtocolError):
        b.ask([Claim(key="skills", operator=ClaimOperator.INTERSECTS, value=["rust"],
                     desired=True, supersedes=[request.claims[0].claim_id])])
