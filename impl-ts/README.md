# GIDP 0.1: a clean-room implementation in TypeScript

This directory holds a second implementation of GIDP 0.1, written
independently of the reference implementation in `impl/`. It is published
so that the protocol can be tested between two implementations, and so
that the record of how it was written can be checked.

## Provenance

**The engine was written by a language model** (GPT-6 Astra Max), in
October 2026, in a fresh session with no access to the reference code, to
the companion documents or to any outside source. It was given the
specification, the exported schemas, the profile format, the co-investment
profile and thirteen conformance scenarios stripped of their expected
outcomes. It was required to record, in a journal, every choice the text
did not determine, with the passage that failed to determine it, before
writing the code that made the choice; then to run the blind scenarios
once. The journal is [`DECISIONS.md`](DECISIONS.md). It declares two
exceptions to the rule of recording before coding (D15, R03).

What happened next is in `impl/SPEC-ISSUES.md`: E-01 to E-12 for what the
evaluation found in October, E-13 to E-21 for what running the two
implementations against each other found in December 2026.

**Changed since, by a language model, and declared here:**

- schema and profile paths, in `src/schema.ts`, `src/validate-profile.ts`
  and `tests/demo.ts`, so that the engine reads `impl/schema/` and
  `profiles/` instead of the copies it was given in October (the schemas
  have since been corrected, E-09; every test passes against both);
- the blind runner (`src/run-blind.ts`): its report text translated into
  English, and it now runs every blind scenario present instead of
  thirteen;
- `conformance/run-corpus.ts`, an interpreter for the corpus with its
  expectations, written from `conformance/README.md` without reading the
  reference's interpreter;
- `interop/peer.ts`, which drives the engine over a line protocol for the
  cross-implementation harness in `../interop/`;
- the English translation of the journal: the original was written in
  French; identifiers, timestamps and quotations of the specification are
  unchanged;
- E-20, in `src/evaluate.ts`, `src/agent.ts` and `src/types.ts`: the
  engine read the co-investment lead as a floor in code written for that
  profile alone. It now reads the attribute's `shape` from the manifest
  and the agent's side under the profile (`profileRole`), as the profile
  format requires; `tests/demo.ts` gives each side its role;
- the rest of the code written for the co-investment profile, in
  `src/agent.ts`, `src/evaluate.ts` and `src/types.ts`: a joint predicate
  is checked from its declared wire form (key, operator, `point`,
  `satisfied_when`) instead of by its name, a `compatible_with` claim on
  such a key is answered as a point test, and the geography hierarchy
  comes from the Standing Interest (Section 14.2) instead of a list in the
  engine; `tests/demo.ts` gives its fixtures that hierarchy. A test checks
  that renaming the profile and its predicate changes nothing on the wire;
- the 0.2 session-model draft, in `src/agent.ts`: the sender of a claim
  whose request expired unanswered may supersede it; one test;
- the lattice check, in `src/evaluate.ts` and `src/types.ts`: it read the
  0.1 lattice, bands whose bounds both fall on multiples of the width, and
  ignored declared edges. It now applies the profile format's cells, a
  band being a union of whole cells for a width or for declared edges and
  a point lying on an edge (E-23); one test. The co-investment demo and
  the renaming test now ask on the manifest's edges;
- E-16, in `src/agent.ts` and `src/types.ts`: a received Handoff whose
  `authorized_scope` could not be verified closed the session
  `unsupported` (D13). Following the 0.2 draft, a carried level now counts
  only if the reference given for it in the Handoff's `evidence` verifies
  (`verifyEvidence`); any other level is treated as absent, the Handoff
  stands, and the recipient closes the handed-off session `completed`
  with the ignored levels in `ignored_scope`. The emitter puts the
  reference of each level it carries in `evidence`. The option
  `acceptUnevidenced` is removed. One test added to `tests/unit.ts`.
- E-24, in `src/evaluate.ts`, `src/agent.ts` and `src/types.ts`: a point
  predicate's wire form may declare `candidates`. The engine declines the
  predicate's claim at any other amount before evaluating it
  (`candidate`); one test added to `tests/unit.ts`.
