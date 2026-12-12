"""Break the protocol on purpose and see whether the tests notice.

    python tools/mutation_check.py

Coverage says which lines ran. It does not say whether anything would have
failed had those lines been wrong, and a suite can execute every line of a
specification while asserting nothing about it. Each mutation below removes
or inverts one guarantee the specification depends on. A mutation that
*survives* (the suite still passes) marks a guarantee the tests do not defend,
and is a finding about the tests and not about the code.

The mutations are chosen from the properties the specification asks a
conforming implementation to have, and not from whatever happens to be easy
to break.
"""

from __future__ import annotations

import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


@dataclass(frozen=True)
class Mutation:
    guarantee: str
    file: str
    old: str
    new: str


MUTATIONS = (
    Mutation(
        "a profile's joint predicate enters the entry conditions (15.2, E-11)",
        "gidp/session.py",
        "            and all(self._joint_holds(p) for p in self.joint_predicates)",
        "            and True",
    ),
    Mutation(
        "a both-directions predicate needs each direction on one value (E-11)",
        "gidp/session.py",
        """        return bool(accepted("sent") & accepted("received"))""",
        """        return bool(accepted("sent") | accepted("received"))""",
    ),
    Mutation(
        "a joint predicate is answered exactly, not coarsened (15.5, E-11)",
        "gidp/agent.py",
        "        coarsen = evaluation.evaluation_only and evaluation.truth is True and not exact",
        "        coarsen = evaluation.evaluation_only and evaluation.truth is True",
    ),
    Mutation(
        "the budget substitutes a dependency primitive where it is read (24.3, P-06)",
        "gidp/auditing.py",
        "        if key in DEPENDENCY_KEYS:",
        "        if False:",
    ),
    Mutation(
        "a lattice attribute must hold integers (24.3, P-07)",
        "gidp/auditing.py",
        "        _require_integers(claim.key, interest.value_of(claim.key))\n",
        "",
    ),
    Mutation(
        "consent does not outlive its session (14.5, P-01)",
        "gidp/agent.py",
        "        self.consents = SessionConsents()\n",
        "        pass\n",
    ),
    Mutation(
        "PROBE approval_required holds the request (16.3, P-02)",
        "gidp/agent.py",
        "        if self._authority(Authority.PROBE) is AuthorityValue.APPROVAL_REQUIRED:",
        "        if False:",
    ),
    Mutation(
        "a late PROBE approval re-reads authority (16.3, P-02)",
        "gidp/agent.py",
        "        if not approved or self._authority(Authority.PROBE) is AuthorityValue.FALSE:",
        "        if not approved:",
    ),
    Mutation(
        "the lattice admits only overlaps (24.3, P-03, P-05)",
        "gidp/auditing.py",
        "        if claim.operator is not ClaimOperator.OVERLAPS:\n            return False",
        "        if False:\n            return False",
    ),
    Mutation(
        "the lattice declines a scalar or a list (24.3, P-03)",
        "gidp/auditing.py",
        """        if not isinstance(value, dict) or not set(value) <= {"min", "max"}:""",
        """        if not isinstance(value, dict):\n            return True\n        if not set(value) <= {"min", "max"}:""",
    ),
    Mutation(
        "a band ends on the last value of a cell, so bands cannot share an edge (24.3, P-05)",
        "gidp/auditing.py",
        "            isinstance(high, int) and (high + 1) % width == 0",
        "            isinstance(high, int) and (high % width == 0 or (high + 1) % width == 0)",
    ),
    Mutation(
        "a request never carries the requester's own private value (14.3, E-01)",
        "gidp/agent.py",
        "            leaked = self._own_private_value_in(claim)",
        "            leaked = None",
    ),
    Mutation(
        "an identity claim re-reads INTRODUCE at every use (10.6, 16.3, E-02)",
        "gidp/agent.py",
        """            elif self._identifying(claim.key) and (
                claim.key not in self.consents.identity_revealed
                or self._authority(Authority.INTRODUCE) is AuthorityValue.FALSE""",
        """            elif self._identifying(claim.key) and (
                claim.key not in self.consents.identity_revealed""",
    ),
    Mutation(
        "an identity disclosure re-reads INTRODUCE at every use (10.6, 16.3, E-02)",
        "gidp/agent.py",
        """            attribute not in self.consents.identity_revealed
            or self._authority(Authority.INTRODUCE) is AuthorityValue.FALSE""",
        """            attribute not in self.consents.identity_revealed""",
    ),
    Mutation(
        "the Handoff barrier counts active compatibility requests (14.7, 0.2)",
        "gidp/session.py",
        "        if \"CompatibilityRequest\" in self.open_requests.values() or any(",
        "        if False and any(",
    ),
    Mutation(
        "an unanswered proposition blocks qualification (15.2, 16.3)",
        "gidp/session.py",
        "            and not self.unanswered",
        "            and True",
    ),
    Mutation(
        "an unanswered question of ours blocks qualification (15.2, 16.3)",
        "gidp/session.py",
        "            and \"CompatibilityRequest\" not in self.open_requests.values()",
        "            and True",
    ),
    Mutation(
        "one request in flight per direction, not zero (17.2)",
        "gidp/session.py",
        "        if direction in self.pending_requests:",
        "        if False:",
    ),
    Mutation(
        "a Handoff needs a granted consent naming its target (14.7)",
        "gidp/agent.py",
        "        if protocol_ref not in self.handoff_consents:",
        "        if False:",
    ),
    Mutation(
        "a profile's required dimensions block qualification (15.2)",
        "gidp/session.py",
        "            and self.required_dimensions <= covered",
        "            and True",
    ),
    Mutation(
        "an identity claim is declined without reveal_identity (10.6)",
        "gidp/agent.py",
        "            elif self._identifying(claim.key) and (",
        "            elif False and (",
    ),
    Mutation(
        "no qualifying status is reported while a request is pending (17.2)",
        "gidp/session.py",
        "        if self.phase is not Phase.EXPLORING or self.pending_requests:",
        "        if self.phase is not Phase.EXPLORING:",
    ),
    Mutation(
        "session_status is kept after qualification (15.2)",
        "gidp/session.py",
        "        if self.opportunity_emitted:\n            return SessionStatus.POTENTIALLY_COMPATIBLE",
        "        if False:\n            return SessionStatus.POTENTIALLY_COMPATIBLE",
    ),
    Mutation(
        "an identity attribute travels only under reveal_identity (10.6)",
        "gidp/agent.py",
        "        if self._identifying(attribute) and (",
        "        if False and (",
    ),
    Mutation(
        "identity cannot ride disclose_attributes (10.6, 14.5)",
        "gidp/agent.py",
        "        if request.action is not ConsentAction.REVEAL_IDENTITY and any(",
        "        if False and any(",
    ),
    Mutation(
        "a grant before qualification opens a gate, not CONSENTED (10.2, 17.2)",
        "gidp/session.py",
        "        if response.status is ConsentStatus.GRANTED and self.phase is Phase.QUALIFIED:",
        "        if response.status is ConsentStatus.GRANTED:",
    ),
    Mutation(
        "the responder's stated contingencies reach the Opportunity (14.3, 14.6)",
        "gidp/session.py",
        "        self.note_dependency(*response.contingent_on)",
        "        pass",
    ),
    Mutation(
        "a responder states its communicable contingencies (14.3)",
        "gidp/agent.py",
        "            contingent_on=self.session.own_contingent_on(),",
        "            contingent_on=[],",
    ),
    Mutation(
        "consent under a false authority is declined, not pending (14.5, 16.3)",
        "gidp/agent.py",
        "        if self._authority(level) is AuthorityValue.FALSE:",
        "        if False:",
    ),
    Mutation(
        "a local attribute is never disclosed (9.1, 10.1)",
        "gidp/policy.py",
        "    if cls.surface is Surface.LOCAL:",
        "    if False:",
    ),
    Mutation(
        "COMMIT authority is always false (16.1)",
        "gidp/objects.py",
        "AuthorityValue.FALSE",
        "AuthorityValue.TRUE",
    ),
    Mutation(
        "a session may not go deeper than both sides agreed (14.1)",
        "gidp/policy.py",
        "    if cls.surface.deeper_than(session_depth):",
        "    if False:",
    ),
    Mutation(
        "an answer never contradicts the private values (15.5)",
        "gidp/evaluation.py",
        "    return ClaimResult.COMPATIBLE if evaluation.truth else ClaimResult.INCOMPATIBLE",
        "    return ClaimResult.COMPATIBLE",
    ),
    Mutation(
        "a private threshold is coarsened rather than confirmed (15.4)",
        "gidp/agent.py",
        "        coarsen = evaluation.evaluation_only and evaluation.truth is True",
        "        coarsen = False",
    ),
    Mutation(
        "a response must correlate to a request (14)",
        "gidp/transport.py",
        "            if ref not in self.outstanding:",
        "            if False:",
    ),
    Mutation(
        "a session qualifies only when every claim resolved acceptably (15.2)",
        "gidp/session.py",
        "        if self.status() is not SessionStatus.POTENTIALLY_COMPATIBLE:",
        "        if False:",
    ),
    Mutation(
        "an Opportunity carries its unresolved dependencies (14.6)",
        "gidp/session.py",
        "            contingent_on=self.contingent_on(),",
        "            contingent_on=[],",
    ),
    Mutation(
        "a withheld dependency is not named on the wire (14.3, 14.6, S-23)",
        "gidp/session.py",
        "        if visibility == \"transmit\":",
        "        if True:",
    ),
    Mutation(
        "a result belongs to its proposition, not its dimension (14.2, S-24)",
        "gidp/session.py",
        "            proposition = f\"{direction}:{outcome.claim_id}\"\n            self.results[proposition] = outcome.result",
        "            proposition = outcome.key\n            self.results[proposition] = outcome.result",
    ),
    Mutation(
        "an incompatible result cannot be superseded (14.2, S-24)",
        "gidp/session.py",
        "            if self.results[proposition] is ClaimResult.INCOMPATIBLE:",
        "            if False:",
    ),
    Mutation(
        "a qualifying result never masks a ruled-out claim (15.5, S-25)",
        "gidp/evaluation.py",
        "            if evaluation.truth\n            else ClaimResult.UNKNOWN",
        "            if True\n            else ClaimResult.UNKNOWN",
    ),
    Mutation(
        "answering a disclosure never moves the phase (17.2, S-22)",
        "gidp/session.py",
        "                self._discharge(response.request_ref)\n            del self.pending_requests[direction]",
        "                self._discharge(response.request_ref)\n            del self.pending_requests[direction]\n            self.phase = Phase.EXPLORING",
    ),
    Mutation(
        "a shape mismatch answers unknown rather than failing (14.2, S-13)",
        "gidp/evaluation.py",
        "        if not all(isinstance(v, Hashable) for v in (*left, *right)):\n            # A range has no membership to intersect. The correct answer is\n            # that this Agent cannot determine one (Section 15.1); raising\n            # would be wrong (see the note on shape mismatches above).\n            return None\n",
        "",
    ),
    Mutation(
        "a held value answers for what it is part of (14.2, S-21)",
        "gidp/evaluation.py",
        "            above = _upward(left, taxonomy)",
        "            above = set(left)",
    ),
    Mutation(
        "approval_required authority forces a pending response (16.2, S-19)",
        "gidp/agent.py",
        "            self._authority(Authority.DISCLOSE) is AuthorityValue.APPROVAL_REQUIRED",
        "            False",
    ),
    Mutation(
        "an audited claim off the lattice is declined (24.3)",
        "gidp/agent.py",
        "                and not self.disclosure_audit.admits(claim, self.standing_interest)",
        "                and False",
    ),
    Mutation(
        "a refusal costs nothing, so it is not a channel (24.3)",
        "gidp/auditing.py",
        "        for surviving in outcomes.values():",
        "        for surviving in list(outcomes.values())[:0]:",
    ),
    Mutation(
        "a stated retention must be dischargeable (10.7, S-18)",
        "gidp/agent.py",
        "        if retention is not None and retention not in self.dischargeable_retention:",
        "        if False:",
    ),
    Mutation(
        "a request_id is unique within the session, whichever side sends (14, E-13)",
        "gidp/agent.py",
        '        return f"r-{uuid4().hex[:16]}-{next(self._ids)}"',
        '        return f"r-{next(self._ids)}"',
    ),
    Mutation(
        "a responder closes a session declared under a profile it lacks (21, E-17)",
        "gidp/agent.py",
        "        if message.profile != PROFILE_CORE and message.profile not in self.profiles:",
        "        if message.profile != PROFILE_CORE and False:",
    ),
    Mutation(
        "the declared profile's rules are in force on both sides (21, E-17)",
        "gidp/agent.py",
        "            apply_qualification(self.session, manifest)",
        "            pass",
    ),
    Mutation(
        "a profile's budget is in force under its sessions (24.3, E-18)",
        "gidp/agent.py",
        "                self._profile_budget_for(self.session.profile, manifest)",
        "                pass",
    ),
    Mutation(
        "a profile's budget binds at its declared bits (24.3, E-18)",
        "gidp/auditing.py",
        "        limit = self.bits.get(claim.key, 0.0) + 1e-9",
        '        limit = float("inf")',
    ),
    Mutation(
        "a new session does not reset a profile's budget (24.3, E-18)",
        "gidp/agent.py",
        "        key = (profile, self.standing_interest.id)",
        "        key = (profile, self.session.session_id if self.session else '')",
    ),
    Mutation(
        "a Principal's own lower budget binds (24.3)",
        "gidp/auditing.py",
        "            limit = min(limit, own + 1e-9)",
        "            pass",
    ),
    Mutation(
        "a carried level counts only if its evidence verifies (16.2, E-16)",
        "gidp/agent.py",
        "            if ref is not None and verify is not None and verify(level, ref):",
        "            if ref is not None:",
    ),
    Mutation(
        "the recipient reports the levels it treated as absent (16.2, E-16)",
        "gidp/agent.py",
        "        if not ignored:\n            return None",
        "        if True:\n            return None",
    ),
    Mutation(
        "a Handoff carries the emitter's evidence reference (16.2, E-16)",
        "gidp/agent.py",
        "            evidence={level: ref for level in scope} if ref else {},",
        "            evidence={},",
    ),
    Mutation(
        "a request expires before the session it belongs to (17.2, E-21)",
        "gidp/agent.py",
        "SESSION_MINUTES = 60",
        "SESSION_MINUTES = 15",
    ),
    Mutation(
        "a narrower value is compatible where the profile types an accepted set (14.2, 21, E-22)",
        "gidp/evaluation.py",
        "                return True if accepted_set else None",
        "                return None",
    ),
    Mutation(
        "the responder reads general_value_means from the manifest (21, E-22)",
        "gidp/agent.py",
        '        return bool(spec.get("general_value_means") == "accepted_set")',
        "        return False",
    ),
    Mutation(
        "a floor is answered as the set its holder accepts (21, E-20)",
        "gidp/profile.py",
        '        return {"min": value}',
        "        return value",
    ),
    Mutation(
        "a point predicate is answered only at its declared candidates (21, E-24)",
        "gidp/session.py",
        "        return self.candidates is None or value in self.candidates",
        "        return True",
    ),
    Mutation(
        "the manifest's candidates reach the predicate (21, E-24)",
        "gidp/profile.py",
        """                tuple(entry["wire"]["candidates"])""",
        """                None""",
    ),
    Mutation(
        "the budget fit check runs over the declared candidates (21, E-24)",
        "tools/validate_profile.py",
        "                if isinstance(listed, list) else list(range(cells))",
        "                if False else list(range(cells))",
    ),
    Mutation(
        "a desired incompatible neither closes nor blocks the session (15.2, 17.2, E-25)",
        "gidp/session.py",
        "        return {p: r for p, r in self.results.items() if p not in self.desired}",
        "        return dict(self.results)",
    ),
    Mutation(
        "the Opportunity tallies the desired claims (14.6, E-25)",
        "gidp/session.py",
        "            desired=self.desired_tally() or None,",
        "            desired=None,",
    ),
    Mutation(
        "a desired claim travels only under its feature (14.1, E-25)",
        "gidp/agent.py",
        "        if Feature.DESIRED_CLAIMS in self.session.features:\n            return",
        "        return",
    ),
    Mutation(
        "the responder closes on the incompatible it reports (17.2, E-19)",
        "gidp/agent.py",
        "        if incompatible:\n            # Section 17.2",
        "        if False:\n            # Section 17.2",
    ),
    Mutation(
        "the requester closes and sends the SessionClose (17.2, E-19)",
        "gidp/agent.py",
        "            or self.session.status() is SessionStatus.INCOMPATIBLE\n        ):\n            self.session.fail_incompatible()",
        "            and False\n        ):\n            self.session.fail_incompatible()",
    ),
    Mutation(
        "a closed session takes no further question (17.2, E-19)",
        "gidp/agent.py",
        '        self.session._require_open("CompatibilityRequest")',
        "        pass",
    ),
    Mutation(
        "a close that crosses one already taken is not an error (17.2, E-19)",
        "gidp/session.py",
        "        if self.phase is Phase.CLOSED:\n            # Closes may cross",
        "        if False:\n            # Closes may cross",
    ),
    Mutation(
        "every object carries the token Section 14 requires",
        "gidp/vocab.py",
        'VERSION: Final = "gidp/0.2"',
        'VERSION: Final = "gidp/0.1"',
    ),
    Mutation(
        "a pending disclosure is answered by the Principal's decision (14.4, R-01)",
        'gidp/agent.py',
        '            self._pending_disclosures[request.request_id] = request\n',
        '            pass\n',
    ),
    Mutation(
        'an approval waits under DISCLOSE approval_required (16.3, R-01)',
        'gidp/agent.py',
        '        authority_wait = (\n            self._authority(Authority.DISCLOSE) is AuthorityValue.APPROVAL_REQUIRED\n            and not decided\n        )',
        '        authority_wait = False',
    ),
    Mutation(
        'a network attribute goes only to a member of the trust domain (10.1, R-05)',
        'gidp/policy.py',
        '    if cls.surface is Surface.NETWORK and not in_trust_domain:',
        '    if False:',
    ),
    Mutation(
        'an asked band excludes its bounds under bounds_exclusive (FORMAT.md, R-02)',
        'gidp/evaluation.py',
        '            value, claim.value, asked_closed=False, private_closed=False',
        '            value, claim.value, asked_closed=True, private_closed=False',
    ),
    Mutation(
        'a held point keeps its point under bounds_exclusive (FORMAT.md, R-02)',
        'gidp/evaluation.py',
        '    held_band = (p_min, p_max, private_closed if isinstance(private, dict) else True)',
        '    held_band = (p_min, p_max, private_closed)',
    ),
    Mutation(
        'an unlisted operator is answered unknown (FORMAT.md, R-03)',
        'gidp/agent.py',
        '            if claim.operator.value not in spec.get("operators", []):',
        '            if False:',
    ),
    Mutation(
        'a budgeted value the model cannot hold is a configuration error (24.3, R-04)',
        'gidp/agent.py',
        '            if value is None or value not in space:',
        '            if False:',
    ),
    Mutation(
        'a second model for one ledger is a configuration error (24.3, R-08)',
        'gidp/agent.py',
        '            if known is not None and known != (tuple(space), budgeted_bits(manifest)[key]):',
        '            if False:',
    ),
    Mutation(
        'a Handoff no consent covers is closed unsupported (14.7, R-06)',
        'gidp/agent.py',
        '        if reference not in self.granted_handoff_targets:',
        '        if False:',
    ),
    Mutation(
        "the initiator emits only on the responder's qualifying report (14.6, R-07)",
        'gidp/session.py',
        '            and self.peer_status is not SessionStatus.POTENTIALLY_COMPATIBLE',
        '            and False',
    ),
    Mutation(
        'a result is allowed or declined (14.3, R-09)',
        'gidp/agent.py',
        '        if allowed is None or result in allowed or result is ClaimResult.DECLINED:',
        '        if True:',
    ),
    Mutation(
        'a never attribute is answered as one not held (10.3, R-10)',
        'gidp/evaluation.py',
        '        # attribute this Agent does not hold (review of the 0.2 draft, R-10).\n        return LocalEvaluation(None, claim.key, True)',
        '        # attribute this Agent does not hold (review of the 0.2 draft, R-10).\n        return LocalEvaluation(None, claim.key, True, permitted=False)',
    ),
    Mutation(
        'a responder not qualified declines identity, contact and handoff (14.5, R-11)',
        'gidp/agent.py',
        '            and self.session.phase is Phase.EXPLORING\n        ):\n            # Section 14.5: identity, contact and handoff follow',
        '            and False\n        ):\n            # Section 14.5: identity, contact and handoff follow',
    ),
    Mutation(
        "the core marks its examples' names identifying (10.6, R-12)",
        'gidp/policy.py',
        '    {"principal_identity", "principal_name", "organisation_name"}',
        '    {"principal_identity"}',
    ),
    Mutation(
        'equals on a set or related places is unknown (14.2, R-13)',
        'gidp/evaluation.py',
        '        if _composite(private) or _composite(asked):\n            return None',
        '        if False:\n            return None',
    ),
    Mutation(
        'a dependency claim without the feature is not evaluated (19.1, R-14)',
        'gidp/agent.py',
        '            and Feature.DEPENDENCY_PRIMITIVES not in self.session.features\n',
        '            and False\n',
    ),
    Mutation(
        'a request names no value the requester holds, whole or pinned (14.3, R-15)',
        'gidp/agent.py',
        '        if claim.value == held or any(p in held_points for p in _points(claim.value)):',
        '        if claim.value == held:',
    ),
    Mutation(
        'the responder qualifies on the response it prepares (17.3, R-23)',
        'gidp/agent.py',
        '            # response that reports it is emitted first.\n            self.session.qualify()',
        '            # response that reports it is emitted first.\n            pass',
    ),
    Mutation(
        'the requester qualifies on the response it records (17.3, R-23)',
        'gidp/agent.py',
        '        # included, is recorded.\n        self.session.qualify()',
        '        # included, is recorded.\n        pass',
    ),
    Mutation(
        'a recorded disclosure response re-evaluates qualification (17.3, R-23)',
        'gidp/session.py',
        '        self.outstanding_requires.discard(response.attribute)\n        self.qualify()',
        '        self.outstanding_requires.discard(response.attribute)',
    ),
    Mutation(
        'a recorded consent response re-evaluates qualification (17.3, R-23)',
        'gidp/session.py',
        '            self.post_qualification_consents.add(direction)\n        self.qualify()',
        '            self.post_qualification_consents.add(direction)',
    ),
    Mutation(
        'the initiator builds its Opportunity on the transition (14.6, R-23)',
        'gidp/session.py',
        '        if self.is_initiator and self.on_qualified is not None:',
        '        if False:',
    ),
    Mutation(
        'a value outside the surviving set restarts it, its bits spent (24.3, R-22)',
        'gidp/auditing.py',
        '        if index is not None and index not in alive:',
        '        if False:',
    ),
    Mutation(
        'bits spent on an earlier value count against the budget (24.3, R-22)',
        'gidp/auditing.py',
        '        prior = log2(len(space)) + self.spent.get(claim.key, 0.0)',
        '        prior = log2(len(space))',
    ),
)


