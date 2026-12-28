"""Build the drug and adverse-event graph as node and edge tables."""

from __future__ import annotations

from dataclasses import dataclass

import pyarrow as pa

from adverse_drug_event_discovery import io
from adverse_drug_event_discovery.jobs._duck import align, run_query
from adverse_drug_event_discovery.schemas import GRAPH_EDGES, GRAPH_NODES

INPUTS = ("drug_mentions", "event_mentions")
OUTPUTS = ("graph_nodes", "graph_edges")


@dataclass(frozen=True)
class Params:
    """Parameters for the graph build."""


def run(inputs: dict[str, pa.Table], params: Params) -> dict[str, pa.Table]:
    """Return graph_nodes and graph_edges built from the mentions."""
    nodes = run_query(io.read_sql("build_graph_nodes"), inputs)
    edges = run_query(io.read_sql("build_graph_edges"), inputs)
    return {"graph_nodes": align(nodes, GRAPH_NODES), "graph_edges": align(edges, GRAPH_EDGES)}
