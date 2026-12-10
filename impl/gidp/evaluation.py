"""Local evaluation of claims, and the truthfulness rule (Sections 15.1-15.5).

The core of the protocol lives in this module: a claim is evaluated
against values that never leave the Agent, and only a result from the closed
vocabulary of Section 15.1 crosses the wire.

Section 15.5 states the rule that makes the result meaningful and, as the
companion note argues, is also the reason the oracle leaks:

    A responder MUST NOT answer `compatible` where its values make the claim
    false, and MUST NOT answer `incompatible` where its values make the claim
    true. A responder MAY replace a truthful `compatible` with
    `conditionally_compatible`, `unknown` or `declined`, and MAY replace a
    truthful `incompatible` with `unknown` or `declined`.

``coarsen`` below implements that rule and only that rule: it can never turn
a false claim into `compatible`.
"""

from __future__ import annotations

from collections.abc import Hashable
from dataclasses import dataclass
from typing import Any

from .objects import Claim, StandingInterest
from .vocab import ClaimOperator, ClaimResult, Surface


class Truthfulness(Exception):
    """Raised when code attempts an answer Section 15.5 forbids."""


@dataclass(frozen=True)
class LocalEvaluation:
    """What the Agent knows privately, before deciding what to say."""

    #: The truthful answer, or None when the Agent cannot determine one.
    truth: bool | None
    #: Attribute the Agent consulted, for the audit trail (Section 25.3).
    attribute: str | None
    #: True when the attribute consulted is evaluation-only, i.e. the value
    #: that produced this answer may never be transmitted (Section 15.4).
    evaluation_only: bool
    #: False when the attribute is `never`: it may not produce a transmitted
    #: result at all, so the only admissible answer is `declined` (S-23).
    permitted: bool = True


#: The dependency primitives of Section 19.1. They are reserved claim keys:
#: they live on the Conditional Interest as lists, outside its
#: conditions, so a claim naming one is resolved from there. Only ``excludes``
#: must be supported by every implementation; the other three require the
#: ``dependency_primitives`` feature (Section 14.1).
DEPENDENCY_KEYS = ("provides", "requires", "conditional_on", "excludes")


def evaluate_claim(
    standing_interest: StandingInterest,
    claim: Claim,
    accepted_set: bool = False,
    *,
    bounds_exclusive: bool = False,
) -> LocalEvaluation:
    """Evaluate one claim against private values.

    Returns the *truth*; the answer is chosen separately. Choosing what to say is
    ``choose_result`` below, and keeping the two apart is what makes the
    truthfulness rule checkable.
    """
    if claim.key in DEPENDENCY_KEYS:
        return _evaluate_dependency(standing_interest, claim)

    value = standing_interest.value_of(claim.key)
    cls = standing_interest.class_of(claim.key)
    evaluation_only = cls.surface is Surface.LOCAL
    if not cls.evaluable:
        # Section 10.3: no object may reflect a `never` attribute, not even
        # as the bare fact that something is withheld. It is answered as an
        # attribute this Agent does not hold (review of the 0.2 draft, R-10).
        return LocalEvaluation(None, claim.key, True)

    if value is None:
        return LocalEvaluation(None, claim.key, evaluation_only)

    taxonomy = standing_interest.interest.taxonomies.get(claim.key, {})
    if claim.operator is ClaimOperator.OVERLAPS and bounds_exclusive:
        # Every band is open, asked or held. A held point stays a point
        # (_overlaps), and the floor or ceiling a shape makes of it keeps
        # that point in effect: against an open asked band, whether the
        # held bound belongs to it changes no answer.
        truth = _overlaps(
            value, claim.value, asked_closed=False, private_closed=False
        )
    else:
        truth = _apply(claim.operator, value, claim.value, taxonomy, accepted_set)
    return LocalEvaluation(truth, claim.key, evaluation_only)


def _evaluate_dependency(
    standing_interest: StandingInterest, claim: Claim
) -> LocalEvaluation:
    """Resolve a claim naming a dependency primitive (Section 19.1).

    The asymmetry is intended. What an Agent *provides* is ordinarily
    disclosable, since it is what makes a partnership findable. What it *requires* is the mirror image of what it lacks, and a
    capability gap admitted to a prospective partner is admitted to a
    prospective competitor, so a Principal will usually classify `requires`
    as evaluation-only and let the answer be coarsened.
    """
    held = list(getattr(standing_interest.interest, claim.key, []))
    cls = standing_interest.class_of(claim.key)
    evaluation_only = cls.surface is Surface.LOCAL
    if not cls.evaluable:
        # As an attribute not held (Section 10.3; R-10).
        return LocalEvaluation(None, claim.key, True)

    if not held:
        # Nothing held: the Agent cannot determine the answer, and Section
        # 14.4's reasoning applies: silence must not reveal absence.
        return LocalEvaluation(None, claim.key, evaluation_only)

    truth = _apply(claim.operator, held, claim.value)
    return LocalEvaluation(truth, claim.key, evaluation_only)


