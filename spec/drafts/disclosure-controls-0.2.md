# Disclosure controls (0.2 draft, revision 2)

Assembled into `spec/GIDP-0.2.md` (Sections 14, 17, 21.1, 24.3 and Appendix H). This draft stays as the record of the reasoning and of what was left out.

Status: draft for GIDP 0.2. Section 24.3 of GIDP 0.1.2 remains normative
until 0.2 is published. This draft collects what the reviews of the
published releases found in the two controls that section recommends, the
information budget and the granularity lattice, and proposes the rules 0.2
should state. It is the place where further findings about these controls
are recorded, so that they reach the specification together, in one
revision.

## What the reviews found

Every finding below was reproduced against the reference implementation
before it was fixed, and each has a regression test. The entries are in
`impl/SPEC-ISSUES.md`.

| Entry | Control | Finding | Where it was wrong |
|---|---|---|---|
| E-12 | budget | A number of bits with no hypothesis space or prior cannot be computed alike by two implementations | profile format |
| P-03 | lattice | A point question (`equals 45`) passed a check written for bands | implementation |
| P-04 | budget | "Under one bit" was one strategy's result; the guarantee is the budget | text |
| P-05 | lattice | Two inclusive bands sharing an edge isolate it; `equals` on a band confirms it | text and implementation |
| P-06 | budget | Candidates were simulated where the evaluator never reads the dependency primitives, so a zero-bit budget answered | implementation |
| P-07 | lattice | Integer cells leave gaps for decimals, which locate a value to one unit | text and implementation |
| P-08 | both | The measurement harness modelled the lattice instead of calling it | measurement |
| P-09 | lattice | `log2(range / width)` bounds resolution and was read as information | text |
| E-18 | budget | Enforced by one implementation only; under the co-investment manifest, three bits over a hundred equal cells refuse the joint predicate the profile requires | profile format and implementation |

None required a change to the wire.

E-18 is the only one found by running two implementations against each
other; it is treated in its own section below.

## The principle both controls rest on

A decision to answer or decline must depend only on the claims asked and
the answers already given, never on the value being protected
([KMN2005]; Section 24.3). The 0.1 text states it for the budget. Two
consequences are not stated, and P-06 and P-07 came from them.

**A configuration error is raised, never answered.** When a control cannot
apply to the value it guards (a decimal under an integer lattice, a value
outside a declared domain), any answer the Agent gives depends on that
value, a `declined` included. The reference implementation raises
`LatticeDomainError` on every claim in that case. The Agent fails before
the session can learn anything; the deployment is wrong, and says so.

This contradicts `profiles/FORMAT.md` as written, which tells an Agent
whose value lies outside a budget's domain to decline claims on that
attribute. A refusal that happens only when the value is out of range
tells the querent that it is. 0.2 should replace that sentence with the
rule above, or make the domain total (below).

**The decision procedure and the answer procedure must be the same
function.** A budget computes what each possible answer would reveal by
evaluating the claim against every candidate value. If that evaluation
differs from the one that produces the answer, in where it reads the
value, how it coarsens or which operator semantics it uses, the budget
measures something other than what is disclosed. P-06 is the instance.
The rule for 0.2: the budget's candidate evaluation is the responder's
own evaluation with the value substituted where it is read, for every
attribute the evaluator can read, the dependency primitives of Section
19.1 included.

## The lattice

**Cells.** A lattice of width `w` cuts an attribute into cells
`[k*w, (k+1)*w - 1]`, origin 0, over integers in the attribute's declared
unit. The profile declares the unit (cents, euros, people, days); an
attribute whose values are not integers in a declared unit cannot carry a
lattice. A decimal quantity is expressed in a finer integer unit
(cents for euros), which is the usual practice for money and costs
nothing.

**Admissible claims.** On a lattice attribute, the only admissible claim is
`overlaps` with a band made of whole cells: a lower bound that is a
multiple of `w` or absent, an upper bound one below a multiple of `w` or
absent, and at least one of the two present. Every other operator and
every other shape is declined. This is the rule the reference
implementation applies since P-05, and a property test checks it over
every question and every value of a small range: two values in the same
cell receive the same answers.

**Domain.** A profile declares the domain of every lattice attribute. 0.2
should make the domain total: the first and last cells are open-ended, so
that every integer falls in exactly one cell and no value can be outside
it. The question of what to do with an out-of-domain value then does not
arise.

