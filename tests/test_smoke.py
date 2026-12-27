"""The Python jobs on the synthetic sample, and the one extraction per text."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pyarrow.parquet as pq
import pytest
from solution import REPO, rows, run, samples

from adverse_drug_event_discovery import cli, io
from adverse_drug_event_discovery.jobs import REGISTRY, call_run
from adverse_drug_event_discovery.text.parse import ASSERTION_KINDS, mention_rows, parse_extraction
from adverse_drug_event_discovery.text.recorded import RecordedTextModel, load_answers


def job(name: str, inputs: dict, model: object = None) -> dict:
    spec = REGISTRY[name]
    return call_run(spec, inputs, spec.params_cls(), model)


@pytest.fixture(scope="module")
def recorded_model() -> RecordedTextModel:
    return RecordedTextModel(load_answers(io.read_json(REPO / "tests" / "recorded_answers.json")))


def test_extraction_returns_exactly_the_sample_mentions(recorded_model) -> None:
    tables = samples()
    outputs = job("extract", {"reports": tables["reports"]}, recorded_model)
    assert outputs["rejected_extractions"].num_rows == 0
    for name in ("drug_mentions", "event_mentions"):
        assert rows(outputs[name]) == rows(tables[name]), name


def test_graph_job_returns_the_sample_graph() -> None:
    tables = samples()
    outputs = job("build_knowledge_graph", tables)
    for name in ("graph_nodes", "graph_edges"):
        assert outputs[name].equals(tables[name].cast(outputs[name].schema)), name


def test_pairs_job_returns_what_the_query_returns() -> None:
    outputs = job("drug_event_pairs", samples())
    assert rows(outputs["pairs"]) == rows(run("drug_event_pairs", samples()))


def test_the_command_line_writes_the_result(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    (tmp_path / "adverse_drug_event_discovery.toml").write_text(
        f'[settings]\nsample_dir = "{REPO / "data" / "sample"}"\n', "utf-8"
    )
    assert cli.main(["drug_event_pairs", "--only-above", "--drug", "warfarin"]) == 0
    written = pq.read_table(tmp_path / "output" / "pairs.parquet")
    assert written.num_rows >= 1 and set(written.column("drug").to_pylist()) == {"warfarin"}


def test_the_sample_is_what_the_generator_writes() -> None:
    spec = importlib.util.spec_from_file_location("generate", REPO / "data" / "generate_sample.py")
    generator = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(generator)
    data = generator.generate()
    for name in ("reports", "drug_mentions", "event_mentions"):
        assert pq.read_table(REPO / "data" / "sample" / f"{name}.parquet").to_pylist() == data[name]
    answers = io.read_json(REPO / "tests" / "recorded_answers.json")
    assert answers == data["answers"]


# --- one extraction per text ----------------------------------------------------------------


def answer(**changes: object) -> str:
    document = {
        "drugs": [{"name": "warfarin"}],
        "events": [{"name": "rash", "assertion": "experienced", "drugs": ["warfarin"]}],
    }
    return json.dumps(document | changes)


@pytest.mark.parametrize(
    "bad",
    [
        "not json",
        "[]",
        answer(extra=1),
        answer(drugs="warfarin"),
        answer(drugs=[{"name": " "}]),
        answer(events=[{"name": "rash", "assertion": "Experienced", "drugs": []}]),
        answer(events=[{"name": "rash", "assertion": "present", "drugs": []}]),
        answer(events=[{"name": "rash", "assertion": "experienced"}]),
        answer(events=[{"name": "rash", "assertion": "experienced", "drugs": [1]}]),
    ],
)
def test_an_answer_outside_the_schema_is_rejected_whole(bad: str) -> None:
    class Model:
        def complete(self, instructions: str, text: str) -> str:
            return bad

    reports = samples()["reports"].slice(0, 1)
    outputs = job("extract", {"reports": reports}, Model())
    assert outputs["drug_mentions"].num_rows == outputs["event_mentions"].num_rows == 0
    rejected = outputs["rejected_extractions"].to_pylist()
    assert len(rejected) == 1 and rejected[0]["reason"] and rejected[0]["model_answer"] == bad


def test_the_schema_the_prompt_and_the_validator_name_the_same_kinds() -> None:
    package = REPO / "src" / "adverse_drug_event_discovery" / "text"
    schema = json.loads((package / "extraction.schema.json").read_text("utf-8"))
    event = schema["properties"]["events"]["items"]
    assert event["properties"]["assertion"]["enum"] == list(ASSERTION_KINDS)
    assert set(schema["required"]) == {"drugs", "events"}
    assert set(event["required"]) == {"name", "assertion", "drugs"}
    prompt = io.read_prompt("extract")
    assert all(f"`{kind}`" in prompt for kind in ASSERTION_KINDS)


def test_places_are_whole_words_in_code_points() -> None:
    text = "Über Nacht: crash, then a Rash. Later the rash again; no nausea."
    document = parse_extraction(
        json.dumps(
            {
                "drugs": [],
                "events": [
                    {"name": "rash", "assertion": "experienced", "drugs": ["Warfarin"]},
                    {"name": "rash", "assertion": "unclear_if_happened", "drugs": []},
                    {"name": "dizziness", "assertion": "denied", "drugs": []},
                ],
            }
        )
    )
    drugs, events = mention_rows("t", text, document)
    # a drug an event names counts as a drug of the text, found or not
    assert [(d["drug"], d["start_offset"]) for d in drugs] == [("Warfarin", None)]
    places = [(e["start_offset"], e["end_offset"]) for e in events]
    assert [text[a:b] for a, b in places[:2]] == ["Rash", "rash"]  # not the one in "crash"
    assert places[2] == (None, None)
    assert [e["drug"] for e in events] == ["Warfarin", None, None]
