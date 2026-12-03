# Query writers with and without categorical value lists

The matched experiment compares exact answers to the same questions on two inputs. Both supply the database schema, question text and mapping between interfaces. One also lists the categorical values stored in each working group's snapshot, including `whole_target` in SQL and `document_disposition` on the graph’s resolution nodes.

| Workload | Input and unit of repetition | Coverage |
|---|---|---|
| 667 main questions | Working-group schema and question packet. A repetition contains one batch per working group and language. | 667 questions × two languages × ten repetitions per model and effort |
| 50 matched questions | Both conditions include the schema and scope mapping. One adds the categorical value lists. A repetition contains one 50-question batch per language and condition. | 35 main questions and 15 ordering questions × two languages × two conditions × ten repetitions per model and effort |

The Codex writers received the full packet in their first message. The Claude Code writers received the packet path and read it with tools. The two protocols use the same fourteen packet files. The earlier medium-effort study used the same Claude observations and a separate Codex cohort. [Frozen packets and prior medium study](../repeated_query_writers/README.md)

## Results on the 50 matched questions

Supplying the stored values increased the ten-run total of exact answers in 40 of 40 combinations of model, effort and language. Each entry below gives the change in exact answers per 500 assignments, first for SQL and then for Cypher. Each condition covers all 50 questions in all ten sessions. [Scores and run identifiers for every table entry](paired_table/results.json)

| Writer | Low, SQL / Cypher | Medium, SQL / Cypher | High, SQL / Cypher |
|---|---:|---:|---:|
| Sol 6.2 | +397 / +305 | +400 / +380 | +400 / +379 |
| Astra 6.2 | +396 / +400 | +400 / +395 | +400 / +400 |
| Terra 6.1 | +400 / +381 | +400 / +380 | +400 / +380 |
| Luna 6 | +179 / +142 | +98 / +6 | +256 / +262 |
| Opus 5.5 | +244 / +350 | +287 / +294 | — |
| Sonnet 5.5 | +360 / +363 | +400 / +360 | — |
| Fable 5.2 | +400 / +235 | +400 / +240 | — |
| Haiku 5.5 | +147 / +305 | +326 / +326 | — |

Thirty-nine settings use the original ten pairs A–J. In the original low-effort Luna Cypher runs B and H with value lists, the writer's query-generation code failed. Both submissions then used a single-column query for each of the 50 questions, which requested two to five columns. For this setting, Table 10 uses all ten new pairs R01–R10, collected with the same two frozen packets and the same meeting-identity score. [Archived submission evidence](https://github.com/spectra-ontology/spec-trace/blob/d7462409699cc777a93bd18b3e92fe740a303ad4/studies/query_writer_effort/luna_cypher_confirmation/pre_submission_events.json) · [Replication protocol](paired_table/protocol.md)

The 40 questions that require a qualifying disposition account for 805 exact answers with the schema and 13,664 with the values, out of 16,000 assignments per input. The ten pack lookups account for 3,609 and 3,723 out of 4,000. We also counted questions answered exactly in every run. That count increased in 20 of 24 Codex settings and 13 of 16 Claude settings. [Counts by family and setting](paired_table/results.json)

For contribution R1-1913654, the Sol medium SQL submission with the schema alone tested four spellings of the decision scope and returned zero rows. The paired submission used the stored value `whole_target` and returned all 17 reference rows. The `scopeExample` entry identifies the run and the submitted query hash for each input. [Original observations and results](results.json)

## Reproduce the scores

From the release root, run the following command to verify the 40 settings in the paper table. It binds the new sessions to the scheduled packets, first submissions and graph inputs, recomputes the row-set scores, and checks all 40,000 assignments.

```sh
python3 -B studies/query_writer_effort/paired_table/verify.py --check
```

In the paper table's directory, `runs.json` identifies the twenty new sessions and their first-file hashes. `first_responses.jsonl.gz` contains their submitted bytes and `observations.jsonl.gz` contains the 1,000 assigned questions and native outcomes. Each input had one session without a first file. Of the nine files received per input, 5 schema-only files and 8 value-list files matched the required 50-query format. All 500 assignments per input enter the score. The 780 original session slots used in the table refer to the Codex and Claude run indexes in this directory. Each contrast in `paired_table/results.json` lists its cohort and the twenty participating run IDs. [Frozen schedule](paired_table/schedule.jsonl) · [Input and protocol checksums](paired_table/pre_execution_freeze.json)

The original A–J collection covers both the 667- and 50-question workloads and contains 306,800 assignments. Its verifier checks packet and item identities, recomputes the recorded-notation and meeting-identity scores, and reconciles 61,360 Claude medium observations with the earlier study's query hashes and returned sets. The original family-count script also uses A–J throughout. [Original family counts](family_counts.py)

```sh
python3 -B studies/query_writer_effort/verify.py
```

Each compressed observation joins its run index by `run` and includes the submitted query, returned rows, execution status and both exact scores. A scored empty result has `rows: []`. A missing submission or execution error has `rows: null`. Both receive zero on their assigned question. Codex scores the first captured file and Claude the delivered response. The indexes record input exposure and response assembly for each batch. [Native replay instructions](../codex_model_comparison/README.md)

The separate three-condition comparison uses A–J to compare adding values at low effort with requesting medium effort on the original input. The earlier artifact edition also preserves the original paired-session diagnostics and the subsequent K–T cohort. [Three-condition comparison](input_and_effort/README.md) · [Earlier artifact edition](https://github.com/spectra-ontology/spec-trace/tree/d7462409699cc777a93bd18b3e92fe740a303ad4/studies/query_writer_effort)
