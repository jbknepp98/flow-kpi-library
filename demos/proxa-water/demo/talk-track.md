# Proxa Water demo: talk track (about 20 minutes)

**Audience:** Proxa Water. Integrated water solutions for mining and resources and for food and beverage, a market leader in zero liquid discharge (ZLD) effluent plants, with operations and maintenance services and offices in Australia, South Africa, Belgium and the UAE.

**The plant on screen is illustrative.** It is a mine water reclamation plant with a ZLD train, built from public information about what Proxa does. It is not one of Proxa's plants, and the numbers are simulated. Say so up front.

**The one line to land:** *Historian stores. Atlas means.* Every Proxa plant already produces the data. What it does not have is one model of what the data means, that operations, maintenance and compliance can all ask questions of.

---

## 0. Set the scene (2 min)

> "Every plant you build and operate is a little different: different tag names, a different SCADA, a different client historian. Every report, dashboard or AI pilot your team wants has to be wired up to each one separately. And the knowledge of how the plant actually works, which RO train feeds what, when a high DP means CIP and when it means a sensor, lives in your senior operators' heads."

Show the architecture: Collector writes to Historian, Connect publishes the Historian to Atlas, Atlas holds three domains.

## 1. Historian: the data is already there (3 min)

1. Open **Explorer** and trend `210-PDIT-14.PV`, `210-PDIT-24.PV`, `210-PDIT-34.PV` (RO differential pressure) over 7 days. Point at the sawtooth: DP climbs as membranes foul, then drops after each clean-in-place.
2. Add `120-PDIT-12.PV` (UF transmembrane pressure). Each backwash knocks it down, the floor creeps up, the chemically enhanced backwash resets it.

> "This is a good historian. Fast, lossless. But look at the tag names. `210-PDIT-14.PV` means something to the engineer who commissioned this plant. It means nothing to a dashboard, a new hire or an AI agent."

## 2. Atlas, domain one: Treatment Process (5 min)

Open the **proxa-process** domain.

1. **Graph view.** Site, three areas, UF skids, RO trains, the brine concentrator and the crystallizer. Every property on every unit is a live Historian value, with description and unit read from the Historian's own catalog, not retyped.
2. **Ask Gage:** *"What is every RO train doing right now, and what recovery is it getting?"* (or paste query **P1** from `queries.cypher`). Recovery is computed in the query from two values Atlas already knows belong to the same train.
3. **The ZLD path:** query **P2**, then **P3**. "What has to be running for the crystallizer to make salt?" is a graph traversal, not a report someone has to maintain.
4. **Query P5:** click from a unit to the raw tags behind it. The model did not hide the Historian; it gave it context.

> "Your process engineer authored this slice. It is their knowledge of how water moves through the plant, now queryable."

## 3. Atlas, domain two: Asset Health (4 min)

Open **proxa-assets**. Same plant, same Historian tags, a different team's view.

1. **Query A1:** HP pumps ranked by vibration, with the RO train state alongside, so maintenance can tell a pump under load from one coasting down.
2. **Query A2:** CIP candidates: membrane racks over 3 bar DP, and the pump paying the energy penalty.
3. **Query A3:** specific energy, kWh per m³ of permeate, per train. For a ZLD plant, energy per cubic metre is the economics.

> "Maintenance owns this domain. They did not wait for process engineering to finish theirs, and they did not need a single architect to design one model for everyone. Atlas is federated by construction: each team models its slice, and the slices sit on the same data."

## 4. Atlas, domain three: Water Quality and Compliance (3 min)

Open **proxa-quality**.

1. **Query Q2:** the feed: pH near 5.9 and sulfate near 2,800 mg/L, the acid mine drainage signature. Watch for a *High salinity event* state.
2. **Query Q1:** product water: conductivity, pH, turbidity, and where it is going. Off-spec water is diverted, not released.
3. **Query Q3:** overall salt rejection, feed to product, from two monitors in one query.
4. **Query Q5:** the conductivity history, the record a client or regulator asks for, read through the model rather than by tag name.

## 5. Close (3 min)

- **One model, every consumer.** Explorer, Grafana, a client portal, Bridge into the client's SQL Server or Snowflake, an AI agent: all query Atlas, not twenty plant historians.
- **Repeatable across Proxa's fleet.** The three type libraries (`proxa-process-types`, `proxa-asset-types`, `proxa-quality-types`) are Proxa's own vocabulary. A new plant is a new set of instance maps against the same types, so the same queries and dashboards work on day one.
- **Your experts stay the source of truth.** Gage helps them build and query the model; it does not replace what they know.
- **The AI path.** The model your teams build is exactly the structured, governed context an agent needs to answer "why did RO Train 2 need an early CIP?" from relationships, not from guessing at tag values.

## KPIs to propose next (from the Flow Master KPI Library)

| KPI id | What it means at a Proxa plant | Built from |
|---|---|---|
| `energy_per_unit` | kWh per m³ of permeate or product water | HP pump and vapour compressor power, permeate and distillate flow |
| `overall_yield` | Water recovery: product water out over mine water in | Feed and product water flow |
| `byproduct_rate` | Salt produced per hour | Crystallizer salt production |
| `compliance_rate` | Share of product water checks that met the reuse specification | Product water conductivity, pH and turbidity |
| `out_of_spec_time` | Hours product water was diverted | Product water state |
| `environmental_exceedance_rate` | Product water excursions per day | Product water state |
| `performance_degradation_rate` | Membrane fouling rate between cleans | RO and UF differential pressure |
| `condition_deviation_score` | How far a pump has drifted from its healthy baseline | HP pump vibration and bearing temperature |
| `time_in_state` | Hours each unit spent producing, cleaning or upset | Unit state tags |
| `availability` | Share of time each RO train was available to produce | RO train state |

## Likely questions

- **"Does Atlas copy our data?"** No. The Historian stays the system of record. Atlas federates the values through the model at query time.
- **"Our plants have different historians."** Connect reaches other historians and SQL sources (LIMS, CMMS, ERP) the same way it reaches this one. A lab result or a work order becomes another property on the same unit.
- **"What if two systems disagree, say online conductivity and the lab?"** Model both, and add a rule that picks the value to trust. The rule lives in the model, visible to everyone. Atlas does not silently pick a winner.
- **"Can it run at our clients' sites?"** Yes. It is customer-hosted: on-premises, in your own cloud tenant, hybrid or at the edge. This whole demo is running on a laptop.
