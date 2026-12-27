"""Write the expected tables of the `[[case]]` entries in facthory.toml.

Every expected table is computed here, in plain Python, from the sample tables and from the rule
each query states in its own comment. The SQL under test is never run by this script, and no
table is read from DuckDB: the sample Parquet files go straight into Python rows through PyArrow.
The 2x2 tables are counted report by report, not with the SQL's totals.

Run from the repository root:

    uv run python tools/make_cases.py
"""

from __future__ import annotations

import hashlib
import math
import re
import tomllib
from collections.abc import Callable
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from statistics import NormalDist
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq

REPO = Path(__file__).resolve().parent.parent

ARROW_TYPES: dict[str, pa.DataType] = {
    "VARCHAR": pa.string(),
    "BIGINT": pa.int64(),
    "INTEGER": pa.int32(),
    "DOUBLE": pa.float64(),
    "DATE": pa.date32(),
    "BOOLEAN": pa.bool_(),
    "VARCHAR[]": pa.list_(pa.string()),
}

Row = dict[str, Any]
Tables = dict[str, list[Row]]

Z_95 = NormalDist().inv_cdf(0.975)
KIND_ORDER = ["present", "someone_else", "possible", "hypothetical", "conditional", "absent"]


def read_tables(manifest: dict[str, Any]) -> Tables:
    """Read every declared sample table into a list of row dictionaries."""
    return {
        table["name"]: pq.read_table(REPO / table["sample"]).to_pylist()
        for table in manifest["table"]
    }


# --- the shared rules ----------------------------------------------------------------------


def norm(name: str | None) -> str:
    """A name as every query compares it."""
    return re.sub(r"[\t\n\f\r ]+", " ", name or "").strip(" ").lower()


def kind_of(assertion: str) -> str:
    return assertion.strip(" ").lower()


def counts(assertion: str, params: Row) -> bool:
    kind = kind_of(assertion)
    return kind in KIND_ORDER and params[f"include_{kind}"]


def counted_reports_of(tables: Tables, params: Row) -> dict[str, tuple[set[str], set[str]]]:
    """text_id to (its drugs, its events), for the reports the 2x2 tables count."""
    drugs: dict[str, set[str]] = {}
    events: dict[str, set[str]] = {}
    for row in tables["event_mentions"]:
        if not counts(row["assertion"], params) or not norm(row["event"]):
            continue
        events.setdefault(row["text_id"], set()).add(norm(row["event"]))
        if norm(row["drug"]):
            drugs.setdefault(row["text_id"], set()).add(norm(row["drug"]))
    return {text_id: (found, events[text_id]) for text_id, found in drugs.items()}


def two_by_two(reports: dict, drug: str, event: str) -> tuple[int, int, int, int]:
    a = b = c = d = 0
    for drugs, events in reports.values():
        if drug in drugs and event in events:
            a += 1
        elif drug in drugs:
            b += 1
        elif event in events:
            c += 1
        else:
            d += 1
    return a, b, c, d


def odds_ratio(a: int, b: int, c: int, d: int) -> tuple[float, float, float, bool]:
    """(ROR, lower, upper, whether 0.5 was added to every cell) with a 95 % interval."""
    added = 0.5 if 0 in (b, c, d) else 0.0
    x, y, z, w = a + added, b + added, c + added, d + added
    log_ratio = math.log((x * w) / (y * z))
    half = Z_95 * math.sqrt(1 / x + 1 / y + 1 / z + 1 / w)
    return (x * w) / (y * z), math.exp(log_ratio - half), math.exp(log_ratio + half), bool(added)


