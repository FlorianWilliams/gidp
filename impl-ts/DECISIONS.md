# Decision journal kept before coding: independent evaluation of GIDP 0.1

*Translation note. The implementer, a language model, wrote this journal in
French between 2 and 5 October 2026. This English translation was made by
another language model in December 2026. Entry identifiers, timestamps,
categories and digests are unchanged, and quotations of the specification
and of the scenario README are given exactly as the implementer quoted
them. The journal names some files of the evaluation folder that are not
published here (`RUNS/`, `AUDIT/AVANT.json`, `AUDIT/APRES.json`,
`TESTS.txt`, `REPORTS/`): they held run traces, before-and-after audit
observations and the raw test log. The audit table is reproduced in
`README.md`. Categories: BLOCKING (the text does not determine a choice the
code must make), DEFAULT (a permitted, observable choice the text does not
impose), REPLAYED (a correction made after a run, with the run kept).*

This file was started after a complete reading of the 1,457 lines of
GIDP-0.1.md, appendices included, and before the first TypeScript file.
Entries are added before the implementation they concern. No companion
document, reference code, expected outcome or outside source is consulted.
The README of the scenario grammar has been read; the contents of the
thirteen scenarios have not. English quotations are reproduced as they
are. Formats and schemas are inputs; under the mandate, only GIDP-0.1.md
is normative.

## D01 — 2026-10-02T17:34Z — BLOCKING — JSON contract and validation

