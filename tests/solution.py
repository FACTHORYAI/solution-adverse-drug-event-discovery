"""The manifest, and its queries run on DuckDB as the platform runs them, for the tests."""

from __future__ import annotations

import importlib.util
import sys
import tomllib
from pathlib import Path
from typing import Any

import duckdb
import pyarrow as pa
import pyarrow.parquet as pq

REPO = Path(__file__).resolve().parent.parent
MANIFEST: dict[str, Any] = tomllib.loads((REPO / "facthory.toml").read_text(encoding="utf-8"))
TABLES: dict[str, dict] = {t["name"]: t for t in MANIFEST["table"]}
QUERIES: dict[str, dict] = {q["name"]: q for q in MANIFEST["query"]}
ANALYSIS: dict = MANIFEST["analysis"][0]
# queries that read only sample tables; the others read a kept result of the analysis
STANDALONE = [name for name, q in QUERIES.items() if set(q["reads"]) <= set(TABLES)]


def independent_rules():
    """tools/make_cases.py: the expected tables, computed in Python from the sample rows."""
    spec = importlib.util.spec_from_file_location("make_cases", REPO / "tools" / "make_cases.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules["make_cases"] = module
    spec.loader.exec_module(module)
    return module


def samples() -> dict[str, pa.Table]:
    return {name: pq.read_table(REPO / table["sample"]) for name, table in TABLES.items()}


def values(query: str, given: dict[str, Any] | None = None) -> dict[str, Any]:
    """Every parameter of the query: the given value, else the default."""
    declared = QUERIES[query]["params"]
    given = given or {}
    return {p["name"]: given.get(p["name"], p.get("default")) for p in declared}


def sql_of(query: str) -> str:
    return (REPO / QUERIES[query]["sql"]).read_text(encoding="utf-8")


def run(
    query: str,
    tables: dict[str, pa.Table],
    given: dict[str, Any] | None = None,
    reverse: bool = False,
    sql: str | None = None,
) -> pa.Table:
    """The query's file as written, over only the tables it declares, with no way to reach a file,
    a URL or another catalog."""
    con = duckdb.connect()
    for name in QUERIES[query]["reads"]:
        if name not in tables:
            continue
        table = tables[name]
        if reverse:
            table = table.take(list(range(table.num_rows - 1, -1, -1)))
        con.register("_input", table)
        con.execute(f'CREATE TABLE "{name}" AS SELECT * FROM _input')
        con.unregister("_input")
    con.execute("SET enable_external_access = false")
    con.execute("SET lock_configuration = true")
    return con.sql(sql or sql_of(query), params=values(query, given) or None).to_arrow_table()


def run_analysis(
    criteria: dict[str, Any] | None = None,
    tables: dict[str, pa.Table] | None = None,
    reverse: bool = False,
    changed: dict[str, str] | None = None,
) -> dict[str, pa.Table]:
    """The analysis's steps in order; every kept table by its name. `changed` gives other SQL for
    a query."""
    visible = dict(tables if tables is not None else samples())
    kept: dict[str, pa.Table] = {}
    for step in ANALYSIS["step"]:
        names = {p["name"] for p in QUERIES[step["query"]]["params"]}
        given = {k: v for k, v in (criteria or {}).items() if k in names}
        given |= step.get("params", {})
        sql = (changed or {}).get(step["query"])
        kept[step["keep"]] = run(step["query"], visible, given, reverse=reverse, sql=sql)
        visible[step["keep"]] = kept[step["keep"]]
    return kept


def rows(table: pa.Table) -> list[tuple]:
    return [tuple(row.values()) for row in table.to_pylist()]