**What the lattice bounds.** It bounds *resolution*: no sequence of
admissible claims distinguishes two values in the same cell. It does not
by itself bound *information*. If the possible values of an attribute are
spread unevenly over the cells, identifying a cell reveals more about the
values it holds alone (P-09: on the measured grid of 41 thresholds, the
last cell holds one, and one answer identifies it). The worst-case leak of
a lattice is `log2(N) - log2(m)` bits, where `N` is the number of possible
values and `m` the fewest any cell holds. It equals `log2(cells)` only when
every cell holds the same mass. 0.2 should state the bound in that form,
and a profile that relies on the lattice should declare a prior under
which the cells carry equal mass; the format's `uniform` prior over cells
does exactly that.

**Joint predicates.** A joint predicate (profile format, `wire`) asks
whether one candidate value suits both sides, and the candidate is a
point. Under the rule above a point is never admissible, so a profile
cannot today put a lattice on an attribute that a joint predicate tests.
Two ways out:

- *Points against ranges only.* When the protected value is a range (the
  manifest's `type: range`, such as an investable ticket), a point claim on
  a lattice edge tests whether the range reaches that edge, which is one
  cell of resolution on each bound. The lattice would admit a point on a
  multiple of `w` for `range` attributes and keep refusing it for scalar
  ones, where it confirms the value exactly. The rule depends on the
  declared type, never on the value, so it stays simulatable.
- *Cells as candidates.* The predicate asks whether both sides accept some
  value in a given cell. The semantics are coarser (two ranges that meet
  only inside one cell would qualify), and the predicate would no longer
  certify a single common amount.

This draft proposes the first. It keeps the predicate's meaning and needs
one sentence in the format.

## The budget

**Scope.** The budget applies to every attribute the evaluator can read,
under the substitution rule above. For the dependency primitives the
hypothesis space is a finite set of candidate lists that the profile
declares, in the same way it declares a numeric domain. The profile
format currently declares domains for numeric attributes only; 0.2 should
add an enumerated domain for list- and label-valued attributes.

**The guarantee.** The budget bounds, per attribute and per Standing
Interest, the worst-case reduction of the declared hypothesis space under
the declared prior. That is the statement 0.2 should make, and the only
number it should attach to the budget is the budget (P-04).
Results of a particular attack are measurements and belong in the
companion documents, labelled with the strategy that produced them.

**What it does not bound.** Correlations between attributes, timing,
knowledge the querent holds from elsewhere, and anything outside the
declared hypothesis space. The 0.1 text says so; 0.2 should keep it next to
the guarantee and not in a separate section.

**Persistence.** The 0.1 requirements stand unchanged: one ledger per
Standing Interest, surviving new sessions, restarts and replicas, with
concurrent requests reserved against the same balance.

**Supersession (R-22; adopted, Sections 17.1 and 24.3 of
`GIDP-0.2.md`).** Section 17.1 lets a Principal supersede a
Standing Interest by a new version, and the text did not say whether the
new version keeps the ledger. Starting a fresh one would let the
Principal's own revision restore the budget, and an unchanged value would
then be narrowed twice. Keeping the surviving set unconditionally breaks
the other way: when the new value is one the answers given so far are not
true of, no surviving hypothesis gives the answer the new value gives, and
the budget can only raise, mid-session, the error Section 24.3 forbids to
surface there. The rule proposed, per budgeted attribute:

- A superseding version keeps the Standing Interest's identity and
  continues its ledger. A new Standing Interest, with a new identity, has
  a new ledger; nothing in the protocol can tell the two apart, and the
  text says which one a revision is.
- Where the new value lies in the surviving set, the set is kept: every
  answer given so far is exactly as true of the new value as of the old
  one, and tells the querent exactly as much about it.
- Where it does not, those answers were about a value no longer held.
  What they revealed stays spent: the surviving set restarts from the
  whole hypothesis space, and the new value has only what remains of the
  budget, `bits - spent`.

The bound this gives is the sum, over the stretches between two such
restarts, of what was revealed about the value held during each; it
equals the budget at most. It does not bound what the earlier answers
tell about the new value through the relation between old and new values,
which is a correlation of the kind Section 24.3 already leaves outside
the budget. The drift paragraph of Section 24.3 is unaffected, and a
Principal gains no budget by revising.

Property test: `impl/tests/test_supersession.py`, every sequence of two
questions, a supersession to any modelled value and a third question, on
both implementations, against an oracle that computes the surviving sets
by brute force. Before the change, 1,296 of the 5,400 sequences failed on
each implementation: a configuration error mid-session where the value
left the surviving set, and in Python a budget the posterior no longer
measured.

## The hypothesis space a profile declares (E-18)

**What went wrong.** The co-investment manifest cut `ticket_eur` into a
hundred cells of 100 000 EUR between 0 and 10 000 000 and gave it three
bits. Its joint predicate asks whether one amount lies inside the
counterparty's private range. A ticket range of a few hundred thousand
euros sits at the bottom of that domain, where few hypotheses contain the
amount asked: counted over the ranges the cells allow (below), a
`compatible` there removes about 3.7 bits in the worst case, so a budget applied as the format defines it refuses the question
the profile makes necessary for qualification, and a declined result
blocks qualification (Section 15.2). The TypeScript implementation did not
meet this because the scenarios gave it a hypothesis model of their own;
the reference did not meet it because it did not read the budget. Neither
implementation was wrong about the format. The format let a manifest
declare a budget that its own qualification path cannot fit.

**Cells with declared edges.** The cause lies in the shape of the space
more than in the width of the cells. Amounts spread over orders of magnitude, and equal
cells put almost all of them in the first few. 0.2 should let a profile
declare the edges of the cells, `granularity.<attr>.edges`, a strictly
increasing list of integers in the attribute's unit: cell `k` is
`[edges[k], edges[k+1] - 1]` and the domain runs from the first edge to one
below the last. `min_bucket_width` stays as the shorthand for equal cells.
The lattice rule is unchanged in form: a band's bounds fall on edges, and
for a `range` attribute a point may be asked on an edge (above). The prior
stays uniform over the hypothesis space, so a profile chooses its
resolution where its values are dense by placing the edges there.

**The hypothesis space follows the attribute's type.** For a scalar
attribute the hypotheses are the cells, one edge each: the lower edge for
a point or a floor, the upper edge for a ceiling, the shape being declared
per side where the sides hold the value differently (E-20). For a `range` attribute they are
the ranges whose bounds fall on the cells, every pair of cells `i <= j`,
the range spanning `i` to `j`: there are `n(n+1)/2` of them for `n` cells.
The 0.1 format counted cells in both cases, which understates what a
`range` attribute can hide and what an answer about it reveals.

**A manifest must fit its own qualification path.** The validator should
reject a manifest under which a joint predicate cannot always be answered
from a fresh ledger: for each budgeted attribute a joint predicate tests,
every admissible candidate must have a worst case within the budget, since
each side asks the amount its own range suggests. Under the co-investment
manifest as it stood, 12 of the 100 candidate edges failed that test:
the six lowest, where small tickets ask, and the six highest. That is
the check that would have caught E-18 when the manifest was written. It
does not suffice: a counterparty that spends the budget on other
questions first can still exhaust it, and the profile's description
should say which questions its qualification path needs.

**Who sets the number.** A manifest types meanings and leaves policy to the
Principal (profile format). The hypothesis space is a meaning: both sides
must compute the same posterior, so it belongs in the manifest. The number
of bits is the most the profile lets any Principal concede on that
attribute; a Principal may declare a lower budget in its own Disclosure
Policy, and a responder applies the lower of the two. The refusal still
depends only on the questions and the answers given, since the Principal's
budget is fixed before the session.

## A share of the budget per requester

**The problem.** The ledger is kept per Standing Interest and not per
counterparty, because a per-counterparty allowance multiplies with the
identities an attacker can mint (Section 24.4). The same choice lets one
counterparty spend the whole balance: a requester that asks enough
questions first leaves nothing for the honest counterparties that come
after it, which refuses their qualification path without any of them
having probed. The validator check above guarantees the path from a
fresh ledger and no further.

**The rule for 0.2.** The ledger stays the bound on what the Standing
Interest concedes, to everyone, and nothing below loosens it. Under it, a
responder MAY hold a quota per requester: the most of the balance that
one requester may spend. A requester is identified for this purpose by a
Principal attestation when one is presented, and the quota is counted per
attested Principal, across its sessions and across the Agents that
present the same attestation. Requests that present none are counted
together, as one requester, so that unattested identities share one quota
and minting them buys nothing. An attestation therefore changes which
quota a request draws on and never the size of the ledger it draws from.

**The slot.** `SessionOpen.trust_context` gains an optional field,
`principal_attestation`: an opaque, binding-specific reference, in the
sense of Section 20, asserting that the initiator acts for a Principal and
naming that Principal by a pseudonym the responder can compare across
sessions. This draft does not say who issues it, how it is verified, or
what it costs to obtain; those belong to the binding and the deployment,
and an implementation MUST NOT require one specific issuer as a condition
of interoperating (Section 20). A responder that cannot verify an
attestation counts the request as unattested.

**What it must not carry.** The pseudonym is not `principal_identity`.
An attestation that named the Principal would disclose identity at
session opening, before qualification and without the `reveal_identity`
consent that Section 10.6 requires. The pseudonym SHOULD be specific to
the responder, so that two responders cannot link the same requester by
comparing what they were shown.

**What it does not bound.** The quota allocates the budget; it is not a
second guarantee. The leakage bound remains the ledger's, over all
requesters together. A deployment in which attestations are free to
obtain has the counterparty allowance of Section 24.4 again, in the
quota's place, and a deployment SHOULD state what an attestation costs to
obtain when it relies on the quota.

## Composing the two

The lattice is stateless and cannot be drained; the budget is stateful and
tighter. Composed, the lattice decides which claims are admissible and the
budget, computed over the lattice's cells, decides how many of them are
answered. Measured with the shipped controls (P-08), a 20M lattice under a
three-bit budget holds the probing strategy to 1.77 bits of 5.36 and
answers forty honest counterparties out of forty, which improves on the
lattice alone; a two-bit budget alone leaks less (0.97 bits) and refuses
five. The composition is the configuration 0.2 should describe first.

## Measurement discipline

Every figure about these controls states its hypothesis space, its prior
and the adversary's strategy, and distinguishes a guarantee (the worst
case over all strategies, which is the budget or the cell structure) from
a measurement (what one strategy obtained). Measurements call the
controls the library ships, never a model of them (P-08); a test fails if
the two diverge. Bits measure the reduction of a hypothesis space chosen
for an experiment. They do not measure economic risk or
re-identification by cross-referencing, and the companion documents say
so where they cite them.

