"""The profile manifest format, its validator, and the contrasted pair.

The pair is the purpose (FORMAT.md): one narrow and numeric
(co-investment), one relational and asymmetric (executive-succession),
both instances of the same manifest format, both driving the same core
through the same machinery. If both hold, verticals multiply without new
protocol work; that is the horizontality claim made testable.
"""

from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_conformance import _interest  # noqa: E402

from gidp.agent import Agent  # noqa: E402
from gidp.objects import (  # noqa: E402
    Claim,
    ConditionalInterest,
    DisclosureClass,
    DisclosurePolicy,
)
from gidp.profile import cell_edges, shape_of  # noqa: E402
from gidp.vocab import ClaimOperator, SessionStatus, Surface  # noqa: E402
from tools.validate_profile import validate_manifest  # noqa: E402

PROFILES = Path(__file__).resolve().parents[2] / "profiles"
MANIFESTS = sorted(PROFILES.glob("*.profile.json"))


def _load(name: str) -> dict:
    return json.loads((PROFILES / name).read_text())


# -- the pair validates -----------------------------------------------------


@pytest.mark.parametrize("path", MANIFESTS, ids=lambda p: p.stem)
def test_published_manifest_is_valid(path):
    assert validate_manifest(json.loads(path.read_text())) == []


def test_the_pair_is_contrasted_on_purpose():
    """One narrow and numeric, one relational and asymmetric: the claim is
    that the same format carries both."""
    assert len(MANIFESTS) >= 2
    co = _load("co-investment-0.1.profile.json")
    succ = _load("executive-succession-0.1.profile.json")
    subjects = {a["subject"] for a in succ["attributes"].values()}
    assert "side_dependent" in subjects, "the asymmetric instance is asymmetric"
    # The narrow instance is asymmetric in one numeric attribute only: the
    # lead is a floor for the follower and a fact for the round (E-20).
    sided = [k for k, a in co["attributes"].items() if a["subject"] == "side_dependent"]
    assert sided == ["lead_commitment_eur"], "the narrow instance is otherwise symmetric"
    assert isinstance(co["attributes"]["lead_commitment_eur"]["shape"], dict)
    assert any(a.get("identifying") for a in succ["attributes"].values())


# -- the validator refuses what would weaken the core -----------------------


def _co() -> dict:
    return copy.deepcopy(_load("co-investment-0.1.profile.json"))


def _expect_finding(manifest: dict, needle: str) -> None:
    findings = validate_manifest(manifest)
    assert any(needle in f for f in findings), (needle, findings)


def test_an_unknown_top_level_field_is_refused():
    broken = _co()
    broken["surfaces"] = ["public_plus"]
    _expect_finding(broken, "unknown top-level field")


def test_an_unnamespaced_extension_is_refused():
    broken = _co()
    broken["extensions"]["intended_use"] = ["dd_preparation"]
    _expect_finding(broken, "not namespaced")


def test_an_undeclared_operator_is_refused():
    broken = _co()
    broken["attributes"]["sector"]["operators"] = ["fuzzy_match"]
    _expect_finding(broken, "neither a core operator")


def test_a_retrievable_identifying_attribute_is_refused():
    broken = _load("executive-succession-0.1.profile.json")
    broken["attributes"]["principal_identity"]["retrieval"] = True
    _expect_finding(broken, "MUST NOT be retrievable")


def test_identity_in_required_dimensions_is_refused():
    broken = _load("executive-succession-0.1.profile.json")
    broken["qualification"]["required_dimensions"].append("principal_identity")
    _expect_finding(broken, "cannot require identity")


def test_an_undeclared_required_dimension_is_refused():
    broken = _co()
    broken["qualification"]["required_dimensions"].append("vibes")
    _expect_finding(broken, "not a declared attribute")


def test_a_budget_scope_cannot_be_changed():
    broken = _co()
    broken["budget"]["scope"] = "per_session"
    _expect_finding(broken, "cannot change it")


def test_a_predicate_without_its_test_is_refused():
    broken = _co()
    broken["qualification"]["joint_predicates"][0].pop("semantics")
    _expect_finding(broken, "predicate's test must be stated")


def test_generality_is_required_where_it_decides_answers():
    broken = _co()
    broken["attributes"]["geography"].pop("general_value_means")
    _expect_finding(broken, "general_value_means is required")


# -- a manifest drives the core ---------------------------------------------

OPERATORS = {
    "equals": ClaimOperator.EQUALS,
    "intersects": ClaimOperator.INTERSECTS,
    "overlaps": ClaimOperator.OVERLAPS,
}

