# Independent Luna Cypher follow-up

In the original Luna Cypher runs, low effort with stored categorical values yielded 119 identity-exact answers out of 500, compared with 60 at medium effort with the schema alone. The direction reversed in the three repetitions that met the common sensitivity rule, with 20 versus 35 exact answers out of 150 per condition. Luna Cypher was the only one of the 16 model–language pairs with this reversal. This follow-up revisits the comparison on the same 50 questions and the same frozen Cypher packets. Each repetition comprises three fresh Codex sessions of `gpt-6-luna`.

The three conditions are low effort with schema only (LS), low effort with the schema and stored values (LD), and medium effort with schema only (MS). Repetitions K–T were scheduled before collection. Earlier sessions A–J stay in the [original comparison](../input_and_effort/). The [dated protocol](protocol.md), [schedule](schedule.jsonl), and [local pre-execution checksum record](pre_execution_freeze.json) document the follow-up design. The first-launch timestamps in the run inventory allow comparison with the local freeze time.

The collector ran fresh sessions through Codex CLI 0.171.0-alpha.13.2, using up to four writers concurrently and the included ChatGPT subscription. Each writer received its entire assigned packet in the original user message. The evaluator reads the first observed submission file and checks its order and question identifiers. Each successfully parsed query is executed on its working group’s Neo4j 5.26.0 snapshot with a 60-second transaction timeout. Execution errors and missing submissions receive zero on the 50-question assigned denominator. The identity scorer applies the released meeting-identity rule to the meeting fields in both native and gold answers before comparing sets.

The primary estimate includes all scheduled sessions. A shared-letter sensitivity estimate keeps a repetition when each of its three sessions has complete documented packet exposure, all 50 queries, and no recorded response-assembly or helper-use deviation under the original rule. Native query errors remain in this estimate. Similar behavior across the two cohorts concerns repeated sessions on the same 50 questions.

## Follow-up results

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
