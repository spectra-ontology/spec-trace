# Stored vocabulary and requested effort on 50 matched questions

Starting from a low-effort, schema-only input, we compared two changes in the archived effort study. One supplied the stored categorical values at low effort. The other requested medium effort with the original schema-only input. Each of eight writers received the same 50 questions in SQL and Cypher in ten independent sessions per condition. The 50 questions include 35 main-workload items and 15 order items. Each cell counts exact native answer sets under the benchmark's meeting-identity rule. [Effort-study design and original observations](../README.md)

| Included sessions | Assignments per input | Low, schema only | Low, with values | Medium, schema only | Model/language pairs where low effort with values exceeded medium effort with schema only |
|---|---:|---:|---:|---:|---:|
| All ten repetitions | 8,000 | 1,875 | 6,806 | 1,805 | 16/16 |
| Repetitions meeting the checks in all three conditions | 6,900 | 1,652 | 6,168 | 1,598 | 15/16 |

The second row keeps a repetition letter for a model and language when all three sessions have documented packet exposure, 50 submitted queries, and no recorded response-assembly or helper-use deviation. The Codex index supplies an explicit helper-use flag. The Claude index records response assembly and has no separate helper-use field. The three arms retain the same 138 of 160 scheduled triples. Each model/language pair contributes between one and ten triples. Luna Cypher retained three, with 25 exact answers on low/schema, 20 on low/values and 35 on medium/schema out of 150 per input. Opus Cypher retained one, with 10, 48 and 10 out of 50. Missing outputs and execution errors score zero on their assigned question. The comparison describes these particular prompts, requested effort settings, and measured sessions. Repetition letters align question batches across independent sessions. [Per-group counts, status totals and retained repetition labels](results.json)

From the release root, verify the saved comparison with Python 3.

```sh
python3 -B studies/query_writer_effort/input_and_effort/compare.py --check
```

The verifier joins the two run indices to the saved native rows, checks the frozen packets and the identities of the 50 questions, and recomputes the meeting-identity score for each of 24,000 assignments. It checks all 48 arm totals against the original effort study before aggregating the three-condition comparison. To regenerate the JSON, use the same command with `--write`. [Run-level verifier](compare.py) · [Original effort-study results](../results.json)
