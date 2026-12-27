"""What the numbers mean, on small tables worked out by hand, and the SQL against the Python rules.

The expected ratios here are literals computed on paper from the formulas in the README, so they
come from neither the SQL nor tools/make_cases.py.
"""

from __future__ import annotations

import random
from collections import Counter
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from solution import (
    MANIFEST,
    REPO,
    independent_rules,
    rows,
    run,
    run_analysis,
    samples,
    values,
)

from adverse_drug_event_discovery.schemas import DRUG_MENTIONS, EVENT_MENTIONS, REPORTS

KINDS = [
    "experienced",
    "experienced_drug_unsure",
    "unclear_if_happened",
    "feared_or_asked",
    "conditional",
    "denied",
]
UNCERTAIN = KINDS[2:5]
EVERYTHING = {"include_drug_unsure": True, "include_uncertain": True}


def mentions(*reports: tuple) -> dict[str, pa.Table]:
    """Each report is (drug, event, kind), or a list of such triples in one text."""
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


def cells(row: dict) -> tuple[int, int, int, int]:
    return (
        row["reports"],
        row["drug_other_event"],
        row["event_other_drug"],
        row["other_pairs"],
    )


def tied(drug: str, event: str, times: int) -> list[tuple]:
    return [(drug, event, "experienced")] * times


def table_of(a: int, b: int, c: int, d: int) -> dict[str, pa.Table]:
    """One tie to a text, so that the 2x2 table for drug x and event y is a, b, c, d."""
    return mentions(*tied("x", "y", a), *tied("x", "z", b), *tied("w", "y", c), *tied("w", "z", d))


# --- the ratio ------------------------------------------------------------------------------


def test_the_ratio_and_its_interval() -> None:
    # a = 4, b = 2, c = 3, d = 11: ROR = 4 * 11 / (2 * 3) = 7.33; sqrt(1/4 + 1/2 + 1/3 + 1/11) =
    # 1.0836, times 1.95996 = 2.1239; exp(ln 7.3333 -/+ 2.1239) = 0.877 and 61.33
    row = pairs(table_of(4, 2, 3, 11))[("x", "y")]
    assert cells(row) == (4, 2, 3, 11) and row["all_pairs"] == 20
    assert (row["ror"], row["ror_low"], row["ror_high"]) == (7.33, 0.88, 61.33)
    assert row["enough_reports"] is True
    assert row["above_expected"] is False  # the interval reaches below 1
    assert row["half_added"] is False


def test_a_pair_with_too_few_reports_says_so() -> None:
    tables = mentions(*tied("x", "y", 2), *tied("w", "z", 5))
    row = pairs(tables)[("x", "y")]
    assert row["reports"] == 2 and row["enough_reports"] is False
    assert (row["ror"], row["ror_low"], row["ror_high"]) == (None,) * 3
    assert (row["above_expected"], row["half_added"]) == (None, False)
    assert pairs(tables, min_reports=2)[("x", "y")]["ror"] is not None


def test_an_empty_cell_adds_a_half_to_every_cell_and_says_so() -> None:
    # a = 3, b = 0, c = 2, d = 5: (3.5 * 5.5) / (0.5 * 2.5) = 15.4;
    # sqrt(1/3.5 + 1/0.5 + 1/2.5 + 1/5.5) = 1.6934; exp(ln 15.4 -/+ 3.3190) = 0.557 and 425.53
    tables = mentions(*tied("p", "q", 3), *tied("r", "q", 2), *tied("r", "s", 5))
    row = pairs(tables)[("p", "q")]
    assert cells(row) == (3, 0, 2, 5)
    assert (row["ror"], row["ror_low"], row["ror_high"]) == (15.4, 0.56, 425.53)
    assert row["half_added"] is True


def test_the_only_pair_has_three_empty_cells_and_still_an_answer() -> None:
    row = pairs(mentions(*tied("x", "y", 3)))[("x", "y")]
    assert cells(row) == (3, 0, 0, 0)
    assert row["ror"] is not None and row["half_added"] is True
    assert row["above_expected"] is False


@pytest.mark.parametrize(
    ("table", "low", "above"),
    [((7, 2, 27, 40), 1.001, True), ((5, 2, 8, 20), 0.999, False)],
    ids=["just above 1", "just below 1"],
)
def test_a_lower_end_near_1_reads_on_the_side_it_is_on(table, low, above) -> None:
    row = pairs(table_of(*table))[("x", "y")]
    assert (row["ror_low"], row["above_expected"]) == (low, above)


