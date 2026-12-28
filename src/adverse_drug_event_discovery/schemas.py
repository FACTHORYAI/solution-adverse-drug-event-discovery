"""PyArrow schemas for every table the jobs read or write."""

import pyarrow as pa

REPORTS = pa.schema(
    [
        pa.field("text_id", pa.string()),
        pa.field("text", pa.string()),
    ]
)

# A place in a text is counted in Unicode code points, start included and end excluded; null when
# the name is not in the text as written.
DRUG_MENTIONS = pa.schema(
    [
        pa.field("text_id", pa.string()),
        pa.field("drug", pa.string()),
        pa.field("start_offset", pa.int32()),
        pa.field("end_offset", pa.int32()),
    ]
)

# One row for each event mention and drug the text ties it to (for a denied event, the drug the
# denial is about); drug is null when it ties it to none.
EVENT_MENTIONS = pa.schema(
    [
        pa.field("text_id", pa.string()),
        pa.field("event", pa.string()),
        pa.field("assertion", pa.string()),
        pa.field("drug", pa.string()),
        pa.field("start_offset", pa.int32()),
        pa.field("end_offset", pa.int32()),
    ]
)

REJECTED = pa.schema(
    [
        pa.field("text_id", pa.string()),
        pa.field("reason", pa.string()),
        pa.field("model_answer", pa.string()),
    ]
)

# Graph tables, draft 0 (the shared contract for all solutions).
# graph_nodes: node_id is stable across runs and built as "<node_type>:<key>"; key is the
# natural key, with its code system where there is one (for example "rxnorm:11289").
GRAPH_NODES = pa.schema(
    [
        pa.field("node_id", pa.string()),
        pa.field("node_type", pa.string()),
        pa.field("key", pa.string()),
        pa.field("label", pa.string()),
        pa.field("properties", pa.string()),  # JSON text, only for things nobody filters on
    ]
)

# graph_edges: one fact per row. A fact points at another node (target_id) or holds a
# literal (value, with target_id null). Every node an edge names exists in graph_nodes.
# evidence_* ties the fact to the character span of a note; null when unknown.
GRAPH_EDGES = pa.schema(
    [
        pa.field("edge_id", pa.string()),  # stable: hash of source, relationship, target, evidence
        pa.field("source_id", pa.string()),
        pa.field("target_id", pa.string()),
        pa.field("relationship", pa.string()),
        pa.field("value", pa.string()),
        pa.field("valid_from", pa.date32()),
        pa.field("valid_to", pa.date32()),
        pa.field("evidence_document_id", pa.string()),
        pa.field("evidence_start", pa.int32()),
        pa.field("evidence_end", pa.int32()),
        pa.field("confidence", pa.float64()),
        pa.field("properties", pa.string()),
    ]
)

DRUG_EVENT_PAIRS = pa.schema(
    [
        pa.field("pair", pa.string()),
        pa.field("drug", pa.string()),
        pa.field("event", pa.string()),
        pa.field("reports", pa.int64()),
        pa.field("drug_other_event", pa.int64()),
        pa.field("event_other_drug", pa.int64()),
        pa.field("other_pairs", pa.int64()),
        pa.field("all_pairs", pa.int64()),
        pa.field("ror", pa.float64()),
        pa.field("ror_low", pa.float64()),
        pa.field("ror_high", pa.float64()),
        pa.field("enough_reports", pa.bool_()),
        pa.field("above_expected", pa.bool_()),
        pa.field("half_added", pa.bool_()),
    ]
)