## Proposed changes for 0.2

1. Section 24.3: state the simulatability principle as a requirement on
   both controls, including that a control which cannot apply to the
   value it guards raises a configuration error and does not answer.
2. Section 24.3: define the lattice over integers in a declared unit, with
   total domains, whole-cell bands as the only admissible claims, and the
   worst-case bound `log2(N) - log2(m)`.
3. Section 24.3: define the budget's candidate evaluation as the
   responder's own evaluation, over every attribute it reads, with the
   guarantee stated as the budget.
4. Profile format: a `unit` required for every lattice attribute; total
   domains; enumerated domains for list- and label-valued attributes;
   points admissible on lattice edges for `range` attributes only;
   declared cell edges; a hypothesis space typed by the attribute (cells
   for scalars, pairs of cells for ranges); a validator check that each
   joint predicate fits the budget from a fresh ledger; the manifest's
   bits as a ceiling that a Principal may lower.
5. Section 20 and Section 14.1: an optional `principal_attestation` in
   `trust_context`, naming the Principal by a responder-specific
   pseudonym; Section 24.4: a quota per attested Principal under the
   Standing Interest's ledger, with unattested requests counted as one
   requester.
6. Conformance: the cell property test and the zero-bit budget test become
   conformance scenarios, runnable against any implementation.
