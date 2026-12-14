# Specification issues found while implementing

Every ambiguity met while writing this implementation is logged here before
being resolved in code; that is the working rule of this implementation. An
implementation that found nothing would mean the implementer stopped reading
carefully.

Each entry states what the specification says, what a reader cannot determine
from it, what this implementation decided, and whether GIDP 0.1 should change.

**Status, 10 December 2026.** The file holds three series. S-01 to S-64 were
found between 23 and 29 September 2026, S-01 to S-21 while writing this
implementation and S-22 to S-64 by external review. The reviewers were large language models, each given the specification without its drafting history or the code; human review begins with publication. All were applied before
the specification was frozen for publication, which is why they belong to 0.1
and not to a later version. Each changed GIDP 0.1 except S-19, an
implementation defect against text that was already correct, applied to the
reference implementation alone. E-01 to E-12 were found on 5 October 2026 by
the first independent implementation, after the freeze. E-01, E-02 and E-09
were corrected in the 0.1 reference implementation and its exported schemas;
the other E-items concern the corpus, the profile format and the gaps recorded
for 0.2 in `spec/open-problems.md`. P-01 to P-09 were found on 6 October 2026
by reviews of the published releases. E-13 to E-21 were found on 9
December 2026 by running the two implementations against each other, and
E-22 to E-26 the same day by three exploration verticals; both groups
are recorded near the end of this file. R-01 to R-27 come from two reviews
of the 0.2 draft by large language models, on 10 December 2026, and close it. E-19, E-24 and E-25 were addressed on
10 December, and E-26 was placed out of scope for 0.2. The entries are kept because the record of
what an implementation found is evidence that the draft was tested as well
as written, and is worth more than a clean file.

---

## S-01 — Whose state machine advances on whose request?

**Spec.** Section 14 correlates a request with its response through
`request_id` / `request_ref`. Section 17.2 says the state is held "per session
and per direction of request", and gives one transition table.

**Ambiguity.** When B sends a `DisclosureRequest` and A answers, both sides
move from `PROBING` to `DISCLOSURE_PENDING` and back, but only B has a
request to discharge, because the `request_id` is B's. The table does not
distinguish the two roles, so an implementer must invent the distinction.

**Decided here.** `Session.record_disclosure(..., discharge=False)` on the
responder's own view: the state moves, nothing is discharged. Same for consent.

**Spec should change.** Yes, minor: state in 17.2 that a side discharges only
the requests it sent, and that the transitions apply to both views.

**Resolution.** Applied to GIDP 0.1 on 2026-09-23. Section 17.2 now states that the transitions apply to both Agents' views and that an Agent discharges only the requests it sent.

---

## S-02 — Appendix C.1 is internally inconsistent

**Spec.** The worked example narrates five claim resolutions (geography,
market access, transaction structures, valuation class, management condition)
and then reports an Opportunity with `evaluated_dimensions: 12` and
`compatible_dimensions: 10`.

**Ambiguity.** Five claims are narrated and twelve reported. A reader cannot tell whether
"dimension" means "claim" or something coarser.

**Decided here.** `evaluated_dimensions` counts claims resolved in the session;
the example accordingly reports 5 and 3.

**Spec should change.** Yes: either narrate twelve claims or report five.

**Resolution.** Applied to GIDP 0.1 on 2026-09-23. Appendix C.1 now reports five dimensions evaluated and three compatible, matching what it narrates and what `examples/cross_border.py` prints.

---

## S-03 — `evaluated_dimensions` and `compatible_dimensions` are undefined

**Spec.** Section 14.6 lists both as required fields of an Opportunity and
defines neither.

**Ambiguity.** Is a `conditionally_compatible` claim evaluated? Is it
compatible? Two implementations will disagree on the same session, and the
Opportunity is the object both sides are supposed to hold identically.

**Decided here.** `evaluated` counts every claim with a result; `compatible`
counts only `compatible`. `conditionally_compatible` and `unknown` therefore
appear in `open_conditions` and not in `compatible_dimensions`.

**Spec should change.** Yes: define both in 14.6.

**Resolution.** Applied to GIDP 0.1 on 2026-09-23. Section 14.6 now defines both counts, counts each claim key once, excludes `conditionally_compatible` from `compatible_dimensions`, and states the identity `compatible + open_conditions = evaluated`.

---

## S-04 — Is a `declined` claim "resolved" for the purpose of qualifying?

**Spec.** Section 15.2 makes `potentially_compatible` require that "every claim
sent in the session has resolved", that at least one resolved `compatible`, and
that none resolved `incompatible`, `unknown` or `requires_principal_approval`.
`declined` appears in neither list.

**Ambiguity.** A session in which one claim is `compatible` and nine are
`declined` qualifies under the letter of 15.2 and produces an Opportunity. That
is almost certainly not intended: `declined` carries no information at all
(Section 18 insists on this), so treating it as neutral lets an
Opportunity rest on silence.

**Decided here.** Followed the letter: `declined` does not block. Flagged as
the most substantive issue found.

**Spec should change.** Yes, and the change is substantive. Either add
`declined` to the blocking list, or require a minimum proportion of
`compatible` results.

**Resolution.** Applied to GIDP 0.1 on 2026-09-23, and the rule changed: Section 15.2 now requires every claim to have resolved `compatible` or `conditionally_compatible`; `declined`, `unknown`, `requires_disclosure` and `requires_principal_approval` all prevent qualification, and a requester may re-ask a claim to unblock it. `test_declined_result_prevents_qualification` guards it.

---

## S-05 — A projection must carry an endpoint, which is a stable identifier

**Spec.** Section 11.1 requires `endpoint`. Section 11.5 recommends distinct
projections per provider, and Section 24.2 warns against stable identifiers
because they let an observer correlate projections across providers.

**Ambiguity.** An endpoint that identifies the Agent is the stable
identifier 24.2 warns about; distinct projections per provider achieve nothing
if all of them carry the same endpoint.

**Decided here.** The example uses one endpoint per Agent, which is the naive
reading, and this note records the cost.

**Spec should change.** Yes: 11.1 should say the endpoint SHOULD be
per-projection or otherwise unlinkable across providers, or 24.2 should
acknowledge the exception.

**Resolution.** Applied to GIDP 0.1 on 2026-09-23. Section 11.1 now says `endpoint` and `projection_id` SHOULD be unlinkable across providers, with the cross-reference to 24.2.

---

## S-06 — Absence of a value and refusal to disclose are the same message

**Spec.** Section 14.4: "A `declined` response MUST NOT indicate whether the
attribute exists or what its value is."

**Ambiguity.** An Agent that does not hold the attribute must therefore
answer `declined`, which is correct for privacy and means the vocabulary has no
way to say "not applicable". A requester cannot distinguish "refused" from
"nothing there", which is by design but is never stated.

**Decided here.** Absence is reported as `declined`.

**Spec should change.** Editorial only: say so explicitly in 14.4, because
every implementer will hesitate here.

**Resolution.** Applied to GIDP 0.1 on 2026-09-23. Section 14.4 now says explicitly that an Agent holding no value answers `declined`, and why the vocabulary has no "not applicable".

---

## S-07 — A depth mismatch has no message

**Spec.** Section 14.1 makes the session depth the shallower of the two
declared values; a responder for which the resulting depth makes the session
pointless SHOULD close with `reason: unsupported`.

**Ambiguity.** `SHOULD` leaves the other side waiting, and no field carries
"the depth you offered is too shallow for me". The initiator learns nothing and
may retry identically.

**Decided here.** Not exercised; the example uses matching depths.

**Spec should change.** Probably: either make the close a MUST, or accept the
cost and say the initiator cannot distinguish this close from any other.

**Resolution.** Applied to GIDP 0.1 on 2026-09-23. Section 14.1 now states that the initiator cannot distinguish a depth-mismatch close from any other `unsupported` close, and that signalling the reason would itself be a disclosure.

---

## S-08 — Claim operators have no defined semantics for partial knowledge

**Spec.** Section 14.2 defines `within` as "value inside a range or bucket".

**Ambiguity.** When the responder's own value is itself a range, which is the
normal case for a reservation value, "inside" is undefined: overlap,
containment, or midpoint?

**Decided here.** Overlap, because containment would make almost every truthful
claim incompatible. The choice is visible in `evaluation._within` and it is the
choice that makes the probing attack of `examples/probing.py` work as cheaply
as it does.

**Spec should change.** Yes: define the comparison for range-valued private
attributes, and note the inference consequence of whichever is chosen.

**Resolution.** Applied to GIDP 0.1 on 2026-09-23. Section 14.2 now defines `within` as overlap for range-valued private attributes, and notes the inference consequence.

---

## S-09 — The privacy property is per sender, and the specification does not say so

**Found.** 2026-09-23, by the end-to-end scenario test, on its first run.

**Spec.** Sections 9.1 and 10.1 say a `local` attribute "MUST NOT be
transmitted through GIDP". Section 15.4 illustrates a private threshold answered
without being transmitted.

**Ambiguity.** Read naively (and the first version of `tests/test_scenario.py`
read it that way), this says the value never appears on the wire. It cannot
mean that. A claim carries a *candidate* value chosen by the querent: asking
"is `founder_operational` compatible?" necessarily puts that string in the
request. If the responder happens to hold that same value, the string is on
the wire, put there by the party that does not hold it.

The guarantee is therefore **per sender**: the holder of a `local` value never
transmits it. A reader who expects the stronger property will believe the
protocol broken the first time they see a claim echo a private value, and a
reviewer looking for a soft target will read it as a leak.

**Decided here.** The test asserts the per-sender property, and a second test
states the nuance explicitly.

**Spec should change.** Yes, editorially, though the point is substantive: Section 9.1 should say
that an Agent MUST NOT transmit a `local` attribute *of the Standing Interest
it holds*, and Section 15.4 should note that a querent may name a candidate
value, that a coarsened answer asserts nothing about it, and that the querent
nevertheless learns its guess is not ruled out. This is the inference channel
of Section 24.3 seen from the other end.

**Resolution.** Applied to GIDP 0.1 on 2026-09-23. Section 9.1 now binds the holder of the Standing Interest, and Section 15.4 notes what a querent naming a candidate value learns.

---

## S-10 — The dependency primitives are not addressable by a claim

**Found.** 2026-09-23, while implementing the third domain
(`examples/partnership.py`), which is the first to use them.

**Spec.** Section 19.1 defines `provides`, `requires`, `conditional_on` and
`excludes` as four generic relationship lists a Standing Interest MAY carry,
usable bilaterally, and gives the example `requires: capability X` meeting
`provides: capability X`.

**Ambiguity.** It never says *how*. A claim names a key (Section 14.2) and the
responder resolves it against its Standing Interest. The four primitives,
however, are lists on the Conditional Interest and not entries among its conditions, so a
claim naming `provides` resolves to nothing and comes back `unknown`. The
bilateral use the section describes is unreachable as written. Nor does the
specification say whether the Disclosure Policy applies to them.