# --- which drug and event make a pair ---------------------------------------------------------


def test_a_report_counts_once_however_often_it_names_the_pair() -> None:
    thrice = [("x", "y", "experienced")] * 2 + [("x", "y", "experienced_drug_unsure")]
    assert pairs(mentions(thrice))[("x", "y")]["reports"] == 1


def test_drugs_and_events_of_one_text_are_never_crossed() -> None:
    two_people = [("x", "y", "experienced"), ("v", "u", "experienced")]
    found = pairs(mentions(two_people, two_people, two_people))
    assert set(found) == {("x", "y"), ("v", "u")}


def test_an_event_tied_to_no_drug_is_in_no_cell() -> None:
    # three texts with x and cough, each also with a headache tied to nothing
    loose = [("x", "cough", "experienced"), (None, "headache", "experienced")]
    others = tied("w", "headache", 2) + tied("w", "rash", 10)
    found = pairs(mentions(loose, loose, loose, *others))
    assert ("x", "headache") not in found
    assert cells(found[("w", "headache")]) == (2, 10, 0, 3)  # nothing in c: the three are in d
    # a text whose only counted event has no drug is no report
    alone = mentions((None, "t", "experienced"), *tied("x", "y", 1))
    assert pairs(alone)[("x", "y")]["all_pairs"] == 1


def test_a_text_that_ties_two_pairs_counts_once_for_each() -> None:
    shared = [("x", "z", "experienced"), ("w", "y", "experienced")]
    row = pairs(mentions(*tied("x", "y", 3), shared, *tied("w", "z", 4)))[("x", "y")]
    assert cells(row) == (3, 1, 1, 4)  # x with z in b, w with y in c
    assert sum(cells(row)) == row["all_pairs"] == 9


def whole_table(tables: dict[str, pa.Table], **given: Any) -> list[tuple]:
    return rows(run("drug_event_pairs", tables, given))


@pytest.mark.parametrize("seed", range(20))
def test_how_ties_are_spread_over_texts_changes_nothing(seed: int) -> None:
    """The same ties, one to a text or several, give the same table."""
    rng = random.Random(seed)
    drugs, events = ["a", "b", "c", "d"], ["u", "v", "w"]
    ties = [
        (rng.choice(drugs), rng.choice(events), rng.choice(KINDS[:2]))
        for _ in range(rng.randint(5, 60))
    ]
    texts: list[list[tuple]] = []
    for tie in ties:  # join a text that does not tie this pair yet, or start one
        open_to = [t for t in texts if tie[:2] not in {other[:2] for other in t}]
        if open_to and rng.random() < 0.7:
            rng.choice(open_to).append(tie)
        else:
            texts.append([tie])
    assert max(len(text) for text in texts) > 1
    alone = whole_table(mentions(*ties), min_reports=1)
    assert whole_table(mentions(*texts), min_reports=1) == alone


def by_texts(events: list[dict], drug: str, event: str) -> tuple[int, int, int, int]:
    """The 2x2 table as counting texts gave it: what a shared text does to it."""
    reports: dict[str, set[tuple[str, str]]] = {}
    for r in events:
        if r["drug"] and r["assertion"] in ("experienced", "experienced_drug_unsure"):
            reports.setdefault(r["text_id"], set()).add((r["drug"].lower(), r["event"].lower()))
    a = sum((drug, event) in ties for ties in reports.values())
    b = sum((drug, event) not in ties and any(d == drug for d, _ in ties)
            for ties in reports.values())  # fmt: skip
    c = sum(all(d != drug for d, _ in ties) and any(e == event for _, e in ties)
            for ties in reports.values())  # fmt: skip
    return a, b, c, len(reports) - a - b - c


def test_shared_texts_do_not_raise_a_ratio() -> None:
    # ten texts that each tie lisinopril to a cough and metformin to nausea
    both = [("lisinopril", "cough", "experienced"), ("metformin", "nausea", "experienced")]
    around = (
        tied("metformin", "cough", 3)
        + tied("lisinopril", "nausea", 3)
        + tied("other", "cough", 20)
        + tied("other", "rash", 60)
    )
    shared = mentions(*[both] * 10, *around)
    apart = mentions(*[tie for tie in both for _ in range(10)], *around)
    assert whole_table(shared) == whole_table(apart)
    row = pairs(shared)[("metformin", "cough")]
    assert cells(row) == (3, 10, 30, 63)
    assert by_texts(shared["event_mentions"].to_pylist(), "metformin", "cough") == (3, 10, 20, 63)


