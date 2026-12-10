"""A budgeted attribute whose value the budget cannot model is a configuration
error raised before a session under the profile sends anything.

Section 24.3: where the private value falls outside the hypothesis space, the
Agent MUST NOT answer, `declined` included, and reports the error to its
operator. Checked claim by claim, the error surfaced at the first question
that reached the attribute, and the session then went silent (Python) or
declined (TypeScript), each time depending on the value (review of the 0.2
draft, R-04; the second review's range of 15,000 to 49,999 is in the
cross-implementation scenarios). The oracle builds the hypothesis space from
the cells of the manifest's lattice as `profiles/FORMAT.md` defines it: every
band from one cell to a later one for a band, the lower edges for a point or
a floor, the upper edges for a ceiling.

For every profile, role, budgeted attribute and value (each hypothesis, each
hypothesis moved off its edge, and no value), the Agent opens, or accepts an
open, exactly when every budgeted value is modelled.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from test_profiles import _agent_from_manifest  # noqa: E402

from gidp.auditing import BudgetDomainError  # noqa: E402
from gidp.profile import cell_edges, shape_of  # noqa: E402

PROFILES = ROOT.parent / "profiles"
MANIFESTS = [
    json.loads(p.read_text())
    for p in sorted(PROFILES.glob("*.profile.json"))
    if json.loads(p.read_text()).get("budget", {}).get("bits_per_attribute")
]


def oracle_space(manifest, key, role):
    edges = cell_edges(manifest, key)
    cells = [(edges[k], edges[k + 1] - 1) for k in range(len(edges) - 1)]
    shape = shape_of(manifest, key, role)
    if shape == "band":
        return [
            {"min": cells[i][0], "max": cells[j][1]}
            for i in range(len(cells))
            for j in range(i, len(cells))
        ]
    if shape == "ceiling":
        return [high for _, high in cells]
    return [low for low, _ in cells]


def _off(value):
    if isinstance(value, dict):
        return {"min": value["min"] + 1, "max": value["max"]}
    return value + 1


def _cases():
    for manifest in MANIFESTS:
        for role in manifest["profile"].get("roles") or [None]:
            for key in manifest["budget"]["bits_per_attribute"]:
                space = oracle_space(manifest, key, role)
                values = [*space, *(_off(v) for v in space), None]
                for value in values:
                    yield manifest, role, key, value, value in space


CASES = list(_cases())


def _configured(manifest, role, key, value):
    profile_id = manifest["profile"]["id"]
    agent = _agent_from_manifest("X", manifest)
    if role is not None:
        agent.profile_roles[profile_id] = role
    conditions = agent.standing_interest.interest.conditions
    # Every other budgeted attribute holds a modelled value.
    for other in manifest["budget"]["bits_per_attribute"]:
        conditions[other] = oracle_space(manifest, other, role)[0]
    if value is None:
        conditions.pop(key, None)
    else:
        conditions[key] = value
    return agent


@pytest.mark.parametrize(
    "manifest,role,key,value,modelled",
    CASES,
    ids=[f"{m['profile']['id']}-{r}-{k}-{v}" for m, r, k, v, _ in CASES],
)
def test_a_session_starts_exactly_when_the_budget_models_the_value(
    manifest, role, key, value, modelled
):
    profile_id = manifest["profile"]["id"]
    peer_role = None
    roles = manifest["profile"].get("roles")
    if roles:
        peer_role = next(r for r in roles if r != role)

    # As initiator: the SessionOpen is not built.
    initiator = _configured(manifest, role, key, value)
    if modelled:
        initiator.open_session("s-1", purpose="t", profile=profile_id)
    else:
        with pytest.raises(BudgetDomainError):
            initiator.open_session("s-1", purpose="t", profile=profile_id)
        assert initiator.session is None

    # As responder: nothing is returned, and no session state is created.
    opener = _configured(manifest, peer_role, key, oracle_space(manifest, key, peer_role)[0])
    responder = _configured(manifest, role, key, value)
    message = opener.open_session("s-2", purpose="t", profile=profile_id)
    if modelled:
        responder.handle_session_open(message)
    else:
        with pytest.raises(BudgetDomainError):
            responder.handle_session_open(message)
        assert responder.session is None
