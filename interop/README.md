# Two implementations on one wire

This directory plays GIDP sessions between the reference implementation
(`impl/`, Python) and the clean-room implementation (`impl-ts/`,
TypeScript). Each side runs behind the same line protocol; the harness
carries JSON wire objects from one to the other, validates each against
`impl/schema/`, and checks the scenario's expectations on what crossed the
wire and on each side's own report of its state. No object of one
implementation is ever handed to the other.

The harness, the reference adapter and the TypeScript peer were written by
a language model.

## Run

From the repository root, with the reference installed as in
`impl/README.md` (its `dev` extra provides `jsonschema`) and Node.js 22.16
or later:

```sh
python interop/run.py                       # every scenario, four pairings
python interop/run.py --pair py-ts          # A = reference, B = TypeScript
python interop/run.py --scenario co-invest  # scenarios whose file name contains this
python interop/run.py --verbose             # print every transcript
```

The pairings are `py-py`, `py-ts`, `ts-py` and `ts-ts`, side A first. The
same-implementation pairings are controls: a scenario that fails in
`py-py` but passes in the reference's own corpus test points at the
adapter, not at the protocol.

## What is played

- `conformance/scenarios/`: the conformance corpus, read with the grammar
  of `conformance/README.md`. Scenarios 14 and 15 test the 0.2
  session-model draft; the TypeScript implementation is written to 0.1, and
  the harness reports them separately.
- `interop/scenarios/`: sessions declared under a profile (the
  co-investment profile and the three exploration verticals), in the same
  grammar plus a top-level `profile` field, the profile id declared in
  SessionOpen, and `roles`, the side each of A and B takes under it
  (E-20). A side's `hierarchies` place its own values in its Standing
  Interest (Section 14.2). The harness derives from the manifest the
  hypothesis space each budget is computed against (`profiles/FORMAT.md`,
  E-18) and hands it to the TypeScript peer, whose engine takes it as an
  argument; the reference reads the manifest itself.

A request the scenario does not mark `hold` is approved at once by the
receiving Principal, the corpus convention for `approval_required`.

## Last run (10 December 2026)

| Scenarios | Pairings passed |
|---|---|
| Corpus, 0.1 (15 scenarios × 4) | 60 of 60 |
| Corpus, 0.2 draft (2 × 4) | 8 of 8 |
| Co-investment profile, the reference vertical (5 × 4) | 20 of 20 |
| Executive succession, exploration (2 × 4) | 8 of 8 |
| Recruiting, exploration (5 × 4) | 20 of 20 |
| B2B procurement, exploration (3 × 4) | 12 of 12 |

Scenario 09 failed with the reference as A until E-16 was corrected: the
reference sends `authorized_scope: [NEGOTIATE_NONBINDING]` with no
evidence, and the TypeScript recipient closed the session `unsupported`.
Both recipients now treat the level as absent and report it in
`ignored_scope`, which the harness checks. Scenario 14 failed wherever
the TypeScript engine played a side until it applied the 0.2 supersession
of an expired claim; the harness now also expires the held question on
the responder's side, without moving either clock. Findings of this run:
E-13 to E-21. The
fourth profile scenario spends the budget on `ticket_eur`; both
implementations decline the same question (E-18). The fifth asks each
side about the lead, a floor for the follower and a fact for the round
(E-20). The fourth recruiting scenario asks the salary predicate at an
amount its manifest does not declare; both implementations decline it,
then answer a declared one (E-24). The fifth opens with the 0.2
`desired_claims` feature: a desired skill the candidate lacks is answered
`incompatible`, the session still qualifies, and both implementations
report the tally in the Opportunity (E-25).

## Line protocol

One JSON object per line on the peer's standard input, one reply per line
on its standard output. Every reply carries `ok`, `out` (the wire objects
the peer emitted, in order) and `notes` (local events, not transmitted);
a refused command carries `refused` and emits nothing.

| Command | Meaning |
|---|---|
| `init` `{role, setup, profile?, profile_role?, hypothesis_model?}` | Build the Agent from a corpus `setup` entry; `profile` is a manifest, `profile_role` the side the Agent takes under it, `hypothesis_model` the space the harness derived from both. |
| `open` `{purpose, max_depth, profile_id, name}` | Side A opens. |
| `ask` `{claims}` / `request_disclosure` `{attribute, purpose}` / `request_consent` `{action, scope}` | Send a request; the reply carries its `request_id`. |
| `receive` `{message, hold?}` | Deliver a wire object; `hold` asks the receiver to hold a request for its Principal. |
| `held` `{request_id}` / `approve` `{request_id, granted}` | Whether a received request is held; the Principal's decision on it. |
| `principal_answers` `{granted}` | The Principal answers the outstanding consent. |
| `release` `{request_id}` | Answer a held disclosure request. |
| `expire` `{request_id}` | The request's deadline passes with no terminal response. |
| `set_authority` `{level, value}` | The Principal changes a delegation; nothing is sent. |
| `qualify` | Re-evaluate qualification; the reply carries `qualified`. |
| `observe` | The side's `state`, `status`, `qualified` and `opportunities_emitted`. |
| `opportunity` | The Opportunity this side would build, not sent. |
| `handoff` `{target}` | Emit a Handoff. |

## Duties the adapters take

The reference is a library whose caller routes each message and records
responses on both sides; `peers.py` is that caller. Where the reference
leaves a duty to its caller, the adapter takes it, and the choices are
listed in the module docstring: the initiator emits its Opportunity on
qualification, with `structure` set to the purpose; a refused incoming
object closes the session `unsupported`; objects after a close are
discarded. A session that reaches `incompatible` was closed by the
adapter until E-19; the reference Agent now closes it and returns the
SessionClose the requester sends.

The TypeScript peer (`impl-ts/interop/peer.ts`) uses the system clock, and
under a profile with joint predicates it is deployed with coarsening off
(E-18).