- E-25, in `src/agent.ts`, `src/types.ts` and `interop/peer.ts`: the 0.2
  `desired_claims` feature. A claim marked `desired` is refused outside the
  feature, is left out of the entry conditions and of the incompatible
  status, and is tallied per role in the Opportunity's `desired`. The
  harness peer passes the features a scenario opens with. One test added
  to `tests/unit.ts`, over every held set and every split of four skills.
- the wire token, in `src/agent.ts`, `src/types.ts`, `src/provider.ts`
  and one fixture of `tests/unit.ts`: every object the engine emits now
  carries `gidp/0.2`, the token of the 0.2 draft, and the built-in `core`
  profile binds to it. The harness in `../interop/` checks every message
  against the token stated in Section 14 of the draft.
- the corrections that follow the review of the 0.2 draft
  (`impl/SPEC-ISSUES.md`, R-01 to R-27). In `src/budget.ts`,
  `src/agent.ts` and `interop/peer.ts`: a budgeted value that is missing
  or outside the declared model raises `ConfigurationError` when a session
  is opened or a SessionOpen received, before anything is sent, instead of
  a `declined` mid-session (R-04); the harness peer reports it as a
  configuration error. In `src/agent.ts`: a claim on a `never` attribute is
  answered as a claim on an attribute not held, and the §10.3 test of
  `tests/unit.ts` now expects `unknown` (R-10). In `src/evaluate.ts`:
  under `bounds_exclusive`, a held point and the floor or ceiling its shape
  makes of it keep the point (R-02); `equals` is compatible on equal
  values, unknown when either side is a set or range or the two values are
  related in the hierarchy, incompatible otherwise (R-13);
  `principal_name` and `organisation_name` are identifying in the core
  (R-12); and `privateFragment` takes the claim's key and refuses a value
  the agent holds for that key as `local` or gated, whole or as a pinned
  point, as the reference does (R-15). Each is tested from the reference's
  suite, against the same oracle, through `impl/tests/support/`.
- R-22, in `src/budget.ts` and `src/agent.ts`: the ledger is told the
  value held. A superseding version keeps the interest's id and the
  ledger; where the value is no longer among the surviving hypotheses,
  they restart from the whole space and what they revealed stays spent,
  instead of a `ConfigurationError` mid-session. Tested from the
  reference's suite (`impl/tests/test_supersession.py`) through
  `impl/tests/support/ts_supersession.ts`.

Apart from those, nothing in `src/` other than the blind runner, and
nothing in `tests/` other than the tests and fixture named above and
the fixtures and amounts of `tests/demo.ts`, was changed.

## Run

Node.js 22.16 or later; no runtime dependency and no network.

```sh
npm test                 # 26 tests written from the text, 4 added since, 15 written after the audit
npm run corpus           # the conformance corpus, with its expectations
npm run demo             # one co-investment session to a Handoff
npm run validate-profile # the co-investment manifest against its schema
npm run blind -- ../conformance/scenarios-blind /tmp/blind-reports
```

Type checking: `tsc -p tsconfig.json` with TypeScript 5.9 and the Node
types (`npm install --no-save typescript@5.9 @types/node@22`).

To run the two implementations against each other, see `../interop/`.

## Results

| Run | Result |
|---|---|
| Unit and audit tests | 45 of 45 |
| Corpus, 0.1 scenarios (`npm run corpus`) | 15 of 15 |
| Corpus, scenarios of the 0.2 session-model draft | 2 of 2 |
| Blind run, October 2026, compared afterwards with the full corpus | 77 of 80 expected outcomes, 79 after journalled corrections; the misses were corpus defects |
| Against the reference over JSON (`../interop/`) | see `impl/SPEC-ISSUES.md`, E-13 to E-21 |

## Layout

- `src/types.ts`: transmitted objects and the local Standing Interest
  (Section 14; D01, D02).
- `src/schema.ts`: offline validation against the exported schemas, plus
  the constraints the text adds (Sections 14, 26). It covers the keywords
  those schemas use, not all of JSON Schema 2020-12.