The omission matters because of an asymmetry between the primitives.
What an Agent *provides* is ordinarily disclosable, since it is what makes it
findable. What it *requires* is the mirror image of what it lacks, and a
capability gap admitted to a prospective partner is admitted to a prospective
competitor. A protocol that cannot express that difference cannot serve the
partnership case.

**Decided here.** The four are treated as reserved claim keys, resolved from
the Conditional Interest's lists, and classified by the Disclosure Policy like
any other attribute. In the example `provides` is `session` and `requires` is
`local`, so "do you provide X?" answers `compatible` while "do you require Y?"
answers `conditionally_compatible`: the answer is truthful and the gap is not revealed.

**Spec should change.** Yes. Section 19.1 should state that the four are
reserved claim keys, that the Disclosure Policy classifies them like any
attribute, and should note the provides/requires asymmetry as the expected
pattern so that each implementer does not have to discover it.

**Resolution.** Applied to GIDP 0.1 on 2026-09-23. Section 19.1 now names the four as reserved claim keys, classified by the Disclosure Policy, and states the asymmetric pattern.

---

## S-11 — An interdependent interest produces an Opportunity that hides its own contingency

**Found.** 2026-09-23, by the fourth domain (`examples/co_investment.py`), the
first to use an interdependent Conditional Interest.

**Spec.** Section 8.4 defines the interdependent class (*I will consider X if
another party performs or commits to Y*) and says it uses the dependency
primitives of Section 19 and is the entry point to multi-party discovery.
Section 14.6 defines the Opportunity's fields, and Section 15.2 the conditions
under which a session qualifies.

**Ambiguity, and a significant one.** A bilateral session between a follower and
a company can qualify with every claim `compatible` or
`conditionally_compatible`, including the claim that asks the follower
whether it has a `conditional_on` dependency, which answers `compatible`
because it truthfully does. The resulting Opportunity carried no trace of that
dependency: `open_conditions` is defined from claim *results*, and a
dependency that is truthfully confirmed is not an open condition. The
Opportunity therefore read as an assembled round when it was a participation
contingent on a lead investor who did not exist.

The issue is serious because nothing in the specification was violated: two
conforming implementations produce an object that misleads a human, and the
protocol's own state machine is satisfied.

**Decided here.** The Opportunity gains a required field, `contingent_on`,
listing the dependencies the session has not resolved. A non-empty value means
the Opportunity is contingent on something outside it.

**Spec should change.** Yes, and it did: Section 14.6 now requires
`contingent_on`, requires an Agent to populate it with every unresolved
dependency it holds or learns of, requires a Handoff to carry it forward, and
forbids a recipient from treating the Opportunity as complete while it is
non-empty. This is a change to the object model, made before publication and
therefore absorbed into 0.1 (see `../spec/CHANGELOG.md`); after publication it
would have required 0.2.

**Resolution.** Applied to GIDP 0.1 on 2026-09-23. Section 14.6 requires `contingent_on`; Section 14.7 carries it on the Handoff.

---

## S-12 — Coarsening is presented as an inference control and is not one

**Found.** 2026-09-23, by the comparative harness (`baselines/mitigations.py`),
which had been built to test a different claim.

**Spec.** Section 15.4 illustrates a private threshold answered
`conditionally_compatible` without being transmitted. Section 15.5 permits
replacing a truthful answer "in order to limit inference (coarsening,
randomised response within these bounds, privacy budgets)". Section 24.3 lists
"bucketed or randomised responses" among the mitigations against probing.

**The defect.** The default policy (coarsen when the truthful answer would
have been affirmative and the attribute is evaluation-only) maps one
deterministic answer onto another. `compatible` becomes
`conditionally_compatible`; `incompatible` stays `incompatible`. The two
truths still produce two distinguishable answers, so a querent's partition of
the responder's possible values is *identical* to the partition it would have
obtained from a fully truthful oracle. Measured over an adaptive querent at
budgets of 4, 8, 16 and 64 claims, the two policies leak the same number of
bits in every cell, to the last decimal.

Coarsening serves the purpose of Section 15.4, keeping `80M` off the wire,
and does nothing for Section 15.5's stated purpose. Since
15.5 and 24.3 both present it as an inference control, an implementer who
follows the specification will believe they have a mitigation in place and
will have none.

The sweep also disposes of the two obvious repairs. Coarsening *every* local
answer leaks nothing and qualifies every counterparty, including those that
should have been refused. Declining every local answer leaks nothing and
qualifies none. Randomising half the local answers holds an adversary to
3.04 bits at a budget of 8 where a deterministic policy has already given up
7.94; it gives up 7.94 itself by a budget of 16, because the adversary
re-asks, while costing 39 points of true-negative rate.

**Decided here.** Nothing in the code changes: the default policy is correct
for what it is for, and the alternatives are worse. The harness, its sweep and
`tests/test_baselines.py` are the record.

**Spec should change.** Yes. This change matters more
than an object-model fix, because it corrects a claim a reader would otherwise
rely on.

**Resolution.** Applied to GIDP 0.1 on 2026-09-23. Section 15.4 now states
that coarsening protects the value and not the inference, and why. Section
15.5 no longer attributes an inference-limiting purpose to the permitted
replacements, and says that the question is answered in 24.3. Section 24.3 now
states that the only mitigation in GIDP 0.1 which bounds adaptive inference is
a bound on the number of claims, names that bound's known weakness, and points
at the measurements. See `../spec/alternatives.md`.

---

## S-13 — A claim whose operator does not fit the value crashes the responder

**Found.** 2026-09-23, by `tests/test_properties.py` on its first run, at the
first generated example. No hand-written test had produced a claim whose
operator did not match the shape of the private value, because no author
writes one.

**Spec.** Section 14.2 defines the operators and the fields of a claim. It
says nothing about what a responder does when the operator does not fit the
value it holds.

**The defect.** `intersects` against a range raised `TypeError: unhashable
type: 'dict'`; `within` against a label or a list raised `TypeError: '<' not
supported between instances of 'str' and 'int'`. Three lines of generated
input produced three uncaught exceptions in the evaluation core.

This is worse than an ordinary crash. The responder's behaviour becomes a
function of the *shape* of its own private value: a querent that sends
`within` and receives an error in place of an answer has learned that the
attribute is not numeric, which is information the Disclosure Policy never
authorised. And a responder that can be made to fail by a well-formed message
with an ill-fitting operator can be made to fail by anyone: the same message
is a denial of service.

**Decided here.** `_apply` returns "cannot determine" on any shape mismatch,
which the vocabulary already renders as `unknown`. The fix is four lines.

**Spec should change.** Yes. An implementer's first instinct is to reject a
mismatched claim as malformed, and that instinct produces both failures.

**Resolution.** Applied to GIDP 0.1 on 2026-09-23. Section 14.2 now requires
`unknown` on a shape mismatch, forbids treating it as a malformed message,
forbids failing, and states both reasons.

---

## S-14 — The A2A binding sketch does not match the mechanism it sketches

**Found.** 2026-09-23, by writing the binding against the published
Agent2Agent 1.0 specification instead of from memory.

**Spec.** Section 22.2 showed an Agent Card fragment with
`capabilities.extensions` entries carrying `uri`, `description` and
`required`, citing "specification §4.6".

**Three errors and an omission.** `AgentCapabilities` is §4.4.3 and
`AgentExtension` is §4.4.4; neither is §4.6. `AgentExtension` has a fourth field,
`params`, which is where a GIDP implementation would naturally declare the
profiles it supports. And the sketch said nothing about activation: in
A2A, declaring an extension in the Agent Card does not turn it on. A client
sends the `A2A-Extensions` header listing the URIs it intends to activate and
the responder echoes the subset it actually activated. An extension that was
not echoed is not in force.

The omission is the substantive one. Activation is the point at which a GIDP
exchange can be refused before any GIDP object exists, and therefore before
any Disclosure Policy has been consulted. It is the earliest and cheapest
refusal available to a responder, and Section 22.2 did not tell an
implementer it was there.

**The question the sketch did not raise.** Layered on A2A there are two
negotiations. A2A activation asks *do you speak GIDP*; Section 14.1's
`features` ask *which optional GIDP features are in force*. Neither implies
the other, and the obvious implementation error is to assume a feature is
available because the extension was activated. `tests/test_a2a_binding.py`
holds a case where a peer activates the extension and supports no optional
feature at all.

**Decided here.** `gidp/bindings/a2a.py` implements declaration, the
activation round trip and carriage in `metadata` under URI-prefixed keys,
with round-trip tests over every object a real session puts on the wire.
Writing it also showed that `REQUEST_TYPES`, `RESPONSE_TYPES` and
`ONE_WAY_TYPES` do not between them enumerate every transmitted object
(`SessionClose` and `DiscoveryProjection` are in none of them), so a binding
that trusts those tuples silently cannot carry two object types.

**Spec should change.** Yes, editorially but concretely: a sketch that cites
the wrong section and omits the handshake is worse than no sketch, because a
reader will copy it.

**Resolution.** Applied to GIDP 0.1 on 2026-09-23. Section 22.2 now cites
§4.4.3 and §4.4.4, includes `params`, describes the activation round trip and
what a non-echo means, states the `metadata` carriage convention and why a
GIDP object does not belong in a Part, warns that the two negotiations are
independent, and notes that an unallocated URI is an interoperability
question and more than a detail.

---

## S-15 — `requires_principal_approval` is normative and unreachable

**Found.** 2026-09-23, by a coverage pass over the closed vocabularies: of 89
values, twenty are referenced nowhere outside their own definition.

**Spec.** Section 15.1 lists `requires_principal_approval` as a compatibility
result meaning "answering requires a per-instance Principal decision that is
pending", and Section 15.2 makes it one of the results that prevent a session
from qualifying.

**The defect.** Nothing can produce it. Gates, including
`principal_approval`, are properties of the Disclosure Policy and govern
disclosure and consent, and Section 15.4 is emphatic that answering a claim is
not disclosing. So within GIDP 0.1's own model there is no construct under
which answering a claim requires a Principal decision, the result is
unreachable by construction, and Section 15.2's rule about it is vacuous.
Three enumerations carry a "pending principal approval" token; two are
reachable and this one is not.

**Decided here.** Removed from the result vocabulary. A closed vocabulary that
nothing can produce is an interoperability
obligation on every implementer, for a case none of them can reach.

**Spec should change.** Yes. Removing it also gives Section 15.2's rule some content.

**Resolution.** Applied to GIDP 0.1 on 2026-09-23. Removed from the Section
15.1 table and from the Section 15.2 blocking list. If a deployment shows that
a Principal should approve *answers* and not only disclosures, a future
version can reintroduce it with the construct that produces it, noting that
such a rule must remain simulatable in the sense of Section 24.3, since a
decision keyed to the responder's own values is a channel.

---

## S-16 — An enumeration for outcomes the specification says it does not define

**Found.** 2026-09-23, same coverage pass. All five members unused.

**Spec.** Section 15.3 says operational outcomes (`unsupported`,
`unauthorized`, `expired`, `rate_limited`, `temporarily_unavailable`) "belong
to the transport binding, not to the GIDP object set: a binding conveys them
through its own error mechanism, and GIDP defines no object for them."

