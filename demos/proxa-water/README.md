# Proxa Water: three-domain Timebase demo on a MacBook

A self-contained demo of **Timebase Historian** and **Timebase Atlas** for [Proxa Water](https://www.proxawater.com/), running entirely in Docker Desktop on a Mac.

- **Historian** holds 7 days (then live) of simulated data from an illustrative mine water reclamation plant with a zero liquid discharge (ZLD) train: feed water, UF, three RO trains, a brine concentrator, a crystallizer and product water. 65 tags.
- **Atlas** models that plant as three domains, each owned by a different team and each with its own small type library:

| Domain | Owner | What it models |
|---|---|---|
| `proxa-process` | Process engineering | Site > areas > UF skids, RO trains, brine concentrator, crystallizer, plus the water flow path from mine water dam to product water and salt |
| `proxa-assets` | Maintenance | High pressure pumps, RO membrane racks, vapour compressors and their condition signals |
| `proxa-quality` | Environmental / QA | Feed water monitor, product water monitor, RO permeate sample points |

All three read the same Historian dataset through one Connect source. That is the story: one source of data, three teams' meaning on top of it, no single architect.

> The plant is **illustrative**, built from public information about what Proxa does (integrated water solutions for mining and F&B, ZLD). It is not a real Proxa plant and the data is simulated.

```
Collector (Simulator) ──> Historian  dataset "Proxa ZLD"
                              │
                         Connect  source "historian-proxa", topic "Proxa ZLD"
                              │
                            Atlas ──> proxa-process | proxa-assets | proxa-quality
                              │
                      Explorer, Ask Gage, Cypher API, MCP
```

## What is in this folder

| Path | What it is |
|---|---|
| `collector/proxa-zld.simulator.json` | Simulator settings to paste into a Collector |
| `atlas/proxa-water-all-domains.zip` | All three domains and their libraries, for **Atlas > Domains > Import** |
| `atlas/proxa-process.zip`, `proxa-assets.zip`, `proxa-quality.zip` | One domain each, for an unlicensed install (see step 5) |
| `atlas/src/` | The same files unzipped, in Atlas's on-disk layout, for reading and diffing |
| `demo/queries.cypher` | The demo queries, one block per domain |
| `demo/talk-track.md` | A 20-minute talk track for Proxa, with KPIs to propose next |
| `docs/tag-list.md` | Every simulated tag, with description and unit |
| `tools/build.py` | Regenerates everything above and checks it (see "Changing the demo") |

## Before you start

- **Docker Desktop for Mac**, current release (Compose v2 is included). Give it plenty of memory in **Settings > Resources**: the Timebase Compose file caps Historian and Atlas at 4 GB each and Pulse and Explorer at 2 GB each. Check the *Hardware Requirements Guide* on the Timebase docs site for the full figures.
- **Python 3** (already on macOS) for one tidy-up command in the install, and to rebuild this kit.
- **An AI provider key** only if you want Gage (Ask Gage) in the demo. Claude works out of the box in Pulse.
- **About 45 minutes** the first time.

## Step 1: Install Timebase 2.0 in Docker

Use the official install, not a copy of it. Two ways:

- **With Claude Code on the Mac (easiest).** Open Claude Code in an empty folder and hand it the *Timebase 2.0 Docker Agent Runbook* (Timebase docs site: **Start Here > Overview**, or `content/10-start-here/10-overview/30-timebase-2-0-docker-agent-runbook.md` in `flow-software/timebase-docs`). When it asks, answer **"only this computer"**. It stops and waits for you at the steps an agent must not do: the admin password, pasting each component's client secret, your AI key, and trusting the Pulse root CA (needs `sudo` on macOS, and a full **Cmd+Q** browser restart afterwards).
- **By hand.** Follow *Start Here for Docker: How to Deploy and Secure Timebase 2.0* on the same docs site.

You are done when you can sign in to all of these with the Administrator account:

| Component | URL |
|---|---|
| Pulse | https://localhost:4542 |
| Historian | https://localhost:4512 |
| Collector | https://localhost:4522 |
| Explorer | https://localhost:4532 |
| Atlas | https://localhost:4552 |
| Connect | https://localhost:4562 |

> Apple silicon: if one container cannot reach another by service name (for example `historian`), the docs' *Docker Network Settings* article suggests trying the host's IP address as a diagnostic.

## Step 2: Generate the plant data (Collector)

1. Open the **Collector** (https://localhost:4522), select **Add Collector**, choose **Simulator**.
2. Open the new instance's **Edit** drawer:
   - **General:** name it `proxa-zld-simulator`.
   - **Settings:** this is a JSON editor. Replace its contents with `collector/proxa-zld.simulator.json`. (If your editor shows a top-level `"Settings"` key, paste the file's contents inside it instead.)
   - **Historians:** switch the Historian on and set **Dataset** to `Proxa ZLD` exactly. Case and the space matter.
   - **General:** switch **Enabled** on.
3. **Save**, then **Start**. The Simulator backfills 7 days and then runs live.

**Check:** in Explorer, the `Proxa ZLD` dataset holds 65 tags (`docs/tag-list.md`). Trend `210-PDIT-14.PV` over 7 days: you should see a sawtooth.

> Re-running a changed simulator? The Simulator keeps state per session. To start clean: stop the session, delete the dataset through the Historian API, clear the Simulator state, then start again (Timebase docs: *Creating Data Simulations*, "Creating New Simulators").

## Step 3: Publish the dataset to Atlas (Connect)

1. Open **Connect** (https://localhost:4562). Check it is registered against Atlas as a target (the install does this).
2. **Sources > Add**, type **Timebase.Historian**.
3. **Name:** `historian-proxa` exactly. Connect derives the alias from the name, and every Atlas binding in this kit starts with `historian-proxa/`. If Connect shows the alias as `historian-proxa-2`, an older source already has the name: rename that one, not this one.
4. Fill in the Historian connection fields and select **Test**.
5. **Datasets:** add one topic with **key** `Proxa ZLD` and **Dataset** `Proxa ZLD`. Leave **Filter** empty.
6. **Preview** the topic: 65 rows with `name`, `description`, `format`, `uom` columns.
7. **Save**, and make sure the source is switched on.

## Step 4: Make sure Atlas has the two standard libraries

The Proxa libraries build on `atlas-common` and `isa95-equipment`. Atlas ships both as examples.

1. Open **Atlas** (https://localhost:4552) > **Libraries**. If `atlas-common` and `isa95-equipment` are listed, skip to step 5.
2. Otherwise select **Import**, and under **Library examples** tick **only** `atlas-common` and `isa95-equipment`. **Import selected**.

Import narrowly: on an unlicensed install every imported type counts against the limit (step 5). Do not import or compile the shipped Water Treatment example for this demo.

## Step 5: Import and compile the Proxa domains (Atlas)

**First, the licence question.** An unlicensed install runs on a default tier for 14 days: **100 Types and 1,000 Instances across all compiled domains**, and each domain counts the library types it imports. Each Proxa domain is sized to fit on its own (about 90 Types and a few hundred Instances by our count, including the two standard libraries), but **all three compiled at once will exceed 100 Types**.

- **To show all three side by side (recommended):** link the install first. In Pulse, copy the Instance ID from **Instance Info** and register it in Portal (Timebase docs: *Licensing Your Timebase Installation*). Check the Atlas entitlements the issued licence carries.
- **Unlicensed:** import all three, but compile one at a time, and unload the previous one before compiling the next (Atlas API: *Unload a domain*). A compile past the limit is refused with `403` and an `Error.License...LimitReached` code; the previously compiled world is left untouched.

Then:

1. **Domains > Import**, drop `atlas/proxa-water-all-domains.zip` on the drop zone. The page lists `proxa-process`, `proxa-assets` and `proxa-quality` as **New**, each with its library. Tick all three and **Import selected**.
2. Open each domain and **Compile**. Atlas reads the `historian-proxa/Proxa ZLD` catalog from Connect, creates one tag entity per matching Historian tag, and binds each to its live value.
3. Expected result per domain:

| Domain | Units | Tag entities |
|---|---|---|
| `proxa-process` | 2 UF skids, 3 RO trains, 1 brine concentrator, 1 crystallizer, 3 feed nodes | 32 |
| `proxa-assets` | 3 HP pumps, 3 membrane racks, 2 vapour compressors | 25 |
| `proxa-quality` | 1 feed water monitor, 1 product water monitor, 3 permeate sample points | 17 |

**Check:** open **Instances**, pick `RO Train 1`, switch **Live** on. Every property shows a timestamp, value and quality, and its tags show description and unit from the Historian.

## Step 6: Run the demo

Follow `demo/talk-track.md`. Paste queries from `demo/queries.cypher` into **Ask Gage** with the matching domain open, or ask Gage the question in plain English.

## When it does not work

| Symptom | Cause | Fix |
|---|---|---|
| Import shows a domain as **Blocked**, naming a library | A library it needs is missing on the branch, or one with the same name and different content is already there | Do step 4. If `proxa-*-types` already exists from an earlier import, delete the old domain and library or import onto a fresh branch |
| Compile fails with rule `I-B10`, "bindingPath ... is not advertised by any connector" | Connect is not advertising `historian-proxa/Proxa ZLD` | Check the Connect source is on, its alias is exactly `historian-proxa`, and it has a topic keyed `Proxa ZLD`. `GET /api/v1/connectors` on Atlas lists what Connect advertises |
| Compile fails with rule `I-B19` on every signal | The catalog returned no rows, so no tag entities exist | The Simulator is not writing to `Proxa ZLD` yet, or the topic has a filter. Preview the topic in Connect |
| Compile refused with `403 Error.LicenseTypesLimitReached` (or Instances) | Default tier exceeded | See step 5: link the install, or unload a compiled domain first |
| Tags appear but `Data` is empty | The dataset name in the Collector differs from `Proxa ZLD`, or the Simulator is stopped | Value bindings are not checked at compile time. Check the Collector session |
| A query returns HTML instead of rows | Wrong API route (Atlas serves its UI for unknown URLs) | Use `/api/v1/branches/main/domains/<domain>/queries` |

## Changing the demo

Everything in `collector/`, `atlas/` and `docs/` is generated. Edit the plant spec or the domain builders in `tools/build.py`, then:

```bash
python3 tools/build.py
```

It rewrites the files and checks them offline: every Atlas catalog regex must match the right number of simulated tags, every equipment property must point at a tag entity that a map creates, and every class, property and enum must be declared in that domain's library. It exits non-zero and lists the problems if anything does not line up.

The Atlas file shapes (ontology JSON-LD, catalog-driven instance maps, the import zip layout) follow the shipped `watertreatment` example domain and the Atlas import code in Timebase 2.0. They have been checked offline only; the first real import and compile on your Mac is the end-to-end test.
