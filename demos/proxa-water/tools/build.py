#!/usr/bin/env python3
"""Build and check the Proxa Water demo kit for Timebase Historian and Atlas.

Generates, from the plant spec below:
  collector/proxa-zld.simulator.json   Simulator settings for the Collector (paste into its Settings tab)
  atlas/src/...                        Three Atlas domains and their type libraries, in Atlas's on-disk layout
  atlas/proxa-water-all-domains.zip    All three domains, for Atlas > Domains > Import
  atlas/proxa-<domain>.zip             One domain per zip, for an unlicensed (default tier) install
  docs/tag-list.md                     Every simulated Historian tag, with unit and description

Then checks the result offline:
  * every Atlas catalog regex matches the expected number of simulated tag names
  * every equipment property points at a tag instance a map actually creates
  * every class, property and enum used by a map is declared in that domain's library
  * every integrate() in the simulator points at a tag in the same sequence

Run from anywhere: python3 tools/build.py
"""
from __future__ import annotations

import json
import re
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

DATASET = "Proxa ZLD"            # Historian dataset the Collector writes to
SOURCE_ALIAS = "historian-proxa"  # Connect source name (its alias) that publishes the dataset
CATALOG = f"{SOURCE_ALIAS}/{DATASET}"
NAME_TEMPLATE = "[Area Code, 000]-[Instrument Code]-[Equipment Number][Loop].PV"
DESC_TEMPLATE = "[Equipment] [Equipment Number] [Measure]"

# --------------------------------------------------------------------------------------------
# 1. The simulated plant: a mine-water reclamation plant with a zero liquid discharge (ZLD) train
# --------------------------------------------------------------------------------------------
# Each analog signal: (loop, instrument code, measure, uom, format, values per step)
# Each sequence's State tag is named "[Equipment Number, <prefix>00].State", e.g. RO01.State.