**The defect.** The implementation shipped a closed `OperationalOutcome`
enumeration anyway, contradicting the sentence it was implementing. Nothing
used it: the specification was right and the code disagreed.

**Decided here.** Removed. The tokens stay in Section 15.3's prose, where they
name what a binding conveys.

**Spec should change.** Only as a precaution: Section 15.3 now adds that GIDP
defines no enumeration for them either, so that the next implementer does not
repeat this.

**Resolution.** Applied to GIDP 0.1 on 2026-09-23.

---

## S-17 — A gated consent could be asked for and never answered

**Found.** 2026-09-23, by the coverage tool: `ConsentStatus.DECLINED` and
`IdentityStatus.GRANTED` were reached by nothing, which turned out to be more than a
documentation gap.

**Spec.** Section 14 requires every request-type object to be answered by
exactly one terminal response, with a provisional response explicitly not
discharging the request. Section 17.2's table has both branches:
`CONSENT_PENDING` goes to `CONSENTED` on a grant and back to `QUALIFIED` on a
refusal.

**The defect, in the implementation.** The Agent could emit
`pending_principal_approval` and had no method by which the Principal's
answer ever arrived. A gated consent therefore stayed provisional for the life
of the session, the request was never discharged, and the refusal branch of
17.2 was unreachable. The `principal_approval` gate, which is the mechanism the
specification offers for the most sensitive attributes, could ask a human a
question and could not hear the reply. The same held for a gated disclosure.

No test noticed it. The conformance suite checked
that a provisional response does not discharge a request, which passed, and
nothing checked that anything ever does.

**Decided here.** `Agent.principal_answers_consent` and
`Agent.principal_answers_disclosure` emit the terminal response on either
branch, with a refusal carrying no scope and a refused disclosure being
`declined` like any other (Section 14.4, so a refusal by the Principal is
indistinguishable from a refusal by the policy).

**Spec should change.** Marginally, and in one place only: Section 14.5 should
say that the Principal's decision arrives as the terminal response to the
original request, because an implementer reading 14.5 alone will build what
this implementation built.

**Resolution.** Applied to GIDP 0.1 on 2026-09-23.

---

## S-18 — `retention` was advice wearing the word "limit"

**Found.** 2026-09-23, by investigating a lead that had been listed as
promising and left uninvestigated: XACML's obligation model.

**Spec.** Section 10.7 said a disclosure request "SHOULD state retention
expectations" and that purpose restrictions enforced by the recipient are
future work. Section 25.4 said "recipients SHOULD honour them."

**The defect.** The two SHOULDs face each other. A requester may state
`session_only` and keep the value for ever without breaching anything, and a
discloser reading the field has no more assurance than if the field were
absent. The field travels on the wire, appears in the object model, and
carries no obligation. That is a worse position than not defining it,
because a Principal shown "retention: session_only" by an implementation will
reasonably believe something enforces it.

XACML made this distinction twenty years ago and resolved it the only way a
protocol can. An *obligation* is an operation the enforcement point must carry
out; *advice* may be safely ignored; and a conforming enforcement point must
deny access when it cannot discharge an obligation attached to a
permit. No policy language has enforcement; the lever is conformance, since
failing to discharge makes the implementation non-conformant where otherwise it
would only be disappointing.

**Decided here.** An Agent declares the retention modes it can discharge and
refuses to *state* one outside that set, defaulting to `session_only` for an
implementation that keeps a session in memory and nothing after it. An Agent
that can discharge none omits the field, leaving the responder free to decline,
which is the safe outcome.

**Spec should change.** Yes. A field that nothing depends on should not be
called a limit.

**Resolution.** Applied to GIDP 0.1 on 2026-09-23. Section 10.7 now forbids
stating a retention the requester cannot discharge and requires omission
instead; Section 25.4's "recipients SHOULD honour them" becomes a MUST for a
recipient that stated one. The specification also states that GIDP cannot
verify discharge and does not pretend to.

---

## S-19 — `approval_required` authority was obeyed for consent and ignored for disclosure

**Found.** 2026-09-24, while testing whether `AuthorityValue.approval_required`
and `Gate.principal_approval` were redundant. They are not (they are
different axes), but the implementation consulted only one of them on the
path that matters.

**Spec.** Section 16.2: "Where a level is `approval_required`, the
corresponding `ConsentResponse` or `DisclosureResponse` MUST be
`pending_principal_approval`." Section 10.6 adds that authority states whether
an Agent may perform a *category* of action while the Disclosure Policy states
what may be disclosed *per attribute*, and that a disclosure happens only if
both permit.

**The defect.** `handle_disclosure_request` checked `DISCLOSE` only for
`false`, then deferred entirely to the attribute's gate. A Principal who set
`DISCLOSE: approval_required` ("ask me before disclosing anything") was
obeyed for attributes that happened to carry `principal_approval` and silently
ignored for every attribute that carried no gate of its own. The consent path
had it right; the disclosure path did not. The reference implementation was
therefore violating a MUST of the section it implements, on the axis a
Principal is most likely to care about.

The two mechanisms look redundant, which is probably why this survived: both
say "ask the human". They are not. Authority is per category of action and
belongs to the delegation; the gate is per attribute and belongs to the
policy. Either alone leaves a case uncovered, and an implementer who reads
them as alternatives will implement one.

**Decided here.** `approval_required` on `DISCLOSE` returns
`pending_principal_approval` regardless of the attribute's gate, unless the
Principal has pre-approved that attribute.

**Spec should change.** No. The specification was already correct and
explicit. This is an implementation defect, recorded because the register
should show what the code got wrong as well as what the text did, and because
the near-redundancy that produced it is a hazard the next implementer should be told about.

**Resolution.** Applied to the reference implementation on 2026-09-24, with a
conformance test and a mutation that fails without it.

---

## S-20 — A required field the specification never asked for

**Found.** 2026-09-24, by the author, in one sentence: if `interest_class` does
nothing, why keep it? The right answer turned out not to be the one being
prepared.

**Spec.** Section 8 recognises four classes of Conditional Interest and says
they "differ in what is hidden, not in protocol mechanics", requiring a
conforming implementation to be able to *represent* all four. Section 23.2's
first criterion repeats that, adding that the class is never transmitted "so
this criterion is verified by local inspection".

**The defect, and it is the implementation's.** The specification never
defines a field. It asks that four *situations* be expressible, and they
are, through the Disclosure Policy, since what distinguishes them is which
attribute is local and which is disclosable. The reference implementation
invented a required `interest_class` attribute, made every Principal populate
it, and then read it nowhere. A required field that no behaviour consults is
work imposed on every implementer, and two implementations given one will eventually
disagree about what it means.

The conformance criterion was worse. "Verified by local inspection" is a
note saying nobody checked, and cannot serve as a criterion. The first version of the test
proved that assigning a Python attribute stores it.

**Decided here.** The field and its enumeration are removed. The four classes
stay in Section 8, as prose, where a taxonomy that guides thinking belongs.

**Spec should change.** Yes, twice. Section 8 now says explicitly that no field
carries the classification and why. Criterion 1 is now executable: express the
four situations, run a session for each, and check that they differ only in
their Disclosure Policies while producing the same sequence of protocol
objects. This is also the criterion that carries the horizontality claim of
Appendix F.2, which had been resting on inspection.

**Resolution.** Applied to GIDP 0.1 on 2026-09-24.

---

## S-21 — Two values at different levels of one hierarchy resolve `incompatible`

**Found.** 2026-09-24, on the first end-to-end run of the demo branch, by the
part of the chain no unit test covers: two participants authored separately.

**Spec.** Section 14.2 defines `intersects` as set intersection. Section 21
lets a profile define attribute vocabularies.

**The defect.** A claim asking `geography intersects ["germany"]`, answered by
a responder holding `["munich"]`, resolves `incompatible`. That is truthful,
since the sets are disjoint, and wrong, since both parties mean the same place. The
result is a false negative asserted as a certainty, and Section 15.2 makes
it block qualification, so a session between two compatible Principals ends
because they named one thing at two granularities.

`unknown` would have been survivable; `incompatible` is not, because
one invites another claim and the other ends the session.

Every unit test in this suite missed it because every test authors both sides
at once and therefore necessarily uses one vocabulary. The four worked
domains have the same blind spot, which is what Appendix F.2 warns its
own threshold cannot remove, and it took two independently written profiles to
show it.

**First answer, and it was wrong.** Section 14.2 was made to require a profile
to fix the level of every attribute. That works and it is brittle: it demands
agreement between parties who have never met, which is what a horizontal
protocol is supposed to avoid, and it fails the moment someone writes a
conforming interest at a different granularity.

The second instinct, putting an interpreter at the operator, is worse. An
operator that resolves `munich` against `germany` *inside a session* has to see
the claims, and possibly the values behind them, which reinstates the
confidential intermediary this protocol exists to remove.

**Decided here, more narrowly than either.** A claim is always resolved by
the party that holds the value, so only that party's own values need placing in
a hierarchy. A Standing Interest may carry, per attribute, a mapping from each
value to the value that contains it; the responder answers `compatible` when an
asked value is anything a held value is part of, `unknown` when the asked value
lies below a held one (a German company has not said which city it is in),
and `incompatible` otherwise. Nothing is negotiated or shared, the
hierarchy never leaves the Standing Interest, and a responder that declares
none keeps set semantics and the false negative with them.

The rule does not widen disclosure: `compatible` to `europe` says what was
asked and not which city, and `unknown` in place of `incompatible` says
strictly less.

**Spec should change.** Yes, and differently from the first attempt.

**Resolution.** Applied to GIDP 0.1 on 2026-09-24. Section 14.2 states the
three-way rule and its asymmetry, notes that the hierarchy is never
transmitted, and contrasts it with Section 12.4: a provider resolves for the
whole index because it sees only projections, while inside a session only the
responder can, because only the responder may see its own value.

---

## S-22 — A consent the session needed could not be asked for

**Found.** 2026-09-25, by the first external review of the specification
(T02), read without the code. Confirmed against the code by a test written
before the fix, which also found a second defect the review had not.

**Spec.** Section 10.2 makes the `consent` gate require a granted
`ConsentResponse`. Section 17.2, which forbids any transition it does not list,
allowed `ConsentRequest` only from `QUALIFIED` or `CONSENTED`.

**The defect.** An attribute classified `session/consent` that qualification
needs is a cycle: it cannot be disclosed without consent, and consent cannot be
asked before qualification. No implementation can resolve that without
inventing a transition.

The test for it found a worse one next to it. `QUALIFIED` + `DisclosureRequest`
led to `DISCLOSURE_PENDING`, whose terminal answer led to `PROBING`
unconditionally. A qualified session that asked one more question was no
longer qualified, could not qualify again because the Opportunity had already
been produced, and could never reach a `Handoff`. Every worked domain stopped
before asking anything after qualification, so none of them met it.

