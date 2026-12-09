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


def holds_a_band(manifest: dict[str, Any], key: str) -> bool:
    """Whether the private value is a band rather than a point, read from
    the declaration alone (`type: range`), never from the value held."""
    return bool(manifest["attributes"][key]["type"] == "range")


def hypothesis_space(manifest: dict[str, Any], key: str) -> tuple[Any, ...]:
    """The finite public hypothesis space of a budgeted attribute, under the
    uniform prior: the cells for a point, every band from cell i to cell
    j >= i for a band (n(n+1)/2 of them)."""
    edges = cell_edges(manifest, key)
    cells = [(edges[k], edges[k + 1] - 1) for k in range(len(edges) - 1)]
    if holds_a_band(manifest, key):
        return tuple(
            {"min": cells[i][0], "max": cells[j][1]}
            for i in range(len(cells))
            for j in range(i, len(cells))
        )
    return tuple(low for low, _ in cells)


def budgeted_bits(manifest: dict[str, Any]) -> dict[str, float]:
    return {
        key: float(bits)
        for key, bits in manifest.get("budget", {}).get("bits_per_attribute", {}).items()
    }