7. Section 24.3, persistence, and Section 17.1: a superseding version
   keeps the Standing Interest's identity and its ledger; a surviving set
   that the new value is not in restarts from the whole space, and what it
   revealed stays spent (R-22).

## Open questions

- Correlated attributes. Both controls work per attribute; a querent who
  learns about two correlated attributes learns more than either budget
  records. Whether 0.2 should offer a joint budget, or only say that it
  does not, is open.
- Non-uniform priors. A profile may know that values cluster. A budget
  computed under a uniform prior then understates what an answer reveals
  about the dense region. Declared edges (E-18) let a profile put its
  resolution where its values are dense while keeping a uniform prior,
  which two implementations compute alike. Whether the format should also
  allow declared weights is open.
- Coarsening. Section 15.4's coarsening is not simulatable (Section 24.3).
  Whether 0.2 should forbid it on budgeted attributes, where the budget
  already governs what is conceded, is open.
- The size of a requester's quota. A quota below the cost of one
  qualification path refuses honest requesters; one at the whole balance
  is no quota. Whether the profile should declare it, as it declares the
  bits, or leave it to the Principal is open.

## What the reference implementation does today

On `master` (implementation 0.1.2) and on this branch: the lattice admits
whole-cell `overlaps` bands only and raises on non-integer values; the
budget substitutes candidates where the evaluator reads them, dependency
primitives included; `baselines/frontier.py` calls the shipped lattice.
On this branch since E-18: a profile's budget is applied, over the
hypothesis space the manifest declares (declared edges or a width; bands
of cells for a `range`), one ledger per Standing Interest held in memory
and shared by every profile that budgets the attribute (R-08), continued by
a superseding version under the rule above (R-22), and the validator checks that every candidate of a joint
predicate fits the budget. Not yet implemented: total domains, enumerated
domains, points for `range` attributes under a lattice, a lattice over
declared edges, a ledger that survives restarts and replicas, the quota
per requester, and the two conformance scenarios. A Principal's lower
budget, declared in its Disclosure Policy as `budget_bits`, is applied
on this branch.
