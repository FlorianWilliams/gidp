# Implementation status

This page records the known implementations of GIDP 0.1 and of the 0.2 draft, in the spirit of
RFC 7942: what exists, who wrote it, how far it goes, and what it showed
about the specification. It is not an endorsement and not a conformance
certificate. Implementers are invited to add theirs.

## Reference implementation (Python)

Location: `impl/` in this repository. Licence: Apache 2.0.
Author: the specification's author.

Coverage: the bilateral core (every transmitted object, the session state
machine of Section 17.2, the disclosure engine, consents, the Opportunity
and the Handoff), plus discovery projections, the dependency primitives,
an A2A binding, four worked domains, a probing attack and four limit cases. It tests the
specification and has no authority over it: where the two disagree, the
disagreement is logged in `impl/SPEC-ISSUES.md` and the text is fixed.

## Independent clean-room implementation (TypeScript), October 2026

Implementer: a large language model (GPT-6 Astra Max), run in a fresh
session with no access to the reference code, to the companion documents
or to any outside source, under an evaluation protocol designed to make
silent invention visible. Location: `impl-ts/` on the `0.2-dev` branch,
with its decision journal, since December 2026. Licence: Apache 2.0.

Given: the specification, the exported schemas, the profile manifest
format and one profile instance (co-investment), and a set of thirteen
conformance scenarios stripped of their expected outcomes. Required: an
implementation of the bilateral core configured by that profile; a
journal in which every choice the text did not determine was recorded,
with the passage that failed to determine it, before the code that made
the choice; then a single run of the blind scenarios, with any correction
made after seeing them journalled separately. The journal declares two
exceptions to the rule of recording before coding: one choice was coded
before its entry was written, though before it was used, and one check
was written without an entry and withdrawn after the blind run exposed it.

Results, compared afterwards with the full scenarios:

- The blind run met 77 of 80 expected outcomes, and 79 after its
  journalled corrections. None of the misses was a misreading of the
  specification: two came from defects in the scenarios, one from a
  scenario expecting more than the text requires.
- The journal recorded 21 decisions the text left open. Most are
  legitimate implementer choices (storage, clocks, binding conventions);
  seven are gaps in the specification and are recorded for 0.2 in
  `spec/open-problems.md`.
- Unprompted, the implementer arrived at the qualification rule the 0.2
  session-model draft adopts (the initiator's transition gated on the
  responder's last reported status) without having seen the draft.
- Its audit of its own code also found two defects in this reference
  implementation, which the text already forbade, and one in the exported
  schemas. All three are corrected in this release (`impl/SPEC-ISSUES.md`,
  E-01, E-02, E-09).

What this did not show in October: that two implementations interoperate
on the wire, since the second was run against the scenarios and not
against the first.

## The two implementations against each other, December 2026

The harness in `interop/` plays every corpus scenario, and three sessions
under the co-investment profile, between two peer processes: side A by one
implementation and side B by the other, in all four pairings, over JSON
only, each object validated against the exported schemas. The harness, the
adapter around the reference and the TypeScript peer were written by a
language model. The TypeScript engine was changed where its README
declares: it reads a value's shape and a joint predicate from the
manifest and no longer contains code for one profile (E-20), treats an
unevidenced Handoff level as absent (E-16), applies the 0.2
supersession of an expired claim, declines a point predicate asked off
its declared candidates (E-24), and supports the 0.2 desired claims
(E-25).

- 60 of 60 pairings passed on the 0.1 scenarios, 8 of 8 on the two
  scenarios of the 0.2 session-model draft, and 20 of 20 under the
  co-investment profile, one scenario spending its budget and one asking
  about the lead floor. Three exploration verticals (executive
  succession, recruiting, B2B procurement) add ten scenarios, 40 of 40.
- The first run found two defects in this reference implementation
  (identifiers repeated across the two sides of a session; no way to
  declare a profile on the wire), both corrected; two scenarios whose
  expectations depended on delivery order or on how qualification is
  triggered, both repaired; a profile budget enforced by one implementation
  only, which the profile format could not let both enforce, corrected in
  the format and the reference; a profile whose meaning on a scalar
  requirement was left to code, now declared in the manifest; a Handoff
  that could not mark a level as unevidenced, now decided for 0.2; an
  `incompatible` transition the reference left to its caller, since
  taken by the reference; and a
  session expiry that 0.1 names without a field. The exploration
  verticals found two defects, one in each implementation, both
  corrected, and three questions for the profile format: declared
candidates answer the first, desired claims the second, and the third is
out of scope for 0.2. Details:
  `impl/SPEC-ISSUES.md`, E-13 to E-26.

What this does not show: that the specification is complete, that the
budgets of Section 24.3 agree between implementations beyond the one
exhaustion scenario played, or that a model-written implementation substitutes for
a human one. The second implementation and every review so far come from
language models. The next step is the same test with an implementation
written by a person.

The conformance scenarios, their blind variant and the profile format are
developed on the 0.2 branch of this repository (`0.2-dev`).