SEQUENCES = {
    "FeedWater": {
        "area": "110", "equipment": "Feed Water Monitor", "numbers": "1", "prefix": "FW",
        "steps": [("10", "random(180, 420)"), ("20", "random(30, 90)"),
                  ("10", "random(180, 420)"), ("30", "random(15, 45)")],
        "states": {"10": "Normal", "20": "High salinity event", "30": "Low dam level"},
        "signals": [
            ("1", "FIT", "Flow", "m³/h", "0.0",
             ["flat(5.0, 460.0, 12.0)", "flat(5.0, 455.0, 12.0)", "flat(5.0, 460.0, 12.0)", "ramp(5.0, 240.0, 10.0)"]),
            ("2", "PHT", "pH", "pH", "0.00",
             ["flat(10.0, 5.9, 0.1)", "ramp(10.0, 4.6, 0.1)", "flat(10.0, 5.9, 0.1)", "flat(10.0, 6.1, 0.1)"]),
            ("3", "CIT", "Conductivity", "µS/cm", "0",
             ["flat(10.0, 6400.0, 150.0)", "ramp(10.0, 9800.0, 200.0)", "flat(10.0, 6400.0, 150.0)", "flat(10.0, 7100.0, 150.0)"]),
            ("4", "AIT", "Sulfate", "mg/L", "0",
             ["flat(30.0, 2800.0, 60.0)", "ramp(30.0, 4300.0, 80.0)", "flat(30.0, 2800.0, 60.0)", "flat(30.0, 3000.0, 60.0)"]),
        ],
    },
    "UFSkids": {
        "area": "120", "equipment": "UF Skid", "numbers": "1-2", "prefix": "UF",
        "steps": [("0", "random(10, 40)"),
                  ("20", "random(25, 40)"), ("30", "random(1, 2)"),
                  ("20", "random(25, 40)"), ("30", "random(1, 2)"),
                  ("20", "random(25, 40)"), ("30", "random(1, 2)"),
                  ("20", "random(25, 40)"), ("40", "random(10, 20)")],
        "states": {"0": "Standby", "20": "Filtration", "30": "Backwash", "40": "Chemically enhanced backwash"},
        "signals": [
            ("1", "FIT", "Filtrate Flow", "m³/h", "0.0",
             ["flat(5.0, 0.0, 0.0)", "flat(5.0, 232.0, 5.0)", "flat(5.0, 0.0, 0.0)", "flat(5.0, 232.0, 5.0)",
              "flat(5.0, 0.0, 0.0)", "flat(5.0, 230.0, 5.0)", "flat(5.0, 0.0, 0.0)", "flat(5.0, 228.0, 5.0)",
              "flat(5.0, 0.0, 0.0)"]),
            # Sawtooth: TMP climbs through each filtration run, backwash knocks it back, and the
            # floor creeps up until the chemically enhanced backwash resets it. Fouling, visible.
            ("2", "PDIT", "Transmembrane Pressure", "kPa", "0.0",
             ["flat(5.0, 2.0, 0.5)", "ramp(5.0, 48.0, 1.0)", "flat(5.0, 12.0, 2.0)", "ramp(5.0, 54.0, 1.0)",
              "flat(5.0, 14.0, 2.0)", "ramp(5.0, 60.0, 1.0)", "flat(5.0, 16.0, 2.0)", "ramp(5.0, 68.0, 1.2)",
              "ramp(5.0, 3.0, 0.5)"]),
            ("3", "AIT", "Filtrate Turbidity", "NTU", "0.000",
             ["flat(10.0, 0.05, 0.01)", "flat(10.0, 0.06, 0.02)", "flat(10.0, 0.3, 0.1)", "flat(10.0, 0.06, 0.02)",
              "flat(10.0, 0.3, 0.1)", "flat(10.0, 0.07, 0.02)", "flat(10.0, 0.3, 0.1)", "flat(10.0, 0.08, 0.02)",
              "flat(10.0, 0.05, 0.01)"]),
            ("4", "FQ", "Filtrate Total", "m³", "#,##0.0",
             ["integrate([Area Code, 000]-FIT-[Equipment Number]1.PV, hour, false)"]),
        ],
    },
    "ROTrains": {
        "area": "210", "equipment": "RO Train", "numbers": "1-3", "prefix": "RO",
        "steps": [("0", "random(10, 40)"), ("10", "random(3, 8)"), ("20", "random(180, 360)"),
                  ("25", "random(5, 20)"), ("20", "random(120, 300)"), ("30", "random(45, 90)")],
        "states": {"0": "Offline", "10": "Flush and startup", "20": "Production",
                   "25": "High differential pressure", "30": "Clean-in-place"},
        "signals": [
            ("1", "FIT", "Feed Flow", "m³/h", "0.0",
             ["flat(5.0, 0.0, 0.0)", "ramp(5.0, 150.0, 3.0)", "flat(5.0, 152.0, 3.0)", "flat(5.0, 140.0, 4.0)",
              "flat(5.0, 150.0, 3.0)", "flat(5.0, 30.0, 2.0)"]),
            ("2", "FIT", "Permeate Flow", "m³/h", "0.0",
             ["flat(5.0, 0.0, 0.0)", "ramp(5.0, 105.0, 2.0)", "ramp(5.0, 101.0, 2.0)", "ramp(5.0, 92.0, 3.0)",
              "ramp(5.0, 96.0, 2.0)", "flat(5.0, 0.0, 0.0)"]),
            ("3", "PIT", "Feed Pressure", "bar", "0.0",
             ["flat(5.0, 1.2, 0.1)", "ramp(5.0, 38.0, 0.5)", "ramp(5.0, 42.0, 0.5)", "ramp(5.0, 46.0, 0.6)",
              "ramp(5.0, 47.0, 0.6)", "flat(5.0, 4.5, 0.3)"]),
            # Differential pressure climbs through production (membrane fouling) and resets after CIP.
            ("4", "PDIT", "Differential Pressure", "bar", "0.00",
             ["flat(5.0, 0.1, 0.02)", "ramp(5.0, 1.4, 0.05)", "ramp(5.0, 2.1, 0.06)", "ramp(5.0, 3.2, 0.08)",
              "ramp(5.0, 3.4, 0.08)", "flat(5.0, 0.8, 0.05)"]),
            ("5", "CIT", "Permeate Conductivity", "µS/cm", "0",
             ["flat(10.0, 40.0, 5.0)", "ramp(10.0, 180.0, 10.0)", "ramp(10.0, 210.0, 8.0)", "ramp(10.0, 290.0, 10.0)",
              "ramp(10.0, 260.0, 10.0)", "flat(10.0, 900.0, 60.0)"]),
            ("6", "VT", "HP Pump Vibration", "mm/s", "0.00",
             ["flat(10.0, 0.2, 0.05)", "ramp(10.0, 2.2, 0.2)", "ramp(10.0, 2.8, 0.25)", "ramp(10.0, 3.4, 0.3)",
              "ramp(10.0, 3.6, 0.3)", "flat(10.0, 0.9, 0.2)"]),
            ("7", "TT", "HP Pump Bearing Temperature", "°C", "0.0",
             ["flat(15.0, 26.0, 0.4)", "ramp(15.0, 48.0, 0.8)", "ramp(15.0, 61.0, 1.0)", "ramp(15.0, 64.0, 1.0)",
              "ramp(15.0, 66.0, 1.0)", "ramp(15.0, 38.0, 0.8)"]),
            ("8", "JT", "HP Pump Power", "kW", "0",
             ["flat(5.0, 0.0, 0.0)", "ramp(5.0, 310.0, 6.0)", "ramp(5.0, 335.0, 6.0)", "ramp(5.0, 360.0, 8.0)",
              "ramp(5.0, 365.0, 8.0)", "flat(5.0, 45.0, 4.0)"]),
            ("9", "FQ", "Permeate Total", "m³", "#,##0.0",
             ["integrate([Area Code, 000]-FIT-[Equipment Number]2.PV, hour, false)"]),
        ],
    },
    "BrineConcentrator": {
        "area": "310", "equipment": "Brine Concentrator", "numbers": "1", "prefix": "BC",
        "steps": [("0", "random(15, 40)"), ("10", "random(20, 45)"), ("20", "random(300, 600)"),
                  ("25", "random(10, 30)"), ("20", "random(240, 480)"), ("30", "random(40, 90)")],
        "states": {"0": "Standby", "10": "Heat-up", "20": "Concentrating", "25": "Scaling upset", "30": "Wash"},
        "signals": [
            ("1", "FIT", "Feed Flow", "m³/h", "0.0",
             ["flat(5.0, 0.0, 0.0)", "ramp(5.0, 90.0, 3.0)", "flat(5.0, 132.0, 4.0)", "flat(5.0, 110.0, 6.0)",
              "flat(5.0, 130.0, 4.0)", "flat(5.0, 20.0, 2.0)"]),
            ("2", "FIT", "Distillate Flow", "m³/h", "0.0",
             ["flat(5.0, 0.0, 0.0)", "ramp(5.0, 60.0, 3.0)", "flat(5.0, 118.0, 3.0)", "ramp(5.0, 92.0, 4.0)",
              "flat(5.0, 116.0, 3.0)", "flat(5.0, 0.0, 0.0)"]),
            ("3", "AIT", "Concentrate TDS", "g/L", "0",
             ["flat(30.0, 60.0, 2.0)", "ramp(30.0, 150.0, 4.0)", "flat(30.0, 240.0, 6.0)", "ramp(30.0, 275.0, 6.0)",
              "flat(30.0, 240.0, 6.0)", "ramp(30.0, 40.0, 3.0)"]),
            ("4", "JT", "Vapour Compressor Power", "kW", "0",
             ["flat(5.0, 0.0, 0.0)", "ramp(5.0, 1200.0, 20.0)", "flat(5.0, 1480.0, 25.0)", "ramp(5.0, 1620.0, 30.0)",
              "flat(5.0, 1490.0, 25.0)", "flat(5.0, 80.0, 5.0)"]),
            ("5", "VT", "Vapour Compressor Vibration", "mm/s", "0.00",
             ["flat(10.0, 0.3, 0.05)", "ramp(10.0, 2.5, 0.2)", "flat(10.0, 2.9, 0.25)", "ramp(10.0, 4.8, 0.3)",
              "flat(10.0, 3.0, 0.25)", "flat(10.0, 0.6, 0.1)"]),
            ("6", "TT", "Sump Temperature", "°C", "0.0",
             ["flat(15.0, 35.0, 0.5)", "ramp(15.0, 98.0, 0.8)", "flat(15.0, 102.0, 0.6)", "flat(15.0, 103.5, 0.8)",
              "flat(15.0, 102.0, 0.6)", "ramp(15.0, 60.0, 1.0)"]),
        ],
    },
    "Crystallizer": {
        "area": "320", "equipment": "Crystallizer", "numbers": "1", "prefix": "CR",
        "steps": [("0", "random(20, 60)"), ("10", "random(20, 40)"), ("20", "random(300, 720)"),
                  ("30", "random(60, 120)")],
        "states": {"0": "Standby", "10": "Startup", "20": "Crystallizing", "30": "Boil-out"},
        "signals": [
            ("1", "FIT", "Feed Flow", "m³/h", "0.0",
             ["flat(5.0, 0.0, 0.0)", "ramp(5.0, 12.0, 0.5)", "flat(5.0, 14.0, 0.6)", "flat(5.0, 2.0, 0.2)"]),
            ("2", "FIT", "Condensate Flow", "m³/h", "0.0",
             ["flat(5.0, 0.0, 0.0)", "ramp(5.0, 9.0, 0.4)", "flat(5.0, 12.2, 0.5)", "flat(5.0, 1.5, 0.2)"]),
            ("3", "WIT", "Salt Production", "t/h", "0.00",
             ["flat(30.0, 0.0, 0.0)", "ramp(30.0, 0.4, 0.05)", "flat(30.0, 1.35, 0.08)", "flat(30.0, 0.0, 0.0)"]),
            ("4", "JT", "Vapour Compressor Power", "kW", "0",
             ["flat(5.0, 0.0, 0.0)", "ramp(5.0, 520.0, 10.0)", "flat(5.0, 610.0, 12.0)", "flat(5.0, 150.0, 8.0)"]),
            ("5", "VT", "Vapour Compressor Vibration", "mm/s", "0.00",
             ["flat(10.0, 0.3, 0.05)", "ramp(10.0, 2.0, 0.2)", "ramp(10.0, 2.6, 0.25)", "flat(10.0, 0.8, 0.1)"]),
            ("6", "LIT", "Level", "%", "0.0",
             ["flat(10.0, 20.0, 1.0)", "ramp(10.0, 55.0, 1.5)", "flat(10.0, 62.0, 2.0)", "ramp(10.0, 15.0, 1.0)"]),
        ],
    },
    "ProductWater": {
        "area": "410", "equipment": "Product Water Monitor", "numbers": "1", "prefix": "PW",
        "steps": [("10", "random(240, 600)"), ("20", "random(5, 25)"), ("10", "random(240, 600)")],
        "states": {"10": "To reuse", "20": "Off-spec, diverted"},
        "signals": [
            ("1", "FIT", "Flow", "m³/h", "0.0",
             ["flat(5.0, 410.0, 10.0)", "flat(5.0, 60.0, 8.0)", "flat(5.0, 405.0, 10.0)"]),
            ("2", "CIT", "Conductivity", "µS/cm", "0",
             ["flat(10.0, 185.0, 15.0)", "ramp(10.0, 950.0, 30.0)", "flat(10.0, 185.0, 15.0)"]),
            ("3", "PHT", "pH", "pH", "0.00",
             ["flat(10.0, 7.3, 0.08)", "flat(10.0, 6.6, 0.1)", "flat(10.0, 7.3, 0.08)"]),
            ("4", "AIT", "Turbidity", "NTU", "0.000",
             ["flat(10.0, 0.08, 0.02)", "flat(10.0, 0.6, 0.1)", "flat(10.0, 0.08, 0.02)"]),
            ("5", "FQ", "Volume Total", "m³", "#,##0.0",
             ["integrate([Area Code, 000]-FIT-[Equipment Number]1.PV, hour, false)"]),
        ],
    },
}


