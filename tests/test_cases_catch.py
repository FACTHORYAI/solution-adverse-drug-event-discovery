"""The platform's gate runs only the cases. Each change below to the SQL must make a case fail.

A change is a piece of text replaced in every query that has it. For each such query, the cases are
run as the gate runs them, with the changed file in place of the real one, and at least one expected
table must differ.
"""

from __future__ import annotations

import pyarrow.parquet as pq
import pytest
from solution import ANALYSIS, MANIFEST, QUERIES, REPO, rows, run, run_analysis, samples, sql_of

CROSSED = (
    "FROM (SELECT d.text_id, d.drug, e.event, e.assertion FROM noted AS d\n"
    "          JOIN noted AS e USING (text_id)) AS crossed\n"
    "    WHERE drug <> '' AND event <> '' AND"
)


def switch(name: str, always: str) -> str:
    return f"(${name} OR true)" if always == "on" else f"(${name} AND false)"


CHANGES: dict[str, tuple[str, str]] = {
    "0.5 replaced by 0": ("THEN 0.5::DOUBLE", "THEN 0::DOUBLE"),
    "0.5 replaced by 1": ("THEN 0.5::DOUBLE", "THEN 1::DOUBLE"),
    "half_added always false": (
        "CASE WHEN enough THEN zero_cell END AS half_added",
        "CASE WHEN enough THEN false END AS half_added",
    ),
    **{
        f"{name} always {state}": (f"${name}", switch(name, state))
        for name in ("include_drug_unsure", "include_uncertain")
        for state in ("on", "off")
    },
    "experienced not counted": ("WHEN 'experienced' THEN true", "WHEN 'experienced' THEN false"),
    "unclear not behind its switch": (
        "WHEN 'unclear_if_happened' THEN $include_uncertain",
        "WHEN 'unclear_if_happened' THEN false",
    ),
    "feared not behind its switch": (
        "WHEN 'feared_or_asked' THEN $include_uncertain",
        "WHEN 'feared_or_asked' THEN false",
    ),
    "conditional not behind its switch": (
        "WHEN 'conditional' THEN $include_uncertain",
        "WHEN 'conditional' THEN false",
    ),
    "denied counted": ("ELSE false\n", "ELSE true\n"),
    "only_above ignored": ("NOT $only_above", "NOT ($only_above AND false)"),
    "drug filter ignored": ("nfc_normalize($drug)", "nfc_normalize(left($drug, 0))"),
    "event filter ignored": ("nfc_normalize($event)", "nfc_normalize(left($event, 0))"),
    "min_reports ignored": ("greatest($min_reports, 1)", "greatest($min_reports * 0 + 3, 1)"),
    "no limit on the texts of a cell": ("<= $max_reports", "<= $max_reports + 1000000"),
    "uncounted reports in the event totals": (
        "SELECT DISTINCT text_id, event FROM ties",
        "SELECT DISTINCT text_id, event FROM noted WHERE event <> ''",
    ),
    "uncounted reports in the drug totals": (
        "SELECT DISTINCT text_id, drug FROM ties",
        "SELECT DISTINCT text_id, drug FROM noted WHERE drug <> ''",
    ),
    "uncounted reports in the total": (
        "SELECT count(DISTINCT text_id) AS reports FROM ties",
        "SELECT count(DISTINCT text_id) AS reports FROM noted",
    ),
    "drugs and events of a text crossed": (
        "FROM noted\n    WHERE drug <> '' AND event <> '' AND",
        CROSSED,
    ),
    "a report with both counted as event without drug": (
        "e.reports - n.reports AS event_only",
        "e.reports - t.reports AS event_only",
    ),
    "a denial makes a graph link": ("AND assertion <> 'denied'", ""),
}

APPLIED = [
    (change, query)
    for change, (old, _) in CHANGES.items()
    for query in QUERIES
    if old in sql_of(query)
]


def differs(query: str, got, path: str) -> bool:
    expected = pq.read_table(REPO / path)
    return got.schema.names != expected.schema.names or rows(got) != rows(expected)


def failing_case(query: str, sql: str) -> str | None:
    """The first case that fails with this SQL for the query."""
    for case in MANIFEST["case"]:
        if case.get("query") == query:
            got = run(query, samples(), case["params"], sql=sql)
            if differs(query, got, case["expected"]):
                return case["name"]
    if query not in {step["query"] for step in ANALYSIS["step"]}:
        return None
    for case in MANIFEST["case"]:
        if "analysis" in case:
            kept = run_analysis(case["criteria"], changed={query: sql})
            for step in ANALYSIS["step"]:
                if differs(step["query"], kept[step["keep"]], case["expected"][step["keep"]]):
                    return f"{case['name']}.{step['keep']}"
    return None


def test_every_change_applies_to_some_query() -> None:
    assert {change for change, _ in APPLIED} == set(CHANGES)


@pytest.mark.parametrize(("change", "query"), APPLIED, ids=lambda v: str(v))
def test_a_case_fails_on_the_changed_query(change: str, query: str) -> None:
    old, new = CHANGES[change]
    sql = sql_of(query).replace(old, new)
    assert sql != sql_of(query)
    assert failing_case(query, sql), f"no case notices: {change} in {query}"
