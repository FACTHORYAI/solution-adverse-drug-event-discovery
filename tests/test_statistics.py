"""What the numbers mean, on small tables worked out by hand, and the SQL against the Python rules.

The expected ratios here are literals computed on paper from the formulas in the README, so they
come from neither the SQL nor tools/make_cases.py.
"""

from __future__ import annotations

from typing import Any

import pyarrow as pa
import pytest
from solution import independent_rules, rows, run, run_analysis, samples, values

from adverse_drug_event_discovery.schemas import DRUG_MENTIONS, EVENT_MENTIONS, REPORTS

KINDS = ["present", "someone_else", "possible", "hypothetical", "conditional", "absent"]


def mentions(*reports: tuple) -> dict[str, pa.Table]:
    """Each report is (drug, event, kind); a report may repeat as a list of such triples."""
    events, drugs, texts = [], [], []
    for number, report in enumerate(reports):
        text_id = f"r{number:03d}"
        items = report if isinstance(report, list) else [report]
        texts.append({"text_id": text_id, "text": "a report"})
        for drug, event, kind in items:
            events.append(
                {
                    "text_id": text_id,
                    "event": event,
                    "assertion": kind,
                    "drug": drug,
                    "start_offset": None,
                    "end_offset": None,
                }
            )
            if drug:
                drugs.append(
                    {"text_id": text_id, "drug": drug, "start_offset": None, "end_offset": None}
                )
    return {
        "reports": pa.Table.from_pylist(texts, schema=REPORTS),
        "drug_mentions": pa.Table.from_pylist(drugs, schema=DRUG_MENTIONS),
        "event_mentions": pa.Table.from_pylist(events, schema=EVENT_MENTIONS),
    }


def pairs(tables: dict[str, pa.Table], **given: Any) -> dict[tuple[str, str], dict]:
    answer = run("drug_event_pairs", tables, given).to_pylist()
    return {(r["drug"], r["event"]): r for r in answer}


def present(drug: str, event: str, times: int) -> list[tuple]:
    return [(drug, event, "present")] * times


def test_the_ratio_and_its_interval() -> None:
    # x and y: a = 4, b = 2, c = 3, d = 11.
    # ROR = 4 * 11 / (2 * 3) = 7.33; sqrt(1/4 + 1/2 + 1/3 + 1/11) = 1.0836, times 1.95996 =
    # 2.1239; exp(ln 7.3333 -/+ 2.1239) = 0.877 and 61.33
    tables = mentions(
        *present("x", "y", 4),
        *present("x", "z", 2),
        *present("w", "y", 3),
        *present("w", "z", 11),
    )
    found = pairs(tables)
    row = found[("x", "y")]
    assert (row["reports"], row["drug_only"], row["event_only"], row["neither"]) == (4, 2, 3, 11)
    assert row["total"] == 20
    assert (row["ror"], row["ror_low"], row["ror_high"]) == (7.33, 0.88, 61.33)
    assert row["enough_reports"] is True
    assert row["above_expected"] is False  # the interval reaches below 1
    assert row["half_added"] is False


def test_a_pair_with_too_few_reports_says_so() -> None:
    tables = mentions(*present("x", "y", 2), *present("w", "z", 5))
    row = pairs(tables)[("x", "y")]
    assert row["reports"] == 2
    assert row["enough_reports"] is False
    assert (row["ror"], row["ror_low"], row["ror_high"], row["above_expected"]) == (None,) * 4
    assert row["half_added"] is False  # nothing was computed
    assert pairs(tables, min_reports=2)[("x", "y")]["ror"] is not None


def test_an_empty_cell_adds_a_half_to_every_cell() -> None:
    # p and q: a = 3, b = 0, c = 2, d = 5, so (3.5 * 5.5) / (0.5 * 2.5) = 15.4;
    # sqrt(1/3.5 + 1/0.5 + 1/2.5 + 1/5.5) = 1.6934; exp(ln 15.4 -/+ 3.3190) = 0.557 and 425.53
    tables = mentions(*present("p", "q", 3), *present("r", "q", 2), *present("r", "s", 5))
    row = pairs(tables)[("p", "q")]
    assert (row["reports"], row["drug_only"], row["event_only"], row["neither"]) == (3, 0, 2, 5)
    assert (row["ror"], row["ror_low"], row["ror_high"]) == (15.4, 0.56, 425.53)
    assert row["half_added"] is True