**Decided.** A disclosure or a consent is a request made *within* a stage of
the session and is not a stage of its own: its answer returns the session to the
stage it was asked in. `ConsentRequest` with `action: disclose_attributes` may
be sent from `PROBING`; a grant there opens the gate and leaves the session in
`PROBING`. Every other consent action (identity, contact, handoff) stays
behind qualification, which now enforces Section 5 by an explicit rule instead
of by an absent row. `DisclosureRequest` is permitted from `CONSENTED`.
`granted_if_reciprocal` and `granted_if_verified` stay pending, as Section 14
already said and the table contradicted; the implementation had followed
Section 14.

**Resolution.** Applied to GIDP 0.1 on 2026-09-25. Sections 14.5 and 17.2.

---

## S-23 — A required field that the Disclosure Policy forbids

**Found.** 2026-09-25, external review (T03). The test found that it was a
live leak in the code as well as a contradiction in the text.

**Spec.** Section 19.1 classifies the dependency lists like any other
attribute. Section 14.6 required every Agent to put every dependency it holds
in the Opportunity's `contingent_on`.

**The defect.** A dependency classified `evaluation_only` or `never` either
had to be transmitted or the field left incomplete, and the text chose
neither. The implementation chose transmission, silently: the default class of
an unlisted attribute is `evaluation_only`, and `contingent_on` copied
`conditional_on` verbatim, so by default a private dependency went on the
wire.

Two further gaps surfaced while fixing it. The implementation could not express
`never` at all: every local attribute was evaluation-only. And Section 14.6
required a `Handoff` to carry the contingency forward while Section 14.7 gave
the Handoff no field to carry it in.

**Decided.** A required field does not outrank the policy. A learned
dependency travels as named. A held one travels by name only if the policy
permits `conditional_on` at the session's depth when the Opportunity is built;
otherwise the single token `undisclosed` says the Opportunity is contingent
without saying on what. That is a derived result, which is what `evaluation_only`
permits. A `never` dependency leaves no trace, because a flag that exists only
because of it is a result produced from it. A claim on a `never` attribute is
declined. The Handoff carries `contingent_on` under the same rule.

**Resolution.** Applied to GIDP 0.1 on 2026-09-25. Sections 10.3, 14.6, 14.7.

---

## S-24 — A result named its dimension, not its question

**Found.** 2026-09-25, external review (T04). The tests showed it qualifying
sessions it should have closed.

**Spec.** Section 14.2 identified a claim by its `key`, and Section 15.2 said
results are "keyed by claim key and the most recent answer stands".

**The defect.** A key is a dimension; a claim is a proposition. Asked whether
a value lay in two different ranges, the responder answered `incompatible`
then `compatible`, and the second overwrote the first: the session
qualified on a dimension that had failed. The same overwrite ran across
directions (a proposition one side declined was erased by the other side's
compatible answer on the same key) and within one request, where two claims
on one key collapsed into one entry.

**Decided.** Every claim carries a `claim_id`, and a result belongs to the
proposition it answers, identified by that id and the direction. Asking again
adds a proposition; replacing one takes an explicit `supersedes` naming claims
of the same sender. A proposition answered `incompatible` cannot be withdrawn:
a known contradiction closes the session, and a requester allowed to withdraw
it and ask a neighbouring value would have bisection (the attack of Section
24.3) as a supported feature. The counts of Section 14.6 are per dimension
over the standing propositions, which keeps their identity intact.

The JSON Schema publishes `claim_id` as required even though the in-process
constructor lets the Agent fill it, because the schema describes the wire.

**Resolution.** Applied to GIDP 0.1 on 2026-09-25. Sections 14.2, 14.3,
14.6, 15.2.

---

## S-25 — A qualifying answer could stand over a ruled-out claim

**Found.** 2026-09-25, external review (T01).

**Spec.** Section 15.5 let a responder replace *either* truthful answer with
`conditionally_compatible`. Section 15.2 counts `conditionally_compatible` as
qualifying.

**The defect.** A responder whose own evaluation said `incompatible` could
answer `conditionally_compatible`, and with one dimension truthfully
compatible elsewhere the session reached an Opportunity on a dimension the responder knew
had failed. The default Agent never did this (it coarsened only true answers),
but the library function every profile would call allowed it, and so did the
text. Separately, nothing said what an Opportunity asserts, and the obvious
reading, that the Principals are compatible, is false even without coarsening:
dimension-by-dimension claims cannot see that two sides agree on every
dimension and on no whole configuration.

**Decided.** Coarsening is asymmetric: `compatible` may become
`conditionally_compatible`, `unknown` or `declined`; `incompatible` may become
only `unknown` or `declined`. And Section 14.6 now states what an Opportunity
asserts (no standing proposition met a contradiction its responder knew of)
and what it does not, with the counterexample, and tells a profile that needs
joint satisfiability to ask for the combination as one claim.

**Resolution.** Applied to GIDP 0.1 on 2026-09-25. Sections 14.6, 15.2, 15.5.

---

## S-26 — Residues of resolved issues, and other editorial faults

**Found.** 2026-09-25, external review (section 4 of its report).

Two of these are faults in this file's own process and not in the
specification. S-15 removed `requires_principal_approval` from the result
vocabulary and was marked resolved while Section 14 still listed it as a
provisional response. S-16 removed the enumeration of operational outcomes and
was marked resolved while Section 26 still listed them among the closed
vocabularies to register. Closing an issue now means searching the whole
document for what it removed, beyond the paragraph it was found in.

The others, corrected on the same day: the fallback of Section 15.3 assumed a
close reason for every operational outcome, and there are fewer; Section 14.8
gave an empty `features` intersection as a reason to refuse although the
bilateral core needs no feature; Section 22.2 justified carrying GIDP objects
in A2A `metadata` by claiming a Part is for humans, which is false (A2A Parts
carry structured data), and the real reason is Section 6.10; Section 2
referred to an Appendix H that does not exist; Section 20's reference to an
`evidence_ref` named a field no section defines; Section 12 required a
provider to stop returning a withdrawn projection both on acceptance and within
a published latency; the preamble described the reference implementation as
future; the example Standing Interest carried a `class` field Section 8 says
does not exist; and the example Opportunity omitted the required
`contingent_on`. Also corrected: two sentences broken by the rename to GIDP,
and "those four" after a list of three.

**Resolution.** Applied to GIDP 0.1 on 2026-09-25.


---

## S-27 to S-32 — second external review (28 September 2026)

The same reviewer read the corrected text. It confirmed the earlier
corrections and found the following, all applied to GIDP 0.1 before
publication.

**S-27 — Section 3 still promised joint satisfiability.** The terminology
entry defined an Opportunity as a configuration "found potentially jointly
satisfiable", which Section 14.6 now explicitly does not assert. The entry
now points at Section 14.6 instead of contradicting it.

**S-28 — an authority of `false` fell into the pending branch.** Section
14.5 said: granted without a human decision only if the level is `true` and
no gate applies, *otherwise* `pending_principal_approval`. For a level of
`false` that told the counterparty to wait for a decision nobody would be
asked to make, and contradicted Section 18, which already required a
`DISCLOSE` level of `false` to answer `declined`. A refused authority is now
a refusal on the consent path too, in the specification and in
`Agent.handle_consent_request`.

**S-29 — one absolute sentence survived the Section 24.3 correction.**
Section 15.3 still said `declined` "carries no information whatever";
Section 24.3 had just spent a paragraph qualifying that very claim. The
sentence now says what is true: it is constructed to convey nothing about
compatibility to the counterparty, which does not make it information-free to every observer.

**S-30 — the Handoff example omitted `contingent_on`.** The field had been
made required (S-11) and the example not updated.

**S-31 — the state table lacked `CompatibilityResponse` from `QUALIFIED`,
and the fate of an emitted Opportunity was undecided.** The reference
implementation already accepted the response (its `COMPATIBILITY` event
covers both directions); the table now says so. The open question the
reviewer posed, what becomes of an Opportunity when a later result is
non-qualifying, is now decided: the Opportunity represents the evaluation
at the moment of the transition, qualification is reached at most once, a
later `incompatible` closes the session and any other result changes
nothing; re-evaluation is a new session, and the disclosure budget, kept per
Standing Interest, carries over.

**S-32 — the initiator could not know the responder's contingencies.** The
Opportunity is emitted by the initiator from its own session view; a
dependency held by the responder under `evaluation_only` was invisible to
it, so the responder received an Opportunity that misstated its own
evaluation. The confidentiality of `contingent_on` (S-23) had been fixed; its
bilateral construction had not. `CompatibilityResponse` now carries an
OPTIONAL `contingent_on` under the same rule as Section 14.6, the
responder states its communicable contingencies there, and the initiator
merges them.

Also added on the same date, from the review's robustness proposals: a
normative decision order for authorisation checks (new Section 16.3, with
the two rules easiest to get wrong: an authenticated peer is not a network
member, and a late approval is re-checked against the current policy), and
the persistence requirements for the disclosure budget (Section 24.3: no
reset by new session, restart or replica; no double-spend under
concurrency). The review's structural proposals (separating session phase
from pending requests and granted consents, a bilaterally accepted summary
before emission, a fully typed first profile, an implementation-independent
conformance corpus) are recorded in `spec/open-problems.md` for 0.2.

**Resolution.** Applied to GIDP 0.1 on 2026-09-28.


---

## S-33 to S-46 — third review round (28 September 2026): the reviewer's third pass, and a first fresh reading

Two reports: the reviewer of S-22 to S-32 read the corrected text a third
time and found four consistency fixes to make; a second reviewer, reading the specification
for the first time, found the rest. All applied to GIDP 0.1 before
publication.

**S-33 — identity could ride `disclose_attributes` (fresh reviewer; the
most serious of the batch).** `reveal_identity` was forbidden before
qualification, but `disclose_attributes` was permitted before it, gated on
`DISCLOSE`, and nothing excluded `principal_identity` from its scope; a
direct `DisclosureRequest` on an identity attribute classified as plain
`session` had the same reading. Section 10.6 now attaches the identity
rules to the nature of the data: an identity attribute travels only under a
`reveal_identity` consent (INTRODUCE, post-qualification), MUST NOT appear
in any other consent scope, and a `DisclosureRequest` naming it without
that consent is `declined`. Enforced in `Agent.handle_consent_request` and
`Agent.handle_disclosure_request`, with the no-gate case tested.

**S-34 — a qualifying result arriving while a request is pending.**
Probing continues during `DISCLOSURE_PENDING`/`CONSENT_PENDING`, but the
transition to `QUALIFIED` was defined only from `PROBING`, so the case had
three defensible readings. Decided: the status neither fires nor lapses
while a request is pending; it fires on the return to `PROBING`, where the
implementation MUST apply it before any further message. `Session.qualify`
defers accordingly.

**S-35 to S-37 — consistency fixes on our own recent corrections.** Section 15.2's
definition of `potentially_compatible` now says its conditions are
conditions of entry and the status is kept thereafter (the freeze of S-31
had not been propagated into the definition); Section 16.3 gains the depth
row (Section 14.1's `declined` could otherwise fall into the approval
branch) and a scope paragraph saying the table governs transmission and leaves
local evaluation alone, since applied literally it would have refused the
evaluation `evaluation_only` permits; and Section 14's "MAY close" on a
disagreeing Opportunity recipient is harmonised with Section 14.6's "MUST
close" on a mismatched one.

