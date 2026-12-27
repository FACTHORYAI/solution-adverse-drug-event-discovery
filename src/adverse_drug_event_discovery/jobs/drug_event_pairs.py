"""Drug-event pairs with their reporting odds ratio."""

from __future__ import annotations

from dataclasses import asdict, dataclass

import pyarrow as pa

from adverse_drug_event_discovery import io
from adverse_drug_event_discovery.jobs._duck import align, run_query
from adverse_drug_event_discovery.schemas import DRUG_EVENT_PAIRS

INPUTS = ("event_mentions",)
OUTPUTS = ("pairs",)


@dataclass(frozen=True)
class Params:
    """The criteria of the analysis; see sql/drug_event_pairs.sql."""

    include_present: bool = True
    include_someone_else: bool = True
    include_possible: bool = False
    include_hypothetical: bool = False
    include_conditional: bool = False
    include_absent: bool = False
    drug: str = ""
    event: str = ""
    min_reports: int = 3
    only_above: bool = False


def run(inputs: dict[str, pa.Table], params: Params) -> dict[str, pa.Table]:
    """Return the pairs, strongest first."""
    table = run_query(io.read_sql("drug_event_pairs"), inputs, asdict(params))
    return {"pairs": align(table, DRUG_EVENT_PAIRS)}