def test_the_only_pair_has_three_empty_cells_and_still_an_answer() -> None:
    row = pairs(mentions(*present("x", "y", 3)))[("x", "y")]
    assert (row["drug_only"], row["event_only"], row["neither"]) == (0, 0, 0)
    assert row["ror"] is not None and row["half_added"] is True
    assert row["above_expected"] is False


def test_a_report_counts_once_however_often_it_names_the_pair() -> None:
    twice = [("x", "y", "present"), ("x", "y", "present"), ("x", "y", "someone_else")]
    assert pairs(mentions(twice))[("x", "y")]["reports"] == 1


def test_a_drug_counts_only_when_the_text_ties_it_to_a_counted_event() -> None:
    report = [("x", "y", "present"), ("v", "u", "absent"), (None, "t", "present")]
    found = pairs(mentions(report))
    assert set(found) == {("x", "y"), ("x", "t")}  # t is in the report; v has no counted event
    assert found[("x", "t")]["total"] == 1
    # a text whose only counted event has no drug is no report
    assert pairs(mentions((None, "t", "present"), ("x", "y", "present")))[("x", "y")]["total"] == 1


# --- which mentions count -----------------------------------------------------------------


def one_of_each_kind() -> dict[str, pa.Table]:
    return mentions(*[("x", "y", kind) for kind in KINDS])


def test_only_experienced_events_count_by_default() -> None:
    assert pairs(one_of_each_kind())[("x", "y")]["reports"] == 2  # present and someone_else


@pytest.mark.parametrize("kind", ["possible", "hypothetical", "conditional", "absent"])
def test_a_suspected_or_hypothetical_mention_does_not_count_and_can_be_included(kind: str) -> None:
    tables = mentions(("x", "y", kind))
    assert pairs(tables) == {}
    assert run("counted_reports", tables).num_rows == 0
    assert pairs(tables, **{f"include_{kind}": True})[("x", "y")]["reports"] == 1
    assert run("counted_reports", tables, {f"include_{kind}": True}).num_rows == 1


def test_a_counted_kind_can_be_left_out() -> None:
    tables = one_of_each_kind()
    assert pairs(tables, include_someone_else=False)[("x", "y")]["reports"] == 1
    assert pairs(tables, include_present=False, include_someone_else=False) == {}


def test_an_unknown_kind_is_never_counted() -> None:
    everything = {f"include_{kind}": True for kind in KINDS}
    assert pairs(mentions(("x", "y", "family_history")), **everything) == {}


def test_mention_kinds_counts_every_kind_and_says_which_are_counted() -> None:
    answer = run("mention_kinds", one_of_each_kind()).to_pylist()
    assert [r["assertion"] for r in answer] == KINDS
    assert [r["mentions"] for r in answer] == [1] * 6
    assert [r["counted"] for r in answer] == [True, True, False, False, False, False]


# --- names ---------------------------------------------------------------------------------


def test_names_are_compared_the_same_way_in_every_query() -> None:
    tables = mentions(
        ("Zyrtec", "Dry Mouth", "present"),
        ("zyrtec", "dry  mouth", "present"),
        (" ZYRTEC ", "dry mouth ", "Present"),
    )
    everything = run_analysis(tables=tables)
    pair = everything["pairs"].to_pylist()
    assert [(r["drug"], r["event"], r["reports"]) for r in pair] == [("zyrtec", "dry mouth", 3)]
    assert everything["mention_kinds"].to_pylist() == [
        {"assertion": "present", "mentions": 3, "texts": 3, "counted": True}
    ]
    assert {r["label"] for r in everything["pair_evidence"].to_pylist()} == {"zyrtec", "dry mouth"}
    assert {r["label"] for r in everything["mention_evidence"].to_pylist()} == {
        "dry mouth \u2013 zyrtec"
    }
    reports = everything["counted_reports"].to_pylist()
    assert [(r["drugs"], r["events"]) for r in reports] == [(["zyrtec"], ["dry mouth"])] * 3
    nodes = run("build_graph_nodes", tables).column("node_id").to_pylist()
    assert nodes == ["ADE:dry mouth", "Drug:zyrtec"]
    for given in ({"drug": "ZYR"}, {"event": "Dry   Mouth"}):
        assert run("drug_event_pairs", tables, given).num_rows == 1
        assert run("mention_kinds", tables, given).column("mentions").to_pylist() == [3]
        assert run("mention_evidence", tables, given).num_rows == 3