1. **Quotations.** §14: « Every transmitted object MUST carry `type`, `version` (`"gidp/0.1"` — the token is the protocol's acronym in lower case; its choice is discussed in `rationale.md`), `session_id` (`DiscoveryProjection` excepted; in `SessionOpen` the value is the proposed identifier) and `expires_at`. » §14: « Future drafts SHOULD minimise this set where equivalent semantics can be achieved with fewer primitives, and SHOULD define a normative JSON Schema. » The supplied schemas leave `type` and `version`, among others, out of `required`.
2. **Readings.** Use the schemas' defaults on receipt; or require explicitly every field the text names. The schemas also close some points the text leaves extensible (`intended_use`, operators, projection attributes).
3. **Choice before code.** Require the fields of the text, also check the supplied schemas, and inject none of their defaults on receipt. The local constructor produces explicit fields. Extensions the text explicitly permits are checked separately and departures from the schemas reported. In-memory endpoints are opaque strings, a form the schemas admit. The reference to the token's choice in `rationale.md` is not needed to code: the token is fixed here.
4. **Category.** BLOCKING: a contract both peers actually accept is needed; the precedence of the text is set by the mandate.

## D02 — 2026-10-02T17:34Z — BLOCKING — Missing authority levels

1. **Quotations.** §16.1: « Each level takes one of the values `true`, `false`, `approval_required` (a per-instance Principal decision is needed each time). » §16.2: « An Agent MUST NOT perform an action at one authority level on the strength of holding a lower one ». Scenario README, Setup: « Unset levels take the specification's default. » §16 gives no default.
2. **Readings.** Missing levels refused; everything authorised except COMMIT; a particular initial delegation for the laboratory.
3. **Choice before code.** The library fills missing levels with `false`. To give the incomplete fixtures an experimental meaning, the scenario adapter supplies an explicit synthetic delegation: OBSERVE, SEARCH, PUBLISH_PROJECTION, PROBE and DISCLOSE `true`; INTRODUCE `approval_required`; NEGOTIATE_NONBINDING and COMMIT `false`. Explicit fixture values prevail. This is not a default attributed to GIDP; every report will say so. A missing `principal_identity` explicitly receives the `evaluation_only` policy in the laboratory constructor.
4. **Category.** BLOCKING: without a convention, the fixtures do not describe a fully interpretable Standing Interest. The library's closed default keeps an absence from turning into a real delegation.

## D03 — 2026-10-02T17:34Z — BLOCKING — Profile identifier and version, and contradictory coverage

1. **Quotations.** §21: « A session uses exactly one profile, declared in `SessionOpen` and confirmed in `SessionAccept` (Section 14.1). » §14.6: « a profile whose domain gives an Opportunity operational meaning MUST state the minimum claims, joint predicates included, a session must have asked before its Opportunities carry that meaning ». FORMAT, profile: « `version` (immutable once published; a changed convention is a new version) ». Instance, qualification: `"required_dimensions": ["sector", "geography", "ticket_eur", "lead_commitment_eur"]`; opportunity_meaning: « A qualified Opportunity asserts that sector, geography and stage are compatible, that a committed lead meeting the follower's floor exists as claimed, and that the ticket_meets predicate held for at least one candidate allocation. »
2. **Readings.** Add stage to the coverage implicitly; take the structured list as the minimum and limit the textual promise; encode the version in `profile` or negotiate it elsewhere.
3. **Choice before code.** The local registry maps exactly `gidp.profile.co-investment` to the supplied 0.1 instance; no version negotiation is invented on the wire. The minimum coverage is the structured list, without adding stage. No report will claim the instance's overstated sentence if stage has not been tested. Requirements an Agent adds of its own are added to the profile's. Scenarios that declare no profile use `core` and their `required_dimensions`, if any: an adapter choice announced before reading the cases, since imposing co-investment on every general fixture would change its meaning.
4. **Category.** BLOCKING: the qualification criteria and the profile's identity must be executable; interoperability between two versions bearing the same id remains undetermined.

## D04 — 2026-10-02T17:34Z — BLOCKING — Encoding of the ticket_meets predicate

1. **Quotations.** §14.2: « `compatible_with` (profile-defined predicate). » §14.6: « the profile must say what its predicate actually tests — the same candidate configuration on both sides, a predicate computable from the information the session may hold, or a private computation the profile brings ». Instance, ticket_meets: « this predicate is answered by each side evaluating the other's stated candidate allocation against its own private range. » §14.3: « A claim is a test of a hypothesis, not a position ».
2. **Readings.** A new key ticket_meets; key ticket_eur with a tagged object; a scalar or a range; one answer or two answers on the same hypothesis. Two distinct candidate ranges do not prove that a common ticket exists.
3. **Choice before code.** `key: ticket_eur`, `operator: compatible_with`, `value: an amount in EUR` represents a point hypothesis, never an offer. To qualify, both directions must have answered `compatible` to the same amount, still standing. No new transmitted field and no new operator. A range is not this predicate; result unknown. One direction does not satisfy the predicate. Other profiles may supply their own declared evaluators.
4. **Category.** BLOCKING: the profile gives a semantic goal but no claim form, no bilateral matching and no aggregation rule. `open-problems.md`, announced in §1 for « typed attribute meanings », would have helped choose between encodings; it is not supplied and will not be consulted.

## D05 — 2026-10-02T17:38Z — BLOCKING — Local values and operators

1. **Quotations.** §14.2: « GIDP 0.1 defines the operators `equals`, `intersects` (set overlap), `overlaps` (the asked range, expressed as `{min, max}` or a named bucket from the profile, intersects the responder's private value or range). » §14.2: « A responder MUST answer `unknown` in that case. » Instance, lead_commitment_eur: « Minimum committed institutional lead the follower requires in the round. A condition on the counterparty's round, not a property of the holder. »
2. **Readings.** Structural equality or coercion; a scalar treated as a singleton, or an invalid form for intersects; a monetary amount as a point or as a lower bound; missing bounds infinite, or an invalid range.
3. **Choice before code.** Structural JSON equality without coercion; intersects requires an asked list and accepts a local scalar as a singleton (stage explicitly permits intersects). Closed ranges; a missing bound is unbounded; min > max yields unknown. For lead_commitment_eur, a held number is the lower bound of a requirement, as its description says. Core gives no exhaustive dictionary of condition keys: its keys are taken literally, without synonyms. Missing attribute: unknown, unless the profile's absent_means says otherwise. The profile's geographic relations are limited to its five European regions → europe, plus a local hierarchy supplied explicitly; no ontology is imported.
4. **Category.** BLOCKING: several of these conventions are not given by the abstract semantics. Shape mismatches stay unknown, never a crash.

## D06 — 2026-10-02T17:38Z — DEFAULT — Answer policy and allowed_results

1. **Quotations.** §15.5: « A responder MAY replace a truthful `compatible` with `conditionally_compatible`, `unknown` or `declined`, and MAY replace a truthful `incompatible` with `unknown` or `declined`. » §14.3: « a result from Section 15.1 that is a member of `allowed_results`, or `declined` ». §16.3: « Local evaluation is not a row in it ».
2. **Readings.** Always answer truthfully; coarsen evaluation_only attributes only; choose any permitted deviation. Nothing orders the permitted results.
3. **Choice before code.** compatible becomes conditionally_compatible for evaluation_only, as §§15.4 and 19.1 suggest; incompatible stays incompatible. If that result is excluded from allowed_results, use unknown if permitted, otherwise declined; never turn a refusal or unknown into a qualifying result. Never evaluate never, nor an identity before a reveal_identity consent. For other attributes, gates prevent the value, not the local evaluation of claims; identity keeps its special rule. The API allows a declared evaluator for requires_disclosure; receiving a value does not rewrite an earlier proposition: it has to be superseded.
4. **Category.** DEFAULT: an observable choice, permitted and not imposed. Deterministic coarsening is not presented as a protection against inference.

## D07 — 2026-10-02T17:38Z — BLOCKING — Budget, prior domain and lattice

1. **Quotations.** §24.3: « GIDP 0.1 does not define a universal privacy-budget algorithm. » §24.3: « before answering a new claim asks what that posterior would become **under every answer it might give**, refusing if the worst case would cross its budget ». FORMAT, budget: « `granularity` (the minimum bucket width a claim may name; the lattice of the reference implementation) ». §24.3: « constraining the width of a band achieves nothing while constraining where edges may fall caps the resolution outright ». The profile sets 3 and 2 bits but gives no prior and no upper bound for lead_commitment_eur.
2. **Readings.** Minimum width only; lattice and origin to be defined; inference over thresholds, points or ranges; uniform distribution or another; a budget that ignores the missing domain, or a conservative refusal.
3. **Choice before code.** Lattice with origin zero: the finite bounds of overlaps must be multiples of the step, and the width at least the step. The point candidate of compatible_with (D04) must be a multiple of the step; the width applies only to overlaps. A budget requires a public, finite list of possible hypotheses, supplied explicitly by the deployment; uniform prior, cumulative cost log2(N_initial/N_posterior), admission against the smallest non-empty partition. With no domain configured: declined before the value is consulted. No domain is guessed from the secret. This restriction can prevent a co-investment session from qualifying: that follows from an insufficient text, not from a universal property of the protocol.
4. **Category.** BLOCKING. `alternatives.md` and the document *Why not use an existing mechanism?*, cited in §24.3 for distributions and measurements, are missing here: their assumptions cannot be reused. `open-problems.md`, announced in §1 for « the composition of information budgets », is missing for composition; each attribute is counted separately, with no claim to bound correlations between attributes.

## D08 — 2026-10-02T17:38Z — BLOCKING — Persistence and local binding

1. **Quotations.** §24.3: « a restart or crash of the Agent, or the existence of a copy or replica of the same Standing Interest — replicas share one ledger or they are distinct budgets an adversary sums ». §24.3: « Two requests decided concurrently MUST NOT each be admitted against the same remaining balance; the reservation is part of the decision, not of the answer. » §15.3: « An implementation that has no binding-level error mechanism available MUST use `SessionClose` instead ».
2. **Readings.** Transactional database, shared service, file lock; binding errors or close; synchronous delivery or asynchronous queue.
3. **Choice before code.** In-memory binding with JSON copies and two separate private views; a controllable delivery queue. The budget is a durable file with an exclusive lock per file, atomic write and fsync before answering. The key is the stable identifier of the Standing Interest, not the session, the peer or the version. Replicas must share this path; a lock abandoned after a crash fails closed, with no automatic reset. A context error is logged locally and closed under §15.3; a message received after the close emits nothing. Local caller errors before emission have no compatibility result.
4. **Category.** BLOCKING: the realisation is unspecified. This does not claim to coordinate copies that would deliberately ignore the shared store.

## D09 — 2026-10-02T17:38Z — BLOCKING — Clock and session duration

1. **Quotations.** §14: « Every transmitted object MUST carry [...] `expires_at`. » §17.2: « any state | `SessionClose`, or expiry of the session | `CLOSED` ». §14: « A responder that cannot obtain a decision, or whose condition is not satisfied, before `expires_at` MUST send a terminal `declined` or a `SessionClose`. »
2. **Readings.** The expires_at of SessionOpen bounds only its response, or the whole session; a new duration in SessionAccept; an implicit infinite duration.
3. **Choice before code.** The session expires at the earlier of the Open and Accept deadlines; other messages do not extend it. Injectable clock, comparison now >= expires_at. In the laboratory: fixed epoch 2026-10-02T12:00:00Z, one-hour session, five-minute requests; opaque deterministic ids. Provisional responses are ended by declined at the last valid millisecond on the tick, or by a close with reason expired if the session expires. A PROBE held without response expires on its own, under the explicit exception. No real timer changes the order of steps.
4. **Category.** BLOCKING: duration negotiation is not described; numeric durations are binding parameters, not GIDP values.

## D10 — 2026-10-02T17:42Z — BLOCKING — Hypotheses, provenance and composite attributes

1. **Quotations.** §14.3: « A request MUST NOT contain the requester's own private values; it asks whether the responder is compatible with a class. » §9.1: « a claim carries a candidate value chosen by the querent ». §10.3: « MUST NOT itself be transmitted. »
2. **Readings.** Mandatory provenance tracking; refuse any accidental equality with a secret; leave all responsibility to the application.
3. **Choice before code.** The claims API receives explicit hypotheses, with no generator that reads the secrets. Additional guard: a candidate JSON fragment equal to a protected local value known to the same Agent is refused before emission. No mechanism can establish the intellectual provenance of a number the caller supplies; this limit is stated. Attributes are atomic: no implicit sub-paths, no merging of parent and child policies. The Agent never sends its Standing Interest directly; serialisers have closed fields.
4. **Category.** BLOCKING: neither a language of composite attributes nor a provenance mechanism is defined.

## D11 — 2026-10-02T17:42Z — BLOCKING — Local views, concurrency and qualification

1. **Quotations.** §17.2: « The state is held per session and per direction of request ». §17.2: « The transitions apply to **both** Agents' views of the session ». §14.6: « each side evaluates the entry conditions of Section 15.2 over its own view — its own profile requirements included — so the two statuses can differ, and qualification is their conjunction. » §15.2: « These are conditions of *entry*: they decide the transition, and once the status is reached it is kept ».
2. **Readings.** A single global state despite delayed delivery; two lanes with a common phase; wait for a qualification acknowledgement that does not exist; a local qualified state as soon as it is evaluated.
3. **Choice before code.** Each Agent keeps its phase and pending requests per direction. Only one disclosure or consent can wait in a direction; both directions can wait at once, and claims continue. Any known pending request blocks local entry into qualification. B may report its local potentially_compatible status and enter QUALIFIED locally as it answers; A produces the Opportunity only with its own conditions met and B's last CompatibilityResponse positive. A divergent Opportunity closes B, as §14.6 requires. The peer's private state is never read to refresh a status. When several waits exist, the observation also returns both lanes; the summary label prefers DISCLOSURE_PENDING. Propositions sent and not answered prevent qualification. Latched at the first local transition; no second Opportunity.
4. **Category.** BLOCKING: the local qualified state and joint qualification are not separated enough; there is no acknowledgement or refresh message. `open-problems.md` (§1: « separating the session's phase from its pending requests, a bilaterally accepted summary before emission ») is missing exactly here. `rationale.md`, referred to in §17.2 for restoring the phase, is missing to decide between concurrent waits.

## D12 — 2026-10-02T17:42Z — BLOCKING — Partial consent, pre-approval and gates

1. **Quotations.** §14.5: « `granted_scope` (MAY be narrower than requested; empty when not granted) ». §10.2: « A per-instance decision by the Principal (a human or an explicitly designated approver) for this session. Cannot be satisfied by Agent authority alone. » §16.3: « The gate is satisfied and the Disclosure Policy permits the action ». §10.2: « A `ConsentResponse` with status `granted` covering the attribute has been issued by this side for this session ».
2. **Readings.** Refuse any mixed request; grant the possible subset; global pre-approval or pre-approval attached to the session; a DisclosureRequest on a consent-gated attribute triggers an exchange automatically, or is refused.
3. **Choice before code.** Total refusal if an identity is under the wrong action (explicit rule). Otherwise reduce the scope to the attributes that can be authorised; an empty scope is not granted for actions on attributes. If a remaining item needs the Principal, wait, then check the whole request again. A fixture pre-approval is attached only to the session that fixture opened, and never replaces a reveal_identity ConsentResponse. A DisclosureRequest that lacks a required consent receives declined; the requester can then open a ConsentRequest explicitly. Consents expire with their response and stay limited to their action, session and scope.
4. **Category.** BLOCKING: the reduction policy and the trigger of the consent path are not fixed.

## D13 — 2026-10-02T17:42Z — BLOCKING — Handoff, references and evidence

1. **Quotations.** §14.7: « a granted consent whose `action` is `handoff` and whose scope names this Handoff's target ». §14.7: « a binding-specific target reference otherwise ». §16.2: « An implementation that cannot produce such an artefact MUST represent the level as unevidenced, and a counterparty MUST be free to treat an unevidenced assertion as absent. » §14.7: « `authorized_scope` (subset of authority levels of Section 16 that the handing Agent carries into the target ».
2. **Readings.** Consent of the emitter, of the recipient, or of both; a human or workflow reference in a new field or in the binding; represent an authority without evidence on the wire, or refuse to transfer it.
3. **Choice before code.** A Handoff is emitted only if the peer has granted this transfer and the emitter holds INTRODUCE (or its local per-instance decision). The recipient requires the consent it granted itself; an authorisation received from the emitter does not authorise transferring the recipient. protocol_ref remains the protocol reference; human and workflow use a binding table outside the message, without adding a field the schema forbids. Without a verifiable artefact, authorized_scope stays empty; the local evidence state is explicitly unevidenced. Levels added deliberately require a provider of verifiable evidence. requires_principal_presence is true by default. The in-memory target receives the values retained until_handoff; no negotiation action is executed.
4. **Category.** BLOCKING. `open-problems.md`, cited in §14.5 about the identity of the receiving system and the duration of the transfer, is missing for a richer consent; the minimal binding does not claim to provide one.

## D14 — 2026-10-02T17:42Z — DEFAULT — Projection, discovery and retention

1. **Quotations.** §12.2: « Exact APIs are not specified in 0.1. » §11.4: « Agents SHOULD minimise projections while preserving sufficient retrieval quality. » §10.7: « an implementation that cannot discharge any retention mode MUST omit the field rather than state one it will ignore ».
2. **Readings.** Automatic derivations or attributes supplied explicitly; retention kept in the audit trail, or values erased; delayed or immediate withdrawal.
3. **Choice before code.** A local provider with immediate withdrawal (published latency 0), matching by token intersection, no bulk export. Projections take only keys whose policy is explicitly public or discovery (or network within the authorised domain), without automatic coarsening. The profile's retrieval fields go into an internal projection extension, whose departure from the closed schema is reported; demonstrations that conform to the schemas use the core fields. The disclosure API omits retention by default in the laboratory, which archives full traces; it accepts unrestricted. session_only and until_handoff are admitted only if the binding is configured without a value log and really purges its caches on close or transfer. No promise is made to purge the JavaScript runtime or copies kept by an outside application.
4. **Category.** DEFAULT: deployment options recommended, not fixed. `alternatives.md` and `rationale.md` (§§11.4, 12.4) are missing to choose the best granularity and hierarchies; no general performance is claimed. `rationale.md` (§10.7) is missing for the justification of the retention obligations, but the omission rule is enough for our laboratory binding.

## D15 — 2026-10-03T08:50Z — BLOCKING — Trust branches and disclosure conditions

1. **Quotations.** §10.5: « A policy SHOULD be able to depend on properties of the counterparty, such as its trust level, verified attributes or membership ». §14.4: « `granted_if_reciprocal` means the value will be released once the requester has released the same attribute. » §20: « as opaque, binding-specific references ».
2. **Readings.** Precedence to the most permissive branch, the most restrictive, the first branch, or an unambiguous configuration; a credential declared or verified; reciprocity as a systematic condition or a local option.
3. **Choice before wiring into the engine.** Trust properties are supplied by the binding, never self-declared by the peer. A single applicable branch; none or several yield never (closed). The application may configure a reciprocal condition or a list of credentials and supply an external verifier; these conditions never replace surface, depth, authority and gate. If both disclosures are conditional, the initiator is the one allowed to go first, unless refused locally and explicitly. No notion of an authentic credential is simulated by the mere presence of a string.
4. **Category.** BLOCKING. Method note: the helper `policyOf` had already been written with the never fallback, without this entry beforehand; it was not yet connected to an Agent nor executed. This is a departure from the journal rule, reported here without backdating the entry. The decision is stated before its first use, and any result that depends on it will be identifiable. The dates of earlier entries are those of writing, to the minute; work resumed on 3 October UTC.

## D16 — 2026-10-03T08:50Z — BLOCKING — Contingencies and content of the Opportunity

1. **Quotations.** §14.6: « `structure` (profile-defined description of the candidate state transition; as non-binding as the Opportunity that carries it, and not an offer of the structure it names) ». §14.6: « the union of its own communicable contingencies and every contingency the responder stated in a `CompatibilityResponse` ». §14.6: « a dependency it **learned** — named by the peer in a claim or a disclosure — is already known to the peer and MUST be listed as named ».
2. **Readings.** Generate a commercial structure; reuse the purpose; treat every conditional_on claim as confirmation of a dependency; remember only the dependencies explicitly named.
3. **Choice before coding the engine.** Structure equal to the purpose of the open, a screening label for want of a profile template. Contingencies: a stable union, without duplicates, of the names explicitly mentioned under conditional_on and of the tokens in responses, even if the peer later omits a token (the text says every). Never resolve an outside dependency by a mere bilateral compatibility. On receiving an Opportunity, compare the two counts, the open keys and the visible contingencies, plus the structure and the identity statuses; no access to the other side's secret. The token undisclosed is a single indicator, never a count.
4. **Category.** BLOCKING: the form of the structure and the full concordance criterion are unspecified. The refusal to amend an Opportunity is explicit.

## D17 — 2026-10-03T08:50Z — DEFAULT — next.permitted and local acts

1. **Quotations.** §14.3: « `next` (`permitted`: subset of `{compatibility_request, disclosure_request, consent_request, handoff, close}`; `requires`: attribute keys whose disclosure would allow a `requires_disclosure` result to be resolved, MAY be empty) ». §14: « Every request-type object MUST be answered by exactly one response-type object or by `SessionClose` ».
2. **Readings.** An exhaustive list of accepted actions, a suggested path, or an authorisation replacing the check at the next message; the absence of an action forbids sending it.
3. **Choice before code.** next.permitted announces the categories the state permits, without guaranteeing a later authorisation per attribute; the rules are always checked again. close remains possible. The API refuses forbidden transitions locally before emission; if the peer sends them anyway, the binding closes unsupported. No message is invented to notify the peer of the local application's refusals.
4. **Category.** DEFAULT: no locking or commitment semantics of the list is given.

## D18 — 2026-10-03T09:00Z — BLOCKING — Acceptance under conditional PROBE

1. **Quotations.** §16.3: « On any request received, an Agent MUST decide in this order, stopping at the first row that applies ». §16.3: « For `PROBE` — an Agent asked to answer claims while its `PROBE` level is `approval_required` — no provisional response exists and none is added ». §16.1: « PROBE                 open sessions and answer compatibility claims ».
2. **Readings.** Accept the SessionOpen before the decision, then hold only the claims; hold the SessionOpen too, since the order covers every request.
3. **Choice before replacing the acceptance path.** Also hold the SessionOpen without response until the Principal has decided. The API can receive a local decision for this Open; it then accepts, or closes declined. The engine's first draft accepted an Open under conditional PROBE unless held explicitly; this rereading replaces it before any blind test. It is a reading decision, not something learned from the scenarios. Expiry of this wait closes the session without adding a claim result.
4. **Category.** BLOCKING: the general rule and the claim-specific explanation do not delimit acceptance explicitly.

## D19 — 2026-10-03T09:00Z — BLOCKING — New contingencies in the Opportunity

1. **Quotations.** §14.6: « the initiator cannot know the responder's undisclosed dependencies, so an Opportunity built from the initiator's view alone would misstate the responder's evaluation ». §14.6: « the responder, on receiving an `Opportunity` whose content does not match its own evaluation, MUST NOT act on it and MUST close the session with `reason: unspecified` ».
2. **Readings.** Exact equality of the list with what B knew before receipt; an obligation to include what B knows, with the possibility that A announces its own contingencies there for the first time.
3. **Choice before replacing the comparator.** B checks that all its communicable and learned contingencies are included, and accepts additional dependencies declared by A. Counts and keys are still compared exactly. The additions do not claim to describe B's secrets. The draft's first, strict comparator would have refused these additions; it is replaced before the scenarios are run, applying the asymmetry of §14.3. A known removal closes unspecified.
4. **Category.** BLOCKING: the text imposes a common result without a complete concordance protocol.

## D20 — 2026-10-03T09:09Z — DEFAULT — Exact result and economic scope of the profile

1. **Quotations.** §15.4: « A claim MAY be evaluated locally against `evaluation_only` values without exposing them. » §15.5: « A responder MAY replace a truthful `compatible` with `conditionally_compatible`, `unknown` or `declined` ». §14.3: « sending it asserts neither that the sender offers what it names nor that it would accept it ». Instance, opportunity_meaning: « a committed lead meeting the follower's floor exists as claimed ».
2. **Readings.** Every evaluation_only answer necessarily coarsened (which the text does not say); an exact compatible result permitted at the holder's discretion; a claim on the lead taken as an attestation that a lead exists.
3. **Choice before adding an option.** Keep D06 as the default, but expose an explicit local option to transmit the true result of the private evaluation, an option the co-investment demonstration uses where the predicate requires compatible. The budget still applies to the result actually transmitted. No private value is disclosed by this option. Even a demonstration that qualifies does not prove a lead is really committed: the protocol carries hypotheses, and the profile specifies neither an attestation that the lead exists nor its validation. The text of its economic promise is therefore too strong; I do not add missing infrastructure.
4. **Category.** DEFAULT for the coarsening choice; the insufficient scope of the evidence is a documentary limit, not a compensating rule invented here.

## D21 — 2026-10-03 09:13:45 UTC — BLOCKING — Adapting the blind steps

1. **Quotations.** README, Steps: « `hold: true` means the receiving side holds the request for a Principal decision and produces no response. » README, Setup: « `required_dimensions` (optional): the profile's minimum qualification coverage in force for that side. » §17.2: « Where the recomputed conditions hold, status, state and Opportunity advance together, before any further message is sent ».
2. **Readings.** Disable automatic transitions until the qualify and opportunity steps; read the steps as inspections or attempts after the automatic effects; hold as network latency or a pending local decision.
3. **Choice before coding the adapter.** Transitions stay automatic. qualify says whether a new transition took place; opportunity returns the copy A already produced, or the refusal to produce it, without re-emission. Spontaneous effects appear in the trace of the step that caused them. hold is a laboratory intervention explicitly requested, applied to the recipient; undelivered leaves the message in the queue without showing it to the recipient. Expiry advances the binding clock and also logs any side effects. Both Agents use core unless a profile is explicitly named; required_dimensions is an additional local restriction (D03). A report will be treated as a request for observation, never as an authority that modifies the protocol. No scenario has yet been read or run.
4. **Category.** BLOCKING: the neutral scenario API does not define the timing of local methods; this choice is fixed before reading them.

## Milestone before the blind pass — 2026-10-03T09:16:50.394323+00:00

Implementation judged complete; 26 local tests and strict compilation pass. The original manifest passes the supplied schema and the cross-checks. No scenario content has been read or run. Frozen digest: `363f91f3e08a17de7825ea90fd78c91d628f41f5fd2dcf04374b67df95d0e9f1`. This milestone records a procedure, not an interpretive decision.

## R01 — 2026-10-03 09:18:26 UTC — REPLAYED — Encoding of authority levels in the adapter

1. **Quotations.** §16.1: « Each level takes one of the values `true`, `false`, `approval_required` (a per-instance Principal decision is needed each time). » README, Setup: « `authority`: level -> `true` / `false` / `approval_required`. » In t01: `"PROBE": "true"` and `"INTRODUCE": "true"`.
2. **Readings.** JSON booleans; text values of a local enumeration; support for both at the laboratory's input. The specification does not fix the JSON of the local Standing Interest.
3. **Choice before correction.** Normalise exactly the strings true and false into booleans in the fixture adapter, leave approval_required unchanged, never use JavaScript's truthy conversion. The library is not relaxed. The runner will also record a configuration failure per scenario instead of interrupting the whole loop, so that any complete attempt keeps thirteen observations. The scenario identifier will be read from `scenario`, a name revealed by the same file, and from id if present.
4. **Category.** REPLAYED. The first launch failed while building A for t01, before SessionOpen, before any emission and before t02 to t13 were read. No scenario step was therefore completed. What t01 taught that the text had not fixed: the textual JSON representation of authority levels. The core is unchanged; the new pass will run t01 to t13 without interruption and without modification between cases. The earlier freeze and the error log are kept.

## R02 — 2026-10-03 09:21:36 UTC — REPLAYED — Handoff target in the grammar

1. **Quotations.** README, Steps: « `{"handoff": {"from", "target"}}` ». §14.7: « `target` (an object whose `kind` is `human`, `workflow` or `protocol`, with `protocol_ref` REQUIRED when `kind` is `protocol`) ». t09, step 6: `"target": "urn:example:negotiation"`.
2. **Readings.** The fixture's string is already a transmissible object (incorrect under §14.7); it must be converted into a protocol reference by the binding; it must be refused as an unspecified fixture.
3. **Choice before correction.** The adapter converts a string target into `{kind: "protocol", protocol_ref: target}`. A target that is already an object is left unchanged. The core still requires the normative object. Before the correction, its lookup had produced binding:undefined from the string, hence three local refusals and no Handoff in t09, even after consent on the right target.
4. **Category.** REPLAYED: a missing binding conversion, revealed by the concrete representation in t09, which the README did not document. First complete pass kept in RUNS/pass-1; nothing was changed between its thirteen cases. Replay all thirteen together after the correction.

## R03 — 2026-10-03 09:21:36 UTC — REPLAYED — An unjustified negative check on reveal_identity

1. **Quotations.** §10.6: « It MUST NOT appear in the scope of a `ConsentRequest` whose action is `disclose_attributes`, and a request whose scope names it under any other action MUST be answered `declined` ». §14.5: « Where the level is `approval_required`, or an attribute in scope carries the gate `principal_approval`, the Agent MUST answer `pending_principal_approval` until the Principal decides. » §14.5: « `scope` (list of attribute keys or, for `reveal_identity`, the identity attributes requested) ». t13: `"action": "reveal_identity", "scope": ["open_attribute"]`, with INTRODUCE approval_required.
2. **Readings.** Only identifying keys already catalogued may appear under reveal_identity; or the scope declares the attribute aimed at and follows the restrictions of its own policy, the chosen action requiring INTRODUCE. The text forbids identity under the wrong action; it does not state the converse « any uncatalogued key means a refusal of reveal_identity », and core has no complete catalogue.
3. **Choice before correction.** Remove the predicate `badReveal` added in the first draft. Keep in full the prohibition of a known identity under any other action, the depth, audience and policy checks, the INTRODUCE authority and the order of §16.3. The answer in t13 can then take the Principal path the text provides, without assuming that any attribute named open_attribute is a public identity. This is not imitating an expected outcome: none is supplied; the defect identified is the addition of a converse prohibition the text does not impose.
4. **Category.** REPLAYED: an excessive code check, revealed by t13, which had short-circuited pending_principal_approval and made the Principal's decision fail for want of an open request. **Additional methodological departure**: this negative check had not been journalled before it was first written. It is declared now and withdrawn, not backdated. The results of the first pass remain available. Replay the whole batch after this correction and R02.

## Close of the experiment — 2026-10-03T09:28:55.047536+00:00

The final pass t01 to t13 executed 89 steps and transmitted 103 objects, including 9 Opportunities and 1 Handoff. No expected outcome is available. Digest unchanged during the pass: `73346cb010115f1af8a61b25ce98c4a2792e59dd338abce211a4c4967c332867`. The 26 local tests, strict TypeScript checking and the manifest validation pass after the corrections. No code was modified after this pass. The thirteen report fields are absent from the files received; the reports apply the observations the README asks for. D15 and R03 remain two declared exceptions to the journal kept beforehand. This paragraph records results; it reconstructs no decision.

## Resumption at the request « continue » — 2026-10-03 09:38:38 UTC

The continuation adds a targeted audit of the delivered implementation. The seven experiments A01 to A07 were written after the scenarios had been read; they are therefore not new blind tests. They were run on the digest `73346cb010115f1af8a61b25ce98c4a2792e59dd338abce211a4c4967c332867`, without changing its code. The seven defects observed are kept in AUDIT/AVANT.json, the previous reports in RUNS/pass-2, and the complete delivery in RUNS/livraison-pre-audit.zip. The entries that follow are written before correction. They record defects of our code; they do not attribute them to new ambiguities of the protocol.

## R04 — 2026-10-03 09:38:38 UTC — REPLAYED — Private dependencies missed by the emission guard

1. **Quotations.** §14.3: « A request MUST NOT contain the requester's own private values; it asks whether the responder is compatible with a class. » §19.1: « The four names are **reserved claim keys**: a claim (Section 14.2) naming one of them is resolved against the corresponding list rather than against the Conditional Interest's conditions, which is what makes the bilateral use above reachable. »
2. **Finding and possibilities.** A01 emits the requester's private conditional_on list because privateFragment looked only at conditions. Checking only ordinary conditions is an oversight; the four lists are local attributes too.
3. **Correction decided before code.** Include conditional_on, provides, requires and excludes in the same D10 guard, with their own policy and the same equality rules. Do not claim that this guard settles the provenance of transformed values or derived fragments: that limit remains.
4. **Category.** REPLAYED. No tNN had tested this emission by the holder; A01 shows the missed data branch. The text already gave the rule. Replay A01, then the thirteen cases, without modifying their fixtures.

## R05 — 2026-10-03 09:38:38 UTC — REPLAYED — Identity confirmation after INTRODUCE was refused

1. **Quotations.** §10.6: « because `compatible` to `principal_identity equals X` confirms the identity without any `DisclosureResponse` carrying it ». §16.3, authority row: « The authority level the action requires is `false` | `declined` — a refusal, never `unauthorized` (Sections 14.5, 18) ». §16.3: « Consent opens a limited possibility; it does not waive any other row. »
2. **Finding and possibilities.** A02 obtains compatible after the holder has set INTRODUCE to false, because the engine only rechecked PROBE and the earlier consent. The confirmation is the same identity disclosure as the one already protected in DisclosureResponse.
3. **Correction decided before code.** The identity claim path also requires INTRODUCE to be other than false at the time of the answer. Keep the required reveal_identity consent; no new status and no justification transmitted.
4. **Category.** REPLAYED. A02, an additional audit, reveals an omitted check; neither the text nor the blind scenarios supplied a new right to continue after revocation.

## R06 — 2026-10-03 09:38:38 UTC — REPLAYED — Deferred answer after expiry without an intermediate tick

1. **Quotations.** §14: « A responder that cannot obtain a decision, or whose condition is not satisfied, before `expires_at` MUST send a terminal `declined` or a `SessionClose`. » §16.3: « Session closed, message expired, or context invalid (unknown session, malformed object) | No new effect; operational outcome at the transport and session layer (Section 15.3) ».
2. **Finding and possibilities.** A03 delays the timer, then delivers a credential after the deadline: the engine still sends the value. Relying only on tick is not enough when a condition resumes a computation already held.
3. **Correction decided before code.** Recheck the end of the session and the request's deadline on entry to every deferred-answer routine. Past the deadline, no value and no granted consent; close expired. The silent PROBE exception is still handled by tick; no compatibility result is invented on expiry. A timer run late cannot go back in time: the correction prevents the late disclosure; it does not claim to have sent a close before a timer that did not run.
4. **Category.** REPLAYED. A03 reveals an undue dependency on the scheduler, absent from the initial test model. The text suffices to forbid the late value.

## R07 — 2026-10-03 09:38:38 UTC — REPLAYED — State mutated before an emission was validated

1. **Quotations.** §14.4: « `DisclosureRequest` required fields: `request_id`, `attribute`, `purpose` ». §16.3: « Session closed, message expired, or context invalid (unknown session, malformed object) | No new effect; operational outcome at the transport and session layer (Section 15.3) ».
2. **Finding and possibilities.** A04 calls the API without purpose: no object is sent, but the Agent stays in DISCLOSURE_PENDING. The same validation and mutation order could affect other local constructors.
3. **Correction decided before code.** Validate the constructed object before inserting it into the pending requests, before recording a new session, and before marking a Handoff as done. A local refusal leaves the phase and the existing requests intact. The reservation of an internal identifier is not undone.
4. **Category.** REPLAYED. A04 is a calling-error case absent from the corpus, not an ambiguity of the state machine.

## R08 — 2026-10-03 09:38:38 UTC — REPLAYED — Retention not kept in copies and hypotheses

1. **Quotations.** §10.7: « A requester MUST NOT state a retention it is not able to discharge ». §14.4: « what any stated retention covers — copies, caches, derivations — is what the statement covers under Section 10.7 ».
2. **Finding and possibilities.** A05 disables the logging of DisclosureResponse values, asks for session_only, then copies the value into a hypothesis. The disclosure caches are purged, but the copy survives in the claims log and the requests. Purging that one cache is therefore not enough. Alternatives: complete tracking of provenance and erasure of every derivation, or not promising these two modes.
3. **Correction decided before code.** For this binding, refuse session_only and until_handoff locally, whatever retainsValues is. Support omitting retention, and unrestricted; recipients can still interpret the three tokens of the closed vocabulary. Withdraw the documented promise of support for the two purge modes. This is the restriction §10.7 explicitly permits, not an added retention mode.
4. **Category.** REPLAYED. A05 establishes a capability announced but not delivered by our code. The absence of rationale.md is not the cause: the normative sentence already covers copies.

## R09 — 2026-10-03 09:38:38 UTC — REPLAYED — An outside result contradicting a known answer

1. **Quotations.** §15.5: « A responder MUST NOT answer `compatible` where its values make the claim false, and MUST NOT answer `incompatible` where its values make the claim true. » §15.5: « These are the only permitted deviations from the truthful answer ».
2. **Finding and possibilities.** A06 injects an evaluator returning compatible where equals contradicts the local value; the engine emits an Opportunity. Trusting the callback blindly bypasses the deterministic guard.
3. **Correction decided before code.** Where the base evaluator can answer compatible or incompatible, limit the callback's proposed result to the deviations listed in §15.5; otherwise replace the invalid proposal by declined and log the callback's fault locally. A result outside the vocabulary is refused too. Where the core cannot resolve a domain predicate, the callback remains trusted profile code, not a free model result certified by the engine.
4. **Category.** REPLAYED. A06 reveals a code bypass absent from the scenarios; no new rule is inferred from an expected outcome.

## R10 — 2026-10-03 09:38:38 UTC — REPLAYED — Discovery query and the provider boundary

1. **Quotations.** §13, Stage 2: « The Agent submits a query projection and receives candidate references (Section 12). » §24.11: « A provider sees every projection and query it serves. Implementations SHOULD assume a curious provider, MUST keep every attribute of surface `session` or `local` off providers, MUST keep `network` attributes off providers outside the trust domain ».
2. **Finding and possibilities.** A07 passes an evaluation_only attribute to query without refusal. Moreover, the class combined client and index and kept Agent references: it did not properly represent a separate curious provider. Adding a check after hand-over to the provider would not be enough at that boundary.
3. **Correction decided before code.** Separate the local adapter (which consults policy and authority) from the in-memory index (which receives only reduced projections copied as JSON, references and opaque endpoints). Apply the content checks to queries before they are handed to the index. A query receives the mandatory projection metadata, with a fixed five-minute deadline like the binding's requests (D09), never copied from a private validity value. Keep the facade methods for callers, immediate withdrawal and the revocation callbacks on the local side.
4. **Category.** REPLAYED. A07 reveals an omitted content check, and reviewing its path reveals the wrong simulated boundary. The content restrictions were already explicit; the client and index separation is a realisation chosen before correction, without changing the GIDP objects.

## Milestone before the third complete pass — 2026-10-03T09:50:05.981975+00:00

R04 to R10 applied; the 26 initial tests, 15 audit regression tests and strict TypeScript compilation pass. The co-investment demonstration reaches the Handoff. The unchanged manifest has just passed its schema and the cross-checks again. The seven before-and-after experiments separate the defects of our code from documentary gaps. The implementation is judged complete for this scope and frozen at `b930f96f9c807392b71607910b334d90ad1a259c44d602078d0ac9467ba6b8f1` before replaying t01 to t13 in a single process, with no intermediate modification. This third pass is a re-execution after knowledge of the corpus, not a new independent blind experiment.

## Editorial check of the quotations — 2026-10-05T07:10:12.994283+00:00

The final check of the quotations, with no code change, finds two transcription departures: D09 uses an explicitly marked ellipsis; D16 begins its extract with a lower-case letter instead of the text's capital. The original entries are kept so as not to modify the journal retroactively. The exact sentences are:

- D09, §14: « Every transmitted object MUST carry `type`, `version` (`"gidp/0.1"` — the token is the protocol's acronym in lower case; its choice is discussed in `rationale.md`), `session_id` (`DiscoveryProjection` excepted; in `SessionOpen` the value is the proposed identifier) and `expires_at`. »
- D16, §14.6: « A dependency it **learned** — named by the peer in a claim or a disclosure — is already known to the peer and MUST be listed as named. »

This correction does not claim to make the initial transcriptions exact after the fact; it changes neither a choice nor a result. The other quoted extracts in the Quotations sections are found in the documents supplied, normalising only line breaks.

## Close of the continuation — 2026-10-05T07:10:12.994283+00:00

The seven defects of our own code are corrected, after R04 to R10 were entered beforehand. The 26 initial tests and the 15 audit tests pass; the raw log of the npm test command is kept in TESTS.txt. The manifest validation, strict compilation and the co-investment demonstration had passed before the freeze. The third complete pass, run on 2026-10-03T09:50:28.415Z, keeps the same digest before and after: `b930f96f9c807392b71607910b334d90ad1a259c44d602078d0ac9467ba6b8f1`. It counts 89 steps, 103 messages, 9 Opportunities, 1 Handoff, with no schema or adapter error. All traces are identical to those of the second pass, apart from the digest. The implementation's code has not changed since this pass; only the folder's documents were finalised afterwards. The two earlier exceptions D15 and R03 and the quotation corrections above remain visible. No expected outcome and no outside document were consulted.
