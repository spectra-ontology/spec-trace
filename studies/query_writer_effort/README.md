# Query writers with and without categorical value lists

SPECTRA supplies the answer sets for two database interfaces. This study asks which questions a writer can answer when it receives the categorical values stored in its working-group snapshot, and whether the same questions stay correct across ten independent runs. Each platform evaluates the two input conditions on the same questions with the same row-set scorer.

| Workload | Input and unit of repetition | Coverage |
|---|---|---|
| 667 main questions | Working-group schema and question packet. A repetition contains one batch per working group and language. | 667 questions × two languages × ten repetitions per model and effort |
| 50 matched questions | Both conditions include schema and scope mapping. One adds the categorical value lists. A repetition contains one 50-question batch per language and condition. | 35 main questions and 15 ordering questions × two languages × two conditions × ten repetitions per model and effort |

The paired prompt texts have identical instructions, schema, interface mapping, questions and requested output fields. The added field gives each working group’s stored SQL and Cypher values, including `whole_target` in SQL and `document_disposition` on the graph’s resolution nodes. The verifier checks this difference directly in the four input files.

The Codex sessions cover Sol 6.2, Astra 6.2, Terra 6.1 and Luna 6 at low, medium and high. Each direct-input session receives the complete packet in its first user message. The Claude Code sessions cover Opus 5.5, Fable 5.2, Sonnet 5.5 and Haiku 5.5 at low and medium. These writers receive the packet path and read it using tools. The fourteen packet files have identical bytes across the two protocols. The earlier study also reports the same Claude medium observations. Its Codex medium observations form a separate cohort. [Frozen packets and prior medium study](../repeated_query_writers/README.md)

## What the value lists changed

Across ten runs on the 50 matched questions, providing the stored categorical values increased the total number of exact answers in 24 of 24 Codex combinations and 16 of 16 Claude combinations of model, effort and query language. The differences ranged from +6 to +400 exact answers per 500 assignments for Codex and +147 to +400 for Claude.

The count of distinct questions answered exactly in every run changed as follows. For Codex, 20 increased, 4 tied and 0 decreased. For Claude, 13 increased, 2 tied and 1 decreased. In the Claude Haiku low-effort Cypher condition, providing the lists added 305 exact answers across the ten runs, while an invalid submission covering all 50 questions in one run left zero questions exact in every run.

For contribution R1-1913654, the Sol medium SQL submission without the value lists tested four spellings of the decision scope and returned zero rows. The paired submission used the stored value `whole_target` and returned all 17 reference rows. The two submitted queries and their hashes are recoverable through `scopeExample` in [results.json](results.json).

Each entry gives the change in exact answers out of 500, first for SQL and then for Cypher. Each difference compares the two inputs within one model and effort. A dash marks a setting outside the study.

| Writer | Low, SQL / Cypher | Medium, SQL / Cypher | High, SQL / Cypher |
|---|---:|---:|---:|
| Sol 6.2 | +397 / +305 | +400 / +380 | +400 / +379 |
| Astra 6.2 | +396 / +400 | +400 / +395 | +400 / +400 |
| Terra 6.1 | +400 / +381 | +400 / +380 | +400 / +380 |
| Luna 6 | +179 / +69 | +98 / +6 | +256 / +262 |
| Opus 5.5 | +244 / +350 | +287 / +294 | — |
| Fable 5.2 | +400 / +235 | +400 / +240 | — |
| Sonnet 5.5 | +360 / +363 | +400 / +360 | — |
| Haiku 5.5 | +147 / +305 | +326 / +326 | — |

Table 10 reports gains in all 40 settings across the ten assigned repetitions. We also compared pairs with documented exposure to the full packet and 50 submitted queries in both sessions. We excluded sessions with a flagged response-assembly deviation and Codex sessions flagged for helper use. This retained 221 of 240 Codex pairs and 145 of 160 Claude pairs. With these pairs, the value lists increased the total exact count in 39 of 40 settings (23 of 24 Codex and 16 of 16 Claude).

The remaining setting was Luna at low effort in Cypher. In two value-list sessions, the query-generation scripts failed before submission. Each session then used a single-column template for all 50 questions, which asked for two to five columns. Both batches scored zero. Over the original ten repetitions the exact count rose from 50 to 119 out of 500 assignments per input. On the three retained pairs it fell from 25 to 20 out of 150. Ten further repetitions used the same questions and frozen prompts. The exact count rose from 58 to 143 out of 500 and from 48 to 76 out of 250 across their five retained pairs. The original ten repetitions supply the paper's comparison across all writers. The [Luna follow-up](luna_cypher_confirmation/README.md#value-lists-at-fixed-low-effort) gives both cohorts and the individual repetition counts.

## Reproduce the paper results

Run this command from the repository root with Python 3. It reads the local compressed data and the published normalization rules.

```sh
python3 -B studies/query_writer_effort/verify.py
```

The verifier reconstructs both the recorded-value and identity-aware exact scores from each returned row set, checks the question inventory and packet hashes, and recomputes every entry in [the results table](results.json). It also reconciles all 61,360 Claude medium observations against the earlier query hashes and returned-set fingerprints. The SQLite and Neo4j replay instructions describe the engine inputs, query policies and working-group snapshots. [Native replay instructions](../codex_model_comparison/README.md)

The [family breakdown](family_counts.py) groups all 40,000 assigned answers from these original ten repetitions by the matched question’s family. Across the two pack-lookup families, exact answers rose from 3,625 to 3,698 out of 4,000 per input. Across the other eight families, which require a qualifying disposition, exact answers rose from 805 to 13,632 out of 16,000 per input. The command prints both inputs for each family and for each of these two groups.

```sh
python3 -B studies/query_writer_effort/family_counts.py
```

## Reading the files

The [three-condition comparison](input_and_effort/README.md) starts from the same low-effort, schema-only input. It compares adding stored categorical values at low effort with requesting medium effort on the original input for the same 50 questions. The [Luna Cypher follow-up](luna_cypher_confirmation/README.md) reports ten new sessions per condition on these 50 questions and gives the results for each retained repetition.

The Codex and Claude run indexes give the model, effort, workload, condition, repetition, packet hash and scored-response hash for each batch. Join each compressed JSON Lines observation to its index entry using `run`. Each observation contains both question identifiers, the submitted query, returned rows, execution status and both exact scores. A scored empty answer has `rows: []`. A missing submission or execution error has `rows: null`. Both count toward the assigned denominator.

Codex scores the first captured file. Claude scores the delivered response. The `assemblyDeviation` flag identifies Claude sessions where a previously written file differed from that response. For direct-input Codex, `exposureComplete` records the full initial packet in the session transcript. For Claude, it records a check of the file contents visible in tool output. The full-workload check uses nonempty packet lines and the matched check uses all assigned packet leaves.

Every matched contrast gives two counts. `changeInExact` subtracts the schema-only total from the total with value lists across 500 assignments per condition. `changeInAllTen` compares the number of distinct questions answered exactly in all ten repetitions, out of 50 per condition. For the paired-session comparison above, the denominator per input is 50 times the number of retained pairs. Repetition letters identify the same input batch across independent writer sessions. The full 667-question cells use 6,670 assignments per language at each model and effort.

The stricter exposure check retains 73 Claude medium pairs. The earlier report retains 74. In the schema-only Opus Cypher run I, every individual schema line and item field appeared in the log, and the checker found the complete schema strings intact for two of the five working groups. Both analyses use the same delivered queries and scores.