**S-38 — `within` renamed `overlaps`.** The operator's semantics were
overlap, stated in its own definition; its name suggested containment. An
operator rename is free before publication and breaking after it. Renamed
in the specification, the vocabulary, the schemas and every example.

**S-39 to S-46 — propagation and honesty.** The A2A binding no longer
claims `metadata` keeps objects "out of the prompt by construction": the
container frames, the implementation enforces. The Section 14.6 example
showed an identity granted at the instant of qualification, before it
could be requested. Section 14.6 now carries the fresh reviewer's
within-one-dimension example (ceiling 80, floor 90, both `compatible`
with 50–100 both ways, no common price) and requires (MUST, was MAY) a
profile to state the minimum claims before its Opportunities carry
operational meaning; absent that, an Opportunity is a screening result.
Conformance criterion 1's broken sentence is rewritten (invariants across
the four situations, as opposed to identical traces; the interdependent case is
conditional on the optional feature), and criterion 3 adds the budget
ledger to its inputs, since a shared budget and randomised refusals make a
lone session's replay underdetermined. Section 26's closure now names its
two profile-extensible vocabularies instead of contradicting them.
Appendix A's `class` field, which Section 8 spends a paragraph refusing to
define, is removed. C.1's Opportunity proposed a minority investment
nobody had authorised; A's mandate now includes it. Three "MUST NOT infer"
are rephrased to bind what a result means in the protocol instead of
legislating statistics. And three sentences are softened to what is true:
the introduction's "the only way to be found is to announce"
(confidential islands exist, and Section 1.1 describes them), the claim that
neighbouring protocols "all assume" capability discovery (PAP's mandates
carry search and disclosure scopes), and "[RANI2026] solves the passive
case" (it treats one, under its own model).

**Also added:** `projection_ref` (OPTIONAL) on `SessionOpen`, the routing
key without which an endpoint representing several Standing Interests
cannot know which interest a session is about; and the negotiation
boundary stated operationally in Section 14.3: a claim is a test of a
hypothesis and does not state a position, and a recipient MUST NOT treat it, or its
pattern, as an offer or an indication of availability.

Found while testing: one conformance test asserted a private value's
digits were absent from a serialisation that included `expires_at`, so it
failed whenever the clock's microseconds contained "80". This was the source of
two phantom failures. It now excludes the timestamp.

**Resolution.** Applied to GIDP 0.1 on 2026-09-28.


---

## S-47, S-48 — the reviewer's fourth pass (28 September 2026): two consistency fixes, then approval

The reviewer judged the version fit to stabilise as the experimental 0.1
and submit to implementers, with two targeted fixes.

**S-47 — a deferred qualification is recomputed, not remembered.** The
S-34 rule ("neither fires nor lapses") could be read as memorising a
qualification met mid-wait, although a further result (an `unknown` at
step three) could arrive during the same wait. Decided, per the
reviewer's own proposal: while a request is pending, `session_status`
remains `open`; on the return to `PROBING` the entry conditions are
recomputed over the propositions standing at that moment; where they
hold, status, state and Opportunity advance together, which also
restores the coincidence Section 14.6 asserts. Fixing the text
exposed that `Session.status()` had never implemented the S-35 keep
either: the "status is kept after qualification" rule existed only in
prose. Both are now in the code, each with a mutation.

**S-48 — identity confirmation is a third route to identity.** S-33 closed
disclosure and consent; a claim `principal_identity equals "Acme GmbH"`
answered `compatible` confirms the identity without any
`DisclosureResponse` carrying it. A claim on an identity attribute is
now `declined` unless a `reveal_identity` consent is in force, in the
text and in the agent, tested before and after consent.

The reviewer's remaining request, a light editorial pass moving the
historical justifications out of the normative text and into this file
and the rationale document, is not bundled here: it
touches many sections at once and deserves its own pass with nothing
else in flight.

**Resolution.** Applied to GIDP 0.1 on 2026-09-28.


---

## S-49 to S-55 — the fresh reviewer's second reading (28 September 2026)

Read the corrected version directly, withdrew its earlier criticisms in
their previous form, and asked for consistency between the new rules
in place of new protections. All applied.

**S-49 — profile requirements enter the entry conditions.** Section 14.6
required a profile to state minimum claims; Section 15.2 qualified
without consulting them, so a compatible answer on role alone qualified
a session whose profile also required location. The profile's
requirements are now part of the entry conditions, in the text and in
`Session.required_dimensions` (the core profile requires none), with a
test and a mutation. Added alongside: naming `compatible_with` does not by
itself answer buyer-at-80; the profile must say what its
predicate tests.

**S-50 — the pending-`open` rule narrowed to its case.** S-47's "remains
`open` whatever the standing results" was too broad in both directions
the reviewer named: a wait after qualification keeps the kept status
(the normal QUALIFIED to CONSENT_PENDING path), and an `incompatible`
recorded mid-wait closes at once. The
implementation already did both, because its checks run in the right order,
so this is a text-only fix, now pinned by two tests.

**S-51 — `PROBE: approval_required` has one defined path.** No
provisional CompatibilityResponse exists and none is added: the Agent
holds the request locally until its Principal decides, answers
terminally before `expires_at`, and silence resolves by expiry. A
provisional "my Principal is deciding whether I may answer" would
itself disclose the shape of the responder's authority. The reference
implementation is a synchronous library; the wait belongs to its
caller.

**S-52 — "reciprocal" gets its guarantee.** The guarantee is no stronger
than sequential exchange, with the risk assumed by the first revealer. Where both sides
answer `granted_if_reciprocal` on the same attribute, the session
initiator releases first; two policies each refusing first position
expire explicitly, which is the designed outcome. The orchestration sits
above the library, so the change is to the specification text only.

**S-53 — the hierarchy rule presumed one meaning of a general value.**
`germany` held as approximate knowledge answers `unknown` to `munich` (the
core's cautious default); for `germany` held as an accepted set, a profile MAY
direct `compatible`. The profile types the distinction, and that is where a
horizontal protocol avoids the trap of one word with three meanings.

**S-54 — projection routing closed.** A candidate reference carries the
`projection_ref` the SessionOpen should cite; the reference binds to
the provider that assigned it; and a multi-interest endpoint receiving
an open without one refuses it as ambiguous (`unsupported`) instead of
guessing.

**S-55 — the all-`conditionally_compatible` policy named for what it
is.** Section 24.3 listed it among possible behaviours; Section 15.5
forbids that answer over a truth of `incompatible`. It is now stated as
a non-conforming comparator that appears in the measurements as a
bound, and is no longer offered as an option.

The reviewer's remaining asks are the same two as everyone's now: the
editorial pass (history out of the normative text, one normative home
per rule) and the handover to independent implementers, with its five
traces, of which 1, 2 and 3 are pinned by tests here, and 4 and 5 are
the spec-defined behaviours of S-51 and S-52, whose orchestration lives
above this library.

**Resolution.** Applied to GIDP 0.1 on 2026-09-28.


---

## S-56 to S-64 — a third fresh reading (29 September 2026), and why the same points resurface

A new reviewer, given the current version with no history, re-derived
much of the recorded 0.2 programme (the expected behaviour of
a competent reader meeting a document that states its own limits) and
contributed what previous passes had not seen. The new items,
applied:

**S-56 — qualification is now bilateral over the wire.** Three
reviewers independently proposed local confirmation before
introduction; the third's scenario (one question, one `compatible`,
identity requestable) settled it. The mechanism costs no new object:
each side evaluates Section 15.2's entry conditions over its own view,
its own profile requirements included, and the initiator MUST NOT emit an
Opportunity unless the responder's most recent `CompatibilityResponse`
reported `potentially_compatible`. The responder's reported status is
its local confirmation, given without disclosing why. Implemented
(`Session.peer_status`), tested on the reviewer's exact sequence,
mutation added.

**S-57 — what a session is about.** A session evaluates one candidate
configuration; an `incompatible` refutes the candidate and leaves the
Principals unrejected (the executive who refuses Paris but would take London has
not been rejected; the Paris session has). Alternatives travel inside
one session as sets or ranges, or in a new session against the same
budget, which is also why closure hands no bisection tool to an
adversary. Stated in Section 17.2.

**S-58 — a Handoff needs its own consent.** Being in `CONSENTED`
establishes nothing about *this* action: a Handoff MUST be preceded by
a granted consent whose action is `handoff` and whose scope names the
target; a recipient not covered closes `unsupported`. The meaning of
`scope` is now stated per action. Enforced in `Agent.handoff` (the
emitting side), exercised by every example, negative-tested (a consent
for something else does not suffice; a consent for one target does not cover
another), mutation added. What a handoff consent does not yet carry
(recipient identity beyond the target reference, information set,
duration) is recorded in open-problems.

**S-59 to S-64 — the local table, all real.** The PROBE-expiry path of
S-51 is now an explicit exception to "every request is answered";
`features` are declared *offered*, the intersection *in force*, and
required-ness explicitly unexpressed in 0.1; the dangling "reciprocity
note" reference S-52 introduced is removed; `until_handoff` is defined
for the session that closes without a Handoff (falls back to
`session_only`); the reference implementation is named a demonstration,
and not a conforming deployment, on budget persistence; and Section
24.12 states that a trusted intermediary trades away the no-custodian
property, which is architectural and not universal.

Also added: a reading-guide paragraph in Section 7, telling a reader
that a limit stated outright is usually a decision with its reasoning in
`open-problems.md`. It answers the question of why fresh readers keep
re-deriving the deferred questions. The reviewer's remaining points
(typed attribute meanings as profile obligations, trust-actor table,
symmetric output control, budget knowledge model, three-document split)
were already recorded; consent content per action and the trust
boundary table are added to the 0.2 list.

**Resolution.** Applied to GIDP 0.1 on 2026-09-29.


---

## E-01 to E-12 — the first independent implementation (5 October 2026)

A clean-room implementation in TypeScript, written from the specification,
the schemas, the profile format and the blind corpus alone, without the
reference code or any companion document, kept a decision journal (21
entries) written before each choice, ran the thirteen blind scenarios in
one pass, then audited its own code. Compared afterwards with the full
corpus, its truly blind pass met 77 of 80 expectations, its corrected
pass 79; none of the misses was a misreading of the specification.
Classified here: *reference* (a defect of this implementation), *corpus*,
*artefact* (schemas, profile), *specification* (a gap, recorded in
open-problems for 0.2, since 0.1 is frozen).

**E-01 — reference. A request could carry the requester's own private
value.** Section 14.3 forbids it; `Agent.ask` checked nothing, and the
co-investment example itself sent the company's private valuation range
as its hypothesis. `ask` now refuses, before anything is emitted or
recorded, a claim that pins one of this side's private values (surface
`local` or gated), the four reserved dependency lists included. The
guard compares pinned values (the value, an element of it, a range
collapsed onto it) and does no provenance tracking: a band built around
the secret passes. Example corrected; tests, a property and a mutation
added.