# --- every number leads to its rows and its text --------------------------------------------

CRITERIA = [
    {},
    {"include_possible": True, "include_hypothetical": True},
    {"include_present": False, "include_conditional": True, "include_absent": True},
    {"drug": "ine", "event": "a", "min_reports": 1},
    {"only_above": True, "min_reports": 6},
    {"drug": "no such drug"},
]


@pytest.fixture(scope="module", params=CRITERIA, ids=lambda c: str(c))
def analysis(request: pytest.FixtureRequest) -> tuple[dict, dict[str, list[dict]]]:
    kept = run_analysis(request.param)
    return request.param, {name: table.to_pylist() for name, table in kept.items()}


def test_each_pair_has_the_reports_behind_its_counts(analysis) -> None:
    _, kept = analysis
    shown: dict[tuple[str, str], set[str]] = {}
    for r in kept["pair_evidence"]:
        shown.setdefault((r["pair"], r["cell"]), set()).add(r["text_id"])
    for p in kept["pairs"]:
        assert p["reports"] + p["drug_only"] + p["event_only"] + p["neither"] == p["total"]
        assert p["total"] == len(kept["counted_reports"])
        assert len(shown[(p["pair"], "both")]) == p["reports"]
        first = 10 if p["enough_reports"] else 0
        assert len(shown.get((p["pair"], "drug_only"), ())) == min(p["drug_only"], first)
        assert len(shown.get((p["pair"], "event_only"), ())) == min(p["event_only"], first)


def test_each_kind_has_the_mentions_behind_its_count(analysis) -> None:
    _, kept = analysis
    for k in kept["mention_kinds"]:
        found = [r for r in kept["mention_evidence"] if r["assertion"] == k["assertion"]]
        assert len(found) == k["mentions"]
        assert len({r["text_id"] for r in found}) == k["texts"]


def test_every_marked_place_shows_its_label_in_the_text(analysis) -> None:
    _, kept = analysis
    for r in kept["pair_evidence"]:
        assert r["text"][r["start_offset"] : r["end_offset"]].lower() == r["label"]
    for r in kept["mention_evidence"]:
        marked = r["text"][r["start_offset"] : r["end_offset"]].lower()
        assert r["label"].split(" \u2013 ")[0] == marked


def test_the_network_holds_the_pairs_above_expected(analysis) -> None:
    _, kept = analysis
    lines = {(r["source_label"], r["target_label"]) for r in kept["connections"]}
    assert lines == {(p["drug"], p["event"]) for p in kept["pairs"] if p["above_expected"]}


DIFFERENTIAL = [
    {},
    {"include_possible": True, "include_conditional": True, "min_reports": 1},
    {"include_present": False, "drug": "in", "event": "PAIN"},
    {"include_hypothetical": True, "drug": "sertraline"},
    {"only_above": True, "include_absent": True, "min_reports": 8},
    {"drug": "%", "event": "_"},
]


@pytest.mark.parametrize("criteria", DIFFERENTIAL, ids=lambda c: str(c))
def test_every_result_equals_the_python_rules(criteria: dict) -> None:
    """For criteria no case uses; a % or _ is an ordinary character."""
    rules = independent_rules()
    given = values("drug_event_pairs", criteria)
    manifest = __import__("solution").MANIFEST
    want = rules.run_analysis(manifest, rules.read_tables(manifest), manifest["analysis"][0], given)
    got = run_analysis(criteria, samples())
    for keep, table in got.items():
        found = [tuple(list(v) if isinstance(v, list) else v for v in row) for row in rows(table)]
        assert found == want[keep], keep
