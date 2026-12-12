"""An Agent acting under a Standing Interest (Sections 3, 13-18).

The Agent composes the other modules and adds nothing of its own to the
protocol semantics: evaluation lives in ``evaluation``, what may leave lives
in ``policy``, and what may happen next lives in ``session``. That separation
is what makes conformance criterion 3 testable: replay the same Standing
Interest, policy and session state, and the same objects come out.

Abuse controls (Section 24.3) are represented by a query budget. It is a
crude mitigation by design, and ``examples/probing.py`` measures how crude:
a budget is what an implementer must set, and this implementation exists partly
to give them a measured number to set it by.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from itertools import count
from typing import Any
from uuid import uuid4

from .auditing import BudgetDomainError, DisclosureAudit, ProfileBudget
from .evaluation import LocalEvaluation, choose_result, evaluate_claim
from .objects import (
    Claim,
    ClaimOutcome,
    CompatibilityRequest,
    CompatibilityResponse,
    ConsentRequest,
    ConsentResponse,
    DisclosureRequest,
    DisclosureResponse,
    Handoff,
    HandoffTarget,
    NextBlock,
    Opportunity,
    SessionAccept,
    SessionClose,
    SessionOpen,
    StandingInterest,
)
from .policy import (
    IDENTITY_ATTRIBUTES,
    TRUSTED_NETWORK_MEMBER,
    SessionConsents,
    effective_depth,
    evaluate_disclosure,
)
from .session import Phase, ProtocolError, Session
from .vocab import (
    CONSENT_ACTION_AUTHORITY,
    PROFILE_CORE,
    Authority,
    AuthorityValue,
    ClaimOperator,
    ClaimResult,
    CloseReason,
    ConsentAction,
    ConsentStatus,
    DisclosureStatus,
    Feature,
    Gate,
    HandoffKind,
    IdentityStatus,
    IntendedUse,
    NextAction,
    Retention,
    SessionState,
    SessionStatus,
    Surface,
)


def _now() -> datetime:
    return datetime.now(UTC)


def _soon(minutes: int = 15) -> datetime:
    return _now() + timedelta(minutes=minutes)


#: The lifetime the reference gives a session through the deadlines of its
#: SessionOpen and SessionAccept, longer than any request it sends, so that
#: a request can expire while its session survives (E-21).
SESSION_MINUTES = 60


@dataclass
class AuditEntry:
    """One line of the local audit trail (Section 25.3).

    Note what is *not* here: the value of any `local` attribute. Section 25.3
    forbids recording those in plaintext outside the Agent, and an audit trail
    is itself highly sensitive.
    """

    event: str
    detail: str


def _points(value: Any) -> list[Any]:
    """The exact values a held or asked value pins down.

    A scalar pins itself, a list pins its elements, and a range pins a value
    only when it is degenerate (min == max). A non-degenerate range pins
    nothing: an interval whose edge happens to equal a private number is not
    refused, since a shared origin such as 0 would refuse half of all ranges.
    """
    if isinstance(value, dict):
        low, high = value.get("min"), value.get("max")
        return [low] if low is not None and low == high else []
    if isinstance(value, list | tuple | set):
        return [p for item in value for p in _points(item)]
    return [value]


@dataclass
class Agent:
    """An Agent holding one Standing Interest."""

    ref: str
    standing_interest: StandingInterest
    #: Claims answered in this session, against the budget of Section 24.3.
    query_budget: int = 20
    #: Attributes the Principal has approved in advance, for demonstration
    #: purposes. A real deployment asks a human (Section 10.2).
    pre_approved: set[str] = field(default_factory=set)
    #: Optional features this implementation supports (Section 14.1). The
    #: bilateral core is implied and is never declared. Section 19.1: only
    #: `excludes` must be supported by every implementation; `provides`,
    #: `requires` and `conditional_on` require this feature. The 0.2 draft
    #: adds `desired_claims` (E-25).
    supported_features: set[Feature] = field(
        default_factory=lambda: {Feature.DEPENDENCY_PRIMITIVES, Feature.DESIRED_CLAIMS}
    )

    session: Session | None = None
    #: The Opportunity this Agent emitted as initiator, built on the
    #: transition itself (Sections 14.6, 17.3). The caller transmits it
    #: after the message whose event produced it. None until then, and
    #: always None on the responder, which emits none.
    opportunity: Opportunity | None = None
    #: The Opportunity's `structure`, the candidate state transition as the
    #: Principal describes it (Section 14.6); the session's purpose if unset.
    opportunity_structure: str | None = None
    #: Per side, the state of identity revelation as this Agent knows it,
    #: carried in the Opportunity (Section 14.6).
    identity_status: dict[str, IdentityStatus] = field(default_factory=dict)
    consents: SessionConsents = field(default_factory=SessionConsents)
    #: Section 14.7: target references covered by a granted `handoff`
    #: consent in this session.
    handoff_consents: set[str] = field(default_factory=set)
    #: Section 14.7: target references this Agent granted a `handoff`
    #: consent for in this session; a Handoff to any other is refused.
    granted_handoff_targets: set[str] = field(default_factory=set)
    #: Verifies a delegation reference carried in a Handoff for one level
    #: (Section 20). None verifies nothing: every carried level is then
    #: unevidenced to this Agent (E-16).
    evidence_verifier: Callable[[Authority, str], bool] | None = None
    #: What this Agent knows about its peers by means outside GIDP (Section
    #: 20). `trusted_network_member` means the peer belongs to the trust
    #: domain a `network` surface names (Section 10.1); without it, no
    #: `network` attribute is disclosed (16.3).
    trust_properties: set[str] = field(default_factory=set)
    _consent_actions: dict[str, tuple[ConsentAction, list[str]]] = field(
        default_factory=dict
    )
    #: Section 16.3: compatibility requests held while PROBE is
    #: `approval_required` and the Principal has not decided.
    _held_probes: dict[str, CompatibilityRequest] = field(default_factory=dict)
    #: The `allowed_results` of the request being answered (Section 14.3);
    #: None outside one.
    _allowed: frozenset[ClaimResult] | None = None
    #: Section 14.4: disclosure requests answered `pending_principal_approval`
    #: and awaiting the Principal's decision, by request_id.
    _pending_disclosures: dict[str, DisclosureRequest] = field(default_factory=dict)
    audit: list[AuditEntry] = field(default_factory=list)
    queries_answered: int = 0
    #: Retention modes this Agent can enforce on what it receives.
    #: The default is the accurate one for an implementation that keeps a
    #: session in memory and nothing after it.
    dischargeable_retention: set[Retention] = field(
        default_factory=lambda: {Retention.SESSION_ONLY}
    )
    #: What this Agent declines to be asked (Section 24.3). None means it
    #: answers whatever Section 15.5 permits, which bounds nothing.
    #: Named at length because `audit` is already the audit *trail*, and the
    #: two are unrelated: one records what happened, this decides what may.
    disclosure_audit: DisclosureAudit | None = None
    #: Profile manifests this Agent implements, by profile id (Section 21,
    #: profiles/FORMAT.md). `core` is always implemented and is not listed.
    profiles: dict[str, dict[str, Any]] = field(default_factory=dict)
    #: The budget each profile declares, by (profile, Standing Interest),
    #: over the ledgers below: a new session, a new counterparty or another
    #: profile does not reset them (Section 24.3; E-18, R-08). Held in
    #: memory; a deployment that restarts or replicates the Agent must
    #: persist and share them.
    profile_budgets: dict[tuple[str, str], ProfileBudget] = field(
        default_factory=dict
    )
    #: The ledgers themselves, one per Standing Interest whatever the
    #: profile (Section 24.3; R-08): the posterior, the model and the bits
    #: already spent on earlier values of each budgeted attribute, shared by
    #: every profile budget of the interest. Keyed by the interest's id, so
    #: that a superseding version, which keeps the id, inherits it (R-22).
    budget_ledgers: dict[
        str,
        tuple[
            dict[str, set[int]],
            dict[str, tuple[tuple[Any, ...], float]],
            dict[str, float],
        ],
    ] = field(default_factory=dict)
    #: The side this Agent takes under each profile that declares roles
    #: (FORMAT.md `profile.roles`; E-20), by profile id. Configuration, like
    #: the profile itself: an attribute's shape may depend on it.
    profile_roles: dict[str, str] = field(default_factory=dict)
    _ids: Any = field(default_factory=lambda: count(1))

    # -- helpers -----------------------------------------------------------

    def _rid(self) -> str:
        # Section 14: unique within the session, whichever side sends. A
        # per-Agent counter alone repeats the peer's identifiers (E-13).
        return f"r-{uuid4().hex[:16]}-{next(self._ids)}"

    def _log(self, event: str, detail: str) -> None:
        self.audit.append(AuditEntry(event, detail))

    def _authority(self, level: Authority) -> AuthorityValue:
        return self.standing_interest.authority.value(level)

    def _in_trust_domain(self) -> bool:
        return TRUSTED_NETWORK_MEMBER in self.trust_properties

    # -- session establishment --------------------------------------------

    def _start_session_state(self) -> None:
        """Section 14.5: consent is scoped to a session. Whatever a previous
        session granted, recorded or held does not carry into a new one, even
        when the same Agent instance serves both."""
        self.consents = SessionConsents()
        self.opportunity = None
        self.identity_status = {
            "initiator": IdentityStatus.NOT_REQUESTED,
            "responder": IdentityStatus.NOT_REQUESTED,
        }
        self.handoff_consents = set()
        self.granted_handoff_targets = set()
        self._consent_actions = {}
        self._held_probes = {}
        self._pending_disclosures = {}

    def open_session(
        self,
        session_id: str,
        purpose: str,
        max_depth: Surface = Surface.SESSION,
        features: Iterable[Feature] = (),
        profile: str = PROFILE_CORE,
    ) -> SessionOpen:
        if self._authority(Authority.PROBE) is AuthorityValue.FALSE:
            raise ProtocolError("PROBE authority is false; cannot open a session (16)")
        if profile != PROFILE_CORE and profile not in self.profiles:
            raise ProtocolError(
                f"profile {profile!r} is not implemented by this Agent (Section 21)"
            )
        self.check_budget_configuration(profile)
        self._start_session_state()
        self.session = Session(
            session_id=session_id,
            is_initiator=True,
            profile=profile,
            max_depth=max_depth,
        )
        message = SessionOpen(
            session_id=session_id,
            request_id=self._rid(),
            initiator=self.ref,
            purpose=purpose,
            max_depth=max_depth,
            profile=profile,
            features=list(features),
            expires_at=_soon(SESSION_MINUTES),
        )
        self.session.open(message)
        self.session.on_qualified = lambda: self._emit_opportunity(purpose)
        self._apply_profile()
        self._note_own_dependencies()
        self._log("session_open", f"purpose={purpose} max_depth={max_depth.value}")
        return message

    def handle_session_open(self, message: SessionOpen) -> SessionAccept | SessionClose:
        if message.profile != PROFILE_CORE and message.profile not in self.profiles:
            # Section 21: a responder that does not implement the declared
            # profile closes with reason 'unsupported' and does not propose an
            # alternative.
            return SessionClose(
                session_id=message.session_id,
                reason=CloseReason.UNSUPPORTED,
                request_ref=message.request_id,
                expires_at=_soon(),
            )

        # Section 24.3: a value the budget cannot model is a configuration
        # error, raised before anything is sent in reply, so that no answer,
        # refusal or silence of this session depends on it.
        self.check_budget_configuration(message.profile)
        depth = effective_depth(message.max_depth, Surface.SESSION)
        # Section 14.1: SessionAccept carries the features supported on both
        # sides, which is the intersection of the two sets; it does not echo
        # the request.
        agreed = sorted(
            set(message.features) & self.supported_features, key=lambda f: f.value
        )
        self._start_session_state()
        self.session = Session(
            session_id=message.session_id,
            is_initiator=False,
            profile=message.profile,
            max_depth=depth,
            features=set(agreed),
        )
        self.session.open(message)
        self._apply_profile()
        accept = SessionAccept(
            session_id=message.session_id,
            request_ref=message.request_id,
            responder=self.ref,
            max_depth=depth,
            profile=message.profile,
            features=list(agreed),
            expires_at=_soon(SESSION_MINUTES),
        )
        self.session.accept(accept)
        self._note_own_dependencies()
        self._log(
            "session_accept",
            f"depth in force={depth.value}; features="
            f"{', '.join(f.value for f in agreed) or 'core only'}",
        )
        return accept

    def check_budget_configuration(self, profile: str) -> None:
        """Raise BudgetDomainError when a budgeted attribute of the profile
        holds no value, or one outside the hypothesis space the manifest
        declares (Section 24.3; review of the 0.2 draft, R-04).

        Called before a session under the profile sends anything, and
        callable when the Standing Interest is loaded. Checked claim by
        claim instead, the error would surface at the first question that
        reaches the attribute, and whether the session then goes on, goes
        silent or is refused would depend on the value."""
        manifest = self.profiles.get(profile)
        if not manifest:
            return
        from .profile import budgeted_bits, hypothesis_space

        role = self.profile_roles.get(profile)
        for key in budgeted_bits(manifest):
            value = self.standing_interest.interest.conditions.get(key)
            space = hypothesis_space(manifest, key, role)
            _, models, _ = self.budget_ledgers.get(
                self.standing_interest.id, ({}, {}, {})
            )
            known = models.get(key)
            if known is not None and known != (tuple(space), budgeted_bits(manifest)[key]):
                raise BudgetDomainError(
                    f"{key}: the profile {profile!r} budgets it under another "
                    "model than the ledger this Standing Interest already "
                    "holds; one ledger per Standing Interest (24.3)"
                )
            if value is None or value not in space:
                raise BudgetDomainError(
                    f"{key}: the Standing Interest holds "
                    f"{'no value' if value is None else 'a value'} the profile "
                    f"{profile!r} budget cannot model; fix the configuration "
                    "before any session under it (24.3)"
                )

    def _note_own_dependencies(self) -> None:
        """Hand the session this side's dependencies and a way to ask, when
        the Opportunity is built, how far its Disclosure Policy lets them
        travel (Sections 10.3, 14.6; S-23)."""
        assert self.session is not None

        def visibility() -> str:
            assert self.session is not None
            cls = self.standing_interest.class_of("conditional_on")
            if not cls.evaluable:
                return "never"
            decision = evaluate_disclosure(
                self.standing_interest,
                "conditional_on",
                self.session.max_depth,
                self.consents,
                in_trust_domain=self._in_trust_domain(),
            )
            return "transmit" if decision.permitted else "withhold"

        self.session.note_own_dependencies(
            self.standing_interest.interest.conditional_on, visibility
        )

    def _apply_profile(self) -> None:
        """Put the session's profile rules in force: its required dimensions
        and joint predicates (Section 21; E-17)."""
        assert self.session is not None
        manifest = self.profiles.get(self.session.profile)
        if manifest is not None:
            from .profile import apply_qualification

            apply_qualification(self.session, manifest)
            if manifest.get("budget", {}).get("bits_per_attribute"):
                self._profile_budget_for(self.session.profile, manifest)

    def _profile_budget_for(
        self, profile: str, manifest: dict[str, Any]
    ) -> ProfileBudget:
        from .profile import budgeted_bits, hypothesis_space

        key = (profile, self.standing_interest.id)
        if key not in self.profile_budgets:
            bits = budgeted_bits(manifest)
            posterior, models, spent = self.budget_ledgers.setdefault(
                self.standing_interest.id, ({}, {}, {})
            )
            self.profile_budgets[key] = ProfileBudget(
                space=lambda k: hypothesis_space(
                    manifest, k, self.profile_roles.get(profile)
                ),
                bits=bits,
                answer=self._result_for,
                posterior=posterior,
                models=models,
                spent=spent,
            )
        return self.profile_budgets[key]

    def _profile_budget(self) -> ProfileBudget | None:
        if self.session is None:
            return None
        return self.profile_budgets.get(
            (self.session.profile, self.standing_interest.id)
        )

    def _evaluate(
        self, interest: StandingInterest, claim: Claim
    ) -> tuple[LocalEvaluation, bool]:
        """Evaluate a claim as this Agent answers it; the flag says whether
        the answer is exact (a joint predicate's point test)."""
        assert self.session is not None
        if (
            claim.key in ("provides", "requires", "conditional_on")
            and Feature.DEPENDENCY_PRIMITIVES not in self.session.features
        ):
            # Section 19.1: these three need the feature. Without it the
            # responder does not evaluate them: `unknown`, which asserts
            # nothing (review of the 0.2 draft, R-14).
            return LocalEvaluation(None, claim.key, True), False
        spec = self._attribute_spec(claim.key)
        if spec is not None:
            # The manifest's attribute fields (FORMAT.md; Section 21.1: an
            # implementation MUST take from the manifest everything it
            # lists). An operator the attribute does not admit has no
            # meaning over it: the truth cannot be determined.
            cls = interest.class_of(claim.key)
            evaluation_only = cls.surface is Surface.LOCAL
            if interest.value_of(claim.key) is None or not cls.evaluable:
                # A `never` attribute is answered as one not held (10.3).
                # Nothing held: `absent_means` says what is answered,
                # whatever the operator.
                declined = spec.get("absent_means") == ClaimResult.DECLINED.value
                return (
                    LocalEvaluation(
                        None, claim.key, evaluation_only, permitted=not declined
                    ),
                    False,
                )
            if claim.operator.value not in spec.get("operators", []):
                return LocalEvaluation(None, claim.key, evaluation_only), False
        interest = self._held(interest, claim.key)
        predicate = self.session.joint_predicate_for(claim.key, claim.operator.value)
        if predicate is not None and predicate.value_form == "point":
            # A profile's joint predicate (FORMAT.md): does this one
            # candidate value satisfy our private value? Answered
            # truthfully. Coarsening is a permitted deviation
            # (15.5), and here it would erase the fact asked.
            candidate = claim.model_copy(update={
                "operator": ClaimOperator.OVERLAPS,
                "value": {"min": claim.value, "max": claim.value},
            })
            return evaluate_claim(interest, candidate), True
        return evaluate_claim(
            interest,
            claim,
            self._accepts_narrower(claim.key),
            bounds_exclusive=bool(spec and spec.get("bounds_exclusive")),
        ), False

    def _check_desired(self, claims: list[Claim]) -> None:
        """A desired claim travels only where the feature is in force
        (Section 14.1; 0.2 draft, E-25)."""
        assert self.session is not None
        if Feature.DESIRED_CLAIMS in self.session.features:
            return
        marked = [c.claim_id for c in claims if c.desired]
        if marked:
            raise ProtocolError(
                f"claims {marked} are marked desired, and the session has not "
                "agreed the desired_claims feature (14.1)"
            )

    def _attribute_spec(self, key: str) -> dict[str, Any] | None:
        """The session profile's declaration of an attribute, if any."""
        assert self.session is not None
        manifest = self.profiles.get(self.session.profile)
        if not manifest:
            return None
        spec = manifest.get("attributes", {}).get(key)
        return spec if isinstance(spec, dict) else None

    def _identifying(self, key: str) -> bool:
        """Section 10.6: `principal_identity`, and what the session's profile
        marks `identifying` (FORMAT.md)."""
        if key in IDENTITY_ATTRIBUTES:
            return True
        if self.session is None:
            return False
        spec = self._attribute_spec(key)
        return bool(spec and spec.get("identifying"))

    def _accepts_narrower(self, key: str) -> bool:
        """Whether the session's profile types a general value of this
        attribute as an accepted set (FORMAT.md; E-22)."""
        assert self.session is not None
        manifest = self.profiles.get(self.session.profile)
        if not manifest:
            return False
        spec = manifest.get("attributes", {}).get(key, {})
        return bool(spec.get("general_value_means") == "accepted_set")

    def _held(self, interest: StandingInterest, key: str) -> StandingInterest:
        """The interest as the evaluator reads it under the session's
        profile: a value whose declared shape is a floor or a ceiling is the
        set of values its holder accepts (FORMAT.md `shape`; E-20). The
        shape comes from the manifest and this Agent's role, never from the
        value."""
        assert self.session is not None
        manifest = self.profiles.get(self.session.profile)
        if manifest is None or key not in manifest.get("attributes", {}):
            return interest
        from .profile import held_view, shape_of

        shape = shape_of(manifest, key, self.profile_roles.get(self.session.profile))
        value = interest.interest.conditions.get(key)
        view = held_view(shape, value)
        if view is value:
            return interest
        conditions = {**interest.interest.conditions, key: view}
        return interest.model_copy(
            update={"interest": interest.interest.model_copy(
                update={"conditions": conditions}
            )}
        )

    def _result_for(self, interest: StandingInterest, claim: Claim) -> ClaimResult:
        """What this Agent would answer, budget aside: the function the
        profile budget simulates, so that it measures what is said."""
        evaluation, exact = self._evaluate(interest, claim)
        return self._answer(evaluation, over_budget=False, exact=exact)

    def confirm_accept(self, accept: SessionAccept) -> None:
        assert self.session is not None
        if accept.profile != self.session.profile:
            # Section 14.1: the accept confirms the profile the open declared.
            raise ProtocolError(
                f"SessionAccept confirms profile {accept.profile!r}, "
                f"the session declared {self.session.profile!r} (Section 14.1)"
            )
        self.session.max_depth = effective_depth(
            self.session.max_depth, accept.max_depth
        )
        self.session.features = set(accept.features)
        self.session.accept(accept)
        self._log("session_confirmed", f"depth in force={self.session.max_depth.value}")

    # -- probing -----------------------------------------------------------

    def ask(self, claims: list[Claim]) -> CompatibilityRequest:
        assert self.session is not None
        # A closed session takes no further question (Section 17.2): after
        # an `incompatible`, a new interaction needs a new session (E-19).
        self.session._require_open("CompatibilityRequest")
        request_id = self._rid()
        # Every claim is a proposition with its own name (S-24).
        claims = [
            c if c.claim_id is not None else c.model_copy(update={"claim_id": f"{request_id}.{i}"})
            for i, c in enumerate(claims)
        ]
        for claim in claims:
            leaked = self._own_private_value_in(claim)
            if leaked is not None:
                # Section 14.3: a request MUST NOT contain the requester's own
                # private values, the four reserved dependency lists of
                # Section 19.1 included. Refused before anything is emitted
                # or recorded. The guard compares known values; it cannot
                # prove the provenance of a value the caller transformed.
                raise ProtocolError(
                    f"claim {claim.claim_id!r} on {claim.key!r} carries this "
                    f"side's own private value of {leaked!r} (14.3)"
                )
        self._check_desired(claims)
        withdrawn = [cid for c in claims for cid in c.supersedes]
        self.session.check_supersedes("sent", withdrawn)
        request = CompatibilityRequest(
            session_id=self.session.session_id,
            request_id=request_id,
            claims=claims,
            allowed_results=list(ClaimResult),
            expires_at=_soon(),
        )
        self.session.register_request(request.request_id, request.type)
        self.session.note_claims("sent", claims)
        if withdrawn:
            self.session.pending_supersedes[request.request_id] = withdrawn
        self._log("compatibility_request", ", ".join(c.key for c in claims))
        return request

    def _own_private_value_in(self, claim: Claim) -> str | None:
        """The key whose private value this claim would carry, if any.

        Private means: not releasable at session depth without a decision --
        surface `local` (evaluation_only, never) or any gate. Compared by
        the exact values each side pins down, so `intersects [x]` over a
        private set containing x, or the degenerate range {x, x} over a
        private x, is caught as well as `equals x`. The check is conservative (a
        hypothesis that coincides with the secret is refused too)
        and does no provenance tracking: a value the caller transformed, such
        as a band built around the secret, passes unseen.
        """
        interest = self.standing_interest.interest
        own: dict[str, Any] = dict(interest.conditions)
        for reserved in ("conditional_on", "provides", "requires", "excludes"):
            values = getattr(interest, reserved)
            if values:
                own[reserved] = values
        if claim.key not in own:
            return None
        cls = self.standing_interest.class_of(claim.key)
        if cls.surface is not Surface.LOCAL and cls.gate is Gate.NONE:
            return None
        held = own[claim.key]
        held_points = _points(held)
        if claim.value == held or any(p in held_points for p in _points(claim.value)):
            return claim.key
        return None

    def handle_compatibility_request(
        self, request: CompatibilityRequest
    ) -> CompatibilityResponse | SessionClose | None:
        """Answer a compatibility request, or hold it.

        Returns None when the request is held: PROBE is `approval_required`
        and Section 16.3 gives that row no provisional response. The Agent
        sends nothing until `principal_answers_probe` is called; silence is
        the only wait signal the protocol has here.
        """
        assert self.session is not None

        if self._authority(Authority.PROBE) is AuthorityValue.FALSE:
            return self._decline_probe(request)

        if self._authority(Authority.PROBE) is AuthorityValue.APPROVAL_REQUIRED:
            self._held_probes[request.request_id] = request
            # 0.2 deadline semantics: a held proposition is unresolved on the
            # holder's side too, and blocks qualification until answered,
            # expired and superseded, or withdrawn.
            self.session.note_unanswered(
                "received", [c.claim_id for c in request.claims if c.claim_id]
            )
            self._log("probe_held", f"{len(request.claims)} claim(s), awaiting Principal")
            return None

        return self._answer_compatibility(request)

    def principal_answers_probe(
        self, request: CompatibilityRequest, approved: bool
    ) -> CompatibilityResponse | SessionClose | None:
        """The Principal's decision on a held compatibility request.

        Section 16.3: a late approval re-runs the earlier rows against the
        authority in force now. A refusal closes the session `declined`,
        which tells the peer nothing about why. Returns None if the request
        was not held or the session has since moved on.
        """
        held = self._held_probes.pop(request.request_id, None)
        if held is None or self.session is None:
            return None
        if self.session.state is SessionState.CLOSED:
            return None
        if not approved or self._authority(Authority.PROBE) is AuthorityValue.FALSE:
            return self._decline_probe(held)
        return self._answer_compatibility(held)

    def _decline_probe(self, request: CompatibilityRequest) -> SessionClose:
        assert self.session is not None
        return SessionClose(
            session_id=self.session.session_id,
            reason=CloseReason.DECLINED,
            request_ref=request.request_id,
            expires_at=_soon(),
        )

    def _answer_compatibility(
        self, request: CompatibilityRequest
    ) -> CompatibilityResponse:
        self._allowed = frozenset(request.allowed_results)
        try:
            return self._answer_compatibility_within(request)
        finally:
            self._allowed = None

    def _answer_compatibility_within(
        self, request: CompatibilityRequest
    ) -> CompatibilityResponse:
        assert self.session is not None
        self.session.note_compatibility()
        outcomes: list[ClaimOutcome] = []
        requires: list[str] = []
        self._check_desired(request.claims)
        self.session.withdraw(
            "received", [cid for claim in request.claims for cid in claim.supersedes]
        )

        self.session.note_claims("received", request.claims)
        for claim in request.claims:
            self.queries_answered += 1
            over_budget = self.queries_answered > self.query_budget
            profile_budget = self._profile_budget()
            predicate = self.session.joint_predicate_for(
                claim.key, getattr(claim.operator, "value", str(claim.operator))
            )
            if predicate is not None and not predicate.admits(claim.value):
                # E-24: a joint predicate asked at an amount its manifest does
                # not declare. The budget was sized on the declared amounts
                # only, so the answer is declined before anything reads the
                # private value.
                result = ClaimResult.DECLINED
            elif (
                self.disclosure_audit is not None
                and not self.disclosure_audit.admits(claim, self.standing_interest)
            ) or (
                profile_budget is not None
                and not profile_budget.admits(claim, self.standing_interest)
            ):
                # Section 18: a refusal implies nothing, and this one implies
                # less than most, since an observer can reproduce the decision.
                result = ClaimResult.DECLINED
            elif self._identifying(claim.key) and (
                claim.key not in self.consents.identity_revealed
                or self._authority(Authority.INTRODUCE) is AuthorityValue.FALSE
            ):
                # Section 10.6: `compatible` to `principal_identity equals
                # "Acme GmbH"` confirms the identity without any
                # DisclosureResponse carrying it. This is the third such path,
                # after the two S-33 closed. Declined, which implies nothing. A
                # consent opens a possibility and waives no other row of
                # Section 16.3: INTRODUCE is re-read at every use (E-02).
                result = ClaimResult.DECLINED
            else:
                evaluation, exact = self._evaluate(self.standing_interest, claim)
                result = self._answer(evaluation, over_budget=over_budget, exact=exact)
                if self.disclosure_audit is not None:
                    self.disclosure_audit.record(claim, self.standing_interest, result)
                if profile_budget is not None:
                    profile_budget.record(claim, self.standing_interest, result)
            assert claim.claim_id is not None
            outcomes.append(
                ClaimOutcome(key=claim.key, claim_id=claim.claim_id, result=result)
            )
            if claim.key == "conditional_on" and result is ClaimResult.COMPATIBLE:
                # The responder has confirmed it holds this dependency. The
                # session cannot resolve it, so it travels with the
                # Opportunity (Section 14.6).
                values = claim.value if isinstance(claim.value, list) else [claim.value]
                self.session.note_dependency(*[str(v) for v in values])
            if result is ClaimResult.REQUIRES_DISCLOSURE and not claim.desired:
                # A desired claim is not an entry condition (E-25): the
                # disclosure it would need is not outstanding.
                requires.append(claim.key)
            self._log(
                "claim_answered",
                f"{claim.key} -> {result.value}"
                + (" [budget exhausted]" if over_budget else ""),
            )

        # A held question, now answered, is no longer unresolved here.
        for outcome in outcomes:
            self.session.unanswered.discard(f"received:{outcome.claim_id}")
        self.session.record_results(outcomes, direction="received")
        self.session.outstanding_requires = set(requires)

        status = self.session.status()
        incompatible = status is SessionStatus.INCOMPATIBLE
        response = CompatibilityResponse(
            session_id=self.session.session_id,
            request_ref=request.request_id,
            results=outcomes,
            session_status=status,
            contingent_on=self.session.own_contingent_on(),
            next=NextBlock(
                permitted=[NextAction.CLOSE] if incompatible else [
                    NextAction.COMPATIBILITY_REQUEST,
                    NextAction.DISCLOSURE_REQUEST,
                    NextAction.CONSENT_REQUEST,
                    NextAction.CLOSE,
                ],
                requires=requires,
            ),
            expires_at=_soon(),
        )
        if incompatible:
            # Section 17.2, "session_status reaches incompatible -> CLOSED",
            # from any stage (E-19). The requester sends the SessionClose.
            self.session.fail_incompatible()
        else:
            # Section 17.3: re-evaluated before any further message; the
            # response that reports it is emitted first.
            self.session.qualify()
        return response

    def _side(self, *, mine: bool) -> str:
        assert self.session is not None
        return "initiator" if self.session.is_initiator == mine else "responder"

    def _emit_opportunity(self, purpose: str) -> None:
        """The initiator's transition and its Opportunity are one event
        (Section 14.6): built here, as the evaluation stands at the
        transition, for the caller to transmit (Section 17.3)."""
        assert self.session is not None
        self.opportunity = self.session.build_opportunity(
            structure=self.opportunity_structure or purpose,
            expires_at=_soon(SESSION_MINUTES),
            identity_status={k: v.value for k, v in self.identity_status.items()},
        )
        self._log("opportunity_emitted", self.opportunity.structure)

    def _answer(
        self, evaluation: LocalEvaluation, *, over_budget: bool, exact: bool = False
    ) -> ClaimResult:
        """Decide what to say, within Section 15.5.

        The default policy: coarsen whenever the value consulted is
        evaluation-only and the truthful answer is affirmative, which is the
        canonical case of Section 15.4: a private threshold answered without
        being transmitted. Once the query budget is exhausted, decline.
        """
        if over_budget:
            return choose_result(evaluation, decline=True)
        coarsen = evaluation.evaluation_only and evaluation.truth is True and not exact
        return self._admitted(choose_result(evaluation, coarsen=coarsen))

    def _admitted(self, result: ClaimResult) -> ClaimResult:
        """Section 14.3: every result is a member of the request's
        `allowed_results`, or `declined`. A result the requester did not
        admit becomes `unknown` where that is admitted, which asserts
        nothing (15.5), and `declined` otherwise. Applied inside the
        decision function, so a profile budget measures the constrained
        answer (review of the 0.2 draft, R-09)."""
        allowed = self._allowed
        if allowed is None or result in allowed or result is ClaimResult.DECLINED:
            return result
        if result is not ClaimResult.REQUIRES_DISCLOSURE and ClaimResult.UNKNOWN in allowed:
            return ClaimResult.UNKNOWN
        return ClaimResult.DECLINED

    def receive_compatibility_response(
        self,
        response: CompatibilityResponse,
        request: CompatibilityRequest | None = None,
    ) -> SessionClose | None:
        """Record a response. Returns the SessionClose this side must send
        when the session has reached `incompatible` (Section 17.2, E-19)."""
        assert self.session is not None
        self.session.record_compatibility(response)
        if request is not None:
            self._mirror_dependencies(response, request)
        if (
            response.session_status is SessionStatus.INCOMPATIBLE
            or self.session.status() is SessionStatus.INCOMPATIBLE
        ):
            self.session.fail_incompatible()
            return SessionClose(
                session_id=self.session.session_id,
                reason=CloseReason.INCOMPATIBLE,
                expires_at=_soon(),
            )
        # Section 17.3: re-evaluated once the response, its contingencies
        # included, is recorded.
        self.session.qualify()
        return None

    def _mirror_dependencies(
        self, response: CompatibilityResponse, request: CompatibilityRequest
    ) -> None:
        assert self.session is not None
        # Mirror of the responder's bookkeeping: a confirmed dependency is
        # unresolved for both sides (Section 14.6).
        by_id = {claim.claim_id: claim for claim in request.claims}
        for outcome in response.results:
            if (
                outcome.key == "conditional_on"
                and outcome.result is ClaimResult.COMPATIBLE
            ):
                claim = by_id.get(outcome.claim_id)
                if claim is None:
                    continue
                values = claim.value if isinstance(claim.value, list) else [claim.value]
                self.session.note_dependency(*[str(v) for v in values])

    # -- disclosure --------------------------------------------------------

    def request_disclosure(
        self,
        attribute: str,
        purpose: str,
        *,
        requested_surface: Surface = Surface.SESSION,
        intended_use: IntendedUse = IntendedUse.COMPATIBILITY_EVALUATION,
        retention: Retention | None = Retention.SESSION_ONLY,
        reciprocal: bool = True,
    ) -> DisclosureRequest:
        """Section 14.4.

        A stated retention is an obligation on this Agent towards the
        discloser (Section 10.7). An Agent may therefore only state one it
        can discharge; stating and disregarding it would make the field
        advice, and a limit nothing turns on is not a limit.
        """
        assert self.session is not None
        if retention is not None and retention not in self.dischargeable_retention:
            raise ProtocolError(
                f"this Agent cannot discharge retention {retention.value!r}, so "
                "it MUST NOT state it (Section 10.7); omit the field and let "
                "the responder decline"
            )
        request = DisclosureRequest(
            session_id=self.session.session_id,
            request_id=self._rid(),
            attribute=attribute,
            purpose=purpose,
            requested_surface=requested_surface,
            intended_use=intended_use,
            retention=retention,
            reciprocal=reciprocal,
            expires_at=_soon(),
        )
        self.session.register_request(request.request_id, request.type)
        self.session.begin_disclosure()  # SENT: our own request in flight
        self._log("disclosure_request", f"{attribute} ({purpose})")
        return request

    def handle_disclosure_request(
        self, request: DisclosureRequest
    ) -> DisclosureResponse:
        assert self.session is not None
        from .session import RECEIVED

        self.session.begin_disclosure(RECEIVED)
        return self._answer_disclosure(request, approved=False)

    def _answer_disclosure(
        self, request: DisclosureRequest, *, approved: bool
    ) -> DisclosureResponse:
        """Answer a disclosure request, deciding in the order of Section 16.3.

        Every row that can only refuse runs before the approval row, so that
        a request no approval could satisfy is `declined` at once and never
        held as `pending_principal_approval` (16.3, depth row). ``approved``
        is the Principal's decision on this request; the rows run again in
        full when it arrives, against the policy then in force (16.3).
        """
        assert self.session is not None
        attribute = request.attribute

        if self._authority(Authority.DISCLOSE) is AuthorityValue.FALSE:
            # Section 18: an authority refusal is reported as 'declined',
            # never as the operational outcome 'unauthorized'.
            return self._declined(request, "DISCLOSE authority is false")

        decision = evaluate_disclosure(
            self.standing_interest,
            attribute,
            self.session.max_depth,
            self.consents,
            in_trust_domain=self._in_trust_domain(),
        )
        if not decision.permitted and not (
            decision.needs_consent or decision.needs_principal_approval
        ):
            # Audience, evaluation-only and depth rows: no approval can
            # widen them.
            return self._declined(request, decision.reason)

        if self._identifying(attribute) and (
            attribute not in self.consents.identity_revealed
            or self._authority(Authority.INTRODUCE) is AuthorityValue.FALSE
        ):
            # Section 10.6: the identity rules attach to the data, whatever
            # message carries it. An identity attribute travels only under a
            # `reveal_identity` consent, which requires INTRODUCE and
            # cannot precede qualification.
            return self._declined(
                request, "identity attribute without reveal_identity consent"
            )

        if self.standing_interest.value_of(attribute) is None:
            # Section 14.4: a declined response MUST NOT indicate whether the
            # attribute exists. Absence is therefore reported as a refusal.
            return self._declined(request, "no value held")

        # Section 16.2: where a level is `approval_required`, the response
        # MUST be `pending_principal_approval`. Authority and the Disclosure
        # Policy are different axes (authority says whether this Agent may
        # perform a category of action at all, the gate says which attributes
        # need a decision), and an Agent that consulted only the gate would
        # silently ignore a Principal who said "ask me every time", for every
        # attribute that happens to carry no gate of its own.
        decided = approved or attribute in self.pre_approved
        authority_wait = (
            self._authority(Authority.DISCLOSE) is AuthorityValue.APPROVAL_REQUIRED
            and not decided
        )
        gate_wait = decision.needs_principal_approval and not decided
        if authority_wait or gate_wait:
            self._log(
                "disclosure_pending",
                f"{attribute} ({'authority' if authority_wait else 'gate'})",
            )
            self._pending_disclosures[request.request_id] = request
            return DisclosureResponse(
                session_id=self.session.session_id,
                request_ref=request.request_id,
                attribute=attribute,
                status=DisclosureStatus.PENDING_PRINCIPAL_APPROVAL,
                expires_at=_soon(),
            )

        if decision.needs_principal_approval:
            # The Principal decided on this instance (or approved the
            # attribute in advance): the gate is satisfied for the session.
            self.consents.approved_attributes.add(attribute)
            decision = evaluate_disclosure(
                self.standing_interest,
                attribute,
                self.session.max_depth,
                self.consents,
                in_trust_domain=self._in_trust_domain(),
            )

        if not decision.permitted:
            # The consent gate: the requester takes the consent path of
            # Section 14.5; an approval does not stand in for a consent.
            return self._declined(request, decision.reason)

        value = self.standing_interest.value_of(attribute)
        self._log("disclosure_granted", f"{attribute} ({decision.reason})")
        return self._advance(
            DisclosureResponse(
                session_id=self.session.session_id,
                request_ref=request.request_id,
                attribute=attribute,
                status=DisclosureStatus.GRANTED,
                value=value,
                expires_at=_soon(),
            )
        )

    def _declined(self, request: DisclosureRequest, why: str) -> DisclosureResponse:
        self._log("disclosure_declined", f"{request.attribute} ({why})")
        assert self.session is not None
        return self._advance(
            DisclosureResponse(
                session_id=self.session.session_id,
                request_ref=request.request_id,
                attribute=request.attribute,
                status=DisclosureStatus.DECLINED,
                expires_at=_soon(),
            )
        )

    def _advance(self, response: DisclosureResponse) -> DisclosureResponse:
        """Move our own view of the session when we answer a disclosure."""
        assert self.session is not None
        self.session.record_disclosure(response, discharge=False)
        return response

    # -- consent -----------------------------------------------------------

    def record_consent(
        self, response: ConsentResponse, *, discharge: bool = True
    ) -> None:
        """Record a peer's ConsentResponse, remembering what it authorised.

        Section 14.7: a Handoff must be preceded by a granted consent whose
        action is `handoff` and whose scope names the target. The session
        records the transition; the Agent records which action the grant
        was for, which the response alone does not say.
        """
        assert self.session is not None
        asked = self._consent_actions.get(response.request_ref)
        if asked is not None and asked[0] is ConsentAction.REVEAL_IDENTITY:
            self.identity_status[self._side(mine=False)] = IdentityStatus(
                response.status.value
            )
        self.session.record_consent(response, discharge=discharge)
        if response.status is ConsentStatus.PENDING_PRINCIPAL_APPROVAL:
            return  # provisional: the request is not discharged (Section 14)
        pending = self._consent_actions.pop(response.request_ref, None)
        if pending is None or response.status is not ConsentStatus.GRANTED:
            return
        action, _scope = pending
        if action is ConsentAction.HANDOFF:
            self.handoff_consents.update(response.granted_scope)

    def request_consent(
        self, action: ConsentAction, scope: list[str], reciprocal: bool = True
    ) -> ConsentRequest:
        assert self.session is not None
        request = ConsentRequest(
            session_id=self.session.session_id,
            request_id=self._rid(),
            action=action,
            scope=scope,
            reciprocal=reciprocal,
            binding_commitment=False,
            expires_at=_soon(),
        )
        self.session.begin_consent(action)
        self.session.register_request(request.request_id, request.type)
        self._consent_actions[request.request_id] = (action, list(scope))
        self._log("consent_request", f"{action.value}: {', '.join(scope)}")
        return request

    def handle_consent_request(self, request: ConsentRequest) -> ConsentResponse:
        """Section 14.5.

        An Agent may grant consent without a per-instance human decision only
        if its Authority for the corresponding level is `true` *and* no
        attribute in scope carries the `principal_approval` gate.
        """
        assert self.session is not None
        from .session import RECEIVED

        self.session.begin_consent(request.action, RECEIVED)
        return self._answer_consent(request, approved=False)

    def _consent_scope(self, request: ConsentRequest) -> list[str]:
        """The part of a requested scope this Agent may grant at all.

        For an action over attributes, an attribute the audience, surface or
        depth rows of Section 16.3 refuse is left out: no approval could
        widen them, and Section 14.1 forbids a `granted_scope` deeper than
        the session. Other actions name targets, not attributes."""
        assert self.session is not None
        if request.action not in (
            ConsentAction.DISCLOSE_ATTRIBUTES,
            ConsentAction.REVEAL_IDENTITY,
        ):
            return list(request.scope)
        scope = []
        for attribute in request.scope:
            decision = evaluate_disclosure(
                self.standing_interest,
                attribute,
                self.session.max_depth,
                SessionConsents(granted_attributes={attribute},
                                approved_attributes={attribute}),
                in_trust_domain=self._in_trust_domain(),
            )
            if decision.permitted:
                scope.append(attribute)
        return scope

    def _consent_response(
        self, request: ConsentRequest, status: ConsentStatus, scope: list[str]
    ) -> ConsentResponse:
        assert self.session is not None
        if request.action is ConsentAction.REVEAL_IDENTITY:
            self.identity_status[self._side(mine=True)] = IdentityStatus(status.value)
        return ConsentResponse(
            session_id=self.session.session_id,
            request_ref=request.request_id,
            status=status,
            granted_scope=scope if status is ConsentStatus.GRANTED else [],
            expires_at=_soon(),
        )

    def _answer_consent(
        self, request: ConsentRequest, *, approved: bool
    ) -> ConsentResponse:
        """Answer a consent request in the order of Section 16.3; with
        ``approved``, the Principal's decision on this request, every row
        runs again against the policy in force (16.3)."""
        assert self.session is not None
        if request.action is not ConsentAction.REVEAL_IDENTITY and any(
            self._identifying(attribute) for attribute in request.scope
        ):
            # Section 10.6: a scope that names an identity attribute under
            # any action but `reveal_identity` is declined; otherwise
            # `disclose_attributes` before qualification would do, under
            # DISCLOSE, what `reveal_identity` holds until after it.
            self._log("consent_declined", f"{request.action.value} (identity in scope)")
            return self._consent_response(request, ConsentStatus.DECLINED, [])

        if (
            request.action is not ConsentAction.DISCLOSE_ATTRIBUTES
            and self.session.phase is Phase.EXPLORING
        ):
            # Section 14.5: identity, contact and handoff follow
            # qualification, in this side's own view too (R-11).
            self._log("consent_declined", f"{request.action.value} (not qualified)")
            return self._consent_response(request, ConsentStatus.DECLINED, [])

        level = CONSENT_ACTION_AUTHORITY[request.action]
        if self._authority(level) is AuthorityValue.FALSE:
            # Section 14.5: a refused authority is a refusal. Answering
            # `pending_principal_approval` would tell the peer to
            # wait for a decision nobody will be asked to make (Section 18
            # gives the same rule for disclosure). Section 16.3, second row.
            self._log("consent_declined", f"{request.action.value} (authority)")
            return self._consent_response(request, ConsentStatus.DECLINED, [])

        scope = self._consent_scope(request)
        if request.scope and not scope:
            # Audience, surface and depth rows: nothing in scope may be
            # granted, so nothing is put to the Principal.
            self._log("consent_declined", f"{request.action.value} (scope)")
            return self._consent_response(request, ConsentStatus.DECLINED, [])

        gated = [
            attribute
            for attribute in scope
            if self.standing_interest.class_of(attribute).gate
            is Gate.PRINCIPAL_APPROVAL
        ]
        if not approved and (self._authority(level) is not AuthorityValue.TRUE or gated):
            if not (gated and all(attribute in self.pre_approved for attribute in gated)):
                self._log("consent_pending", request.action.value)
                return self._consent_response(
                    request, ConsentStatus.PENDING_PRINCIPAL_APPROVAL, []
                )

        self.consents.approved_attributes.update(gated)
        self.consents.granted_attributes.update(scope)
        if request.action is ConsentAction.REVEAL_IDENTITY:
            self.consents.identity_revealed.update(scope)
        if request.action is ConsentAction.HANDOFF:
            self.granted_handoff_targets.update(scope)
        self._log(
            "consent_granted",
            f"{request.action.value}{' (principal)' if approved else ''}",
        )
        return self._consent_response(request, ConsentStatus.GRANTED, scope)

    # -- the Principal answers ---------------------------------------------

    def principal_answers_consent(
        self, request: ConsentRequest, granted: bool
    ) -> ConsentResponse:
        """The terminal response to a consent the Principal was asked about.

        Without this the `principal_approval` gate is decorative. Section 14
        requires every request to be answered by exactly one terminal
        response, and a provisional `pending_principal_approval` does not
        discharge it; an Agent that can only ever say "pending" leaves a
        request outstanding for the life of the session and a human decision
        with nowhere to go. Section 17.2 has the transition on both branches
        (`CONSENT_PENDING` returns to `QUALIFIED` on a refusal); it was the
        Agent that had no way to fire it.
        """
        assert self.session is not None
        if not granted:
            self._log("consent_declined", f"{request.action.value} (principal)")
            return self._consent_response(request, ConsentStatus.DECLINED, [])
        return self._answer_consent(request, approved=True)

    def principal_answers_disclosure(
        self, request: DisclosureRequest, granted: bool
    ) -> DisclosureResponse:
        """The terminal response to a disclosure the Principal was asked about.

        Exactly one terminal response follows the provisional one (Section
        14). A refusal is `declined`, which Section 14.4 requires to be
        indistinguishable from any other refusal. An approval runs every row
        of Section 16.3 again against the policy and authority in force now,
        so it cannot resurrect what the current policy refuses.
        """
        assert self.session is not None
        if self._pending_disclosures.pop(request.request_id, None) is None:
            raise ProtocolError(
                f"no disclosure request {request.request_id!r} awaits the "
                "Principal in this session (14.4)"
            )
        self.session._require_open("DisclosureResponse")
        if not granted:
            return self._declined(request, "the Principal declined")
        self._log("disclosure_approved", f"{request.attribute} (principal)")
        return self._answer_disclosure(request, approved=True)

    # -- handoff -----------------------------------------------------------

    def handoff(self, protocol_ref: str) -> Handoff:
        assert self.session is not None
        if protocol_ref not in self.handoff_consents:
            raise ProtocolError(
                "a Handoff must be preceded by a granted consent whose "
                "action is `handoff` and whose scope names the target "
                "(Section 14.7)"
            )
        scope: list[Authority] = []
        if self._authority(Authority.NEGOTIATE_NONBINDING) is AuthorityValue.TRUE:
            scope.append(Authority.NEGOTIATE_NONBINDING)
        ref = self.standing_interest.authority.evidence_ref
        message = Handoff(
            session_id=self.session.session_id,
            target=HandoffTarget(kind=HandoffKind.PROTOCOL, protocol_ref=protocol_ref),
            authorized_scope=scope,
            evidence={level: ref for level in scope} if ref else {},
            requires_principal_presence=True,
            contingent_on=self.session.contingent_on(),
            expires_at=_soon(60 * 24),
        )
        self.session.emit_handoff()
        self._log("handoff", protocol_ref)
        return message

    def receive_handoff(self, message: Handoff) -> SessionClose | None:
        """The recipient's side of a Handoff (0.2 draft, E-16).

        A carried level counts only if its delegation reference verifies;
        any other level is treated as absent (Section 16.2) and the
        Handoff still takes effect. The levels treated as absent are
        reported in the close that ends the handed-off session, so that
        the emitter knows which authority the target will not see.
        Raises ProtocolError where 0.1's state rule refuses the Handoff.
        """
        assert self.session is not None
        target = message.target
        reference = (
            target.protocol_ref
            if target.kind is HandoffKind.PROTOCOL
            else f"binding:{target.kind.value}"
        )
        if reference not in self.granted_handoff_targets:
            # Section 14.7: a Handoff no granted `handoff` consent of this
            # session covers is closed `unsupported`.
            self._log("handoff_refused", f"{reference} (no handoff consent)")
            self.session.close(CloseReason.UNSUPPORTED)
            return SessionClose(
                session_id=self.session.session_id,
                reason=CloseReason.UNSUPPORTED,
                expires_at=_soon(),
            )
        self.session.record_handoff(message)
        verify = self.evidence_verifier
        in_force: list[Authority] = []
        ignored: list[Authority] = []
        for level in message.authorized_scope:
            ref = message.evidence.get(level)
            if ref is not None and verify is not None and verify(level, ref):
                in_force.append(level)
            else:
                ignored.append(level)
        self.session.handoff_scope = in_force
        self._log("handoff_received", ",".join(lv.value for lv in in_force))
        if not ignored:
            return None
        self.session.close(CloseReason.COMPLETED)
        return SessionClose(
            session_id=self.session.session_id,
            reason=CloseReason.COMPLETED,
            ignored_scope=ignored,
            expires_at=_soon(),
        )