def simulator_config() -> dict:
    seqs = {}
    for name, s in SEQUENCES.items():
        tags = [{
            "name": f"[Equipment Number, {s['prefix']}00].[Measure]",
            "description": DESC_TEMPLATE,
            "uom": s["states"],
            "fields": {"Measure": "State"},
            "type": "System.Int32",
            "format": "0",
            "values": ["step"],
        }]
        for loop, code, measure, uom, fmt, values in s["signals"]:
            tags.append({
                "name": NAME_TEMPLATE,
                "description": DESC_TEMPLATE,
                "uom": {"1": uom},
                "fields": {"Measure": measure, "Instrument Code": code, "Loop": loop},
                "type": "System.Double",
                "format": fmt,
                "values": values,
            })
        seqs[name] = {
            "map": [
                {"name": "Area Code", "data": s["area"]},
                {"name": "Equipment", "data": s["equipment"]},
                {"name": "Equipment Number", "data": s["numbers"]},
            ],
            "steps": [{"value": v, "duration": d} for v, d in s["steps"]],
            "tags": tags,
        }
    return {"Backfill": 7, "Sequences": seqs}


# --------------------------------------------------------------------------------------------
# 2. Expand the simulator config into concrete tag names (what the Historian will hold)
# --------------------------------------------------------------------------------------------

def _numbers(data: str) -> list[int]:
    out = []
    for part in data.split(","):
        part = part.strip()
        if "-" in part:
            a, b = part.split("-")
            out.extend(range(int(a), int(b) + 1))
        else:
            out.append(int(part))
    return out


def _fmt(value, fmt: str | None) -> str:
    if fmt is None:
        return str(value)
    zeros = re.search(r"0+", fmt)
    if not zeros:
        return str(value)
    padded = str(int(value)).zfill(len(zeros.group(0)))
    return fmt[: zeros.start()] + padded + fmt[zeros.end():]


def _render(template: str, fields: dict) -> str:
    def sub(m):
        name, _, fmt = m.group(1).partition(",")
        name, fmt = name.strip(), fmt.strip() or None
        if name not in fields:
            raise KeyError(f"placeholder [{name}] has no field in {template!r}")
        return _fmt(fields[name], fmt) if fmt else str(fields[name])
    return re.sub(r"\[([^\]]+)\]", sub, template)


def expand_tags(cfg: dict) -> list[dict]:
    tags = []
    for seq_name, seq in cfg["Sequences"].items():
        base = {m["name"]: m["data"] for m in seq["map"]}
        for num in _numbers(base["Equipment Number"]):
            fields = dict(base, **{"Equipment Number": num})
            names_here = []
            for t in seq["tags"]:
                f = dict(fields, **t["fields"])
                name = _render(t["name"], f)
                names_here.append(name)
                uom = t.get("uom", {})
                tags.append({
                    "sequence": seq_name, "name": name, "description": _render(t["description"], f),
                    "uom": uom.get("1", "enumeration") if list(uom) == ["1"] else "enumeration",
                    "type": t["type"], "integrates": [],
                })
                for v in t["values"]:
                    m = re.match(r"integrate\((.+),\s*(second|minute|hour)\b", v)
                    if m:
                        tags[-1]["integrates"].append(_render(m.group(1).strip(), f))
            for t in tags:
                if t["name"] in names_here:
                    for ref in t["integrates"]:
                        if ref not in names_here:
                            raise ValueError(f"{t['name']} integrates {ref}, which is not in its sequence instance")
    names = [t["name"] for t in tags]
    dupes = {n for n in names if names.count(n) > 1}
    if dupes:
        raise ValueError(f"duplicate tag names: {sorted(dupes)}")
    return tags


# --------------------------------------------------------------------------------------------
# 3. Atlas: type libraries (one per domain, so each domain stays small) and domains
# --------------------------------------------------------------------------------------------

AC = "urn:atlas:ontology:atlas-common:"
ISA = "urn:atlas:ontology:isa95-equipment:"


def tvq_property(lib, name, label, comment, enum=None):
    restriction = {
        "@type": "owl:Restriction",
        "owl:onProperty": {"@id": "atlas-common:Value"},
        "owl:allValuesFrom": {"@id": "xsd:long" if enum else "xsd:double"},
    }
    if enum:
        restriction["enumType"] = f"{lib}:{enum}"
    return {
        "@id": f"{lib}:{name}", "@type": "owl:ObjectProperty", "rdfs:label": label, "rdfs:comment": comment,
        "rdfs:range": {"@type": "owl:Class", "owl:intersectionOf": {"@list": [{"@id": "atlas-common:TVQ"}, restriction]}},
    }