def test_the_case_with_shared_texts_differs_from_counting_texts() -> None:
    events = samples()["event_mentions"].to_pylist()
    found = pq.read_table(REPO / "cases" / "pairs_shared_texts.parquet").to_pylist()
    (row,) = found
    assert row["ror"] is not None
    assert cells(row) != by_texts(events, "amlodipine", "swollen ankles")


def test_a_text_that_names_a_pair_twice_counts_it_once() -> None:
    events = samples()["event_mentions"].to_pylist()
    mentioned = Counter((r["text_id"], r["drug"], r["event"].lower()) for r in events if r["drug"])
    assert max(mentioned.values()) == 2
    kept = run("counted_reports", samples()).to_pylist()
    assert all(len(r["pairs"]) == len(set(r["pairs"])) for r in kept)


# --- which mentions count -----------------------------------------------------------------


def one_of_each_kind() -> dict[str, pa.Table]:
    return mentions(*[("x", "y", kind) for kind in KINDS])


def test_experienced_counts_and_so_does_a_drug_that_is_only_suspected() -> None:
    assert pairs(one_of_each_kind())[("x", "y")]["reports"] == 2
    assert pairs(one_of_each_kind(), include_drug_unsure=False)[("x", "y")]["reports"] == 1
    assert pairs(one_of_each_kind(), include_uncertain=True)[("x", "y")]["reports"] == 5


@pytest.mark.parametrize("kind", UNCERTAIN)
def test_an_uncertain_mention_counts_only_when_asked_for(kind: str) -> None:
    tables = mentions(("x", "y", kind))
    assert pairs(tables) == {}
    assert run("counted_reports", tables).num_rows == 0
    assert pairs(tables, include_uncertain=True)[("x", "y")]["reports"] == 1
    assert run("counted_reports", tables, {"include_uncertain": True}).num_rows == 1


@pytest.mark.parametrize("kind", ["denied", "family_history"])
def test_a_denied_or_unknown_kind_is_never_counted(kind: str) -> None:
    assert pairs(mentions(("x", "y", kind)), **EVERYTHING) == {}


def test_mention_kinds_counts_every_kind_and_says_which_are_counted() -> None:
    answer = run("mention_kinds", one_of_each_kind()).to_pylist()
    assert [r["how_reported"] for r in answer] == KINDS
    assert [r["mentions"] for r in answer] == [1] * 6
    assert [r["counted"] for r in answer] == [True, True, False, False, False, False]


def test_a_denial_is_found_under_the_drug_it_is_about() -> None:
    text = "Caller says the warfarin has not caused hair loss; no side effects reported."
    found = run("mention_evidence", samples(), {"drug": "warfarin"}).to_pylist()
    denial = [r for r in found if r["text"] == text]
    assert [(r["how_reported"], r["label"]) for r in denial] == [
        ("denied", "hair loss \u2013 warfarin")
    ]
    edges = run("build_graph_edges", mentions(("x", "y", "denied"))).to_pylist()
    assert [e["relationship"] for e in edges] == ["ASSERTION"]  # a denial is no link


# --- names and rows ----------------------------------------------------------------------


def test_names_are_compared_the_same_way_in_every_query() -> None:
    tables = mentions(
        ("Zyrtec", "Dry Mouth", "experienced"),
        ("zyr\u200btec", "dry\u00a0 mou\u00adth", "experienced"),
        (" ZYRTEC\t", "dry mouth\n", "Experienced\r\n"),
    )
    everything = run_analysis(tables=tables)
    pair = everything["pairs"].to_pylist()
    assert [(r["drug"], r["event"], r["reports"]) for r in pair] == [("zyrtec", "dry mouth", 3)]
    assert everything["mention_kinds"].to_pylist() == [
        {"how_reported": "experienced", "mentions": 3, "texts": 3, "counted": True}
    ]
    assert {r["label"] for r in everything["pair_evidence"].to_pylist()} == {"zyrtec", "dry mouth"}
    labels = {r["label"] for r in everything["mention_evidence"].to_pylist()}
    assert labels == {"dry mouth \u2013 zyrtec"}
    reports = everything["counted_reports"].to_pylist()
    assert [r["pairs"] for r in reports] == [["zyrtec \u2013 dry mouth"]] * 3
    nodes = run("build_graph_nodes", tables).column("node_id").to_pylist()
    assert nodes == ["ADE:dry mouth", "Drug:zyrtec"]
    for given in ({"drug": "ZYR"}, {"event": "Dry\u00a0 Mouth"}):
        assert run("drug_event_pairs", tables, given).num_rows == 1
        assert run("mention_kinds", tables, given).column("mentions").to_pylist() == [3]
        assert run("mention_evidence", tables, given).num_rows == 3