**E-02 — reference. Identity confirmed after INTRODUCE was withdrawn.**
A granted `reveal_identity` consent kept both identity doors open after
the Principal set INTRODUCE to `false`: a claim `principal_identity
equals …` answered positively, and a DisclosureResponse carried the
value. Section 16.3: consent waives no other row. Both paths now re-read
INTRODUCE at every use. Tests and two mutations added.

**E-03 to E-08 — corpus.** Handoff targets written as bare strings where
Section 14.7 requires an object; authority levels written as strings
`"true"` where the grammar says booleans; scenario 13 seeking
`reveal_identity` over a non-identity attribute; scenario 09 requiring
`HANDED_OFF` to persist where Section 17.2 lets the session close
`completed` at once; a README announcing a "specification default" for
unset authority levels that the specification does not define (the
reference silently used `false`); and an undefined `qualify` step, whose
meaning depended on whether the transition is triggered or automatic.
All repaired in the corpus; see its README.

**E-09, E-10 — artefacts.** The exported schemas omitted `type` and
`version` from `required` although Section 14 makes them mandatory; the
co-investment manifest promised in `opportunity_meaning` a stage check
its `required_dimensions` did not require, and an attestation of the lead
commitment no claim can provide. Both repaired.

**E-11, E-12 — profile format.** A joint predicate (`ticket_meets`) had
no wire encoding: two implementers cannot agree on what claim carries it
or when it holds. `bits_per_attribute` had no hypothesis space or prior,
so no worst-case posterior could be computed. The format now requires
each joint predicate to state its `wire` form and each budgeted attribute
to declare its finite `domain`.

**Specification gaps.** Recorded in `spec/open-problems.md` under the
same date, with the implementer's journal entries in parentheses: the scope of `reveal_identity` (R03), whether a SessionOpen
is held under PROBE `approval_required` (D18), who sets a session's
duration (D09), the concordance rule when an initiator's Opportunity adds
contingencies (D19), partial consent (D12). The evaluator independently
re-derived the 0.2 draft's qualification rule (initiator gated on the
responder's last reported status, D11) without having seen the draft.

## P-01 to P-04 — first review of the published release (6 October 2026)

A reviewer, a large language model given the published repository without
its drafting history, read the release and ran the code. Three defects were in this reference implementation; the
specification was right each time and is unchanged. A fourth finding is a
claim in the prose that overstated a measurement. Reference implementation
0.1.1 carries the corrections.

**P-01 — consent outlived its session.** Section 14.5 scopes a consent to a
session and an action. The Agent kept granted consents on itself, so a
second session served by the same instance inherited them: after B granted
A a consent-gated attribute and the session closed, a new peer C received it
without asking. Consents, handoff consents and pending consent actions now
start empty with every session the Agent opens or accepts. The information
budget of Section 24.3 is deliberately not reset: it is kept per Standing
Interest, which is what makes it resist Section 24.4. Test and mutation
added.

**P-02 — `PROBE: approval_required` was not held.** Section 16.3 requires an
Agent whose PROBE level is `approval_required` to hold a compatibility
request until its Principal decides, with no provisional response. The
reference checked only `false` and answered at once. It now holds the
request and sends nothing; `principal_answers_probe` answers terminally on
approval, closes `declined` on refusal, and re-reads the authority in force
when the decision arrives. Four tests and two mutations added. On this
branch the held claims are also recorded as unresolved on the holder's side,
as the 0.2 deadline semantics require, and the corpus runner now uses the
Agent's own hold instead of simulating it.

**P-03 — the lattice let point questions through.** `GranularityLattice`
checked the bounds of a band and admitted every other shape, so on a scalar
attribute held at width 20, `equals 45` was answered and tested the value
exactly. On a constrained attribute it now admits only a band whose bounds
fall on the lattice; a scalar, a list or a point is declined. Tests and a
mutation added.

**P-04 — "under one bit" described one strategy.** The README, the
specification (Section 24.3) and `spec/alternatives.md` said a two-bit
information budget holds a probing counterparty to under one bit. That is
what the strategy measured in `baselines/auditing.py` extracted (0.97 bits);
the reviewer extracted 1.90 bits with two other admissible claims. The
budget caps every strategy at two bits, which is the guarantee; the lower
figure is one attacker's result. The README and `alternatives.md` now say
so. The sentence in Section 24.3 is editorial and was corrected in 0.1.1 of
the specification, which changes no conforming behaviour.

The same review reported three `mypy` errors under a recent pydantic; they
are fixed, and `mypy gidp` is clean.

## P-05 — the lattice still answered questions finer than a cell (6 October 2026)

A second review of the release, also by a large language model given the
repository without its history, ran the code after P-03 and found that the
correction had closed one door of two. With a width of 20 and a private
threshold `{"min": 40}`, `equals {"min": 40}` has both bounds on the lattice
and was answered, confirming the threshold exactly. With a scalar 40, the
inclusive bands `[20, 40]` and `[40, 60]` both answered positively isolate
40, since each ends on the point the other begins with.

The lattice now cuts an attribute into cells `[k*w, (k+1)*w - 1]` and admits
only an `overlaps` band made of whole cells: a lower bound on a multiple of
the width, an upper bound one below a multiple. Every other operator and
shape is declined on a constrained attribute. A test now checks the property
the lattice promises: over a small range, every band, point
and threshold under every core operator is put to the lattice, and two
values in the same cell must receive identical answers, for a scalar and
for a threshold. It failed before this change and passes after it.

Section 24.3 says a profile may require "every claim's bounds to fall on a
lattice". Read with inclusive bounds, that wording admits the edge-sharing
case. Specification 0.1.1 now says that an admissible claim is a band of
whole cells. It is the one change in 0.1.1 that an implementation can
observe, and only one that implements this optional control;
`spec/open-problems.md` states it too, and `profiles/FORMAT.md` defines the
lattice in cells. A joint predicate's candidate is a point, which the
whole-cell rule declines; 0.2 must say whether a lattice point is
admissible against a range-valued attribute. The measurements in `baselines/frontier.py` use their own policy
over a private threshold, which any band tests at one edge only; for that
model the resolution cap holds as published, and the figures are unchanged.

## P-06 to P-09 — review of release 0.1.1 (6 October 2026)

Two reviews of 0.1.1, both by large language models given the repository
without its history, ran the code. P-03 and P-05 were confirmed fixed. Four
further findings follow.

**P-06 — the budget did not count the dependency primitives.** `BitBudget`
works out what each answer would reveal by substituting every candidate
value and re-evaluating the claim. It substituted into `conditions`, while
`provides`, `requires`, `excludes` and `conditional_on` live in their own
lists (Section 19.1). The real value was never replaced, every candidate
answered like it, and a claim confirming the secret looked free: with four
possible values and a budget of zero bits, `intersects ["cap-2"]` was
answered and `disclosed` still reported zero. Candidates are now
substituted where the evaluator reads them. Test (all four primitives) and
mutation added.

**P-07 — the lattice assumed integers.** Cells `[20, 39]` and `[40, 59]`
leave 39.5 between them, answered `incompatible` by both, which places it
to within one unit. The lattice is now defined over integers in the
attribute's unit, and a constrained attribute holding anything else raises
`LatticeDomainError` on every claim. It is raised and not declined, because
a refusal that depended on the value would leak. Specification 0.1.2 states
the integer domain. Test and mutation added.

**P-08 — the frontier measured a model of the lattice.**
`baselines/frontier.py` carried its own copy of the lattice rule, which
still accepted the point questions P-05 forbids, so its figures did not
measure the shipped control. It now calls `GranularityLattice`, and its
adversary and customers ask in whole cells. The leak figures are unchanged
(2.36, 3.36 and 4.36 bits for 40M, 20M and 10M). Service changes in one
row: a 20M lattice with a three-bit budget now answers forty customers out
of forty instead of thirty-six, which makes it an improvement on the
lattice alone; `spec/open-problems.md` is corrected accordingly.

**P-09 — `log2(range / width)` bounded resolution and was read as information.** On the
measured grid of 41 thresholds and a 40M lattice, the last cell holds one
threshold, and the admissible claim `overlaps {"max": 199999999}` answered
`incompatible` identifies it: 5.36 bits, where the formula promised 2.32.
The lattice caps resolution at one cell; what a cell reveals depends on how
many possible values it holds. Specification 0.1.2, the module docstring,
`frontier.py` and `open-problems.md` now say so.

The same reviews repeat two points already recorded: the leak figures
measure the reduction of a hypothesis space chosen for each experiment,
not economic risk or re-identification; and the second implementation has
not been run against this one.

## E-13 to E-21 — the two implementations on one wire (9 December 2026)