def _composite(value: Any) -> bool:
    return isinstance(value, (list, tuple, set, dict))


def _upward(values: Any, taxonomy: dict[str, str]) -> set:
    """Everything a held value also is: munich is also germany, also europe."""
    out: set = set()
    for value in values:
        current = value
        seen = set()
        while current is not None and current not in seen:
            out.add(current)
            seen.add(current)
            current = taxonomy.get(current)
    return out


def _descends(value: Any, held: set, taxonomy: dict[str, str]) -> bool:
    """Is the asked value somewhere *below* something held?"""
    current = taxonomy.get(value)
    seen = set()
    while current is not None and current not in seen:
        if current in held:
            return True
        seen.add(current)
        current = taxonomy.get(current)
    return False


def _apply(
    operator: ClaimOperator,
    private: Any,
    asked: Any,
    taxonomy: dict[str, str] | None = None,
    accepted_set: bool = False,
) -> bool | None:
    """Resolve one operator against one private value.

    Returns ``None`` ("cannot determine") whenever the operator does not
    fit the shape of the value it is applied to: `within` against a label or
    a list, `intersects` against a range. Section 14.2 does not say what a
    responder does with a shape mismatch, and the first instinct is to treat
    it as a malformed request. That instinct is wrong for two reasons. A responder
    that raises has been made to behave differently by the *shape* of its own
    private value, which tells the querent something it should not learn; and
    a responder that can be crashed by a well-formed message with an
    ill-fitting operator can be crashed by anyone. `unknown` is the answer
    that discloses nothing and stays available (SPEC-ISSUES S-13).
    """
    if operator is ClaimOperator.EQUALS:
        # Section 14.2 (0.2): `equals` compares two scalars. Unequal values
        # are `incompatible` only when both are scalars and neither lies
        # above the other in the holder's hierarchy; over a set, a range or
        # related places the claim has no defined answer, and a false
        # `incompatible` would close the session (review of the 0.2 draft,
        # R-13).
        if private == asked:
            return True
        if _composite(private) or _composite(asked):
            return None
        if taxonomy and isinstance(private, Hashable) and isinstance(asked, Hashable) and (
            _descends(asked, {private}, taxonomy)
            or _descends(private, {asked}, taxonomy)
        ):
            return None
        return False

    if operator is ClaimOperator.INTERSECTS:
        left = private if isinstance(private, (list, set, tuple)) else [private]
        right = asked if isinstance(asked, (list, set, tuple)) else [asked]
        if taxonomy:
            # Asymmetric on purpose, and the asymmetry is the whole point.
            # A responder holding `munich` truthfully answers `compatible` to
            # `germany`, because Munich *is* in Germany. A responder holding
            # `germany`, asked about `munich`, answers `unknown`: a German
            # company may or may not be in Munich and it has not said which.
            # Only the responder's own values are placed in the hierarchy, so
            # nothing is negotiated, nothing is shared and no third party is
            # consulted.
            if not all(isinstance(v, Hashable) for v in (*left, *right)):
                return None
            above = _upward(left, taxonomy)
            if set(right) & above:
                return True
            held = set(left)
            if any(_descends(value, held, taxonomy) for value in right):
                # A narrower value than one held. Under the cautious default
                # the holder has not said which (unknown); where the profile
                # types the general value as an accepted set, every narrower
                # value is accepted (FORMAT.md, general_value_means; E-22).
                return True if accepted_set else None
            return False

        if not all(isinstance(v, Hashable) for v in (*left, *right)):
            # A range has no membership to intersect. The correct answer is
            # that this Agent cannot determine one (Section 15.1); raising
            # would be wrong (see the note on shape mismatches above).
            return None
        return bool(set(left) & set(right))

    if operator is ClaimOperator.OVERLAPS:
        # The canonical example of Section 15.4: a private threshold answered
        # against an asked range, without the threshold being transmitted.
        return _overlaps(private, asked)

    if operator is ClaimOperator.COMPATIBLE_WITH:
        # Profile-defined predicate. The core profile has none, so the correct
        # answer is that the Agent cannot determine it.
        return None

    raise ValueError(f"unknown operator {operator!r}")