def enum_type(lib, name, label, states):
    return {
        "@id": f"{lib}:{name}", "@type": "owl:Class", "rdfs:label": label,
        "rdfs:comment": f"Operating state of a {label.lower().replace(' state', '')}, as the integer code its State tag carries.",
        "rdfs:subClassOf": [{"@id": "atlas:NodeBase"}, {"@id": "atlas:EnumerationType"}],
        "enumKeyType": "xsd:long",
        "enumMembers": [
            {"rdfs:label": text, "enumKey": {"@type": "xsd:long", "@value": key},
             "enumName": re.sub(r"[^A-Za-z0-9]", "", text.title())}
            for key, text in states.items()
        ],
    }


def unit_class(lib, name, label, comment, props):
    return {
        "@id": f"{lib}:{name}", "@type": "owl:Class", "rdfs:label": label,
        "rdfs:comment": comment + " Its historian signals are Tag entities it contains via "
                                  "isa95-equipment:equipmentContainsTag; each signal property references the matching tag's Data.",
        "rdfs:subClassOf": [{"@id": "isa95-equipment:Unit"}] + [
            {"@type": "owl:Restriction", "owl:onProperty": {"@id": f"{lib}:{p}"},
             "owl:minCardinality": {"@type": "xsd:nonNegativeInteger", "@value": "0"}}
            for p in props
        ],
    }


def feeds_types(lib, medium_note):
    return [
        {
            "@id": f"{lib}:FeedNode", "@type": "owl:Class", "rdfs:label": "Feed Node",
            "rdfs:comment": "A piece of supply infrastructure outside the modeled units (dam, tank, store, bagging line). "
                            "Participates in the feeds topology.",
            "rdfs:subClassOf": {"@id": "atlas:NodeBase"},
        },
        {
            "@id": f"{lib}:feeds", "@type": "owl:Class", "rdfs:label": "Feeds",
            "rdfs:comment": f"Directed supply edge: Source feeds Target. {medium_note}",
            "rdfs:subClassOf": [
                {"@id": "atlas-common:feeds"},
                {"@type": "owl:Restriction", "owl:onProperty": {"@id": "atlas:Source"}, "owl:allValuesFrom": {"@id": "atlas:NodeBase"}},
                {"@type": "owl:Restriction", "owl:onProperty": {"@id": "atlas:Target"}, "owl:allValuesFrom": {"@id": "atlas:NodeBase"}},
            ],
            "inverseName": "fedBy",
            "inverseProperty": f"{lib}:fedBy",
            "traversalProperty": f"{lib}:feeds/traversal",
        },
        {"@id": f"{lib}:fedBy", "@type": "owl:ObjectProperty", "rdfs:label": "fedBy",
         "owl:inverseOf": {"@id": f"{lib}:feeds/traversal"}},
        {"@id": f"{lib}:feeds/traversal", "@type": "owl:ObjectProperty", "rdfs:label": "Feeds",
         "rdfs:domain": {"@id": "atlas:NodeBase"}, "rdfs:range": {"@id": "atlas:NodeBase"}},
    ]


def library_doc(lib, label, comment, graph):
    return {
        "@context": ["atlas-core.jsonld", "atlas-common.jsonld", "isa95-equipment.jsonld",
                     {lib: f"urn:atlas:ontology:{lib}:"}],
        "@graph": [{"@id": f"urn:atlas:ontology:{lib}", "@type": "owl:Ontology", "rdfs:label": label,
                    "rdfs:comment": comment}] + graph,
    }


def domain_doc(domain, lib, label, comment):
    return {
        "@context": ["../../libraries/atlas-core.jsonld", "../../libraries/atlas-common.jsonld",
                     "../../libraries/isa95-equipment.jsonld", f"../../libraries/{lib}.jsonld",
                     {domain: f"urn:atlas:ontology:{domain}:"}],
        "@graph": [{"@id": f"urn:atlas:ontology:{domain}", "@type": "owl:Ontology", "rdfs:label": label,
                    "rdfs:comment": comment}],
    }


# ---- instance-map helpers (same shapes as the shipped watertreatment example) ----

def static(value):
    return [{"type": "StaticStrategy", "value": value}]


def node(id_, name, type_urn, label, description=None, props=None):
    n = {"id": id_, "name": name, "type": type_urn, "instanceId": id_, "label": label}
    p = {AC + "Description": static(description or label)} if description is not False else {}
    p.update(props or {})
    if p:
        n["properties"] = p
    return n


def rel(type_urn, source, target, label, prefix):
    rid = f"{prefix}-{source}-{target}"
    return {"id": rid, "name": f"{prefix} ({source} -> {target})", "type": type_urn, "instanceId": rid,
            "source": source, "target": target, "label": label}


def hierarchy(site_id, site_label, areas):
    """areas: [(area_id, area_label, pu_id, pu_label)]"""
    out = [node(site_id, site_label, ISA + "Site", site_label)]
    for area_id, area_label, pu_id, pu_label in areas:
        out.append(node(area_id, area_label, ISA + "Area", area_label))
        out.append(rel(ISA + "siteContains", site_id, area_id, f"Contains {area_label}", "contains"))
        out.append(node(pu_id, pu_label, ISA + "ProductionUnit", pu_label))
        out.append(rel(ISA + "areaContains", area_id, pu_id, f"Contains {pu_label}", "contains"))
    return out


class Signal:
    """One equipment property bound, through a tag entity, to a simulated Historian tag."""

    def __init__(self, prop, tag_regex_body, kind="AnalogTag", label=None):
        self.prop = prop                 # property local name in the domain library
        self.body = tag_regex_body       # tag name with (?<Num>...) in it, no anchors
        self.kind = kind                 # AnalogTag | IntegerTag
        self.label = label or prop


def tag_maps(lib, eq_prefix, nums, signals):
    """Catalog-driven tag entities + equipmentContainsTag relationships for one equipment class."""
    alternation = "|".join(str(n) for n in nums)
    maps, rels = [], []
    for s in signals:
        regex = "^" + s.body.replace("(?<Num>)", f"(?<Num>{alternation})") + "$"
        transforms = {"name": {"regex": regex}}
        fields = [{"name": "Num", "data": "[catalog.Num]"}, {"name": "Tag", "data": "[catalog.name]"},
                  {"name": "Descr", "data": "[catalog.description]"}]
        props = {AC + "Description": static("[Descr]")}
        if s.kind == "AnalogTag":
            transforms["uom"] = {"regex": "\"1\"\\s*:\\s*\"(?<Unit>[^\"]*)\""}
            fields.append({"name": "Unit", "data": "[catalog.Unit]"})
            props[AC + "UOM"] = static("[Unit]")
        fields.append({"name": "Fmt", "data": "[catalog.format]"})
        props[AC + "Format"] = static("[Fmt]")
        props[AC + "Data"] = [{"type": "BoundStrategy", "bindingPath": f"{CATALOG}/[Tag]"}]
        maps.append({
            "id": f"tags-{eq_prefix}-{s.prop}", "name": f"{eq_prefix} {s.label} tags",
            "type": AC + s.kind, "instanceId": f"{eq_prefix}-[Num]-{s.prop}", "label": "[Descr]",
            "sources": {"catalog": {"bindingPath": CATALOG, "transforms": transforms}},
            "map": fields, "properties": props,
        })
        rels.append({
            "id": f"containsTag-{eq_prefix}-{s.prop}", "name": f"{eq_prefix} contains {s.label} tag",
            "type": ISA + "equipmentContainsTag", "instanceId": f"containsTag-{eq_prefix}-[Num]-{s.prop}",
            "sources": {"catalog": {"bindingPath": CATALOG, "transforms": {"name": {"regex": regex}}}},
            "map": [{"name": "Num", "data": "[catalog.Num]"}],
            "source": f"{eq_prefix}-[Num]", "target": f"{eq_prefix}-[Num]-{s.prop}",
        })
    return maps, rels