def test_composed_and_decomposed_letters_and_every_dash_are_one_name() -> None:
    tables = mentions(
        ("Le\u0301vothyrox", "self\u2013harm", "experienced"),
        ("L\u00e9vothyrox", "self-harm", "experienced"),
    )
    assert set(pairs(tables)) == {("l\u00e9vothyrox", "self-harm")}
    spread = mentions(("\ufeffx", "\u2060y\u200d", "experienced"), ("x", "y", "experienced"))
    assert set(pairs(spread)) == {("x", "y")}


def test_two_pairs_never_share_a_displayed_name() -> None:
    tables = mentions(("a \u2013 b", "c", "experienced"), ("a", "b \u2013 c", "experienced"))
    names = [r["pair"] for r in pairs(tables).values()]
    assert sorted(names) == ["a - b \u2013 c", "a \u2013 b - c"]


def test_a_row_without_a_text_id_is_left_out() -> None:
    tables = mentions(*tied("x", "y", 3), *tied("w", "z", 3))
    stray = dict(tables["event_mentions"].to_pylist()[0], text_id=None)
    changed = dict(tables)
    changed["event_mentions"] = pa.concat_tables(
        [tables["event_mentions"], pa.Table.from_pylist([stray], schema=EVENT_MENTIONS)]
    )
    for name in ("drug_event_pairs", "counted_reports", "mention_kinds", "mention_evidence"):
        assert rows(run(name, changed)) == rows(run(name, tables)), name


def test_a_text_id_given_twice_is_one_report_with_one_text() -> None:
    tables = mentions(*tied("x", "y", 3))
    again = [dict(r, text="another text") for r in tables["reports"].to_pylist()]
    tables["reports"] = pa.concat_tables(
        [tables["reports"], pa.Table.from_pylist(again, schema=REPORTS)]
    )
    kept = run_analysis(tables=tables)
    assert kept["pairs"].to_pylist()[0]["reports"] == 3
    for name in ("pair_evidence", "mention_evidence", "counted_reports"):
        found = kept[name].to_pylist()
        ids = {r.get("text_id", r.get("report")) for r in found}
        assert len(found) == len(ids) * (2 if "pair" in name else 1)
        assert {r["text"] for r in found} == {"a report"}, name


# --- the texts that must make no pair, in the sample ------------------------------------------


@pytest.mark.parametrize(
    ("case", "never"),
    [
        ("pairs_two_people_first", "gabapentin"),
        ("pairs_two_people_second", "metoprolol"),
    ],
)
def test_two_people_in_one_text_are_not_crossed(case: str, never: str) -> None:
    drugs = pq.read_table(REPO / "cases" / f"{case}.parquet").column("drug").to_pylist()
    assert drugs and never not in drugs


@pytest.mark.parametrize("case", ["pairs_untied_event", "pairs_not_from_this_drug"])
def test_an_untied_event_and_a_drug_ruled_out_make_no_pair(case: str) -> None:
    assert pq.read_table(REPO / "cases" / f"{case}.parquet").num_rows == 0
    given = next(c for c in MANIFEST["case"] if c["name"] == case)["params"]
    event = given["event"]
    in_the_sample = run("mention_evidence", samples(), {"event": event}).to_pylist()
    assert len(in_the_sample) >= 3 and all(" \u2013 " not in r["label"] for r in in_the_sample)


# --- every number leads to its rows and its text --------------------------------------------

CRITERIA = [
    {},
    {"include_uncertain": True},
    {"include_drug_unsure": False},
    {"drug": "ine", "event": "a", "min_reports": 1},
    {"only_above": True, "min_reports": 6},
    {"drug": "no such drug"},
]


@pytest.fixture(scope="module", params=CRITERIA, ids=lambda c: str(c))
def analysis(request: pytest.FixtureRequest) -> tuple[dict, dict[str, list[dict]]]:
    kept = run_analysis(request.param)
    return request.param, {name: table.to_pylist() for name, table in kept.items()}


