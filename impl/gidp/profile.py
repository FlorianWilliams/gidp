"""Read a profile manifest's qualification rules into the core.

A manifest (profiles/FORMAT.md) is data. What the core needs from it to
decide qualification is the dimensions a session must have examined and
the joint predicates that must hold. Nothing here is
specific to any vertical; a profile that needed code here would be a
profile that had weakened the core.
"""

from __future__ import annotations

from typing import Any

from .session import JointPredicate, Session


def joint_predicates(manifest: dict[str, Any]) -> list[JointPredicate]:
    return [
        JointPredicate(
            name=entry["name"],
            key=entry["wire"]["key"],
            operator=entry["wire"]["operator"],
            value_form=entry["wire"]["value"],
            satisfied_when=entry["wire"]["satisfied_when"],
            candidates=(
                tuple(entry["wire"]["candidates"])
                if "candidates" in entry["wire"] else None
            ),
        )
        for entry in manifest["qualification"].get("joint_predicates", [])
    ]


def apply_qualification(session: Session, manifest: dict[str, Any]) -> None:
    """Put a manifest's qualification rules in force for one session."""
    qualification = manifest["qualification"]
    session.required_dimensions = set(qualification["required_dimensions"])
    session.joint_predicates = joint_predicates(manifest)


# -- the hypothesis space a manifest declares (E-18) --------------------------


def cell_edges(manifest: dict[str, Any], key: str) -> list[int]:
    """The edges of a budgeted attribute's cells: cell k is
    `[edges[k], edges[k+1] - 1]`. Declared (`granularity.<key>.edges`) or
    derived from `min_bucket_width` over the domain."""
    budget = manifest["budget"]
    granularity = budget["granularity"][key]
    if "edges" in granularity:
        return [int(edge) for edge in granularity["edges"]]
    width = int(granularity["min_bucket_width"])
    domain = budget["domain"][key]
    return list(range(int(domain["min"]), int(domain["max"]) + 1, width))


class ProfileRoleError(ValueError):
    """An attribute's shape depends on the holder's role and the Agent has
    no role under the profile. Raised, never answered (E-20)."""


def shape_of(manifest: dict[str, Any], key: str, role: str | None) -> str:
    """How the holder's value of `key` is held, from the declaration and
    the holder's role alone, never from the value (FORMAT.md `shape`;
    E-20): `band` for a range, else `point`, `floor` or `ceiling`."""
    spec = manifest["attributes"][key]
    if spec["type"] == "range":
        return "band"
    shape = spec.get("shape", "point")
    if isinstance(shape, dict):
        if role not in shape:
            raise ProfileRoleError(
                f"{key}: its shape depends on the holder's role, and this "
                f"Agent has no role among {sorted(shape)} under the profile"
            )
        return str(shape[role])
    return str(shape)


def held_view(shape: str, value: Any) -> Any:
    """The set of values the holder holds or accepts, as the evaluator reads
    it: a floor accepts its value and more, a ceiling its value and less."""
    if value is None or isinstance(value, (dict, list)):
        return value
    if shape == "floor":
        return {"min": value}
    if shape == "ceiling":
        return {"max": value}
    return value


def hypothesis_space(
    manifest: dict[str, Any], key: str, role: str | None = None
) -> tuple[Any, ...]:
    """The finite public hypothesis space of a budgeted attribute, under the
    uniform prior: every band from cell i to cell j >= i for a range
    (n(n+1)/2 of them), the lower edges of the cells for a point or a
    floor, their upper edges for a ceiling."""
    edges = cell_edges(manifest, key)
    cells = [(edges[k], edges[k + 1] - 1) for k in range(len(edges) - 1)]
    shape = shape_of(manifest, key, role)
    if shape == "band":
        return tuple(
            {"min": cells[i][0], "max": cells[j][1]}
            for i in range(len(cells))
            for j in range(i, len(cells))
        )
    if shape == "ceiling":
        return tuple(high for _, high in cells)
    return tuple(low for low, _ in cells)


def budgeted_bits(manifest: dict[str, Any]) -> dict[str, float]:
    return {
        key: float(bits)
        for key, bits in manifest.get("budget", {}).get("bits_per_attribute", {}).items()
    }