SAMPLE_VALUES = {
    "gidp.profile.co-investment": {
        "sector": ["ai_infrastructure", "enterprise_software"],
        "geography": ["europe"],
        "ticket_eur": {"min": 100000, "max": 499999},
        "lead_commitment_eur": 1000000,
        "stage": ["seed", "series_a"],
    },
    "gidp.profile.executive-succession": {
        "role": ["ceo"],
        "sector": ["b2b_software"],
        "company_arr_eur": {"min": 10000000, "max": 79999999},
        "location": ["paris", "london"],
        "timing": ["within_6_months", "exploratory"],
        "equity_pct": {"min": 2, "max": 7},
    },
    "gidp.profile.recruiting": {
        "role_family": "software_engineering",
        "seniority": "senior",
        "location": ["france"],
        "work_mode": ["hybrid"],
        "salary_eur": 70000,
    },
    "gidp.profile.procurement": {
        "category": ["electronics"],
        "delivery_region": ["france"],
        "annual_volume_units": {"min": 0, "max": 9999},
        "unit_price_eur_cents": 499,
    },
}

#: Values that differ by side, for an attribute whose shape depends on the
#: holder's role (E-20): one sample cannot be both a floor and a ceiling
#: that a single candidate satisfies without being either side's value.
ROLE_VALUES = {
    "gidp.profile.recruiting": {
        "candidate": {"salary_eur": 70000},
        "employer": {"salary_eur": 119999},
    },
    "gidp.profile.procurement": {
        "buyer": {"unit_price_eur_cents": 499, "lead_time_days": 30},
        "supplier": {"unit_price_eur_cents": 300, "lead_time_days": 21},
    },
}

PROBE_CLAIMS = {
    "gidp.profile.co-investment": [
        ("sector", "intersects", ["ai_infrastructure"]),
        ("geography", "intersects", ["france", "europe"]),
        ("lead_commitment_eur", "overlaps", {"min": 1000000, "max": 4999999}),
        ("stage", "intersects", ["seed"]),
    ],
    "gidp.profile.executive-succession": [
        ("role", "intersects", ["ceo"]),
        ("sector", "intersects", ["b2b_software", "fintech"]),
        ("company_arr_eur", "overlaps", {"min": 20000000, "max": 59999999}),
        ("location", "intersects", ["paris"]),
    ],
    "gidp.profile.recruiting": [
        ("role_family", "equals", "software_engineering"),
        ("seniority", "intersects", ["senior", "staff"]),
        ("location", "intersects", ["france"]),
    ],
    "gidp.profile.procurement": [
        ("category", "intersects", ["electronics"]),
        ("delivery_region", "intersects", ["france"]),
        ("lead_time_days", "overlaps", {"min": 0, "max": 29}),
    ],
}


def _agent_from_manifest(name: str, manifest: dict) -> Agent:
    """Configure an Agent from the manifest alone.

    The manifest types meanings and marks retrievability; the Disclosure
    Policy remains the Principal's (FORMAT.md). The sample Principal here
    follows the obvious mapping: retrievable attributes at `discovery`,
    everything else left to the default class, `evaluation_only` -- which
    is why numeric ranges answer `conditionally_compatible` (coarsened,
    Section 15.5) while open descriptors answer `compatible`.
    """
    from gidp.objects import DisclosureClass
    from gidp.vocab import Surface

    profile_id = manifest["profile"]["id"]
    policy = {
        key: DisclosureClass(surface=Surface.DISCOVERY)
        for key, spec in manifest["attributes"].items()
        if spec.get("retrieval")
    }
    agent = Agent(
        ref=f"agent:{name}",
        standing_interest=_interest(
            interest=ConditionalInterest(
                action="consider",
                conditions=dict(SAMPLE_VALUES[profile_id]),
            ),
            disclosure_policy=DisclosurePolicy(attributes=policy),
        ),
        profiles={profile_id: manifest},
    )
    # Every budgeted attribute holds a value the budget can model, under a
    # role, or no session under the profile opens (Section 24.3, R-04).
    roles = manifest["profile"].get("roles")
    if roles:
        agent.profile_roles[profile_id] = roles[0]
    return agent


PREDICATE_CANDIDATES = {
    "gidp.profile.co-investment": 250000,
    "gidp.profile.executive-succession": 5,
    "gidp.profile.recruiting": 85000,
    "gidp.profile.procurement": 400,
}