- `src/evaluate.ts`: operators, hierarchies, surfaces and coarsening
  (Sections 10, 14.2, 15.5; D05, D06).
- `src/agent.ts`: states, requests, disclosures, consents, Opportunity,
  Handoff (Sections 13 to 18; D11 to D19).
- `src/budget.ts`: a durable information ledger shared per Standing
  Interest (Section 24.3; D07, D08).
- `src/memory.ts`: an in-memory link with explicit delivery order, and an
  audit trail that separates local observations from transmitted objects.
- `src/provider.ts`: a local discovery provider and a separate index that
  receives only JSON projections and opaque references (Sections 11, 12,
  24.11; R10).
- `tests/unit.ts`: tests written from the text before the scenarios were
  read. `tests/audit.ts`: regression tests written after them (R04 to R10).
  `tests/demo.ts`: a co-investment session with a declared public
  hypothesis model, consent and Handoff.

## Conventions and limits

These are the engine's own choices; none is a default of GIDP.

- Authority levels left unset are `false`. The blind runner injected an
  explicit laboratory preset because the scenario grammar of the time
  announced a default the specification does not state (D02); the corpus
  interpreter does not, following the corpus convention.
- Under `approval_required`, every request is held for the Principal,
  SessionOpen included (D18).
- A `compatible` answer on an `evaluation_only` attribute is coarsened to
  `conditionally_compatible` by default (D06). This predates the rule of
  `profiles/FORMAT.md` that a coarsened answer never satisfies a joint
  predicate; under a profile with joint predicates the engine has to be
  configured with `coarsenEvaluationOnly: false`, as the demo is (E-18).
- `ticket_meets` is encoded as `ticket_eur compatible_with <amount>`,
  answered `compatible` to the same amount in both directions (D04). The
  profile format later adopted this encoding (E-11).
- A budgeted claim is answered only against a public, finite hypothesis
  model supplied by the deployment; without one it is declined (D07). The
  bound holds only for that model, per attribute, and for a ledger shared
  by every copy of the interest. It does not bound correlations between
  attributes, timing channels, outside data or a compromised Agent.
- A Handoff level whose evidence cannot be verified is treated as absent
  and reported in `ignored_scope`; the engine was given no verifier, so it
  treats every level as absent. Before E-16 it closed such a session
  `unsupported` (D13).
- `retention` `session_only` and `until_handoff` are refused locally: this
  binding cannot erase every copy and derivation (R08).
- No production deployment, cryptographic guarantee or conformance
  certificate is claimed.

## Audit

After the blind run, the implementer was asked to audit its own code. Seven
defects were reproduced and fixed; in each case the specification already
forbade the behaviour, so none counts as an ambiguity of the protocol. The
decisions are R04 to R10 in the journal, written before the fix.

| Case | Before | After | Text that sufficed |
|---|---|---|---|
| R04 | A hypothesis could carry the requester's own private `conditional_on` list. | Refused before emission; the guard covers the four reserved lists. | 14.3, 19.1 |
| R05 | An earlier consent still confirmed an identity after INTRODUCE was set to `false`. | `declined`; the current authority is read. | 10.6, 16.3 |
| R06 | A credential arriving after the deadline released a value if the timer had not run. | No value; closed `expired` with `request_ref`. | 14, 16.3 |
| R07 | A request without `purpose` was refused but left the session in DISCLOSURE_PENDING. | State unchanged, nothing sent; the same validation order for open, consent, Handoff and close. | 14.4, 16.3 |
| R08 | `session_only` was accepted by a binding that cannot erase every copy. | Refused before transmission. | 10.7, 14.4 |
| R09 | A contradicting evaluation callback produced `compatible`, then an Opportunity. | Callback refused; `declined`; no Opportunity. | 15.5 |
| R10 | A query holding an `evaluation_only` value reached the provider's logic. | Checked before the boundary; the index receives reduced projections and opaque references. | 13, 24.11 |

The audit tests and every later run were written after the scenarios had
been read: they are not blind.

## Licence

Apache 2.0, as the rest of the code in this repository.