def test_each_pair_has_the_first_ties_of_each_group_and_says_how_many_there_are(analysis) -> None:
    criteria, kept = analysis
    rules = independent_rules()
    given = values("drug_event_pairs", criteria)
    ties = rules.ties_of(rules.read_tables(MANIFEST), given)
    marked: dict[tuple[str, str, str], dict[str, str]] = {}
    said: dict[tuple[str, str], set[tuple[int, str]]] = {}
    for r in kept["pair_evidence"]:
        side = "drug" if r["kind"].startswith("drug") else "event"
        marked.setdefault((r["pair"], r["cell"], r["report"]), {})[side] = r["label"]
        tail = r["heading"].rsplit(" \u00b7 ", 1)[1]
        said.setdefault((r["pair"], r["cell"]), set()).add((r["total"], tail))
    for p in kept["pairs"]:
        assert sum(cells(p)) == p["all_pairs"] == len(ties)
        counts = {"both": p["reports"]}
        if p["enough_reports"]:
            counts |= {"drug_other": p["drug_other_event"], "event_other": p["event_other_drug"]}
        for cell, total in counts.items():
            found = [m for (pair, c, _), m in marked.items() if pair == p["pair"] and c == cell]
            assert len(found) == min(total, 10), (p["pair"], cell)
            if total == 0:
                continue
            assert said[(p["pair"], cell)] == {(total, f"{min(total, 10)}/{total}")}
            # every text shows a tie of its group
            for m in found:
                assert (m["drug"] == p["drug"]) == (cell != "event_other"), (p["pair"], cell, m)
                assert (m["event"] == p["event"]) == (cell != "drug_other"), (p["pair"], cell, m)


def test_each_kind_has_the_mentions_behind_its_count(analysis) -> None:
    _, kept = analysis
    for k in kept["mention_kinds"]:
        found = [r for r in kept["mention_evidence"] if r["how_reported"] == k["how_reported"]]
        assert len(found) == k["mentions"]
        assert len({r["text_id"] for r in found}) == k["texts"]


def test_every_marked_place_shows_its_label_in_the_text(analysis) -> None:
    _, kept = analysis
    for r in kept["pair_evidence"]:
        assert r["text"][r["start_offset"] : r["end_offset"]].lower() == r["label"]
    for r in kept["mention_evidence"]:
        marked = r["text"][r["start_offset"] : r["end_offset"]].lower()
        assert r["label"].split(" \u2013 ")[0] == marked


def test_the_network_holds_the_pairs_above_expected_strongest_first(analysis) -> None:
    _, kept = analysis
    lines = [(r["source_label"], r["target_label"]) for r in kept["connections"]]
    assert set(lines) == {(p["drug"], p["event"]) for p in kept["pairs"] if p["above_expected"]}
    lows = [r["ror_low"] for r in kept["connections"]]
    assert lows == sorted(lows, reverse=True)


def test_the_network_is_capped_by_strength_and_says_how_many_nodes_there_are() -> None:
    kept = run_analysis()
    everything = kept["connections"].to_pylist()
    strength: dict[str, float] = {}
    for r in everything:
        for node in (r["source_id"], r["target_id"]):
            strength[node] = max(r["ror_low"], strength.get(node, 0))
    for most in (1, 2, 5, 20, len(strength)):
        shown = run("connections", {"pairs": kept["pairs"]}, {"max_nodes": most}).to_pylist()
        top = set(sorted(strength, key=lambda n: (-strength[n], n))[:most])
        assert shown == [r for r in everything if {r["source_id"], r["target_id"]} <= top]
        assert all(r["nodes_total"] == len(strength) for r in shown)


DIFFERENTIAL = [
    {},
    {"include_uncertain": True, "min_reports": 1},
    {"include_drug_unsure": False, "drug": "in", "event": "PAIN"},
    {"drug": "sertraline", "include_uncertain": True},
    {"only_above": True, "min_reports": 8},
    {"drug": "%", "event": "_"},
]


@pytest.mark.parametrize("criteria", DIFFERENTIAL, ids=lambda c: str(c))
def test_every_result_equals_the_python_rules(criteria: dict) -> None:
    """For criteria no case uses; a % or _ is an ordinary character."""
    rules = independent_rules()
    given = values("drug_event_pairs", criteria)
    want = rules.run_analysis(MANIFEST, rules.read_tables(MANIFEST), MANIFEST["analysis"][0], given)
    got = run_analysis(criteria, samples())
    for keep, table in got.items():
        found = [tuple(list(v) if isinstance(v, list) else v for v in row) for row in rows(table)]
        assert found == want[keep], keep