def _exchange(asker: Agent, answerer: Agent, claim: Claim):
    request = asker.ask([claim])
    response = answerer.handle_compatibility_request(request)
    asker.receive_compatibility_response(response, request)
    return response


def _manifest_session(manifest: dict) -> tuple[Agent, Agent]:
    a = _agent_from_manifest("A", manifest)
    b = _agent_from_manifest("B", manifest)
    profile_id = manifest["profile"]["id"]
    # A side per role the profile declares (E-20): for co-investment, A is
    # the follower and B the round.
    roles = manifest["profile"].get("roles", [])
    if roles:
        a.profile_roles[profile_id], b.profile_roles[profile_id] = roles[0], roles[1]
        for agent, role in ((a, roles[0]), (b, roles[1])):
            agent.standing_interest.interest.conditions.update(
                ROLE_VALUES.get(profile_id, {}).get(role, {})
            )
    # The profile is declared on the wire and confirmed by the responder
    # (Sections 14.1, 21); each side puts its rules in force (E-17).
    a.confirm_accept(
        b.handle_session_open(
            a.open_session(f"s-{profile_id}", purpose=profile_id, profile=profile_id)
        )
    )
    return a, b


def _predicate_claim(manifest: dict) -> Claim:
    wire = manifest["qualification"]["joint_predicates"][0]["wire"]
    return Claim(
        key=wire["key"],
        operator=ClaimOperator(wire["operator"]),
        value=PREDICATE_CANDIDATES[manifest["profile"]["id"]],
    )


@pytest.mark.parametrize("path", MANIFESTS, ids=lambda p: p.stem)
def test_a_manifest_drives_a_session_through_the_same_core(path):
    """The same machinery, configured only by the manifest: required
    dimensions block qualification until each has been examined, the joint
    predicate blocks it until both directions have accepted one candidate,
    then the session qualifies, for both instances, with no
    profile-specific code anywhere in this test or in the core."""
    manifest = json.loads(path.read_text())
    profile_id = manifest["profile"]["id"]
    required = manifest["qualification"]["required_dimensions"]
    a, b = _manifest_session(manifest)

    claims = PROBE_CLAIMS[profile_id]
    # A dimension a joint predicate tests is examined by the predicate: under
    # a budget, an overlap probe on it first would spend what the predicate
    # needs, and proves nothing the predicate does not (E-18).
    tested = {
        entry["wire"]["key"]
        for entry in manifest["qualification"]["joint_predicates"]
    }
    assert {key for key, _, _ in claims} | (tested & set(required)) == set(required)

    for key, operator, value in claims:
        assert operator in manifest["attributes"][key]["operators"], (
            f"the probe uses only operators the manifest permits for {key}"
        )
        response = _exchange(a, b, Claim(key=key, operator=OPERATORS[operator], value=value))
        assert response.session_status is SessionStatus.OPEN, (
            f"{profile_id}: after {key}, qualification is blocked -- a required "
            "dimension is unexamined, or the joint predicate does not hold yet"
        )
        assert a.session.qualify() is False

    # The joint predicate, in its wire form: B tests the candidate against
    # A's private value, then A against B's; only the second answer can
    # carry B's positive status, since 0.1 has no status-refresh message.
    predicate = _predicate_claim(manifest)
    response = _exchange(b, a, predicate)
    assert [o.result.value for o in response.results] == ["compatible"]
    # One direction proves nothing, in either view: A's (which also lacks
    # B's positive report) and B's own, which has everything else.
    assert a.session.qualify() is False
    assert b.session.status() is SessionStatus.OPEN, "one direction proves nothing"
    response = _exchange(a, b, predicate)
    assert [o.result.value for o in response.results] == ["compatible"]
    assert response.session_status is SessionStatus.POTENTIALLY_COMPATIBLE
    assert b.session.qualify() is True
    assert a.session.qualify() is True

    opportunity = a.session.build_opportunity(
        structure=manifest["qualification"]["opportunity_meaning"][:40],
        expires_at=__import__("test_review_findings").__dict__["_soon"](),
        identity_status={},
    )
    assert opportunity.evaluated_dimensions == len(set(required) | {predicate.key})


