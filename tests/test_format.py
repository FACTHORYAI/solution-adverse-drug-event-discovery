"""Self-check: facthory.toml, its files and the app's spec against solution format 3.

The format is specified in docs/solution-format.md of FACTHORYAI/solution-patient-cohort-engine;
the platform's own reader decides. This checks what can go wrong while editing this repository:
paths, parameters, declared columns, cases, the analysis, the story and what the spec names.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import duckdb
import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from solution import (
    ANALYSIS,
    MANIFEST,
    QUERIES,
    REPO,
    STANDALONE,
    TABLES,
    rows,
    run,
    run_analysis,
    samples,
    sql_of,
)

NAME = re.compile(r"^[a-z][a-z0-9_]{0,62}$")
ARROW = {
    "string": "VARCHAR",
    "int64": "BIGINT",
    "int32": "INTEGER",
    "double": "DOUBLE",
    "bool": "BOOLEAN",
    "date32[day]": "DATE",
    "list<l: string>": "VARCHAR[]",
    "list<element: string>": "VARCHAR[]",
    "list<item: string>": "VARCHAR[]",
}
QUERY_CASES = [c for c in MANIFEST["case"] if "query" in c]
ANALYSIS_CASES = [c for c in MANIFEST["case"] if "analysis" in c]
SPEC = json.loads((REPO / MANIFEST["app"]["spec"]).read_text(encoding="utf-8"))
BLOCKS = [entry["block"] for entry in SPEC["blocks"]]


def columns_of(table: pa.Table) -> list[tuple[str, str]]:
    return [(field.name, ARROW[str(field.type)]) for field in table.schema]


def declared(query: str) -> list[tuple[str, str]]:
    return [(c["name"], c["type"]) for c in QUERIES[query]["columns"]]


def files() -> list[str]:
    paths = ["facthory.toml", MANIFEST["guide"]["instructions"], MANIFEST["app"]["spec"]]
    paths += [t["sample"] for t in TABLES.values()]
    paths += [q["sql"] for q in QUERIES.values()]
    for case in MANIFEST["case"]:
        expected = case["expected"]
        paths += expected.values() if isinstance(expected, dict) else [expected]
    paths += [MANIFEST["story"]["page"], MANIFEST["story"]["page_de"]]
    return list(dict.fromkeys(paths))


def test_every_named_file_exists_within_the_caps() -> None:
    sizes = [(REPO / path).stat().st_size for path in files()]
    assert len(sizes) <= 128 and max(sizes) <= 4 * 1024 * 1024 and sum(sizes) <= 8 * 1024 * 1024
    assert len((REPO / MANIFEST["guide"]["instructions"]).read_text("utf-8")) <= 20_000
    for key in ("question", "question_de", "data", "data_de"):
        assert len(MANIFEST["offer"][key]) <= 300, key


@pytest.mark.parametrize("name", list(TABLES))
def test_sample_has_the_declared_columns(name: str) -> None:
    table = TABLES[name]
    assert columns_of(pq.read_table(REPO / table["sample"])) == [
        (c["name"], c["type"]) for c in table["columns"]
    ]


@pytest.mark.parametrize("query", list(QUERIES.values()), ids=lambda q: q["name"])
def test_parameters_equal_the_names_in_one_select(query: dict) -> None:
    statements = duckdb.extract_statements((REPO / query["sql"]).read_text("utf-8"))
    assert len(statements) == 1 and statements[0].type == duckdb.StatementType.SELECT
    assert set(statements[0].named_parameters) == {p["name"] for p in query["params"]}


def test_a_criterion_is_declared_the_same_in_every_query() -> None:
    question = next(s for s in ANALYSIS["step"] if s["keep"] == ANALYSIS["question"])
    criteria = {p["name"]: p for p in QUERIES[question["query"]]["params"]}
    for query in QUERIES.values():
        for param in query["params"]:
            if param["name"] in criteria:
                assert param == criteria[param["name"]], (query["name"], param["name"])


@pytest.mark.parametrize("name", STANDALONE)
def test_query_declares_its_answer_and_does_not_depend_on_the_row_order(name: str) -> None:
    answer = run(name, samples())
    assert columns_of(answer) == declared(name)
    assert rows(run(name, samples(), reverse=True)) == rows(answer)


@pytest.mark.parametrize("name", list(QUERIES))
def test_every_read_is_needed(name: str) -> None:
    visible = samples() | run_analysis()
    for read in QUERIES[name]["reads"]:
        with pytest.raises(duckdb.CatalogException):
            run(name, {n: t for n, t in visible.items() if n != read})


def test_a_required_column_is_one_a_query_cannot_run_without() -> None:
    base = samples() | run_analysis()
    for name, table in TABLES.items():
        for column in table["columns"]:
            changed = dict(base)
            changed[name] = base[name].drop_columns([column["name"]])
            needed = False
            for query in QUERIES.values():
                if name not in query["reads"]:
                    continue
                try:
                    run(query["name"], changed)
                except duckdb.BinderException:
                    needed = True
            assert needed == column["required"], (name, column["name"])


def same_as_expected(query: str, got: pa.Table, path: str) -> None:
    expected = pq.read_table(REPO / path)
    assert columns_of(got) == declared(query) == columns_of(expected), path
    assert rows(got) == rows(expected), path  # every query here is ordered


@pytest.mark.parametrize("case", QUERY_CASES, ids=lambda c: c["name"])
def test_case_gives_its_expected_table(case: dict) -> None:
    same_as_expected(case["query"], run(case["query"], samples(), case["params"]), case["expected"])


@pytest.mark.parametrize("case", ANALYSIS_CASES, ids=lambda c: c["name"])
def test_analysis_case_gives_its_expected_tables(case: dict) -> None:
    kept = run_analysis(case["criteria"])
    results = [s for s in ANALYSIS["step"] if s["stage"] == "result"]
    assert set(case["expected"]) == {s["keep"] for s in results}
    for step in results:
        same_as_expected(step["query"], kept[step["keep"]], case["expected"][step["keep"]])


def test_every_query_has_a_case_and_one_analysis_case_is_empty() -> None:
    assert {c["query"] for c in QUERY_CASES} == set(STANDALONE)
    assert set(QUERIES) - set(STANDALONE) <= {s["query"] for s in ANALYSIS["step"]}
    sizes = [pq.read_table(REPO / c["expected"][ANALYSIS["question"]]).num_rows
             for c in ANALYSIS_CASES]  # fmt: skip
    assert 0 in sizes and any(sizes)


def test_the_cases_stay_within_what_the_gate_reads_back() -> None:
    """The platform's gate reads each result with at most 5,000 rows and 50,000 cells."""
    for case in MANIFEST["case"]:
        expected = case["expected"]
        for path in expected.values() if isinstance(expected, dict) else [expected]:
            table = pq.read_table(REPO / path)
            assert table.num_rows <= 5000, path
            assert table.num_rows * table.num_columns <= 50_000, path