The clean-room TypeScript implementation (E-01 to E-12) is published in
`impl-ts/`, with an interpreter for the corpus and its expectations. The
harness in `interop/` plays every corpus scenario between two peer
processes, side A by one implementation and side B by the other, in the
four pairings, carrying only JSON wire objects and validating each against
`impl/schema/`. The corpus is the arbiter. The interpreter, the harness
and the adapter around the reference (`interop/peers.py`) were written by
a language model, as were the corrections below; the TypeScript engine is
unchanged except where E-16, E-20 and its README say. First run, on the
seventeen corpus scenarios: 61 of 68 pairings passed. After E-13 to E-15
and E-17, and with the adapter duties listed in `interop/peers.py`: 59 of
60 on the 0.1 scenarios (60 of 60 after E-16), 5 of 8 on the two
scenarios of the 0.2 draft (8 of 8 once the TypeScript engine applied the
draft's supersession of an expired claim), and 12 of 12 on three co-investment scenarios played under the profile;
after E-18 and E-20, 20 of 20 on five. Classified as in E-01 to E-12.

**E-13 — reference. Both sides could send the same `request_id`.**
Section 14 requires a `request_id` unique within the session. Each Agent
numbered its requests from `r-1`, so in a session between two reference
Agents a DisclosureRequest from the responder carried the identifier of
the initiator's SessionOpen. Nothing in the reference's own suite put two
of its Agents on one wire with requests in both directions. Identifiers
now carry a random part. Property test added: every interleaving of claims
and disclosure requests from both sides, up to four requests, checked
against the identifiers that crossed the wire.

**E-14 — corpus. Scenario 05 asserted a status that depends on delivery.**
After an `incompatible` result the responder may close at once (Section
17.2); the TypeScript responder does, the reference does not. The
initiator that has received the SessionClose reports `closed`, the one that
has not reports `incompatible`, and Section 15.2 maps both to CLOSED
without saying which a session closed for incompatibility reports. The
scenario now asserts the status reported on the wire, which is what its
note states. The question for 0.2: which `session_status` a side reports
once a session has closed with reason `incompatible`.

**E-15 — corpus. Scenario 14 relied on qualification being triggered.**
Its initiator was expected not to be QUALIFIED while a held question was
outstanding, but the first answer already met every entry condition. The
corpus README allows an implementation to qualify on its own after each
event, and one that does qualified before the held question was asked. B
now requires both dimensions. Scenario 14 tests the 0.2 deadline semantics
(supersession of an expired claim), which the TypeScript implementation,
written against 0.1, does not implement; it fails there for that reason
only.

**E-16 — specification. An unevidenced authority level in a Handoff.**
Section 16.2 requires an implementation that cannot produce a delegation
artefact to "represent the level as unevidenced", and lets the
counterparty "treat an unevidenced assertion as absent". The Handoff
(Section 14.7) has no field that marks a level as unevidenced, and its
own example carries `authorized_scope: [NEGOTIATE_NONBINDING]` with no
evidence. The reference sends that example; the TypeScript recipient
closes the session `unsupported` on any `authorized_scope` it cannot
verify (its D13). Scenario 09 passes in each implementation alone and
fails between them, with the reference as A. Not resolved in either
implementation: 0.2 has to say how a level travels unevidenced, and
whether a recipient that treats it as absent proceeds or refuses.

Decided for 0.2 and corrected on this branch, with the text in
`spec/drafts/session-model-0.2.md`: a Handoff carries, in an optional
`evidence`, an opaque delegation reference per level, and a carried level
with no entry is unevidenced. A recipient treats every level it cannot
verify as absent, keeps the Handoff, and reports the levels in
`ignored_scope` on the SessionClose (`completed`) that ends the handed-off
session. Reference: `Agent.receive_handoff`, an optional
`evidence_verifier`, and the emitter's `evidence_ref` carried for each
level. TypeScript engine: the same, in place of its D13 refusal, declared
in its README. Property test: the four states of each of the five levels
(not carried, unevidenced, evidence rejected, evidence verified), 1,024
assignments, against the scope in force and the levels reported read off
the assignment; it fails on the previous reference, which had no recipient
side. Three mutations. Scenario 09 passes in the four pairings, and the
harness checks the report.

**E-17 — reference. A profile could not be declared on the wire.** The
reference wrote `profile: core` in every SessionOpen and SessionAccept and
closed `unsupported` on any other value; its profile tests applied a
manifest's rules inside a session that declared `core`. An Agent now holds
the manifests it implements, declares one in SessionOpen, confirms it in
SessionAccept, refuses an accept that names another (Section 14.1), and
puts the profile's required dimensions and joint predicates in force on
both sides. Tests and mutations added.

**E-18 — reference and profile. A profile's budget is enforced by one
implementation only.** The co-investment manifest budgets `ticket_eur`
and `lead_commitment_eur`. The TypeScript implementation answers a
budgeted claim only against a public, finite hypothesis model (its D07),
and declines otherwise; the reference does not read the manifest's
`budget` block at all. The profile scenarios declare a hypothesis model,
and their claims stay within budget, so both answer; budget exhaustion is
not compared. Also seen there: the TypeScript engine coarsens every
`evaluation_only` answer by default (its D06), which can never satisfy a
joint predicate (`profiles/FORMAT.md`, written after it); its peer is
deployed with coarsening off under such a profile, as its own demo is.

Measured once the reference applied the budget: three bits over a hundred
equal cells refuse the joint predicate itself for a ticket range near the
bottom of the domain, about 3.7 bits for a `compatible`, and a declined
result blocks qualification. The format let a manifest declare a budget
that its own qualification path cannot fit. Corrected on this branch, with
the reasoning in `spec/drafts/disclosure-controls-0.2.md`: a manifest may
declare cell edges (the co-investment manifest now uses edges that widen
with the amounts); the hypothesis space follows the declared type (every
band of cells for a `range`, the cells otherwise); the validator rejects a
manifest under which any candidate of a joint predicate costs more than the
budget from a fresh ledger (the previous co-investment manifest fails, on
12 of its 100 candidates, and so did the executive-succession manifest's
`equity_pct`, on 2 of 25, now on declared edges as well). The reference
applies the budget, one ledger per profile and Standing Interest, with the
manifest's model and its own answer function. Property test: every
sequence of up to three questions from five, each asked in a new session
by a new counterparty, against every one of the 45 ranges, checked by
interval arithmetic that the answers never narrow the ranges consistent
with them below the prior over 2^3, and that a refusal is the same for
every range with the same history; it fails on the previous reference at
3.49 bits. Three mutations. The interop harness hands the TypeScript peer
the model the manifest declares, and a fourth profile scenario spends the
budget: both implementations decline the same question (16 of 16
pairings). The ledger is held in memory; persisting and sharing it across
restarts and replicas (Section 24.3) is left to a deployment. A
Principal's own lower budget, which the draft proposes, is applied:
`DisclosurePolicy.budget_bits` lowers the manifest's bits for its
attribute, and the property test runs with a ceiling of one bit as well
(it fails on the previous reference at 2.32 bits); one mutation.

**E-19 — reference. Nothing took the `incompatible` transition.**
Section 17.2 closes the session when `session_status` reaches
`incompatible`, from any stage, and either Agent sends the SessionClose.
`Session.fail_incompatible` models the transition; no caller in the
repository invoked it, so two reference Agents stayed in PROBING after an
`incompatible`. The mutation check cannot see a call that is missing
(VERIFICATION.md, rule 8). Taking the transition inside `Agent` would
close the sessions that the guarantee tests, the probing example and the
measurement harness use to ask many questions in a row, so the duty stays
with the caller for now: `interop/peers.py` takes it. Whether the library
should take it, and how the harness would then probe, is recorded for 0.2
in `spec/drafts/session-model-0.2.md`.

Corrected on 10 December. The responder closes when the status it reports
is `incompatible`; the requester closes on receiving it and returns the
SessionClose it must send; a closed session refuses any further question;
and a close that reaches a side already closed changes nothing, since
closes may cross. A session closed this way keeps reporting
`incompatible`. Property test: every set of three skills the answerer may
hold, asked in one batch by either side; both sides close exactly when
one is missing, only the requester produces the close, and neither side
can ask again. It fails on the previous reference. The guarantee tests,
the lattice review test and the probing example open a new session after
each `incompatible`: the audit and the query budget belong to the
responder's Standing Interest and span sessions, so their measurements
are unchanged, and the probing example shows that closing costs the
attacker one round trip and nothing more. The adapter no longer takes the
transition. Four mutations.

**E-20 — profile. What `overlaps` means on a scalar requirement.**
`lead_commitment_eur` is a `money` attribute with `subject: requirement`:
the follower's floor for the round's committed lead. The TypeScript engine
reads a private scalar there as a floor, `[value, infinity)`, in code
specific to this profile (its evaluator); the reference reads any private
scalar as a point. The two give different answers to a band that lies
above the floor, and under a budget they partition the hypothesis space
differently. The lead is also a fact for the round, which holds the amount
committed, so neither reading is right for both sides.

Corrected on this branch. A manifest may name the sides of its profile
(`profile.roles`) and declare, for a numeric scalar, how its value is held:
a point, a floor, a ceiling, or one of these per side (`shape`). A claim
is answered against the set of values the holder holds or accepts, and the
hypothesis space of a budget follows the shape. An Agent's side under a
profile is part of its configuration; an attribute whose shape depends on
it raises when the Agent has none. The co-investment lead is declared a
floor for the follower and a point for the round. The reference and the
TypeScript engine both read the shape from the manifest; the engine's code
for this profile's lead is removed, and the change is declared in its
README. Property test: every value and band on a five-edge grid, for each
shape and each side, against set intersection computed without the
library; it fails on the previous reference for floors, ceilings and sides.
One mutation. A fifth profile scenario asks the follower and the round the
same band and expects opposite answers (20 of 20 pairings).

**E-21 — specification. A session's expiry has no field.** Section 17.2
closes a session on "expiry of the session" with reason `expired`, and no
field says when that is. The TypeScript engine reads it as the earlier of
the SessionOpen and SessionAccept deadlines (its D09). The reference gave
those two messages and every request the same fifteen-minute lifetime, so
each request it sent outlived its session by milliseconds under that
reading, and no request could expire while the session survived, which
is the case the 0.2 deadline semantics (scenario 14) exist for. The
reference now gives SessionOpen and SessionAccept a sixty-minute deadline
and keeps fifteen minutes for requests. Test: every request type, from
both sides, expires before the earlier of the two deadlines; it fails on
the previous reference. One mutation. Not resolved in the text: whether
0.2 should give the session's expiry its own field or state that the
SessionOpen and SessionAccept deadlines set it, recorded in
`spec/drafts/session-model-0.2.md`. The harness also expired a held
question on the asker's side only, by moving the TypeScript peer's clock;
it now discharges the question on the responder's side too, without
moving either clock, since the reference runs on the wall clock.

## E-22 to E-26 — three exploration verticals (9 December 2026)

Co-investment is the reference vertical, the one 0.2 is verified
against end to end. Three more are run beside it to find what the format
and the implementations do not yet handle: executive succession (its
manifest now names the roles `candidate` and `organisation`), recruiting
and B2B procurement (new manifests, `profiles/recruiting-0.1.profile.json`
and `profiles/procurement-0.1.profile.json`). Each has two or three
scenarios in `interop/scenarios/`, played in the four pairings; a side's
setup may now carry the hierarchies of its own Standing Interest. The
manifests, scenarios and corrections were written by a language model.
Result: 32 of 32 pairings, after the two corrections below. The three
format questions are recorded in `spec/drafts/profile-format-0.2.md`.

**E-22 — reference. `general_value_means` was not applied.** The format
types a general value either as approximate knowledge (holding `france`,
asked about `paris`: `unknown`) or as an accepted set (`compatible`,
since every French city is accepted). The reference answered `unknown`
in both cases; the TypeScript engine read the manifest. Seen on the first
succession scenario, where the candidate accepts `france` and the
organisation asks about `paris`. Corrected: the responder reads the
attribute's meaning from the session's manifest. Property test: every
held and asked value of a five-edge hierarchy, under both meanings,
against the tree walked without the library; it fails on the previous
reference for every narrower value under `accepted_set`. Two mutations.

**E-23 — TypeScript engine. Its lattice check predated whole cells.** It
admitted a band whose two bounds fall on multiples of the width, the 0.1
reading, and ignored declared edges. The format's cells are
`[k*w, (k+1)*w - 1]` and a band is a union of whole cells (P-05), so the
engine declined a whole-cell band the reference answered (succession,
`company_arr_eur`). Corrected and declared in its README; its demo and
one test asked off the manifest's edges and now ask on them.

**E-24 — profile format. A one-sided shape cannot carry a budget under a
point predicate.** For a floor, the hypothesis space is the lower edges
of the cells; a point test at the lowest edge answers `compatible` for
one hypothesis only, and at the highest for one only on the other side.
The validator requires every candidate of a joint predicate to fit the
budget, so any budget below `log2(n)` fails, and a budget of `log2(n)`
never binds. The recruiting salary (floor for the candidate, ceiling for
the employer) and the procurement unit price (the reverse) were therefore
declared without a budget. Corrected in the format: a point predicate may
declare its `candidates`, lower edges of the attribute's cells; a
responder declines the predicate's claim at any other amount, and the
validator checks the budget over the declared candidates only. Salary and
unit price now carry 2 bits, asked at their four middle edges. Property
test: under the recruiting manifest, every held floor and ceiling against
every pair of questions over all the edges, each from a new counterparty;
an undeclared amount is declined, a declared one answered truthfully or
declined, and the values consistent with the answers never fall below a
quarter of the space. It fails on the previous reference, which answered
the extreme edges the budget admitted. Both implementations decline the
undeclared amount (scenario `recruiting-salary-undeclared`). Three
mutations.

**E-25 — profile format. A requirement of every member of a set.** An
employer needing python and sql, or a buyer needing two certifications,
holds a requirement over a whole set; `intersects` asks whether any asked
value is held, so one claim on the pair is `compatible` for a candidate
holding python alone. The core expresses the requirement one value per
claim (scenario `recruiting-skills-every-one`), and the manifest can say
so only in prose. The case in practice is the other one: an opening lists
more skills than any hire holds, and only some are demanded. Every claim
being a condition, a wanted skill could only be asked as a demanded one or
left out. Addressed in the 0.2 session-model draft: under a new feature,
`desired_claims`, a claim may be marked `desired`; it is answered as any
other, is not an entry condition, does not close the session on
`incompatible`, and the Opportunity reports per role how many desired
claims were asked and how many answered `compatible` or
`conditionally_compatible`. A threshold stays in the Principal's Standing
Interest. Property test: every set of four skills the candidate may hold,
every split of four asked skills into required and desired, under two
disclosure classes; the session closes exactly when a required skill is
missing, qualifies otherwise, and the tally matches the intersection
computed without the library. Both implementations; scenario
`recruiting-skills-desired`. Three mutations.

**E-26 — profile format. A value that depends on another attribute.** A
supplier's floor price depends on the volume ordered; the format holds
one value per attribute, so a schedule of prices by volume cannot be held
or asked. A manifest can split the attribute into one per tier, each with
its own predicate. Recorded from the procurement manifest; not exercised
by a scenario. Out of scope for 0.2: GIDP qualifies, and a price schedule
by volume is a term negotiated after qualification. Where a price depends
on volume, the volume is a qualification attribute like any other, and the
price is asked for the volume the buyer states (`profiles/FORMAT.md`).
No protocol or format change.

---

## R-01 to R-27 — two reviews of the 0.2 draft (10 December 2026)

The `0.2-dev` branch at commit `6efdfdd` was reviewed by a large language
model given only the repository, without the drafting history or the
conclusions of the sessions that wrote the text and the code (Appendix G of
`spec/GIDP-0.2.md`). It reported five findings of high severity, fourteen
of medium severity and nine of low severity; the findings it marked as
verified were reproduced against that commit. A second review of the same
commit, by another large language model (ChatGPT), reached R-04
independently and supplied one case for it. No person has reviewed the
findings yet. Each correction below was written as a property, tested
against an oracle written from the text, run against the old code to see it
fail, and only then made. The corrections were written by a language model.
The labels in parentheses (H for high, M for medium, F for low severity)
are the first review's own.

**R-01 — reference. A pending disclosure could not be granted, and the
order of 16.3 did not hold** (review H1, M4). A `DisclosureRequest` held as
`pending_principal_approval` had no path to a terminal answer, and under
`DISCLOSE: approval_required` the reference waited before checking audience
and depth. The decision now follows the rows of 16.3 in order, and a late
approval re-runs them all. Property: every combination of authority level,
gate, surface, audience, session depth, held value and Principal decision,
answered against an oracle that reads the 16.3 table
(`test_disclosure_order.py`, 1,441 cases, all failing on the old code).

**R-02, R-03 — reference. Manifest fields not applied** (H2, H3). A floor
or ceiling with `bounds_exclusive` answered `incompatible` on an accepted
value; `absent_means`, the operators an attribute admits, `identifying` and
the held point of a non-range shape were ignored. Property: every shape,
operator, held and asked value and absent case of the manifests, against an
oracle written from `profiles/FORMAT.md`, on both implementations
(`test_manifest_fields.py`, 1,403 Python cases and 42 TypeScript groups; 622
failed on the old code). The TypeScript engine had the same defect on a
held point under `bounds_exclusive`, corrected and declared in its README.

**R-04 — both. A configuration error of the budget was observable** (H4,
second review point 1). A budgeted value outside the hypothesis space, or
missing, was answered `declined` or silenced mid-session, so the peer
learned that it was out of range. The check now runs before a session under
the profile sends anything and raises to the operator. Section 24.3 names
the missing value and the second model; Section 21.1 says that every
budgeted attribute holds a modelled value. Property: every value in and
around each budgeted space, present and absent, as initiator and responder
(`test_budget_configuration.py`, 4,530 cases, 2,242 failing on the old
code). Interop scenarios `co-investment-range-outside-model-responder`
(the second review's ticket range of 15,000 to 49,999 against a question at
25,000), `co-investment-range-outside-model-initiator` and
`co-investment-budgeted-value-absent`: nothing reaches the wire beyond what
precedes the check, in the four pairings.

**R-05 — reference. A `network` attribute went to any session peer** (H5).
The audience row of 16.3 now refuses a peer outside the Agent's trust
domain. Covered by the R-01 property.

**R-06 — reference. A Handoff no consent covered was accepted** (M1). The
recipient now closes `unsupported` before recording it. Property: every
pair of granted and received targets (`test_session_rules.py`).

**R-07 — reference. An Opportunity without the responder's report** (M2).
The initiator emitted with no `potentially_compatible` from the peer. It
now waits for it. Property in `test_session_rules.py`.

**R-08 — reference. Consent scope and the ledger** (M3, M5). A consent
granted attributes deeper than the session or outside their audience; the
budget's ledger was kept per profile and Standing Interest. A grant is now
filtered by the 16.3 rows, and one ledger serves a Standing Interest across
profiles; a second model for the same ledger is a configuration error.
Section 24.3 says "per profile" among what the ledger is not kept per.

**R-09 — reference. `allowed_results` ignored** (M6). A result outside the
requester's set is coarsened to `unknown` where allowed, else `declined`.
Property: every allowed set, surface, held and asked value; each result is
allowed or `declined` and truthful.

**R-10 — both. A `never` attribute was distinguishable from an absent
one** (M7). Both implementations answered `declined`, which is the fact
Section 10.3 forbids reflecting. A `never` claim is now answered as a claim
on an attribute not held: `unknown` in the core, `absent_means` under a
profile. Section 10.3 and corpus scenario 10 changed. Property in
`test_manifest_fields.py` and `test_review_findings.py`.

**R-11 — text, both. "Before qualification" in whose view** (M10).
Section 14.5 now reads it in each side's own view: a requester does not
send, a responder not yet qualified answers `declined`. The reference
raised in both roles; it now raises as requester and declines as responder.

**R-12 — text, reference. Identifying attributes in the core** (M12).
`principal_name` and `organisation_name`, used by the examples, are
identifying in the core (Section 10.6), in both implementations.

**R-13 — text, both. `equals`** (M13). Section 14.2 defines it: equal
values `compatible`; unequal scalars unrelated in the responder's hierarchy
`incompatible`; a set, a range or related places `unknown`. Both
implementations closed sessions on a set holding the asked value. Property
on both (`test_claim_reading.py`).

**R-14 — text, reference. Dependency claims without the feature** (M14).
Section 19.1: answered `unknown`. The reference evaluated them.

**R-15 — text, TypeScript. What a request may not contain** (M11). Section
14.3 now says which values a request may not name: a value the requester
holds as `local` or gated, whole or as a pinned point. The reference's rule
is kept and the TypeScript engine aligned to it. Property on both.

**R-16 — text. The hierarchy rule tells more than the set reading** (M8).
"Strictly less" is removed from Section 14.2; the distinction between
`unknown` and `incompatible` is listed in 24.3 among what the budget does
not bound.

**R-17 — text. The shape of authority through `declined` and
`pending_principal_approval`** (M9). Section 16.3 states the channel and
why it is accepted for `DISCLOSE` and `INTRODUCE`; 24.3 lists it.

**R-18 — text. References to 0.1 in the normative text** (F1). They name
this document or 0.2, and Section 26 says the vocabularies are closed in
0.2 with the feature it adds.

**R-19 — text. The A2A reference** (F2). Section 22 cites §4.4.3 and §4.4.4
of the A2A specification, and §4.6 for extensions in general.

**R-20 — text. Stage 6 against 14.4** (F3). A `principal_approval` gate is
met by consent or by the provisional `DisclosureResponse`.

**R-21 — text. Whether the budget is required** (F4). Section 24.3: a
profile that declares a budget binds every implementation of it, which
applies the budget or declines every claim on the budgeted attributes. The
deployment requirements of Section 23 are left as written; they bind a
deployment and are not tested.

**R-22 — both, text. Supersession and the ledger** (F5; settled
12 December). The text
did not say whether a new version of a Standing Interest keeps the ledger.
A fresh ledger lets the Principal's own revision restore the budget; a
kept surviving set that the new value is not in leaves no hypothesis that
gives the new value's answer, and both implementations then raised a
configuration error mid-session. Rule, reasoned in
`spec/drafts/disclosure-controls-0.2.md`: a superseding version keeps the
interest's identity and its ledger; where the new value lies in the
surviving set, the set is kept; where it does not, the set restarts from
the whole space and what it revealed stays spent. Property: every
sequence of two questions, a supersession to any modelled value and a
third question, on both implementations, against an oracle computing the
surviving sets by brute force (`test_supersession.py`, 5,400 sequences;
1,296 failed on each implementation before the change). Sections 17.1 and
24.3 of `spec/GIDP-0.2.md` state the rule.

**R-23 — reference. The reference did not qualify by itself** (F6; settled
12 December).
`qualify()` was called by the harness and the examples, not by the
library after each event as Section 17.3 asks, so a responder used alone
never qualified. The session now takes the transition at the end of each
event that changes the evaluation or empties a pending slot, and the
Agent after each `CompatibilityResponse` it prepares or receives; the
initiator builds its Opportunity on the transition (`Agent.opportunity`).
`qualify()` remains, and says whether the session has qualified. Property:
every exchange of up to three questions from either side; after every
call, each side's phase is what the results on the wire say
(`test_qualification.py`, 584 exchanges, 190 failing before the change).
The harness, the corpus runner and the examples no longer trigger the
transition. No text change: Section 17.3 already says this.

**R-24 — note. The default class and coarsening** (F7). Under the default
`evaluation_only` class, a session on unclassified attributes cannot
qualify in the reference. Conforming; noted for whoever writes an example.

**R-25 — text. A narrowed `granted_scope`** (F8). Listed in 24.3 among what
the budget does not bound.

**R-26 — reference. Stale metadata** (F9). The package version, the
implementation notices and the interop README named 0.1; the docstring of
`evaluation.py` cited a former rule. Updated.

**R-27 — second review, other points.** The second review also asked that
the README's promise be stated more narrowly, that the README stop naming
0.1.2 as current, that the status of the schemas be stated, that a short
guide to 0.2 be written and that the suites run in continuous integration.
These belong to the publication of 0.2 and are not made in the draft.