@pytest.mark.parametrize("path", MANIFESTS, ids=lambda p: p.stem)
def test_a_candidate_one_side_refuses_does_not_satisfy_the_predicate(path):
    """The trap the predicate exists for: each private range overlaps an
    asked band, yet no single amount suits both. A candidate outside one
    side's range is answered incompatible and does not qualify."""
    manifest = json.loads(path.read_text())
    profile_id = manifest["profile"]["id"]
    a, b = _manifest_session(manifest)
    for key, operator, value in PROBE_CLAIMS[profile_id]:
        _exchange(a, b, Claim(key=key, operator=OPERATORS[operator], value=value))
    wire = manifest["qualification"]["joint_predicates"][0]["wire"]
    held = a.standing_interest.interest.conditions[wire["key"]]
    edges = cell_edges(manifest, wire["key"])
    roles = manifest["profile"].get("roles", [])
    shape = shape_of(manifest, wire["key"], roles[0] if roles else None)
    if shape == "band":
        outside = min(edge for edge in edges if edge > held["max"])
    elif shape == "floor":
        outside = max(edge for edge in edges if edge < held)
    else:
        outside = min(edge for edge in edges if edge > held)
    response = _exchange(b, a, Claim(key=wire["key"],
                                     operator=ClaimOperator(wire["operator"]),
                                     value=outside))
    assert [o.result.value for o in response.results] == ["incompatible"]
    assert a.session.qualify() is False


def test_a_predicate_without_its_wire_form_is_refused():
    broken = _co()
    broken["qualification"]["joint_predicates"][0].pop("wire")
    _expect_finding(broken, "predicate's test must be stated")


def test_a_wire_form_must_use_the_predicate_attribute_and_its_operator():
    broken = _co()
    broken["qualification"]["joint_predicates"][0]["wire"]["key"] = "sector"
    _expect_finding(broken, "not among the attributes")
    broken = _co()
    broken["qualification"]["joint_predicates"][0]["wire"]["operator"] = "equals"
    _expect_finding(broken, "is not an operator of")


def _es() -> dict:
    return copy.deepcopy(_load("executive-succession-0.1.profile.json"))


def test_a_bit_budget_needs_a_finite_domain():
    broken = _es()
    broken["budget"].pop("domain")
    _expect_finding(broken, "no posterior can be computed")


def test_a_domain_must_fall_on_the_lattice():
    broken = _es()
    broken["budget"]["domain"]["company_arr_eur"]["min"] = 10000
    _expect_finding(broken, "must fall on the lattice")


def test_a_budget_larger_than_its_domain_never_binds():
    broken = _co()
    broken["budget"]["bits_per_attribute"]["ticket_eur"] = 6
    _expect_finding(broken, "would never bind")


def test_a_range_hides_more_than_its_cells():
    """A range is a pair of cells, n(n+1)/2 hypotheses for n cells: nine
    ticket cells hold log2(45) = 5.49 bits, not log2(9) = 3.17 (E-18)."""
    fine = _co()
    fine["budget"]["bits_per_attribute"]["ticket_eur"] = 5
    assert validate_manifest(fine) == []


def test_edges_must_increase():
    broken = _co()
    broken["budget"]["granularity"]["ticket_eur"]["edges"] = [10000, 5000, 20000]
    _expect_finding(broken, "strictly increasing")


def test_edges_replace_the_width_and_the_domain():
    broken = _co()
    broken["budget"]["granularity"]["ticket_eur"]["min_bucket_width"] = 100000
    _expect_finding(broken, "give one form")


def test_a_joint_predicate_must_fit_the_budget_from_a_fresh_ledger():
    """E-18: a hundred equal ticket cells under three bits. A ticket range
    at the bottom of the domain asks an amount there, where a `compatible`
    costs more than the budget, so the question qualification requires is
    declined."""
    broken = _co()
    broken["budget"]["granularity"]["ticket_eur"] = {"min_bucket_width": 100000}
    broken["budget"]["domain"] = {"ticket_eur": {"min": 0, "max": 10000000}}
    _expect_finding(broken, "12 of its 100 candidate edges cost more than 3")



def _recruiting() -> dict:
    return json.loads((PROFILES / "recruiting-0.1.profile.json").read_text())


def test_declared_candidates_size_the_budget():
    """E-24: the fit check runs over the declared candidates only. Two bits
    hold the four middle salary edges; every edge would need more."""
    fine = _recruiting()
    assert validate_manifest(fine) == []
    del fine["qualification"]["joint_predicates"][0]["wire"]["candidates"]
    _expect_finding(fine, "6 of its 10 candidate edges cost more than 2")
    wide = _recruiting()
    wide["qualification"]["joint_predicates"][0]["wire"]["candidates"] = [
        50000, 60000, 70000, 85000, 100000]
    _expect_finding(wide, "1 of its 5 candidate edges cost more than 2")