def test_story_runs_on_the_samples_and_its_charts_name_real_columns() -> None:
    kept = {}
    for step in MANIFEST["story"]["step"]:
        assert step["query"] in STANDALONE
        assert run(step["query"], samples(), step.get("params")).num_rows <= 1000
        kept[step["keep"]] = QUERIES[step["query"]]
    for chart in MANIFEST["story"]["chart"]:
        query = kept[chart["from"]]
        types = {c["name"]: c["type"] for c in query["columns"]}
        assert query["aggregated"]
        assert types[chart["y"]] in {"BIGINT", "INTEGER", "DOUBLE"} and chart["x"] in types


# --- the app's spec -----------------------------------------------------------------------


def result_columns(app_table: str) -> dict[str, str]:
    result = next(t["result"] for t in MANIFEST["app"]["table"] if t["name"] == app_table)
    step = next(s for s in ANALYSIS["step"] if s["keep"] == result)
    assert step["stage"] == "result"
    return dict(declared(step["query"]))


def test_each_block_reads_a_table_of_its_section_and_names_its_columns() -> None:
    sections = {s["name"]: s for s in MANIFEST["app"]["section"]}
    assert len(BLOCKS) <= 32
    for entry in SPEC["blocks"]:
        block = entry["block"]
        binding = block.get("binding")
        if not binding:
            assert block["node"] in {"text", "criteria"}
            continue
        source = binding["source"]["id"]
        assert source in sections[entry["section"]]["reads"], block["title"]
        columns = result_columns(source)
        selected = binding["columns"]
        assert set(selected) <= set(columns), block["title"]
        assert {w["column"] for w in binding.get("where", [])} <= set(columns)
        assert {s["by"] for s in binding.get("sort", [])} <= set(selected)
        assert binding.get("limit", 1) * len(selected) <= 50_000
        named = set(block.get("labels", {}))
        encode = block.get("encode", {})
        named |= {v for v in encode.values() if isinstance(v, str)}
        named |= {m["field"] for m in encode.get("y", [])}
        assert named <= set(selected), block["title"]


