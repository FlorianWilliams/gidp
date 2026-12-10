# Profile format: what the exploration verticals found (0.2 draft, revision 2)

Assembled into `spec/GIDP-0.2.md` (Sections 14, 17, 21.1, 24.3 and Appendix H). This draft stays as the record of the reasoning and of what was left out.

Status: draft for GIDP 0.2. `profiles/FORMAT.md` describes the format as
it stands on this branch; this draft collects the questions it does not
yet answer, found by running verticals beside the reference one, so that
they reach the format and the specification together.

Co-investment is the reference vertical, verified end to end between two
implementations. Executive succession, recruiting and B2B procurement are
exploration verticals: each has a manifest that passes the validator and
a few scenarios played between the two implementations
(`interop/scenarios/`). They do not gate 0.2; what they find is recorded
here and in `impl/SPEC-ISSUES.md` (E-22 to E-26).

## A one-sided shape under a point predicate cannot carry a budget (E-24)

A floor or a ceiling has as many hypotheses as the attribute has cells,
the cells' lower or upper edges. A point test at an extreme edge splits
them one against the rest, so a `compatible` there identifies the value.
The validator requires every candidate of a joint predicate to fit the
budget from a fresh ledger, and no budget below `log2(n)` meets that; a
budget of `log2(n)` never binds. Two of the three exploration manifests
(salary, unit price) were therefore declared without a budget.

Of three directions (declared candidates, a check over the candidates a
holder of each hypothesis would ask, or an unbudgeted one-sided value
stated in the format), the first is taken. A point predicate may declare
`candidates`, lower edges of the attribute's cells. A responder declines
the predicate's claim at any other amount, before reading its value, and
the validator checks the budget from a fresh ledger over the declared
candidates only. Salary and unit price carry 2 bits, asked at their four
middle edges.

What the specification would need: Section 24.3 sizes a budget on a
hypothesis space and says nothing of which questions a profile admits.
The declined answer is the one Section 18 already provides, and an
observer can reproduce it from the manifest, so it implies nothing about
the value. The cost falls on the askers: two sides whose bounds meet only
outside the declared candidates cannot establish the predicate, and a
profile author trades that reach against the budget.

## A requirement over a whole set (E-25)

A requirement that the counterparty hold every listed value (skills,
certifications) is a containment test. The core's `intersects` asks
whether any asked value is held, and `equals` asks for the same set. The
requirement is expressed one value per claim, which works, costs one claim
per value and lets each answer be read alone.

The case that matters is narrower than containment: an opening lists more
skills than any hire holds, and demands only some. The format is not
where this is solved, because every claim of 0.1 is a condition whatever
the profile. The session-model draft adds the `desired_claims` feature and
a `desired` mark on a claim: a desired claim is answered as any other, is
not an entry condition, and is counted in the Opportunity. The recruiting
manifest asks required skills as conditions and wanted ones as desired
claims (scenario `recruiting-skills-desired`). No containment operator is
added, and the closed vocabulary of operators (Section 26) is unchanged.

## A value that depends on another attribute (E-26)

A supplier's floor price depends on the volume ordered, a candidate's
salary floor sometimes on the work mode. One value per attribute cannot
hold a schedule. Out of scope for 0.2: GIDP establishes whether there is
ground for agreement, and a schedule of prices by volume is a term of the
negotiation that follows. A manifest whose price depends on volume
declares the volume as a qualification attribute, and the price is asked
for the volume the buyer states. A manifest can still split the attribute
by tier (`unit_price_eur_cents_10k`, `_50k`), each with its own predicate,
at the cost of asking each tier. A declared dependency between two
attributes, and a budget computed over the pair, stay with the open
question of correlated attributes in `disclosure-controls-0.2.md`.

## What the verticals confirmed

Roles and shapes per role (E-20) carried all three: a floor for one side
and a ceiling for the other, in either direction (salary, unit price,
payment terms), and a point for one side against a ceiling for the other
(lead time, start date). Hierarchies placed in each side's Standing
Interest, with `general_value_means`, carried location and delivery
region once the reference applied the latter (E-22). Joint predicates in
their wire form needed no code specific to any vertical in either
implementation.