@pytest.mark.parametrize("candidates, finding", [
    ([60000, 65000], "not lower edges"),
    ([300000], "not lower edges"),
    ([70000, 60000], "strictly increasing"),
    ([], "strictly increasing"),
    ([60000.5], "strictly increasing"),
])
def test_declared_candidates_are_lower_edges_listed_once(candidates, finding):
    broken = _recruiting()
    broken["qualification"]["joint_predicates"][0]["wire"]["candidates"] = candidates
    _expect_finding(broken, finding)


def test_only_a_point_predicate_declares_candidates():
    broken = _co()
    wire = broken["qualification"]["joint_predicates"][0]["wire"]
    wire["value"] = "band"
    wire["candidates"] = [0]
    _expect_finding(broken, "only a point predicate declares candidates")


# -- the profile on the wire (E-17) -------------------------------------------


@pytest.mark.parametrize("path", MANIFESTS, ids=lambda p: p.stem)
def test_the_profile_is_declared_confirmed_and_applied_on_both_sides(path):
    manifest = json.loads(path.read_text())
    profile_id = manifest["profile"]["id"]
    a = _agent_from_manifest("A", manifest)
    b = _agent_from_manifest("B", manifest)
    opened = a.open_session("s-wire", purpose="test", profile=profile_id)
    accept = b.handle_session_open(opened)
    a.confirm_accept(accept)
    assert opened.profile == accept.profile == profile_id
    required = set(manifest["qualification"]["required_dimensions"])
    predicates = [p["name"] for p in manifest["qualification"].get("joint_predicates", [])]
    for agent in (a, b):
        assert agent.session.profile == profile_id
        assert agent.session.required_dimensions == required
        assert [p.name for p in agent.session.joint_predicates] == predicates


@pytest.mark.parametrize("path", MANIFESTS, ids=lambda p: p.stem)
def test_a_responder_without_the_profile_closes_unsupported(path):
    from gidp.objects import SessionClose
    from gidp.vocab import CloseReason

    manifest = json.loads(path.read_text())
    profile_id = manifest["profile"]["id"]
    a = _agent_from_manifest("A", manifest)
    b = _agent_from_manifest("B", manifest)
    b.profiles = {}
    reply = b.handle_session_open(a.open_session("s-x", purpose="test", profile=profile_id))
    assert isinstance(reply, SessionClose)
    assert reply.reason is CloseReason.UNSUPPORTED


def test_an_agent_declares_only_a_profile_it_implements():
    from gidp.session import ProtocolError

    manifest = json.loads(MANIFESTS[0].read_text())
    a = _agent_from_manifest("A", manifest)
    with pytest.raises(ProtocolError):
        a.open_session("s-y", purpose="test", profile="gidp.profile.unknown")


def test_an_accept_confirming_another_profile_is_refused():
    from gidp.session import ProtocolError

    manifest = json.loads(MANIFESTS[0].read_text())
    profile_id = manifest["profile"]["id"]
    a = _agent_from_manifest("A", manifest)
    b = _agent_from_manifest("B", manifest)
    accept = b.handle_session_open(a.open_session("s-z", purpose="test", profile=profile_id))
    with pytest.raises(ProtocolError):
        a.confirm_accept(accept.model_copy(update={"profile": "core"}))


def test_a_shape_per_role_names_every_role():
    broken = _co()
    broken["attributes"]["lead_commitment_eur"]["shape"] = {"follower": "floor"}
    _expect_finding(broken, "give a shape for each role")


def test_a_shape_needs_a_numeric_scalar():
    broken = _co()
    broken["attributes"]["ticket_eur"]["shape"] = "floor"
    _expect_finding(broken, "a range is a band")


def test_a_shape_per_role_needs_the_roles():
    broken = _co()
    broken["profile"].pop("roles")
    _expect_finding(broken, "needs profile.roles")


_TREE = {"paris": "france", "lyon": "france", "france": "europe",
         "berlin": "dach", "dach": "europe"}
_NODES = sorted({*_TREE, *_TREE.values()})


def _ancestors(value: str) -> set[str]:
    found = set()
    while value in _TREE:
        value = _TREE[value]
        found.add(value)
    return found