def test_each_parameter_of_the_page_is_set_once_and_used() -> None:
    set_by = [b["select"]["param"] for b in BLOCKS if "select" in b]
    used = {
        w["value"]["param"]
        for b in BLOCKS
        for w in b.get("binding", {}).get("where", [])
        if isinstance(w["value"], dict)
    }
    assert len(set_by) == len(set(set_by)) and used == set(set_by)


def test_the_criteria_block_labels_every_criterion() -> None:
    question = next(s for s in ANALYSIS["step"] if s["keep"] == ANALYSIS["question"])
    names = {p["name"] for p in QUERIES[question["query"]]["params"]}
    criteria = next(b for b in BLOCKS if b["node"] == "criteria")
    assert set(criteria["labels"]) == names


def texts(value: object, path: str = "spec"):
    """Every {en, de} pair of the spec, and every place that should be one."""
    if isinstance(value, dict):
        for key, inner in value.items():
            if key in {"title", "text", "label"} and not path.endswith(".encode"):
                yield f"{path}.{key}", inner
            elif key in {"labels", "value_labels"}:
                for name, entry in inner.items():
                    if key == "labels":
                        yield f"{path}.{key}.{name}", entry
                    else:
                        yield from ((f"{path}.{key}.{name}.{raw}", v) for raw, v in entry.items())
            else:
                yield from texts(inner, f"{path}.{key}")
    elif isinstance(value, list):
        for index, inner in enumerate(value):
            yield from texts(inner, f"{path}[{index}]")


def test_every_text_is_in_english_and_german() -> None:
    found = list(texts(SPEC))
    assert len(found) > 40
    for where, value in found:
        if where.endswith(".text") and isinstance(value, str):
            continue  # passages' encode names the column `text`
        assert isinstance(value, dict) and set(value) == {"en", "de"}, where
        most = 2000 if where.endswith(".text") else 200
        assert all(0 < len(v.strip()) <= most for v in value.values()), where
    for table in (MANIFEST["solution"], MANIFEST["app"], *MANIFEST["app"]["section"]):
        assert table["title_de"]
    assert all(q["title_de"] for q in QUERIES.values()) and ANALYSIS["title_de"]


@pytest.mark.parametrize("name", ["pages/overview.md", "pages/overview.de.md"])
def test_the_page_says_what_the_result_is_not(name: str) -> None:
    page = Path(REPO / name).read_text("utf-8")
    german = ".de." in name
    cause, clinical = (
        ("kein Beweis", "nicht klinischen Entscheidungen")
        if german
        else ("no proof", "not for clinical decisions")
    )
    assert cause in page and clinical in page
    language = "de" if german else "en"
    together = " ".join(
        e["block"]["text"][language]
        for e in SPEC["blocks"]
        if e["section"] == "together" and e["block"]["node"] == "text"
    )
    interval = "95-%-Konfidenzintervall" if german else "95 % confidence interval"
    assert cause in together and interval in together and interval in page
    assert "Nebenwirkung" not in page + json.dumps(SPEC, ensure_ascii=False)


@pytest.mark.parametrize("name", list(QUERIES))
def test_every_query_compares_names_and_kinds_the_same_way(name: str) -> None:
    """One rule for names and one for kinds, written the same wherever a file lowers a text."""
    sql = sql_of(name)
    space = re.escape(r"[\t\n\x0b\f\r\x{85}\p{Z}]+")
    dashes = "\u2010\u2011\u2012\u2013\u2014\u2015\u2212"
    what = r"(?:\$?\w+|coalesce\(drug, ''\))"
    unseen = re.escape(r"[\x{ad}\x{200b}-\x{200d}\x{2060}\x{feff}]")
    named = re.compile(
        rf"lower\(trim\(regexp_replace\(translate\(nfc_normalize\("
        rf"regexp_replace\({what}, '{unseen}', '', 'g'\)\), "
        rf"'{dashes}', '-------'\), '{space}', ' ', 'g'\)\)\)"
    )
    kind = re.compile(
        r"lower\(trim\(regexp_replace\(coalesce\(assertion, ''\), "
        rf"'{space}', ' ', 'g'\)\)\)"
    )
    assert sql.count("lower(") == len(named.findall(sql)) + len(kind.findall(sql))


def test_the_jobs_of_the_manifest_are_the_jobs_of_the_package() -> None:
    from adverse_drug_event_discovery.jobs import REGISTRY

    jobs = {j["name"]: j for j in MANIFEST["job"]}
    assert set(jobs) == set(REGISTRY)
    for name, spec in REGISTRY.items():
        assert tuple(jobs[name]["inputs"]) == spec.inputs
        assert tuple(jobs[name]["outputs"]) == spec.outputs
    assert all(NAME.match(name) for name in (*TABLES, *QUERIES))
