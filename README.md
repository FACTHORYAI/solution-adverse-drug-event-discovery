<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/FACTHORYAI/.github/main/brand/word-mark-only-mono.svg">
    <img alt="Facthory" src="https://raw.githubusercontent.com/FACTHORYAI/.github/main/brand/word-mark-only.svg" width="360">
  </picture>
</p>

# Adverse Drug Event Discovery

Find which drugs and adverse events are reported together in short texts more often than expected, and whether each event was experienced or only mentioned.

![Licence: Apache-2.0](https://img.shields.io/badge/licence-Apache--2.0-blue) ![Runs on Facthory](https://img.shields.io/badge/runs%20on-Facthory-1f6feb) ![Status: install coming](https://img.shields.io/badge/status-install%20coming-lightgrey)

> **Install coming.** This is a Facthory solution: its data, analysis code, agent skill and starting pages load into a Facthory workspace as a ready project. Installing from this page is not available yet; this repository is being prepared for it.

## What it answers

Which drugs and adverse events are reported together more often than expected, and was each event experienced or only mentioned? For pharmacovigilance teams.

That a drug and an adverse event are reported together is no proof that the drug caused it. The results are for research and analysis, not for clinical decisions.

This is a solution in [solution format 3](https://github.com/FACTHORYAI/solution-patient-cohort-engine/blob/main/docs/solution-format.md): `facthory.toml` declares the sample tables, the verified queries with their parameters, the cases that prove them and the app, whose blocks are in `app/spec.json`.

## The app

In English and German:

1. **Reported together.** Each drug and event with its number of reports, its reporting odds ratio (ROR) and the 95 % confidence interval, sorted by the lower end of the interval. A pair with too few reports says so, and a ratio that rests on a zero cell is marked.
2. **Criteria.** Whether a drug that is only suspected counts, whether uncertain events count, a drug or event name to look for (it chooses what is listed and never changes a count), the fewest reports for a ratio, and whether to list only the pairs above expected.
3. **Behind the pair you pick.** Its 2×2 table, and one list of texts: the first 10 that tie the two, the first 10 other reports with the drug and the first 10 with the event and without the drug, each headed by its group and how many there are in it, such as 10/214. The last two groups are shown for pairs with a ratio.
4. **Experienced or only mentioned.** How the event mentions divide over the kinds, and the marked texts of the kind you choose.
5. **Network.** The drugs and events reported together more often than expected, at most 300 of them, those of the most certain pairs first.
6. **Counted reports.** Every report the 2×2 tables count.

A table of the app reaches its first 5,000 rows.

## The reporting odds ratio

**One report is one text** (one `text_id`). **A pair is counted only where the text ties this drug to this event**, in a mention of a counted kind. Drugs and events of one text are never crossed, and an event tied to no drug is in no cell. The population is every report with at least one counted tie.

For a drug and an event, the reports are divided into four:

| Cell | Reports |
| --- | --- |
| a | tie the drug and the event |
| b | the other reports with this drug |
| c | with this event and without this drug |
| d | the rest |

A report that has the drug and the event, each tied to something else, is in b, so that the four always add up to the population. Then

```
ROR = (a × d) / (b × c)
95 % confidence interval = exp( ln(ROR) ∓ 1.959964 × sqrt(1/a + 1/b + 1/c + 1/d) )
```

- **Zero cells.** When b, c or d is 0, 0.5 is added to all four cells before computing (the Haldane-Anscombe correction) and the result says so (`half_added`).
- **Too few reports.** A pair with a below `min_reports` (default 3, the usual lower limit in screening; see Evans, Waller and Davis, *Pharmacoepidemiology and Drug Safety* 10, 2001, 483–486, [doi:10.1002/pds.677](https://doi.org/10.1002/pds.677)) has no ratio and no interval.
- **Above expected** means the lower end of the interval is above 1. Within 0.995 to 1.005 the lower end is shown with three decimals, rounded away from 1, so that the number and the mark agree.
- **Expected** compares with the other drugs in the same texts, not with how often an event happens in general. Many pairs are tested at once and nothing is corrected for that.

Method: Rothman KJ, Lanes S, Sacks ST. The reporting odds ratio and its advantages over the proportional reporting ratio. *Pharmacoepidemiology and Drug Safety* 2004; 13: 519–523, [doi:10.1002/pds.1001](https://doi.org/10.1002/pds.1001). The ratios are not adjusted for age, sex or time.

## The kinds of event mention

| Kind (`assertion`) | The text says | Counted | Criterion |
| --- | --- | --- | --- |
| `experienced` | the writer or another person has or had the event | always | |
| `experienced_drug_unsure` | it happened, and the drug is only suspected, or either of two | yes, unless left out | `include_drug_unsure` |
| `unclear_if_happened` | it is not sure that it happened | when asked for | `include_uncertain` |
| `feared_or_asked` | it is feared, asked about or read about | when asked for | `include_uncertain` |
| `conditional` | it would happen only under a condition | when asked for | `include_uncertain` |
| `denied` | it did not happen; the drug named is the one the denial is about | never | |

A kind not in this list is never counted.

**Names** of drugs and events are compared the same way in every query: Unicode NFC, every dash a hyphen, every run of white space one space, trimmed, lower-cased. Rows without a `text_id` are left out.

## Tables

| Table | Stage | One row is |
| --- | --- | --- |
| `reports` | raw | a text: `text_id`, `text` |
| `drug_mentions` | extracted | a place where a text names a drug |
| `event_mentions` | extracted | an event mention with its kind (`assertion`) and one drug the text ties it to (empty when none) |
| `graph_nodes`, `graph_edges` | curated | the graph of drugs and events, in the graph-table shape the solutions share |

`drug_mentions` and `event_mentions` come from **one extraction per text**: one model answer that follows [`extraction.schema.json`](src/adverse_drug_event_discovery/text/extraction.schema.json), with the instructions in [`extract.md`](src/adverse_drug_event_discovery/text/prompts/extract.md). The places in the text are found by search, as whole words ignoring letter case, not reported by the model. An answer that does not follow the schema is rejected whole, with the reason.

## Queries

| Query | Answers | Counts |
| --- | --- | --- |
| `drug_event_pairs` | every tied drug and event with its 2×2 counts, ratio and interval | reports, of the counted kinds |
| `pair_evidence` | the first texts of each group behind each pair, marked | lists; `total` is the size of the group |
| `mention_kinds` | how the event mentions divide over the kinds | mentions and texts of every kind |
| `mention_evidence` | every event mention with its text and place | nothing: its rows are not the reports of a pair |
| `counted_reports` | the reports the 2×2 tables count | one row per report |
| `connections` | the lines of the network, most certain first, with the number of nodes | |
| `build_graph_nodes`, `build_graph_edges` | the graph tables; a denial makes no link | |

The SQL is in `src/adverse_drug_event_discovery/sql/`. Each file says what it counts.

## Proof

Every query has a case, or is run by an analysis case: the sample tables in, an expected table out. The expected tables are computed by `tools/make_cases.py` in plain Python from the sample rows, counting each 2×2 table report by report; it never runs the SQL. `tests/test_statistics.py` holds ratios worked out by hand. The platform's gate runs only the cases, so `tests/test_cases_catch.py` changes the SQL (another number for the 0.5, a switch ignored, drugs and events crossed, uncounted reports in the totals, and more) and requires a case to fail each time.

## Size

`tools/measure.py` makes 100,000 reports of 400 characters with 2,000 drug names and 3,000 event names (108,184 pairs, 9,330 of them with a ratio) and runs each step of the analysis in a process of its own, DuckDB held to 2 threads and 4 GB. On an Apple silicon laptop, with DuckDB 2.0:

| Step | Rows | Parquet | Time | Peak memory |
| --- | --- | --- | --- | --- |
| `drug_event_pairs` | 108,184 | 1.0 MB | 0.4 s | 0.2 GB |
| `pair_evidence` | 805,760 | 35 MB | 1.2 s | 1.4 to 1.7 GB |
| `mention_kinds` | 6 | under 0.1 MB | 0.4 s | 0.1 GB |
| `mention_evidence` | 216,088 | 33 MB | 0.8 s | 0.6 GB |
| `connections` | 322 | under 0.1 MB | under 0.1 s | 0.1 GB |
| `counted_reports` | 86,360 | 17 MB | 0.5 s | 0.4 GB |

A pair has at most 30 texts in `pair_evidence`, so the table grows with the number of pairs, not with pairs times reports.

## Data

The sample tables in `data/sample/` are synthetic and CC0-1.0: 1,200 invented texts. **The signals in them are made up**: pairs stand out because the generator puts them there. See [data/README.md](data/README.md). No real patient data, reports or conversations, and no medical dictionary or code system, is used.

## Run it locally

```
uv sync
uv run python -m adverse_drug_event_discovery drug_event_pairs --only-above
uv run python -m adverse_drug_event_discovery drug_event_pairs --include-uncertain --drug sertraline
uv run python -m adverse_drug_event_discovery build_knowledge_graph
uv run pytest
uv run ruff check . && uv run ruff format --check .
```

The results are written to `output/`. The extraction job additionally takes `--model-answers <file>` with recorded answers (`tests/recorded_answers.json` replays the sample), since it reads texts through a model behind `text.interface`.

## Open points

- **No text model ships.** `text/recorded.py`, which replays recorded answers, is the only implementation of `text/interface.py`. The instructions have not been run against a model, and a member's own texts cannot be read in Facthory yet.
- **No dictionary.** Synonyms, spellings, and brand and generic names of one drug are counted apart.
- **The ratios are crude.** No adjustment, no correction for looking at many pairs, and no time dimension: the texts carry no date.
- **Numbers in a column do not have equal decimals.** The app's tables write 32.4 beside 27.24; the format has no number style for a table.
- **The Dockerfile has not been built or verified.**
- **Installing into Facthory is not available yet.**

## Not for clinical use

This is software for research and analytics. It is not a medical device and must not be used to diagnose or treat a patient. Results can be wrong; a qualified person reviews them.

## Disclaimers

Bandpey GmbH (“Facthory”) does not dispense medical, diagnosis, or treatment advice. This Solution (“tool”) is for informational purposes only and may not be used as a substitute for professional medical advice, treatment, or diagnosis. This tool may not be used within Facthory to process Protected Health Information (“PHI”) as defined in the Health Insurance Portability and Accountability Act of 1996, unless you have executed with Facthory a contract that allows for processing PHI, an accompanying Business Associate Agreement (BAA), and are running this tool within a HIPAA Account.

## Licence

Apache-2.0. See [LICENSE](LICENSE). "Facthory" and the Facthory logo are trademarks of their owner and are not covered by that licence.