def equipment(lib, cls, eq_prefix, num, label, description, parent_pu, signals):
    lib_urn = f"urn:atlas:ontology:{lib}:"
    eq_id = f"{eq_prefix}-{num}"
    props = {AC + "Description": static(description)}
    for s in signals:
        props[lib_urn + s.prop] = [{"type": "ReferenceStrategy", "instanceUri": f"{eq_id}-{s.prop}",
                                    "propertyUri": AC + "Data"}]
    n = {"id": eq_id, "name": label, "type": lib_urn + cls, "instanceId": eq_id, "label": label, "properties": props}
    r = rel(ISA + "productionUnitContains", parent_pu, eq_id, f"Contains {label}", "contains")
    return [n, r]


S = re.escape  # shorthand when writing tag-name regex bodies


def area_tag(area, code, loop):
    return f"{area}-{code}-(?<Num>){loop}\\.PV"


def state_tag(prefix):
    return f"{prefix}0(?<Num>)\\.State"


# ---- Domain 1: Treatment Process (process engineering / operations) ----

def build_process():
    lib, dom = "proxa-process-types", "proxa-process"
    L = f"urn:atlas:ontology:{lib}:"
    st = SEQUENCES
    graph = [
        enum_type(lib, "UFSkidStateEnum", "UF Skid State", st["UFSkids"]["states"]),
        enum_type(lib, "ROTrainStateEnum", "RO Train State", st["ROTrains"]["states"]),
        enum_type(lib, "BrineConcentratorStateEnum", "Brine Concentrator State", st["BrineConcentrator"]["states"]),
        enum_type(lib, "CrystallizerStateEnum", "Crystallizer State", st["Crystallizer"]["states"]),
        tvq_property(lib, "UFSkidState", "UF Skid State", "Operating state of the UF skid; Value is a UFSkidStateEnum code.", "UFSkidStateEnum"),
        tvq_property(lib, "ROTrainState", "RO Train State", "Operating state of the RO train; Value is a ROTrainStateEnum code.", "ROTrainStateEnum"),
        tvq_property(lib, "BrineConcentratorState", "Brine Concentrator State", "Value is a BrineConcentratorStateEnum code.", "BrineConcentratorStateEnum"),
        tvq_property(lib, "CrystallizerState", "Crystallizer State", "Value is a CrystallizerStateEnum code.", "CrystallizerStateEnum"),
        tvq_property(lib, "FiltrateFlow", "Filtrate Flow", "UF filtrate flow (m3/h)."),
        tvq_property(lib, "TransmembranePressure", "Transmembrane Pressure", "UF transmembrane pressure (kPa). Climbs through each filtration run; the floor creeping up is irreversible fouling."),
        tvq_property(lib, "FeedFlow", "Feed Flow", "Flow into the unit (m3/h)."),
        tvq_property(lib, "PermeateFlow", "Permeate Flow", "RO permeate flow (m3/h). Recovery is permeate over feed."),
        tvq_property(lib, "FeedPressure", "Feed Pressure", "RO feed pressure after the high pressure pump (bar)."),
        tvq_property(lib, "DifferentialPressure", "Differential Pressure", "Pressure drop across the RO membrane array (bar). Rising DP is fouling; CIP resets it."),
        tvq_property(lib, "PermeateTotal", "Permeate Total", "Lifetime permeate totaliser (m3)."),
        tvq_property(lib, "DistillateFlow", "Distillate Flow", "Brine concentrator distillate returned as product water (m3/h)."),
        tvq_property(lib, "ConcentrateTDS", "Concentrate TDS", "Total dissolved solids of the concentrated brine (g/L)."),
        tvq_property(lib, "SaltProduction", "Salt Production", "Dry salt leaving the crystallizer (t/h). The only thing that leaves a ZLD plant that is not water."),
        tvq_property(lib, "Level", "Level", "Crystallizer body level (%)."),
        unit_class(lib, "UltrafiltrationSkid", "Ultrafiltration Skid", "Pressurised UF pretreatment ahead of the RO trains.",
                   ["UFSkidState", "FiltrateFlow", "TransmembranePressure"]),
        unit_class(lib, "ReverseOsmosisTrain", "Reverse Osmosis Train", "High pressure RO desalination train. Permeate goes to product water, concentrate goes to the brine concentrator.",
                   ["ROTrainState", "FeedFlow", "PermeateFlow", "FeedPressure", "DifferentialPressure", "PermeateTotal"]),
        unit_class(lib, "BrineConcentrator", "Brine Concentrator", "Mechanical vapour recompression evaporator that concentrates RO brine and returns distillate.",
                   ["BrineConcentratorState", "FeedFlow", "DistillateFlow", "ConcentrateTDS"]),
        unit_class(lib, "Crystallizer", "Crystallizer", "Forced circulation crystallizer that takes concentrated brine to dry salt, closing the zero liquid discharge loop.",
                   ["CrystallizerState", "FeedFlow", "SaltProduction", "Level"]),
    ] + feeds_types(lib, "The medium (feed water, filtrate, permeate, concentrate, brine, distillate, salt) is named in the edge's label.")
    library = library_doc(lib, "Proxa Process Types",
                          "Treatment process types for a mine water reclamation plant with a zero liquid discharge train: "
                          "UF pretreatment, RO desalination, brine concentration and crystallisation, plus the water flow topology.",
                          graph)
    ontology = domain_doc(dom, lib, "Proxa ZLD Plant: Treatment Process",
                          "Process engineering's slice of the Proxa ZLD demo plant: how water moves from the mine water dam "
                          "through UF, RO, the brine concentrator and the crystallizer, and what each unit is doing right now.")

    plant = hierarchy("PX-Site", "Proxa ZLD Demo Plant", [
        ("PX-Area-Pretreatment", "Pretreatment (120)", "PX-PU-Pretreatment", "Ultrafiltration"),
        ("PX-Area-Desalination", "Desalination (210)", "PX-PU-Desalination", "Reverse Osmosis"),
        ("PX-Area-Brine", "Brine Management (310-320)", "PX-PU-Brine", "Zero Liquid Discharge"),
    ])

    uf = [Signal("UFSkidState", state_tag("UF"), "IntegerTag", "State"),
          Signal("FiltrateFlow", area_tag("120", "FIT", "1")),
          Signal("TransmembranePressure", area_tag("120", "PDIT", "2"))]
    ro = [Signal("ROTrainState", state_tag("RO"), "IntegerTag", "State"),
          Signal("FeedFlow", area_tag("210", "FIT", "1")),
          Signal("PermeateFlow", area_tag("210", "FIT", "2")),
          Signal("FeedPressure", area_tag("210", "PIT", "3")),
          Signal("DifferentialPressure", area_tag("210", "PDIT", "4")),
          Signal("PermeateTotal", area_tag("210", "FQ", "9"))]
    bc = [Signal("BrineConcentratorState", state_tag("BC"), "IntegerTag", "State"),
          Signal("FeedFlow", area_tag("310", "FIT", "1")),
          Signal("DistillateFlow", area_tag("310", "FIT", "2")),
          Signal("ConcentrateTDS", area_tag("310", "AIT", "3"))]
    cr = [Signal("CrystallizerState", state_tag("CR"), "IntegerTag", "State"),
          Signal("FeedFlow", area_tag("320", "FIT", "1")),
          Signal("SaltProduction", area_tag("320", "WIT", "3")),
          Signal("Level", area_tag("320", "LIT", "6"))]

    eq = []
    for n in (1, 2):
        eq += equipment(lib, "UltrafiltrationSkid", "UF", n, f"UF Skid {n}", f"UF Skid {n}: pressurised ultrafiltration ahead of RO.", "PX-PU-Pretreatment", uf)
    for n in (1, 2, 3):
        eq += equipment(lib, "ReverseOsmosisTrain", "RO", n, f"RO Train {n}", f"RO Train {n}: two-stage high pressure reverse osmosis.", "PX-PU-Desalination", ro)
    eq += equipment(lib, "BrineConcentrator", "BC", 1, "Brine Concentrator 1", "MVR brine concentrator taking combined RO concentrate.", "PX-PU-Brine", bc)
    eq += equipment(lib, "Crystallizer", "CR", 1, "Crystallizer 1", "Forced circulation crystallizer producing dry salt.", "PX-PU-Brine", cr)
    for cls_prefix, nums, sigs in (("UF", [1, 2], uf), ("RO", [1, 2, 3], ro), ("BC", [1], bc), ("CR", [1], cr)):
        m, r = tag_maps(lib, cls_prefix, nums, sigs)
        eq += m + r

    FN = L + "FeedNode"
    FE = L + "feeds"
    flow = [node("PX-DAM", "Mine Water Dam", FN, "Mine Water Dam", False),
            node("PX-PRODUCT-TANK", "Product Water Tank", FN, "Product Water Tank", False),
            node("PX-SALT-BAGGING", "Salt Bagging", FN, "Salt Bagging", False)]
    edges = [("PX-DAM", "UF-1", "Mine water"), ("PX-DAM", "UF-2", "Mine water")]
    edges += [(f"UF-{u}", f"RO-{r}", "Filtrate") for u in (1, 2) for r in (1, 2, 3)]
    edges += [(f"RO-{r}", "PX-PRODUCT-TANK", "Permeate") for r in (1, 2, 3)]
    edges += [(f"RO-{r}", "BC-1", "RO concentrate") for r in (1, 2, 3)]
    edges += [("BC-1", "PX-PRODUCT-TANK", "Distillate"), ("BC-1", "CR-1", "Concentrated brine"),
              ("CR-1", "PX-PRODUCT-TANK", "Condensate"), ("CR-1", "PX-SALT-BAGGING", "Salt")]
    flow += [rel(FE, s, t, f"{medium} to {t}", "feeds") for s, t, medium in edges]

    return dom, lib, library, ontology, {"plant": plant, "equipment": eq, "flow": flow}


