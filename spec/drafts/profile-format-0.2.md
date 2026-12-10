# Profile format: what the exploration verticals found (0.2 draft, revision 2)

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
(salary, unit price) therefore declare their lattice without a budget.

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
per value and lets each answer be read alone. The format could let a
manifest declare an attribute's requirement as `all_of`, which would tell
an implementation to ask per value and to count the dimension examined
only when each value was; or 0.2 could add a containment operator to the
core. The second changes the closed vocabulary of operators (Section 26)
and is the heavier choice.

## A value that depends on another attribute (E-26)

A supplier's floor price depends on the volume ordered, a candidate's
salary floor sometimes on the work mode. One value per attribute cannot
hold a schedule. A manifest can split the attribute by tier
(`unit_price_eur_cents_10k`, `_50k`), each with its own predicate, at the
cost of asking each tier. Whether the format should offer a declared
dependency between two attributes, and how a budget would then be
computed over the pair, joins the open question of correlated attributes
in `disclosure-controls-0.2.md`.

## What the verticals confirmed

Roles and shapes per role (E-20) carried all three: a floor for one side
and a ceiling for the other, in either direction (salary, unit price,
payment terms), and a point for one side against a ceiling for the other
(lead time, start date). Hierarchies placed in each side's Standing
Interest, with `general_value_means`, carried location and delivery
region once the reference applied the latter (E-22). Joint predicates in
their wire form needed no code specific to any vertical in either
implementation.
