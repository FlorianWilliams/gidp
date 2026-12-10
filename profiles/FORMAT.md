# GIDP Profile Manifest Format (0.2 draft)

A domain profile is where GIDP's horizontality claim is kept or broken: the
core organises the exchange, and the profile is what makes an Opportunity
*mean* something in a domain (specification, Sections 14.6, 15.2, 21). This
document defines the **profile manifest**, a machine-readable declaration
of a profile's conventions, so that a profile is data: validatable
automatically, implementable by a party that has never spoken to its
author, and comparable across verticals. `manifest.schema.json` is the
JSON Schema; `impl/tools/validate_profile.py` is the reference validator,
which also enforces the rules a schema alone cannot express.

A registry, venue or community that hosts verticals MAY require a valid
manifest as the condition for opening one. The format is public so
that anyone can write conventions; what no manifest can do is weaken
the core.

## What a manifest is not

A manifest types *meanings*; it never sets *policy*. Which attributes are
`evaluation_only`, which are gated and what the Principal will disclose
belong to the Principal's Disclosure Policy (Section 10), chosen per
Standing Interest, and a profile that tried to demand disclosure would be
asking for what the protocol exists to withhold. The manifest
says what an attribute means and how claims over it are interpreted; each
Principal alone decides how far its own values travel.

A manifest also cannot touch the closed vocabularies (Section 26): it has
no field for new results, surfaces, gates, statuses or close reasons, and
the validator rejects unknown fields. Its only
extension points are the two the specification grants profiles
(`intended_use` values and claim operators), and both must be namespaced
under the profile's own id.

## The manifest, field by field

**`manifest`**: the format version token, `"gidp-profile/0.1"`.

**`profile`**: identity: `id` (reverse-DNS-style, namespaced, e.g.
`gidp.profile.co-investment`), `version` (immutable once published; a
changed convention is a new version), `wire` (the protocol version the
profile binds to, `"gidp/0.2"`), `title`, `description`, and optionally
`roles`, the names of the sides a party can take under the profile (for
co-investment, `follower` and `round`), which `shape` may refer to.

**`attributes`**: the typed dictionary, one entry per claimable key:

- `subject`: what the value is *about* for the party that holds it, one
  of `fact` (a property of the Principal or its asset), `preference` (a set
  of configurations the Principal accepts), `requirement` (a condition on
  the counterparty), or `side_dependent` with a mandatory `subject_note`
  (the executive-succession `role` is a fact for the candidate and a
  requirement for the company).
- `shape`: for a `number`, `integer` or `money` attribute, how the
  holder's value is held: `point` (the value itself, the default), `floor`
  (the holder accepts that value or more) or `ceiling` (that value or
  less); or an object giving one of these per role named in
  `profile.roles`, when the attribute is `side_dependent` and its shape
  depends on the holder's side (E-20). A `range` is a band and takes no
  shape. A claim is answered against the set of values the holder holds or
  accepts: `overlaps` asks whether that set meets the band, and a joint
  predicate's point whether it contains the point. The holder's role is
  part of its configuration under the profile; the value never decides the
  shape.
- `type`: `string`, `number`, `integer`, `boolean`, `money`, `enum`,
  `set`, or `range`. `money` and `range` require `unit`; `enum` and `set`
  require `values`; `bounds` (inclusive) are available where ordering
  exists. Interval bounds are inclusive; a manifest that needs
  exclusive bounds says so per attribute with `bounds_exclusive`: both
  bounds of every band of that attribute, asked or held, are then
  excluded, while a held point, and the floor or ceiling its shape makes
  of it, keep the point.