# ---- Domain 2: Asset Health (maintenance / reliability) ----

def build_assets():
    lib, dom = "proxa-asset-types", "proxa-assets"
    L = f"urn:atlas:ontology:{lib}:"
    graph = [
        enum_type(lib, "ROTrainStateEnum", "RO Train State", SEQUENCES["ROTrains"]["states"]),
        tvq_property(lib, "ROTrainState", "RO Train State", "State of the RO train the asset belongs to; Value is a ROTrainStateEnum code. Tells maintenance whether a reading is under load.", "ROTrainStateEnum"),
        tvq_property(lib, "Vibration", "Vibration", "Overall velocity vibration (mm/s RMS)."),
        tvq_property(lib, "BearingTemperature", "Bearing Temperature", "Drive end bearing temperature (degrees C)."),
        tvq_property(lib, "MotorPower", "Motor Power", "Motor electrical power (kW)."),
        tvq_property(lib, "DischargePressure", "Discharge Pressure", "Pump discharge pressure (bar)."),
        tvq_property(lib, "DifferentialPressure", "Differential Pressure", "Pressure drop across the membrane rack (bar). The CIP trigger."),
        tvq_property(lib, "PermeateFlow", "Permeate Flow", "Permeate flow from the rack (m3/h). Falling flow at rising DP is fouling."),
        unit_class(lib, "HighPressurePump", "High Pressure Pump", "Multistage centrifugal pump feeding an RO train. The largest single energy consumer per cubic metre of permeate.",
                   ["ROTrainState", "Vibration", "BearingTemperature", "MotorPower", "DischargePressure"]),
        unit_class(lib, "MembraneRack", "RO Membrane Rack", "The pressure vessels and membrane elements of one RO train. A consumable asset: fouling, cleaning and replacement.",
                   ["ROTrainState", "DifferentialPressure", "PermeateFlow"]),
        unit_class(lib, "VapourCompressor", "Vapour Compressor", "Mechanical vapour recompression fan on the brine concentrator or crystallizer.",
                   ["Vibration", "MotorPower"]),
    ] + feeds_types(lib, "Here: a high pressure pump feeds the membrane rack it pressurises.")
    library = library_doc(lib, "Proxa Asset Types",
                          "Maintenance and reliability types for the Proxa ZLD demo plant: high pressure pumps, RO membrane racks and vapour compressors.",
                          graph)
    ontology = domain_doc(dom, lib, "Proxa ZLD Plant: Asset Health",
                          "Maintenance's slice of the Proxa ZLD demo plant: the rotating equipment and membranes that fail, "
                          "foul and get cleaned, with the condition signals that say when.")

    plant = hierarchy("PX-Site", "Proxa ZLD Demo Plant", [
        ("PX-Area-Desalination", "Desalination (210)", "PX-PU-ROAssets", "RO Rotating Equipment and Membranes"),
        ("PX-Area-Brine", "Brine Management (310-320)", "PX-PU-ZLDAssets", "ZLD Rotating Equipment"),
    ])
    hp = [Signal("ROTrainState", state_tag("RO"), "IntegerTag", "Train State"),
          Signal("Vibration", area_tag("210", "VT", "6")),
          Signal("BearingTemperature", area_tag("210", "TT", "7")),
          Signal("MotorPower", area_tag("210", "JT", "8")),
          Signal("DischargePressure", area_tag("210", "PIT", "3"))]
    mr = [Signal("ROTrainState", state_tag("RO"), "IntegerTag", "Train State"),
          Signal("DifferentialPressure", area_tag("210", "PDIT", "4")),
          Signal("PermeateFlow", area_tag("210", "FIT", "2"))]
    bcvc = [Signal("Vibration", area_tag("310", "VT", "5")), Signal("MotorPower", area_tag("310", "JT", "4"))]
    crvc = [Signal("Vibration", area_tag("320", "VT", "5")), Signal("MotorPower", area_tag("320", "JT", "4"))]

    eq = []
    for n in (1, 2, 3):
        eq += equipment(lib, "HighPressurePump", "HPP", n, f"HP Pump {n}", f"High pressure pump for RO Train {n}.", "PX-PU-ROAssets", hp)
        eq += equipment(lib, "MembraneRack", "MR", n, f"Membrane Rack {n}", f"Membrane rack of RO Train {n}.", "PX-PU-ROAssets", mr)
    eq += equipment(lib, "VapourCompressor", "BCVC", 1, "Brine Concentrator Vapour Compressor", "MVR fan on Brine Concentrator 1.", "PX-PU-ZLDAssets", bcvc)
    eq += equipment(lib, "VapourCompressor", "CRVC", 1, "Crystallizer Vapour Compressor", "MVR fan on Crystallizer 1.", "PX-PU-ZLDAssets", crvc)
    for p, nums, sigs in (("HPP", [1, 2, 3], hp), ("MR", [1, 2, 3], mr), ("BCVC", [1], bcvc), ("CRVC", [1], crvc)):
        m, r = tag_maps(lib, p, nums, sigs)
        eq += m + r
    links = [rel(L + "feeds", f"HPP-{n}", f"MR-{n}", f"High pressure feed to MR-{n}", "feeds") for n in (1, 2, 3)]
    return dom, lib, library, ontology, {"plant": plant, "equipment": eq, "links": links}


