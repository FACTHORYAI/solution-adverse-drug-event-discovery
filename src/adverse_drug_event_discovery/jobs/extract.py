"""Read each text once and return the drugs and adverse events it names."""

from __future__ import annotations

from dataclasses import dataclass

import pyarrow as pa

from adverse_drug_event_discovery import io
from adverse_drug_event_discovery.schemas import DRUG_MENTIONS, EVENT_MENTIONS, REJECTED
from adverse_drug_event_discovery.text.interface import TextModel
from adverse_drug_event_discovery.text.parse import mention_rows, parse_extraction

INPUTS = ("reports",)
OUTPUTS = ("drug_mentions", "event_mentions", "rejected_extractions")


@dataclass(frozen=True)
class Params:
    """Parameters for extraction."""


def run(inputs: dict[str, pa.Table], params: Params, model: TextModel) -> dict[str, pa.Table]:
    """Return the mention rows of every text, and every answer that failed validation."""
    instructions = io.read_prompt("extract")
    drugs: list[dict] = []
    events: list[dict] = []
    rejected: list[dict] = []
    for record in inputs["reports"].to_pylist():
        answer = model.complete(instructions, record["text"])
        try:
            document = parse_extraction(answer)
        except ValueError as error:
            rejected.append(
                {"text_id": record["text_id"], "reason": str(error), "model_answer": answer}
            )
            continue
        drug_rows, event_rows = mention_rows(record["text_id"], record["text"], document)
        drugs += drug_rows
        events += event_rows
    return {
        "drug_mentions": pa.Table.from_pylist(drugs, schema=DRUG_MENTIONS),
        "event_mentions": pa.Table.from_pylist(events, schema=EVENT_MENTIONS),
        "rejected_extractions": pa.Table.from_pylist(rejected, schema=REJECTED),
    }