- `general_value_means`: `approximate_knowledge` or `accepted_set` (the
  S-53 distinction). Under `approximate_knowledge`, a responder holding
  `germany` answers `unknown` to `munich` (the core's cautious default);
  under `accepted_set` it answers `compatible`, because every German city
  is acceptable. Required for every attribute whose type admits
  generality (`string`, `enum`, `set`, `range`, `money`).
- `operators`: the subset of claim operators valid over this attribute
  (a claim with any other operator is answered `unknown`),
  either core operators (`equals`, `intersects`, `overlaps`, `compatible_with`)
  or profile operators declared under `extensions.operators`.
- `absent_means`: what a responder holding no value answers, whatever the
  operator, either `unknown` or `declined` (`declined` is the specification's default for
  disclosure, Section 14.4; claims default to `unknown`).
- `identifying`: `true` marks the attribute as identity-bearing (Section
  10.6): it then travels only under `reveal_identity`, whatever the
  message. `principal_identity`, if declared, MUST be marked.
- `retrieval`: `true` means the attribute may appear in Discovery
  Projections. An identifying attribute MUST NOT be retrievable.

**`qualification`**: what the profile demands before its Opportunities
carry operational meaning (these requirements enter the entry conditions
of specification Section 15.2 directly):

- `required_dimensions`: the attributes a session must have examined.
  Identifying attributes cannot appear here: qualification would then
  require identity, which cannot precede it.
- `joint_predicates`: the combinations where dimension-by-dimension
  overlap misleads (the buyer-at-80/seller-at-90 trap). Each names the
  attributes it ranges over, states its `semantics` in prose, and says
  what it is `computable_from`: `exchanged_claims` (both sides can verify
  it from what the session carried) or `private_evaluation` (each side
  verifies against its own values and answers as one claim). Naming
  `compatible_with` is not enough; the predicate's test must be stated.
  Each predicate also states its `wire` form, because two implementers
  who agree on what a predicate means but not on how it travels cannot
  agree on whether it held (E-11):
  - `key` and `operator`: the claims that carry it (an attribute the
    predicate ranges over, with one of that attribute's operators);
  - `value`: either `point`, where the claim names one candidate value and
    the responder answers whether that value satisfies its own private
    value (for a range, whether the point lies inside it, bounds
    inclusive), or `range`, where the claim names a band under the
    operator's ordinary meaning;
  - `satisfied_when`: either `both_directions`, where the predicate holds
    when each side has answered `compatible` to the *same* value, asked in
    each direction, both propositions still standing, or `one_direction`,
    where one standing `compatible` suffices;
  - `candidates` (optional, `point` only): the amounts the predicate may
    be asked at, a strictly increasing list of lower edges of the
    attribute's cells. A responder declines the predicate's claim at any
    other amount, before evaluating it, and the budget is checked over
    these amounts only. Absent, every edge is a candidate. A floor or a
    ceiling tested at an extreme edge identifies its value, so a budgeted
    one-sided attribute needs this list (E-24). Two sides whose bounds
    meet only outside the list cannot establish the predicate.

  `conditionally_compatible` does not satisfy a predicate: a coarsened
  answer withholds the fact the predicate exists to establish. A
  responder that wants it to hold answers truthfully, which Section 15.5
  always permits. A candidate value is a hypothesis chosen on the lattice,
  never either side's private bound (Section 14.3). Every declared joint
  predicate enters the entry conditions: a session qualifies only when all
  of them hold. The reference implementation reads both
  `required_dimensions` and the predicates' wire forms from the manifest
  (`impl/gidp/profile.py`) with no vertical-specific code.
- `opportunity_meaning`: one sentence stating what a qualified Opportunity
  asserts under this profile, and no more.

  A value that depends on another attribute (a price that falls with the
  volume ordered) is not a schedule in the manifest: the other attribute
  is a qualification attribute like any other, and the value is asked for
  the amount of it the asker states. Schedules are a term of the
  negotiation that follows qualification (E-26).

**`budget`**: what the profile declares to the information budget of
Section 24.3. A bit budget bounds a posterior, and a posterior needs a
hypothesis space and a prior; a manifest that gives only a number of bits
gives nothing two implementations can compute alike (E-12). So, per
budgeted attribute:

- `granularity.<attr>.min_bucket_width`: the lattice, cells
  `[k*w, (k+1)*w - 1]` (origin 0), over integers in the attribute's unit;
  a lattice applies only to an integer-valued attribute (P-07). A band is a union of whole cells: its
  lower bound falls on a multiple of the width and its upper bound one
  below a multiple. With inclusive bounds, two bands that share an edge
  isolate that edge, so constraining where edges may fall, and not only how
  wide a band is, is what caps resolution (Section 24.3; P-05). A joint
  predicate's candidate is a point and is therefore not a band; whether a
  point on the lattice is admissible against a range-valued attribute,
  where it tests one edge only, is open for 0.2.
- `granularity.<attr>.edges`: instead of a width, the edges of the cells,
  a strictly increasing list of integers in the attribute's unit: cell `k`
  is `[edges[k], edges[k+1] - 1]`, and the domain runs from the first edge
  to one below the last, so no `domain` entry is given. Amounts that
  spread over orders of magnitude need cells that widen with them: equal
  cells put most values in the first few, where one answer reveals most of
  what the budget protects (E-18). Bands and points follow the same rules
  as above, with edges in place of multiples of the width.
- `domain.<attr>`: `{min, max}`, on the lattice, for a width only; the
  cells between them are the cells of the hypothesis space. A Principal whose value lies
  outside the domain is outside what the budget protects. A refusal given
  only in that case would tell the querent so; `spec/drafts/
  disclosure-controls-0.2.md` proposes total domains for 0.2, and until
  then such a value is a configuration error to fix before deployment.
- The hypothesis space follows the declaration and the holder's role,
  never the value held. For a `range` it is every band from cell `i` to
  cell `j >= i`, `n(n+1)/2` hypotheses for `n` cells; for a `point` or a
  `floor` the lower edges of the cells; for a `ceiling` their upper edges. A private value outside that space is a configuration
  error, raised and never answered.
- `prior`: `uniform` over the hypothesis space, the only prior this format
  version defines.
- `bits_per_attribute.<attr>`: the worst-case budget, cumulative over the
  Standing Interest: before answering, the responder computes the
  posterior under every answer it might give and declines if the worst
  case would leave fewer than `hypotheses / 2^bits` candidates. It must
  not exceed the information the space holds, `log2(hypotheses)`, or it
  would never bind. It is the most any Principal concedes under the
  profile; a Principal may set a lower budget in its own policy.
- A joint predicate must fit the budget: for an attribute a joint
  predicate tests, every candidate (every edge, or the predicate's
  declared `candidates`) must have a worst case within
  `bits_per_attribute` from a fresh ledger. Each side picks the
  candidate its own range suggests; asked where it costs more, the
  question the profile requires for qualification is declined, and a
  declined result blocks qualification (E-18). The check does not
  suffice: a counterparty that spends the budget on other questions first
  can still exhaust it.

The scope is always `per_standing_interest`; the manifest cannot change
that. What the budget does not bound (correlations between attributes,
timing, outside knowledge) it does not claim to bound (Section 24.3).

**`extensions`**: the two permitted extension points, every value
prefixed `"<profile id>:"`.

## Validation

`validate_profile.py` checks the schema and then the cross-field rules:
required dimensions and predicate ranges name declared attributes;
operators are core or declared; identifying attributes are neither
retrievable nor required for qualification; extensions are namespaced;
every joint predicate has a wire form over its own attributes and
operators; every bit budget has a lattice and a domain on it, asks no
more bits than its hypothesis space holds, and lets every candidate of a
joint predicate be asked; a shape is declared on a numeric scalar only,
and per role for every role the profile names; granularity and budget
entries name
declared attributes; no unknown fields anywhere. A manifest that passes
can be implemented from this document and the specification alone. That
is the format's conformance bar. The instances in this directory hold it:
`co-investment`, narrow and numeric, is the reference vertical, verified
end to end between two implementations; `executive-succession`,
relational and asymmetric, `recruiting` and `procurement` are exploration
verticals, each with a few cross-implementation scenarios, kept to find
what the format does not yet say (`spec/drafts/profile-format-0.2.md`).
The same core and the same corpus serve all four, with no protocol work
between them.

The first independent implementation (October 2026) implemented the
co-investment instance from this document and the specification alone,
and found the bar was not met: `ticket_meets` had no wire form, the
budget had no hypothesis space, and `opportunity_meaning` promised a
stage check the required dimensions did not require and an attestation no
claim can carry. The format and both instances were corrected
(`impl/SPEC-ISSUES.md`, E-10 to E-12) and are now held to that bar.
