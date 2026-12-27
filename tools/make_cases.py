"""Write the expected tables of the `[[case]]` entries in facthory.toml.

Every expected table is computed here, in plain Python, from the sample tables and from the rule
each query states in its own comment. The SQL under test is never run by this script, and no
table is read from DuckDB: the sample Parquet files go straight into Python rows through PyArrow.
The 2x2 tables are counted report by report, not with the SQL's totals.
The rules on names are written again here, not imported from the package.

Run from the repository root:

    uv run python tools/make_cases.py
"""

from __future__ import annotations

import hashlib
import math
import re
import tomllib
import unicodedata
from collections import Counter
from collections.abc import Callable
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
KIND_ORDER = [
    "experienced",
    "experienced_drug_unsure",
    "unclear_if_happened",
    "feared_or_asked",
    "conditional",
    "denied",
]


def read_tables(manifest: dict[str, Any]) -> Tables:
    """Read every declared sample table into a list of row dictionaries."""
    return {
        table["name"]: pq.read_table(REPO / table["sample"]).to_pylist()
        for table in manifest["table"]
    }


# --- the shared rules ----------------------------------------------------------------------

# the 25 characters Unicode calls white space
SPACE = "\t\n\x0b\x0c\r \x85\xa0\u1680\u2028\u2029\u202f\u205f\u3000" + "".join(
    chr(c) for c in range(0x2000, 0x200B)
)
SPACES = re.compile(f"[{SPACE}]+")
DASHES = str.maketrans("\u2010\u2011\u2012\u2013\u2014\u2015\u2212", "-------")


def spaced(value: str | None) -> str:
    """NFC, every run of white space one space, trimmed: a name as written."""
    return SPACES.sub(" ", unicodedata.normalize("NFC", value or "")).strip(" ")


def norm(name: str | None) -> str:
    """A name as every query compares it: also every dash a hyphen, and lower-cased."""
    return "".join(c.lower()[0] for c in spaced(name).translate(DASHES))


def kind_of(assertion: str | None) -> str:
    return "".join(c.lower()[0] for c in SPACES.sub(" ", assertion or "").strip(" "))


def counts(assertion: str | None, params: Row) -> bool:
    kind = kind_of(assertion)
    if kind == "experienced":
        return True
    if kind == "experienced_drug_unsure":
        return params["include_drug_unsure"]
    if kind in ("unclear_if_happened", "feared_or_asked", "conditional"):
        return params["include_uncertain"]
    return False


def rows_of(tables: Tables, name: str) -> list[Row]:
    return [r for r in tables[name] if r["text_id"] is not None]


def ties_of(tables: Tables, params: Row) -> dict[str, set[tuple[str, str]]]:
    """text_id to the (drug, event) pairs its text ties in a mention of a counted kind: the
    reports of the 2x2 tables."""
    reports: dict[str, set[tuple[str, str]]] = {}
    for row in rows_of(tables, "event_mentions"):
        drug, event = norm(row["drug"]), norm(row["event"])
        if drug and event and counts(row["assertion"], params):
            reports.setdefault(row["text_id"], set()).add((drug, event))
    return reports


def texts_of(tables: Tables) -> dict[str, str]:
    """text_id to its text; the first in order where a text_id is given twice."""
    texts: dict[str, str] = {}
    for r in rows_of(tables, "reports"):
        texts[r["text_id"]] = min(r["text"], texts.get(r["text_id"], r["text"]))
    return texts


def cell_of(ties: set[tuple[str, str]], drug: str, event: str) -> str:
    """Where one report stands in a pair's 2x2 table."""
    if (drug, event) in ties:
        return "both"
    if any(d == drug for d, _ in ties):
        return "drug_only"  # the event may be in this report too, tied to another drug
    if any(e == event for _, e in ties):
        return "event_only"
    return "neither"


def odds_ratio(a: int, b: int, c: int, d: int) -> tuple[float, float, float, bool]:
    """(ROR, lower, upper, whether 0.5 was added to every cell) with a 95 % interval."""
    added = 0.5 if 0 in (b, c, d) else 0.0
    x, y, z, w = a + added, b + added, c + added, d + added
    log_ratio = math.log((x * w) / (y * z))
    half = Z_95 * math.sqrt(1 / x + 1 / y + 1 / z + 1 / w)
    return (x * w) / (y * z), math.exp(log_ratio - half), math.exp(log_ratio + half), bool(added)


def two_places(value: float) -> float:
    return math.floor(value * 100 + 0.5) / 100


def lower_end(value: float) -> float:
    """Two places; near 1 three, rounded away from 1."""
    if not 0.995 <= value < 1.005:
        return two_places(value)
    return (math.ceil if value > 1 else math.floor)(value * 1000) / 1000


# --- the queries ---------------------------------------------------------------------------


