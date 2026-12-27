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

Which drugs and side effects are reported together more often than expected, and was each one experienced or only mentioned? For pharmacovigilance teams.

That a drug and a side effect are reported together is no proof that the drug caused it. The results are for research and analysis, not for clinical decisions.

This is a solution in [solution format 3](https://github.com/FACTHORYAI/solution-patient-cohort-engine/blob/main/docs/solution-format.md): `facthory.toml` declares the sample tables, the verified queries with their parameters, the cases that prove them and the app, whose blocks are in `app/spec.json`.

## The app

In English and German:

1. **Criteria.** Which kinds of event mention count, a drug or event name to look for (it chooses what is listed and never changes a count), the fewest reports for a ratio, and whether to list only the pairs above expected.
2. **Reported together.** Each drug and event with its number of reports, its reporting odds ratio and the 95 % interval, strongest first. A pair with too few reports says so.
3. **Behind the pair you pick.** Its 2×2 table, and the texts of the reports with both, with the drug only and with the event only, each with the drug and event marked. All reports with both are shown; the other two only for pairs with a ratio, the first 10 each.
4. **Experienced or only mentioned.** How the event mentions divide over the kinds, and the marked texts of the kind you choose.
5. **Network.** The drugs and events reported together more often than expected.
6. **Counted reports.** Every text the 2×2 tables count.

The app has not been drawn in Facthory yet: its spec and queries are checked against the platform's format reader and analytics engine, not on screen.

## The reporting odds ratio

**One report is one text.** An event mention counts when its kind is one the criteria include. A drug counts in a report when the text ties a counted event to it; a drug the text only names does not. The reports are the texts with at least one such drug and event.

For a drug and an event, the reports are divided into a (both), b (the drug, not the event), c (the event, not the drug) and d (neither). Then

```
ROR = (a × d) / (b × c)
95 % interval = exp( ln(ROR) ∓ 1.959964 × sqrt(1/a + 1/b + 1/c + 1/d) )
```

- **Zero cells.** When b, c or d is 0, 0.5 is added to all four cells before computing (the Haldane-Anscombe correction) and the result says so.
- **Too few reports.** A pair with a below `min_reports` (default 3, the usual lower limit in screening; see Evans, Waller and Davis, *Pharmacoepidemiology and Drug Safety* 10, 2001, 483–486, [doi:10.1002/pds.677](https://doi.org/10.1002/pds.677)) has no ratio and no interval.
- **Above expected** means the lower end of the interval is above 1.

Method: Rothman KJ, Lanes S, Sacks ST. The reporting odds ratio and its advantages over the proportional reporting ratio. *Pharmacoepidemiology and Drug Safety* 2004; 13: 519–523, [doi:10.1002/pds.1001](https://doi.org/10.1002/pds.1001). The ratios are not adjusted for age, sex, time or the number of pairs looked at.

## The kinds of event mention

| Kind | The text says | Counted by default | Criterion |
| --- | --- | --- | --- |
| `present` | the writer has or had the event | yes | `include_present` |
| `someone_else` | another person has or had it | yes | `include_someone_else` |
| `possible` | it is suspected, or the drug is not certain to be the cause | no | `include_possible` |
| `hypothetical` | it is feared, asked about or read about | no | `include_hypothetical` |
| `conditional` | it would happen only under a condition | no | `include_conditional` |
| `absent` | it did not happen | no | `include_absent` |

A kind not in this list is never counted. Every query compares drug and event names the same way: lower-cased, trimmed, with runs of white space as one space.

## Tables

| Table | Stage | One row is |
| --- | --- | --- |
| `reports` | raw | a text: `text_id`, `text` |
| `drug_mentions` | extracted | a place where a text names a drug |
| `event_mentions` | extracted | an event mention with its kind (`assertion`) and one drug the text ties it to (empty when none) |
| `graph_nodes`, `graph_edges` | curated | the graph of drugs and events, in the graph-table shape the solutions share |

`drug_mentions` and `event_mentions` come from **one extraction per text**: one model answer that follows [`extraction.schema.json`](src/adverse_drug_event_discovery/text/extraction.schema.json), with the instructions in [`extract.md`](src/adverse_drug_event_discovery/text/prompts/extract.md). The places in the text are found by search, as whole words ignoring letter case, not reported by the model. An answer that does not follow the schema is rejected whole, with the reason.

## Queries

| Query | Answers |
| --- | --- |
| `drug_event_pairs` | every drug-event pair with its 2×2 counts, ratio and interval |
| `pair_evidence` | the texts behind each pair, with the drug and event marked |
| `mention_kinds` | how the event mentions divide over the kinds |
| `mention_evidence` | every event mention with its text and place |
| `counted_reports` | the reports the 2×2 tables count |
| `connections` | the lines of the network |
| `build_graph_nodes`, `build_graph_edges` | the graph tables |

The SQL is in `src/adverse_drug_event_discovery/sql/`. Each file says what it counts.

## Proof

Every query has a case, or is run by an analysis case: the sample tables in, an expected table out. The expected tables are computed by `tools/make_cases.py` in plain Python from the sample rows, counting each 2×2 table report by report; it never runs the SQL. `tests/test_statistics.py` also holds ratios worked out by hand.

## Data

The sample tables in `data/sample/` are synthetic and CC0-1.0: 1,200 invented texts about 25 drugs. **The signals in them are made up**: pairs stand out because the generator puts them there. See [data/README.md](data/README.md). No real patient data, reports or conversations, and no medical dictionary or code system, is used.

## Run it locally

```
uv sync
uv run python -m adverse_drug_event_discovery drug_event_pairs --only-above
uv run python -m adverse_drug_event_discovery drug_event_pairs --include-hypothetical --drug sertraline
uv run python -m adverse_drug_event_discovery build_knowledge_graph
uv run pytest
uv run ruff check . && uv run ruff format --check .
```

The results are written to `output/`. The extraction job additionally takes `--model-answers <file>` with recorded answers (`tests/recorded_answers.json` replays the sample), since it reads texts through a model behind `text.interface`.

## Open points

- **No text model ships.** `text/recorded.py`, which replays recorded answers, is the only implementation of `text/interface.py`. A member's own texts cannot be read in Facthory yet.
- **No dictionary.** Synonyms, spellings, and brand and generic names of one drug are counted apart.
- **The ratios are crude.** No adjustment, no correction for looking at many pairs, and no time dimension: the texts carry no date.
- **The evidence tables grow with the data.** `pair_evidence` holds every report with both of each pair, and up to 10 each of the other two groups for pairs with a ratio. The platform's gate reads each result table of a case with at most 5,000 rows, which bounds the sample; on much larger data this table grows with the number of pairs.
- **The Dockerfile has not been built or verified.**
- **Installing into Facthory is not available yet.**

## Not for clinical use

This is software for research and analytics. It is not a medical device and must not be used to diagnose or treat a patient. Results can be wrong; a qualified person reviews them.

## Disclaimers

Bandpey GmbH (“Facthory”) does not dispense medical, diagnosis, or treatment advice. This Solution (“tool”) is for informational purposes only and may not be used as a substitute for professional medical advice, treatment, or diagnosis. This tool may not be used within Facthory to process Protected Health Information (“PHI”) as defined in the Health Insurance Portability and Accountability Act of 1996, unless you have executed with Facthory a contract that allows for processing PHI, an accompanying Business Associate Agreement (BAA), and are running this tool within a HIPAA Account.

## Licence

Apache-2.0. See [LICENSE](LICENSE). "Facthory" and the Facthory logo are trademarks of their owner and are not covered by that licence.

