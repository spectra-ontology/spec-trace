# Independent Luna Cypher follow-up

The follow-up used the same 50 questions and frozen Cypher packets as the first ten repetitions. Each repetition comprises three fresh Codex sessions of `gpt-6-luna`. The results support two comparisons. One tests the effect of supplying stored values at fixed low effort. The other compares that input with medium effort and the schema alone.

The three conditions are low effort with schema only (LS), low effort with the schema and stored values (LD), and medium effort with schema only (MS). Repetitions K–T were scheduled before collection. Earlier sessions A–J stay in the [original comparison](../input_and_effort/). The [dated protocol](protocol.md), [schedule](schedule.jsonl), and [local pre-execution checksum record](pre_execution_freeze.json) document the follow-up design. The first-launch timestamps in the run inventory allow comparison with the local freeze time.

The collector ran fresh sessions through Codex CLI 0.171.0-alpha.13.2, using up to four writers concurrently and the included ChatGPT subscription. Each writer received its entire assigned packet in the original user message. The evaluator reads the first observed submission file and checks its order and question identifiers. Each successfully parsed query is executed on its working group’s Neo4j 5.26.0 snapshot with a 60-second transaction timeout. Execution errors and missing submissions receive zero on the 50-question assigned denominator. The identity scorer applies the released meeting-identity rule to the meeting fields in both native and gold answers before comparing sets.

The primary estimate includes all scheduled sessions. A shared-letter sensitivity estimate keeps a repetition when each of its three sessions has complete documented packet exposure, all 50 queries, and no recorded response-assembly or helper-use deviation under the original rule. Native query errors remain in this estimate. Similar behavior across the two cohorts concerns repeated sessions on the same 50 questions.

## Value lists at fixed low effort

Counts refer to exact answer sets on the same 50 questions. A retained pair requires both low-effort sessions to meet the input, submission, assembly and helper checks. The last column counts individual repetitions in which the value-list input scored higher, the same or lower.

| Cohort | Assignments per input | Schema only | Schema and values | Higher / tied / lower |
|---|---:|---:|---:|---:|
| Original A–J, all ten | 500 | 50 | 119 | 4 / 2 / 4 |
| Original, retained A, B, H | 150 | 25 | 20 | 1 / 0 / 2 |
| Follow-up K–T, all ten | 500 | 58 | 143 | 6 / 0 / 4 |
| Follow-up, retained L, O, P, Q, T | 250 | 48 | 76 | 3 / 0 / 2 |

The three retained original pairs scored 10 → 20 (A), 5 → 0 (B) and 10 → 0 (H) when values were added. The [pre-submission event record](pre_submission_events.json) links B and H to their first submitted files and native evaluations. Each writer initially attempted to generate queries by question type. In B, the initial Python invocation failed, followed by errors reading the packet and locating the draft script. The submitted generator then varied only the packet ID in a single-column query. In H, a JavaScript syntax error stopped the initial generator. The draft included a default query with a constant-false predicate. The next command used that query shape for every item, returning one column. All 50 queries in each batch failed the column-count check because the questions requested two to five columns.

The event record summarizes the authors' inspection of local tool calls. The public verifier checks the three pair scores and the two submitted templates against the released queries, scores and submission hashes. The recorded helper-use filter flags successful external helper use. B's unsuccessful attempt to run a temporary script outside the assigned directory raised no flag under that rule.

The total increased across all ten repetitions in both cohorts. Among retained pairs, the direction differed between cohorts. The [full writer comparison](../README.md#what-the-value-lists-changed) uses A–J for all 40 settings. The five retained K–T pairs also met the checks for the medium-effort input.

## Low effort with values versus medium effort with the schema alone

In the [original three-condition comparison](../input_and_effort/README.md), the low-effort value-list input produced 119 exact answers versus 60 for the medium-effort schema input across 500 assignments each. On the three repetitions retained across all three inputs, the counts were 20 versus 35 out of 150. The corresponding follow-up results are below.

| K–T cohort | Assigned per condition | Low, schema only | Low, schema and values | Medium, schema only |
|---|---:|---:|---:|---:|
| All ten repetitions | 500 | 58 | 143 | 93 |
| Five shared repetitions (L, O, P, Q, T) | 250 | 48 | 76 | 43 |

Entries count identity-exact answers. Low effort with values exceeded medium effort with the schema alone in both follow-up totals. Across the ten individual repetitions, low effort with values scored higher in five and lower in five. Across the two cohorts the all-session comparison had the same direction, while the shared-repetition comparison changed direction. Four first files failed the packet-format check and one session completed without submitting a file. Each accounts for 50 missing assignments. All 30 sessions entered the primary results.

A post hoc breakdown by the expected answer set helps locate the difference. For the 450 assignments per condition with a nonempty gold answer, LS, LD, and MS returned 28, 116, and 43 exact answers. For the 50 assignments per condition with an empty gold answer, the counts were 30, 27, and 50. The verifier derives both groups from the released gold rows.

## Reproduce the scores

From the release root, run

```sh
python3 -B studies/query_writer_effort/luna_cypher_confirmation/verify.py --check
```

The verifier checks the exact packet bytes against the original release, validates each first response and its query text, re-scores every returned row set against the released gold, reconstructs the shared repetition filter, and compares the totals with [results.json](results.json). Running the command without `--check` prints the reconstructed summary. The files contain the following evidence.

- [runs.json](runs.json) records the model, effort, packet, run and attempt timing, first-file and native-evaluation hashes, graph-manifest hashes, and redacted permission and helper audit evidence.
- [first_responses.jsonl.gz](first_responses.jsonl.gz) stores the first submitted file for each session as base64-encoded bytes. A null value denotes an absent first file.
- [observations.jsonl.gz](observations.jsonl.gz) stores one record per assigned question, including the submitted query, returned string cells, outcome, and exact scores with and without the identity rule. For a native failure it also records the error category and a digest of the original error message.

The run index records changes observed after the first submission, including any later file with a different digest. The first observed bytes determine every published query and score. Captured graph-manifest hashes can be checked against the current release through the [source-manifest binding](../../codex_model_comparison/native_restore/analysis_binding.json).