def run_suite() -> bool:
    """True when the suite passes."""
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "-x",
            "-q",
            "--no-header",
            "-p",
            "no:cacheprovider",
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    return result.returncode == 0


def main() -> int:
    print("=" * 88)
    print("Mutation check: does the suite defend what the specification promises?")
    print("=" * 88)
    print()

    if not run_suite():
        print("The suite does not pass unmutated. Fix that first.")
        return 2

    survivors = []
    for mutation in MUTATIONS:
        path = ROOT / mutation.file
        original = path.read_text()
        if mutation.old not in original:
            print(f"  SKIP     {mutation.guarantee}")
            print(
                f"           (anchor not found in {mutation.file}; the mutation "
                "is stale and proves nothing)"
            )
            survivors.append((mutation, "stale"))
            continue
        path.write_text(original.replace(mutation.old, mutation.new, 1))
        try:
            still_passing = run_suite()
        finally:
            path.write_text(original)
        if still_passing:
            print(f"  SURVIVED {mutation.guarantee}")
            survivors.append((mutation, "survived"))
        else:
            print(f"  killed   {mutation.guarantee}")

    print()
    if survivors:
        print(f"{len(survivors)} of {len(MUTATIONS)} mutations were not caught.")
        print("Each is a promise the specification makes and the tests do not keep.")
        return 1
    print(f"All {len(MUTATIONS)} mutations were caught.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