def _overlaps(
    private: Any,
    asked: Any,
    *,
    asked_closed: bool = True,
    private_closed: bool = True,
) -> bool | None:
    """Is a private value or range compatible with the asked range?

    ``asked`` is ``{"min": x, "max": y}`` or a named bucket the profile
    resolves. A private *bound* (``{"max": 80_000_000}``) is compatible with
    an asked range when the ranges overlap at all, which is why a single
    probe cannot locate the bound, and a sequence of them can.
    """
    if not isinstance(asked, dict):
        return None

    a_min = asked.get("min")
    a_max = asked.get("max")

    if isinstance(private, dict):
        p_min = private.get("min")
        p_max = private.get("max")
    elif isinstance(private, (int, float)) and not isinstance(private, bool):
        p_min = p_max = private
    else:
        # A list or a label is not a point on the axis the claim names.
        return None

    if not all(
        isinstance(bound, (int, float)) and not isinstance(bound, bool)
        for bound in (a_min, a_max, p_min, p_max)
        if bound is not None
    ):
        return None

    # A manifest may declare an attribute's bands exclusive (FORMAT.md,
    # `bounds_exclusive`): a band's bounds then belong to it only when the
    # band is closed. A held point is always closed.
    asked_band = (a_min, a_max, asked_closed)
    held_band = (p_min, p_max, private_closed if isinstance(private, dict) else True)
    return _bands_meet(asked_band, held_band)


def _bands_meet(*bands: tuple[Any, Any, bool]) -> bool:
    """Whether intervals given as (min, max, closed) share a point; a None
    bound is unbounded on that side."""
    for low, high, closed in bands:
        if low is not None and high is not None and (
            low > high or (low == high and not closed)
        ):
            return False
    lows = [(low, closed) for low, _, closed in bands if low is not None]
    highs = [(high, closed) for _, high, closed in bands if high is not None]
    if not lows or not highs:
        return True
    low = max(value for value, _ in lows)
    high = min(value for value, _ in highs)
    if low < high:
        return True
    if low > high:
        return False
    return all(closed for value, closed in lows if value == low) and all(
        closed for value, closed in highs if value == high
    )


def choose_result(
    evaluation: LocalEvaluation,
    *,
    coarsen: bool = False,
    decline: bool = False,
    resolvable_by_disclosure: bool = False,
) -> ClaimResult:
    """Choose what to answer, within the bounds of Section 15.5.

    ``coarsen`` and ``decline`` are the inference-limiting levers an
    implementation may pull. Neither can produce an answer that asserts what
    the Agent's values contradict, because the truthful branches are the only
    ones that can return ``compatible`` or ``incompatible``.

    Coarsening is asymmetric (S-25). ``conditionally_compatible`` is a
    *qualifying* result: a session can reach an Opportunity on it. Issued over
    a truth of ``incompatible`` it would let a session qualify on a dimension
    the responder knows to be ruled out, so a ruled-out claim coarsens to
    ``unknown`` instead, which prevents qualification and asserts nothing.
    """
    if decline or not evaluation.permitted:
        return ClaimResult.DECLINED

    if evaluation.truth is None:
        if resolvable_by_disclosure:
            return ClaimResult.REQUIRES_DISCLOSURE
        return ClaimResult.UNKNOWN

    if coarsen:
        return (
            ClaimResult.CONDITIONALLY_COMPATIBLE
            if evaluation.truth
            else ClaimResult.UNKNOWN
        )

    return ClaimResult.COMPATIBLE if evaluation.truth else ClaimResult.INCOMPATIBLE


def assert_truthful(evaluation: LocalEvaluation, answered: ClaimResult) -> None:
    """Check an answer against Section 15.5. Used by the conformance suite.

    This is the check a reviewer would write first, so the implementation
    ships it unprompted.
    """
    if answered is ClaimResult.COMPATIBLE and evaluation.truth is False:
        raise Truthfulness(
            "answered 'compatible' where private values make the claim false (15.5)"
        )
    if answered is ClaimResult.INCOMPATIBLE and evaluation.truth is True:
        raise Truthfulness(
            "answered 'incompatible' where private values make the claim true (15.5)"
        )
    if answered is ClaimResult.CONDITIONALLY_COMPATIBLE and evaluation.truth is False:
        raise Truthfulness(
            "answered 'conditionally_compatible' where private values rule the "
            "claim out; it is a qualifying result and may only replace "
            "'compatible' (15.5, S-25)"
        )
