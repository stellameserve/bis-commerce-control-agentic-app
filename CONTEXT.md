# Context

Glossary for the BIS semiconductor supply-chain knowledge graph. Terms only — no
implementation detail. Where a term names an entity or relationship type in the
graph, it is written in `Code` style.

## Places

**`Country`** — A sovereign geography, keyed by ISO 3166-1 alpha-3. The unit at
which export-control policy is designated. Real geography.

**`Cluster`** — A named industrial concentration such as Hsinchu Science Park.
Sits between `Site` and `Country`. Replaced the earlier term *Region*, which was
overloaded three ways in the source data. Real geography.

**`Site`** — A single physical facility at a point location: a fab, a packaging
and test plant, an equipment plant, a materials plant, or a design centre.
`site_function` distinguishes them. A `Site` is the only thing that makes or
consumes anything — a company does not. Replaced the earlier *Fab* / *Facility*
duplication.

**`LogisticsNode`** — A seaport or airport. Merged the earlier separate *Port*
and *Airport* terms, which differed only by a type code.

## Organisations

**Company** — Not a type in the graph; an umbrella for the six corporate types
(`Foundry`, `IDM`, `FablessCompany`, `OSAT`, `EquipmentSupplier`,
`MaterialsSupplier`). A company `OPERATES` sites; it has no capacity of its own.
Company capacity is always a rollup over the sites it operates.

## Things made and traded

**`Product`** — A traded item, from raw material to finished device. The hinge of
the dependency backbone: `PRODUCES` and `REQUIRES` both terminate here, and a
supply dependency is a path through a `Product`, never a direct company-to-company
edge.

**Chokepoint** — Not an attribute and not a type. A `Product` with one producing
`Site` or none. Derived at query time from `PRODUCES` / `REQUIRES` counts, so it
cannot go stale.

**Leading edge** — A `Site` whose `process_node_nm` is 5 or below. A property of a
site, never of a company or a country.

## Regulation

**`ExportControlClassification`** — An ECCN, modelled as a node rather than a
string field so that "which fabs depend on 3B-controlled equipment" is a traversal
rather than a `WHERE` clause.

**`PolicyDesignation`** — A destination grouping that determines licensing
treatment. **Fictional.** The four groups here are invented to exercise queries and
are not a real licensing regime.

## Flows

**Shipment** — *Not a noun in this domain.* A shipment is the relationship
`SHIPS_TO`, not an entity. It was previously a node with `ORIGIN` and
`DESTINATION` edges pointing out at two sites, which left the flow itself
locationless and undrawable.

**`SHIPS_TO`** — The monthly aggregate flow of one `Product` along one lane,
directed from the origin `Site` to the destination `Site`. Carries product, month,
quantity, transport mode. A lane running six months is six parallel edges; they are
not duplicates and must not be merged, because month is a real dimension.

**Leg** — One of the three stages a `SHIPS_TO` edge can belong to. Not stored as a
field; readable from the tier of the product and the function of the endpoints.

- **Inbound leg** — Raw material, material or equipment moving to the `Site` that
  consumes it. The only leg derived from `PRODUCES` / `REQUIRES`.
- **Wafer leg** — A fab to a packaging site whose operator its own operator
  `OUTSOURCES_TO`. Follows the contract, not the cross product.
- **Device leg** — A packaging site to the design centre of a `FablessCompany` that
  is `CUSTOMER_OF` the maker which outsourced the work.

The last two follow the commercial chain deliberately, so the physical route a chip
takes and the contracts behind it never disagree.

**Delivery** — A design centre receiving a finished device is *taking delivery*, not
consuming a process input. This is why device legs are not modelled as `REQUIRES`:
that term is reserved for manufacturing dependency, and widening it would corrupt
the chokepoint derivation.

**Origin** and **destination** — *Roles a `Site` plays in one shipment*, not kinds
of thing. There is no `Origin` type and no `Destination` type. The same `Site` is an
origin on one `SHIPS_TO` edge and a destination on another, while remaining the one
node that `OPERATES`, `PRODUCES` and `LOCATED_IN` already refer to.

**Lane** — An origin/destination/product triple. Not stored; the set of `SHIPS_TO`
edges sharing those three values.

**`SHIPS_VIA`** — Standing access from a `Site` to the nearest seaport and nearest
airport in its own country. A port serves a site continuously, so this is not
per-shipment. A site in a country with no `LogisticsNode` has none, and that absence
is a finding rather than a gap in the data.

**Cross-border** — A `SHIPS_TO` edge whose origin and destination countries differ.
The countries themselves are not stored on the edge: traverse `LOCATED_IN` to
`Cluster` then `Country`.