# ---- Domain 3: Water Quality and Compliance (environmental / QA) ----

def build_quality():
    lib, dom = "proxa-quality-types", "proxa-quality"
    graph = [
        enum_type(lib, "FeedWaterStateEnum", "Feed Water State", SEQUENCES["FeedWater"]["states"]),
        enum_type(lib, "ProductWaterStateEnum", "Product Water State", SEQUENCES["ProductWater"]["states"]),
        tvq_property(lib, "FeedWaterState", "Feed Water State", "Feed water condition; Value is a FeedWaterStateEnum code.", "FeedWaterStateEnum"),
        tvq_property(lib, "ProductWaterState", "Product Water State", "Where product water is going; Value is a ProductWaterStateEnum code. Off-spec water is diverted, not released.", "ProductWaterStateEnum"),
        tvq_property(lib, "Flow", "Flow", "Volumetric flow at the monitoring point (m3/h)."),
        tvq_property(lib, "pH", "pH", "pH at the monitoring point."),
        tvq_property(lib, "Conductivity", "Conductivity", "Electrical conductivity (uS/cm), the online proxy for dissolved salts."),
        tvq_property(lib, "Sulfate", "Sulfate", "Sulfate (mg/L). The signature contaminant of acid mine drainage."),
        tvq_property(lib, "Turbidity", "Turbidity", "Turbidity (NTU)."),
        tvq_property(lib, "VolumeTotal", "Volume Total", "Lifetime volume totaliser (m3). Water returned for reuse."),
        unit_class(lib, "FeedWaterMonitor", "Feed Water Monitor", "Online analysers on the mine water entering the plant. What the plant has to treat.",
                   ["FeedWaterState", "Flow", "pH", "Conductivity", "Sulfate"]),
        unit_class(lib, "ProductWaterMonitor", "Product Water Monitor", "Online analysers on water leaving the plant for reuse. The compliance number.",
                   ["ProductWaterState", "Flow", "Conductivity", "pH", "Turbidity", "VolumeTotal"]),
        unit_class(lib, "PermeateSamplePoint", "Permeate Sample Point", "Permeate quality off one RO train, the early warning for a membrane breach.",
                   ["Conductivity", "Flow"]),
    ]
    library = library_doc(lib, "Proxa Quality Types",
                          "Water quality and compliance types for the Proxa ZLD demo plant: feed and product water monitors and permeate sample points.",
                          graph)
    ontology = domain_doc(dom, lib, "Proxa ZLD Plant: Water Quality and Compliance",
                          "The environmental and QA slice of the Proxa ZLD demo plant: what comes in, what goes out, "
                          "and whether the water returned for reuse is in specification.")
    plant = hierarchy("PX-Site", "Proxa ZLD Demo Plant", [
        ("PX-Area-Monitoring", "Compliance Monitoring", "PX-PU-Monitoring", "Online Quality Monitoring"),
    ])
    fw = [Signal("FeedWaterState", state_tag("FW"), "IntegerTag", "State"),
          Signal("Flow", area_tag("110", "FIT", "1")),
          Signal("pH", area_tag("110", "PHT", "2")),
          Signal("Conductivity", area_tag("110", "CIT", "3")),
          Signal("Sulfate", area_tag("110", "AIT", "4"))]
    pw = [Signal("ProductWaterState", state_tag("PW"), "IntegerTag", "State"),
          Signal("Flow", area_tag("410", "FIT", "1")),
          Signal("Conductivity", area_tag("410", "CIT", "2")),
          Signal("pH", area_tag("410", "PHT", "3")),
          Signal("Turbidity", area_tag("410", "AIT", "4")),
          Signal("VolumeTotal", area_tag("410", "FQ", "5"))]
    ps = [Signal("Conductivity", area_tag("210", "CIT", "5")), Signal("Flow", area_tag("210", "FIT", "2"))]
    eq = []
    eq += equipment(lib, "FeedWaterMonitor", "FW", 1, "Feed Water Monitor", "Online analysers on mine water entering the plant.", "PX-PU-Monitoring", fw)
    eq += equipment(lib, "ProductWaterMonitor", "PW", 1, "Product Water Monitor", "Online analysers on product water leaving for reuse.", "PX-PU-Monitoring", pw)
    for n in (1, 2, 3):
        eq += equipment(lib, "PermeateSamplePoint", "PS", n, f"RO Train {n} Permeate", f"Permeate sample point on RO Train {n}.", "PX-PU-Monitoring", ps)
    for p, nums, sigs in (("FW", [1], fw), ("PW", [1], pw), ("PS", [1, 2, 3], ps)):
        m, r = tag_maps(lib, p, nums, sigs)
        eq += m + r
    return dom, lib, library, ontology, {"plant": plant, "equipment": eq}


