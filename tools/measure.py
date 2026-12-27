"""Time the analysis at 100,000 reports with many different names: the README's numbers.

The set is made up: 2,000 drug names and 3,000 event names drawn unevenly, texts of 400
characters, a fixed seed. Each step of the analysis runs in a process of its own, with DuckDB held
to 2 threads and 4 GB, so that the peak memory is the step's. Run from the repository root (it
writes some 200 MB into output/measure and takes about a minute):

    uv run python tools/measure.py
"""

from __future__ import annotations

import random
import resource
import subprocess
import sys
import time
import tomllib
from pathlib import Path

import duckdb
import pyarrow as pa
import pyarrow.parquet as pq

from adverse_drug_event_discovery.schemas import DRUG_MENTIONS, EVENT_MENTIONS, REPORTS

REPO = Path(__file__).resolve().parent.parent
OUT = REPO / "output" / "measure"
REPORTS_MADE, DRUGS, EVENTS = 100_000, 2_000, 3_000
KINDS = {
    "experienced": 60,
    "experienced_drug_unsure": 15,
    "unclear_if_happened": 4,
    "feared_or_asked": 8,
    "conditional": 4,
    "denied": 9,
}
MANIFEST = tomllib.loads((REPO / "facthory.toml").read_text(encoding="utf-8"))


def make() -> None:
    rng = random.Random(1)
    letters = "abcdefghijklmnopqrstuvwxyz"
    words = ["".join(rng.choices(letters, k=rng.randint(3, 10))) for _ in range(60_000)]
    drugs = [f"drug{i}" for i in range(DRUGS)]
    events = [f"event {i}" for i in range(EVENTS)]
    drug_weights = [1 / (i + 1) for i in range(DRUGS)]
    event_weights = [1 / (i + 1) ** 0.8 for i in range(EVENTS)]
    reports, drug_rows, event_rows = [], [], []
    for number in range(REPORTS_MADE):
        text_id = f"t{number:06d}"
        named = rng.choices(drugs, drug_weights, k=rng.choice([1, 1, 1, 2, 3]))
        named = list(dict.fromkeys(named))
        had = rng.choices(events, event_weights, k=rng.choice([1, 1, 2, 2, 3, 4]))
        text = f"On {' and '.join(named)} I had {', '.join(dict.fromkeys(had))}. "
        text = (text + " ".join(rng.choices(words, k=60)))[:400]
        reports.append({"text_id": text_id, "text": text})
        for drug in named:
            start = text.index(drug)
            drug_rows.append(
                {"text_id": text_id, "drug": drug, "start_offset": start,
                 "end_offset": start + len(drug)}
            )  # fmt: skip
        for event in dict.fromkeys(had):
            start = text.index(event)
            kind = rng.choices(list(KINDS), list(KINDS.values()))[0]
            roll = rng.random()
            tied = named if roll < 0.3 else [rng.choice(named)] if roll < 0.93 else [None]
            event_rows += [
                {"text_id": text_id, "event": event, "assertion": kind, "drug": drug,
                 "start_offset": start, "end_offset": start + len(event)}
                for drug in tied
            ]  # fmt: skip
    OUT.mkdir(parents=True, exist_ok=True)
    for name, rows, schema in (
        ("reports", reports, REPORTS),
        ("drug_mentions", drug_rows, DRUG_MENTIONS),
        ("event_mentions", event_rows, EVENT_MENTIONS),
    ):
        pq.write_table(pa.Table.from_pylist(rows, schema=schema), OUT / f"{name}.parquet")


def step(query_name: str, keep: str) -> None:
    query = next(q for q in MANIFEST["query"] if q["name"] == query_name)
    params = {p["name"]: p["default"] for p in query["params"]}
    connection = duckdb.connect()
    connection.execute(f"set threads=2; set memory_limit='4GB'; set temp_directory='{OUT}/tmp'")
    for name in query["reads"]:
        connection.execute(f"create view \"{name}\" as select * from '{OUT}/{name}.parquet'")
    sql = (REPO / query["sql"]).read_text(encoding="utf-8")
    target = OUT / f"{keep}.parquet"
    began = time.time()
    copy = f"copy ({sql}) to '{target}' (format parquet, compression zstd)"
    connection.execute(copy, params or None)
    seconds = time.time() - began
    count = connection.execute(f"select count(*) from '{target}'").fetchone()[0]
    # kilobytes on Linux, bytes on macOS
    unit = 1 if sys.platform == "darwin" else 1024
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * unit / 1e9
    size = target.stat().st_size / 1e6
    print(f"{keep:18} {count:>9,} rows {size:7.1f} MB {seconds:6.1f} s  peak {peak:.2f} GB")


def main() -> None:
    if len(sys.argv) == 3:
        step(sys.argv[1], sys.argv[2])
        return
    make()
    for planned in MANIFEST["analysis"][0]["step"]:
        command = [sys.executable, __file__, planned["query"], planned["keep"]]
        subprocess.run(command, check=True)


if __name__ == "__main__":
    main()