def drug_event_pairs(tables: Tables, params: Row) -> list[tuple]:
    reports = ties_of(tables, params)
    rows = []
    for drug, event in {tie for ties in reports.values() for tie in ties}:
        found = Counter(cell_of(ties, drug, event) for ties in reports.values())
        a, b, c, d = (found[cell] for cell in ("both", "drug_only", "event_only", "neither"))
        enough = a >= max(params["min_reports"], 1)
        ror = low = high = above = half = None
        if enough:
            ratio, lower, upper, half = odds_ratio(a, b, c, d)
            ror, low, high = two_places(ratio), lower_end(lower), two_places(upper)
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
    reports = ties_of(tables, params)
    texts = texts_of(tables)
    places: dict[tuple[str, str, str], list[tuple]] = {}
    for r in tables["drug_mentions"]:
        key = (r["text_id"], "drug", norm(r["drug"]))
        places.setdefault(key, []).append((r["start_offset"], r["end_offset"], "drug"))
    for r in tables["event_mentions"]:
        key = (r["text_id"], "event", norm(r["event"]))
        place = (r["start_offset"], r["end_offset"], kind_of(r["assertion"]))
        places.setdefault(key, []).append(place)

    of_drug: dict[str, list[str]] = {}
    of_event: dict[str, list[str]] = {}
    for text_id in sorted(reports):
        for drug in {d for d, _ in reports[text_id]}:
            of_drug.setdefault(drug, []).append(text_id)
        for event in {e for _, e in reports[text_id]}:
            of_event.setdefault(event, []).append(text_id)

    rows = set()
    for listed in tables["pairs"]:
        pair, drug, event = listed["pair"], listed["drug"], listed["event"]
        cells: dict[str, list[str]] = {"both": [], "drug_only": [], "event_only": []}
        for text_id in sorted(set(of_drug.get(drug, [])) | set(of_event.get(event, []))):
            cells[cell_of(reports[text_id], drug, event)].append(text_id)
        for cell, members in cells.items():
            if cell != "both" and not listed["enough_reports"]:
                continue
            shown = members[: params["max_reports"]]
            marks = {
                "both": (" \u2713 \u00b7 ", " \u2713 \u00b7 "),
                "drug_only": (" \u2713 \u00b7 ", " \u2717 \u00b7 "),
                "event_only": (" \u2717 \u00b7 ", " \u2713 \u00b7 "),
            }[cell]
            heading = f"{drug}{marks[0]}{event}{marks[1]}{len(shown)}/{len(members)}"
            for text_id in shown:
                wanted = set()
                if cell != "event_only":
                    wanted.add(("drug", drug))
                if cell != "drug_only":
                    wanted.add(("event", event))
                if cell == "drug_only":
                    wanted |= {("event", e) for _, e in reports[text_id]}
                if cell == "event_only":
                    wanted |= {("drug", d) for d, _ in reports[text_id]}
                for side, name in wanted:
                    for start, end, kind in places.get((text_id, side, name), [(None, None, side)]):
                        rows.add(
                            (pair, cell, heading, len(members), text_id, start, end, name, kind,
                             texts.get(text_id))
                        )  # fmt: skip
    return sorted(
        rows,
        key=lambda r: (r[0], r[1], r[4], null_last(r[5]), null_last(r[6]), r[7], r[8]),
    )


def mentions_of(tables: Tables, params: Row) -> dict[tuple, set[str]]:
    """(text_id, event, assertion, start, end) to its drugs, filtered by drug and event."""
    found: dict[tuple, set[str]] = {}
    for r in rows_of(tables, "event_mentions"):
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
    texts = texts_of(tables)
    rows = []
    for (text_id, event, kind, start, end), drugs in mentions_of(tables, params).items():
        named = ", ".join(sorted(d for d in drugs if d))
        label = f"{event} \u2013 {named}" if named else event
        rows.append((kind, text_id, start, end, label, texts.get(text_id)))
    rows.sort(key=lambda r: (r[0], r[1], null_last(r[2]), null_last(r[3]), r[4]))
    return rows


def connections(tables: Tables, params: Row) -> list[tuple]:
    lines = [
        (
            f"drug:{p['drug']}",
            p["drug"],
            "Drug",
            f"event:{p['event']}",
            p["event"],
            "Event",
            p["reports"],
            p["ror_low"],
        )
        for p in tables["pairs"]
        if p["above_expected"]
    ]
    strength: dict[str, float] = {}
    for line in lines:
        for node in (line[0], line[3]):
            strength[node] = max(line[7], strength.get(node, line[7]))
    kept = set(sorted(strength, key=lambda n: (-strength[n], n))[: params["max_nodes"]])
    rows = [(*line, len(strength)) for line in lines if line[0] in kept and line[3] in kept]
    return sorted(rows, key=lambda r: (-r[7], -r[6], r[0], r[3]))


def counted_reports(tables: Tables, params: Row) -> list[tuple]:
    texts = texts_of(tables)
    return [
        (text_id, sorted({d for d, _ in ties}), sorted({e for _, e in ties}), texts.get(text_id))
        for text_id, ties in sorted(ties_of(tables, params).items())
    ]


def build_graph_nodes(tables: Tables, params: Row) -> list[tuple]:
    mentions = [("Drug", r["drug"]) for r in rows_of(tables, "drug_mentions")]
    mentions += [("Drug", r["drug"]) for r in rows_of(tables, "event_mentions")]
    mentions += [("ADE", r["event"]) for r in rows_of(tables, "event_mentions")]
    labels: dict[tuple[str, str], list[str]] = {}
    for node_type, name in mentions:
        if norm(name):
            labels.setdefault((node_type, norm(name)), []).append(spaced(name))
    rows = [(f"{t}:{key}", t, key, min(found), None) for (t, key), found in labels.items()]
    return sorted(rows, key=lambda r: r[0])


def build_graph_edges(tables: Tables, params: Row) -> list[tuple]:
    facts: dict[tuple, int | None] = {}
    for r in rows_of(tables, "event_mentions"):
        drug, event = norm(r["drug"]), norm(r["event"])
        where = (r["text_id"], r["start_offset"])
        if drug and event and kind_of(r["assertion"]) != "denied":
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