def two_places(value: float) -> float:
    return float(Decimal(repr(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


# --- the queries ---------------------------------------------------------------------------


def drug_event_pairs(tables: Tables, params: Row) -> list[tuple]:
    reports = counted_reports_of(tables, params)
    seen = {(d, e) for drugs, events in reports.values() for d in drugs for e in events}
    rows = []
    for drug, event in seen:
        a, b, c, d = two_by_two(reports, drug, event)
        enough = a >= max(params["min_reports"], 1)
        ror = low = high = above = None
        half = False
        if enough:
            ratio, lower, upper, half = odds_ratio(a, b, c, d)
            ror, low, high = two_places(ratio), two_places(lower), two_places(upper)
            above = lower > 1
        if norm(params["drug"]) not in drug or norm(params["event"]) not in event:
            continue
        if params["only_above"] and not above:
            continue
        pair = f"{drug} \u2013 {event}"
        row = (pair, drug, event, a, b, c, d, len(reports), ror, low, high, enough, above, half)
        rows.append(row)
    rows.sort(key=lambda r: (r[9] is None, -(r[9] or 0), -r[3], r[1], r[2]))
    return rows


def null_last(value: Any) -> tuple[bool, Any]:
    return (value is None, value if value is not None else 0)


def pair_evidence(tables: Tables, params: Row) -> list[tuple]:
    reports = counted_reports_of(tables, params)
    texts = {r["text_id"]: r["text"] for r in tables["reports"]}
    places: dict[tuple[str, str, str], list[tuple]] = {}
    for r in tables["drug_mentions"]:
        key = (r["text_id"], "drug", norm(r["drug"]))
        places.setdefault(key, []).append((r["start_offset"], r["end_offset"], "drug"))
    for r in tables["event_mentions"]:
        key = (r["text_id"], "event", norm(r["event"]))
        place = (r["start_offset"], r["end_offset"], kind_of(r["assertion"]))
        places.setdefault(key, []).append(place)

    rows = set()
    for listed in tables["pairs"]:
        pair, drug, event = listed["pair"], listed["drug"], listed["event"]
        cells: dict[str, list[str]] = {"both": [], "drug_only": [], "event_only": []}
        for text_id in sorted(reports):
            drugs, events = reports[text_id]
            if drug in drugs and event in events:
                cells["both"].append(text_id)
            elif drug in drugs:
                cells["drug_only"].append(text_id)
            elif event in events:
                cells["event_only"].append(text_id)
        for cell, members in cells.items():
            shown = members
            if cell != "both":
                shown = members[: params["max_reports"]] if listed["enough_reports"] else []
            for text_id in shown:
                drugs, events = reports[text_id]
                wanted = set()
                if cell != "event_only":
                    wanted.add(("drug", drug))
                if cell != "drug_only":
                    wanted.add(("event", event))
                if cell == "drug_only":
                    wanted |= {("event", name) for name in events}
                if cell == "event_only":
                    wanted |= {("drug", name) for name in drugs}
                for side, name in wanted:
                    for start, end, kind in places.get((text_id, side, name), [(None, None, side)]):
                        rows.add((pair, cell, text_id, start, end, name, kind, texts.get(text_id)))
    return sorted(
        rows,
        key=lambda r: (r[0], r[1], r[2], null_last(r[3]), null_last(r[4]), r[5], r[6], r[7]),
    )


def mentions_of(tables: Tables, params: Row) -> dict[tuple, set[str]]:
    """(text_id, event, assertion, start, end) to its drugs, filtered by drug and event."""
    found: dict[tuple, set[str]] = {}
    for r in tables["event_mentions"]:
        if norm(r["event"]):
            key = (
                r["text_id"],
                norm(r["event"]),
                kind_of(r["assertion"]),
                r["start_offset"],
                r["end_offset"],
            )
            found.setdefault(key, set()).add(norm(r["drug"]))
    return {
        key: drugs
        for key, drugs in found.items()
        if any(norm(params["drug"]) in d for d in drugs) and norm(params["event"]) in key[1]
    }


def mention_kinds(tables: Tables, params: Row) -> list[tuple]:
    mentions = mentions_of(tables, params)
    kinds = sorted(
        {key[2] for key in mentions},
        key=lambda k: (KIND_ORDER.index(k) if k in KIND_ORDER else len(KIND_ORDER), k),
    )
    return [
        (
            kind,
            sum(1 for key in mentions if key[2] == kind),
            len({key[0] for key in mentions if key[2] == kind}),
            counts(kind, params),
        )
        for kind in kinds
    ]


def mention_evidence(tables: Tables, params: Row) -> list[tuple]:
    texts = {r["text_id"]: r["text"] for r in tables["reports"]}
    rows = []
    for (text_id, event, kind, start, end), drugs in mentions_of(tables, params).items():
        named = ", ".join(sorted(d for d in drugs if d))
        label = f"{event} \u2013 {named}" if named else event
        rows.append((kind, text_id, start, end, label, texts.get(text_id)))
    rows.sort(key=lambda r: (r[0], r[1], null_last(r[2]), null_last(r[3]), r[4], r[5]))
    return rows


def connections(tables: Tables, params: Row) -> list[tuple]:
    rows = [
        (
            f"drug:{p['drug']}",
            p["drug"],
            "Drug",
            f"event:{p['event']}",
            p["event"],
            "Event",
            "reported with",
            p["reports"],
        )
        for p in tables["pairs"]
        if p["above_expected"]
    ]
    return sorted(rows, key=lambda r: (r[0], r[3]))


def counted_reports(tables: Tables, params: Row) -> list[tuple]:
    texts: dict[str, str] = {}
    for r in tables["reports"]:
        texts[r["text_id"]] = min(r["text"], texts.get(r["text_id"], r["text"]))
    return [
        (text_id, sorted(drugs), sorted(events), texts.get(text_id))
        for text_id, (drugs, events) in sorted(counted_reports_of(tables, params).items())
    ]


def build_graph_nodes(tables: Tables, params: Row) -> list[tuple]:
    mentions = [("Drug", r["drug"]) for r in tables["drug_mentions"]]
    mentions += [("Drug", r["drug"]) for r in tables["event_mentions"]]
    mentions += [("ADE", r["event"]) for r in tables["event_mentions"]]
    labels: dict[tuple[str, str], list[str]] = {}
    for node_type, name in mentions:
        if norm(name):
            labels.setdefault((node_type, norm(name)), []).append(name.strip(" "))
    rows = [(f"{t}:{key}", t, key, min(found), None) for (t, key), found in labels.items()]
    return sorted(rows, key=lambda r: r[0])


def build_graph_edges(tables: Tables, params: Row) -> list[tuple]:
    facts: dict[tuple, int | None] = {}
    for r in tables["event_mentions"]:
        drug, event = norm(r["drug"]), norm(r["event"])
        where = (r["text_id"], r["start_offset"])
        if drug and event:
            key = (f"Drug:{drug}", f"ADE:{event}", "HAS_ADVERSE_EVENT", None, *where)
            facts[key] = max_of(facts.get(key), r["end_offset"])
        if kind_of(r["assertion"]) and event:
            key = (f"ADE:{event}", None, "ASSERTION", kind_of(r["assertion"]), *where)
            facts[key] = max_of(facts.get(key), r["end_offset"])
    rows = []
    for (source, target, relationship, value, text_id, start), end in facts.items():
        parts = [source, relationship, target or "", value or "", text_id]
        parts.append(str(start if start is not None else -1))
        edge_id = hashlib.md5("|".join(parts).encode()).hexdigest()
        rows.append(
            (edge_id, source, target, relationship, value, None, None, text_id, start, end,
             None, None)
        )  # fmt: skip
    rows.sort(
        key=lambda r: (r[7], r[1], r[3], null_last(r[2]), null_last(r[4]), null_last(r[8]), r[0])
    )
    return rows


def max_of(first: int | None, second: int | None) -> int | None:
    return max((v for v in (first, second) if v is not None), default=None)


QUERIES: dict[str, Callable[[Tables, Row], list[tuple]]] = {
    function.__name__: function
    for function in (
        drug_event_pairs,
        pair_evidence,
        mention_kinds,
        mention_evidence,
        connections,
        counted_reports,
        build_graph_nodes,
        build_graph_edges,
    )
}


# --- the manifest's cases ------------------------------------------------------------------


def query_of(manifest: dict, name: str) -> dict:
    return next(q for q in manifest["query"] if q["name"] == name)


def values_for(query: dict, given: Row, fixed: Row | None = None) -> Row:
    """The query's parameters: a criterion, else the step's value, else the default."""
    fixed = fixed or {}
    return {
        p["name"]: given.get(p["name"], fixed.get(p["name"], p.get("default")))
        for p in query["params"]
    }


def run_analysis(manifest: dict, tables: Tables, analysis: dict, criteria: Row) -> dict:
    """Run the steps in order; return the rows of every kept table by its name."""
    kept: dict[str, list[tuple]] = {}
    visible = dict(tables)
    for step in analysis["step"]:
        query = query_of(manifest, step["query"])
        params = values_for(query, criteria, step.get("params"))
        rows = QUERIES[query["name"]](visible, params)
        kept[step["keep"]] = rows
        names = [c["name"] for c in query["columns"]]
        visible[step["keep"]] = [dict(zip(names, row, strict=True)) for row in rows]
    return kept


def write(path: str, query: dict, rows: list[tuple]) -> None:
    schema = pa.schema([(c["name"], ARROW_TYPES[c["type"]]) for c in query["columns"]])
    records = [dict(zip(schema.names, row, strict=True)) for row in rows]
    pq.write_table(pa.Table.from_pylist(records, schema=schema), REPO / path, compression="zstd")


def main() -> None:
    with (REPO / "facthory.toml").open("rb") as handle:
        manifest = tomllib.load(handle)
    tables = read_tables(manifest)
    for case in manifest["case"]:
        if "query" in case:
            query = query_of(manifest, case["query"])
            rows = QUERIES[query["name"]](tables, values_for(query, case["params"]))
            write(case["expected"], query, rows)
            print(f"{case['name']}: {len(rows)} rows")
        else:
            analysis = next(a for a in manifest["analysis"] if a["name"] == case["analysis"])
            kept = run_analysis(manifest, tables, analysis, case["criteria"])
            for step in analysis["step"]:
                if step["stage"] == "result":
                    query = query_of(manifest, step["query"])
                    write(case["expected"][step["keep"]], query, kept[step["keep"]])
                    print(f"{case['name']}.{step['keep']}: {len(kept[step['keep']])} rows")


if __name__ == "__main__":
    main()