@pytest.mark.parametrize("meaning", ["accepted_set", "approximate_knowledge"])
def test_a_general_value_is_answered_as_the_manifest_types_it(meaning):
    """Section 14.2 and FORMAT.md, `general_value_means` (E-22).

    Property: for every held value and every asked value of a five-edge
    hierarchy, a responder answers `compatible` when the asked value is the
    held one or above it; when it lies below, `compatible` under
    `accepted_set` and `unknown` under `approximate_knowledge`; and
    `incompatible` otherwise. Oracle: the tree walked here, without the
    library.
    """
    from gidp.vocab import ClaimResult

    manifest = copy.deepcopy(
        json.loads((PROFILES / "executive-succession-0.1.profile.json").read_text())
    )
    manifest["attributes"]["location"]["general_value_means"] = meaning
    for held in _NODES:
        for asked in _NODES:
            a, b = _manifest_session(manifest)
            a.standing_interest.interest.conditions.pop("location", None)
            b.standing_interest.interest.conditions["location"] = [held]
            b.standing_interest.interest.taxonomies["location"] = dict(_TREE)
            request = a.ask([Claim(key="location", operator=ClaimOperator.INTERSECTS,
                                   value=[asked])])
            result = b.handle_compatibility_request(request).results[0].result
            if asked == held or asked in _ancestors(held):
                expected = ClaimResult.COMPATIBLE
            elif held in _ancestors(asked):
                expected = (ClaimResult.COMPATIBLE if meaning == "accepted_set"
                            else ClaimResult.UNKNOWN)
            else:
                expected = ClaimResult.INCOMPATIBLE
            assert result is expected, (meaning, held, asked, result)


@pytest.mark.parametrize("role", ["candidate", "employer"])
def test_a_point_predicate_is_asked_only_at_its_declared_candidates(role):
    """FORMAT.md, a joint predicate's declared `candidates` (E-24).

    Property, under the recruiting manifest (salary: a floor for the
    candidate, a ceiling for the employer) with its budget: for every value
    the holder may hold and every sequence of up to two predicate questions
    over all the cell edges, each from a new counterparty in a new session,
    a question at an undeclared edge is declined, a question at a declared
    one is answered truthfully or declined, and the values consistent with
    the answers never fall below the budget's share of the space. Oracle:
    the floor or ceiling compared with the amount directly.
    """
    from itertools import product

    from gidp.vocab import ClaimResult

    manifest = json.loads((PROFILES / "recruiting-0.1.profile.json").read_text())
    wire = manifest["qualification"]["joint_predicates"][0]["wire"]
    key, candidates = wire["key"], set(wire["candidates"])
    bits = manifest["budget"]["bits_per_attribute"][key]
    edges = cell_edges(manifest, key)
    # A floor is held on a lower edge, a ceiling on an upper one (the
    # hypothesis space of profile.hypothesis_space).
    held_values = edges[:-1] if role == "candidate" else [e - 1 for e in edges[1:]]
    accepts = (lambda held, x: x >= held) if role == "candidate" else (
        lambda held, x: x <= held)
    other = "employer" if role == "candidate" else "candidate"
    for held in held_values:
        for questions in product(edges[:-1], repeat=2):
            responder = _agent_from_manifest("R", manifest)
            responder.profile_roles[manifest["profile"]["id"]] = role
            responder.standing_interest.interest.conditions[key] = held
            alive = set(held_values)
            for n, amount in enumerate(questions):
                asker = _agent_from_manifest(f"Q{n}", manifest)
                asker.profile_roles[manifest["profile"]["id"]] = other
                # The asker holds a value of its own, which these questions
                # never consult (a budgeted attribute must hold one, R-04).
                asker.standing_interest.interest.conditions[key] = (
                    edges[0] if other == "candidate" else edges[1] - 1
                )
                asker.standing_interest.disclosure_policy.attributes[key] = (
                    DisclosureClass(surface=Surface.SESSION)
                )
                responder.session = None
                responder_accept = responder.handle_session_open(
                    asker.open_session(f"s-{held}-{n}", purpose="t",
                                       profile=manifest["profile"]["id"]))
                asker.confirm_accept(responder_accept)
                request = asker.ask([Claim(key=key,
                                           operator=ClaimOperator(wire["operator"]),
                                           value=amount)])
                result = responder.handle_compatibility_request(request).results[0].result
                if amount not in candidates:
                    assert result is ClaimResult.DECLINED, (role, held, questions)
                    continue
                if result is ClaimResult.DECLINED:
                    continue
                truth = accepts(held, amount)
                assert result is (ClaimResult.COMPATIBLE if truth
                                  else ClaimResult.INCOMPATIBLE), (role, held, questions)
                alive = {h for h in alive if accepts(h, amount) == truth}
            assert len(alive) >= len(held_values) / 2 ** bits - 1e-9, (
                role, held, questions, sorted(alive))