# --------------------------------------------------------------------------------------------
# 4. Checks
# --------------------------------------------------------------------------------------------

def check_domain(dom, lib, library, maps, tag_names, errors):
    lib_urn = f"urn:atlas:ontology:{lib}:"
    declared = {n["@id"].split(":", 1)[1] for n in library["@graph"] if n["@id"].startswith(f"{lib}:")}
    class_props = {}
    for n in library["@graph"]:
        if n.get("@type") == "owl:Class" and isinstance(n.get("rdfs:subClassOf"), list):
            class_props[n["@id"].split(":", 1)[1]] = {
                r["owl:onProperty"]["@id"].split(":", 1)[1]
                for r in n["rdfs:subClassOf"] if isinstance(r, dict) and "owl:onProperty" in r
                and r["owl:onProperty"]["@id"].startswith(f"{lib}:")
            }
    for n in library["@graph"]:
        for key in ("inverseProperty", "traversalProperty"):
            if key in n and n[key].split(":", 1)[1] not in declared:
                errors.append(f"{lib}: {n['@id']} {key} {n[key]} not declared")
        rng = n.get("rdfs:range", {})
        for item in rng.get("owl:intersectionOf", {}).get("@list", []) if isinstance(rng, dict) else []:
            if "enumType" in item and item["enumType"].split(":", 1)[1] not in declared:
                errors.append(f"{lib}: {n['@id']} enumType {item['enumType']} not declared")

    all_entries = [e for entries in maps.values() for e in entries]
    instance_ids, templated = set(), []
    for e in all_entries:
        t = e["type"]
        if t.startswith(lib_urn) and t[len(lib_urn):] not in declared:
            errors.append(f"{dom}: {e['id']} uses undeclared type {t}")
        if "sources" in e:
            regex = e["sources"]["catalog"]["transforms"]["name"]["regex"]
            py = re.compile(regex.replace("(?<", "(?P<"))
            hits = [m for m in (py.match(n) for n in tag_names) if m]
            alternation = re.search(r"\(\?<Num>([^)]*)\)", regex).group(1).split("|")
            if len(hits) != len(alternation):
                errors.append(f"{dom}: {e['id']} regex {regex} matched {len(hits)} tags, expected {len(alternation)}")
            if "source" not in e:
                for m in hits:
                    instance_ids.add(e["instanceId"].replace("[Num]", m.group("Num")))
            templated.append(e)
        elif "source" not in e:
            instance_ids.add(e["instanceId"])
    for e in all_entries:
        cls = e["type"][len(lib_urn):] if e["type"].startswith(lib_urn) else None
        for prop, strategies in e.get("properties", {}).items():
            if prop.startswith(lib_urn):
                pname = prop[len(lib_urn):]
                if pname not in declared:
                    errors.append(f"{dom}: {e['id']} sets undeclared property {pname}")
                if cls and pname not in class_props.get(cls, set()):
                    errors.append(f"{dom}: {e['id']} sets {pname}, which class {cls} does not carry")
            for s in strategies:
                if s["type"] == "ReferenceStrategy" and s["instanceUri"] not in instance_ids:
                    errors.append(f"{dom}: {e['id']} references missing instance {s['instanceUri']}")
        if "source" in e and "sources" not in e:
            for end in (e["source"], e["target"]):
                if end not in instance_ids:
                    errors.append(f"{dom}: relationship {e['id']} endpoint {end} does not exist")
        if "source" in e and "sources" in e:
            for m in (re.compile(e["sources"]["catalog"]["transforms"]["name"]["regex"].replace("(?<", "(?P<")).match(n) for n in tag_names):
                if m:
                    for end in (e["source"], e["target"]):
                        if end.replace("[Num]", m.group("Num")) not in instance_ids:
                            errors.append(f"{dom}: relationship {e['id']} endpoint {end} -> missing for Num={m.group('Num')}")
    ids = [e["id"] for e in all_entries]
    dupes = {i for i in ids if ids.count(i) > 1}
    if dupes:
        errors.append(f"{dom}: duplicate map ids {sorted(dupes)}")
    return len([e for e in templated if "source" not in e])


# --------------------------------------------------------------------------------------------
# 5. Write everything
# --------------------------------------------------------------------------------------------

def dump(path: Path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def main() -> int:
    cfg = simulator_config()
    dump(ROOT / "collector" / "proxa-zld.simulator.json", cfg)
    tags = expand_tags(cfg)
    tag_names = [t["name"] for t in tags]

    errors: list[str] = []
    src = ROOT / "atlas" / "src"
    built = []
    for builder in (build_process, build_assets, build_quality):
        dom, lib, library, ontology, maps = builder()
        tag_entity_maps = check_domain(dom, lib, library, maps, tag_names, errors)
        dump(src / "libraries" / f"{lib}.jsonld", library)
        dump(src / "domains" / dom / "ontology.jsonld", ontology)
        for name, entries in maps.items():
            dump(src / "domains" / dom / "instances" / f"{name}.map.json", entries)
        built.append((dom, lib, sum(len(v) for v in maps.values()), tag_entity_maps))

    def write_zip(path: Path, domains):
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
            for dom, lib in domains:
                for f in sorted((src / "domains" / dom).rglob("*")):
                    if f.is_file():
                        z.write(f, f.relative_to(src).as_posix())
                z.write(src / "libraries" / f"{lib}.jsonld", f"libraries/{lib}.jsonld")

    out = ROOT / "atlas"
    write_zip(out / "proxa-water-all-domains.zip", [(d, l) for d, l, _, _ in built])
    for d, l, _, _ in built:
        write_zip(out / f"{d}.zip", [(d, l)])

    lines = ["# Simulated Historian tags", "",
             f"Dataset `{DATASET}`, written by the Collector's Simulator from `collector/proxa-zld.simulator.json`.",
             f"{len(tags)} tags. Generated by `tools/build.py`; do not edit by hand.", "",
             "| Tag | Description | Unit | Type |", "|---|---|---|---|"]
    for t in tags:
        lines.append(f"| `{t['name']}` | {t['description']} | {t['uom']} | {t['type'].replace('System.', '')} |")
    (ROOT / "docs").mkdir(exist_ok=True)
    (ROOT / "docs" / "tag-list.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(f"Simulator: {len(cfg['Sequences'])} sequences, {len(tags)} tags in dataset '{DATASET}'")
    for dom, lib, entries, tagmaps in built:
        print(f"Atlas domain {dom:16} library {lib:22} {entries:4} map entries, {tagmaps:2} catalog tag maps")
    if errors:
        print("\nCHECK FAILED:")
        for e in errors:
            print("  -", e)
        return 1
    print("All checks passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
