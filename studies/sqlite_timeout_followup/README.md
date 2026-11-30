# SQLite replay of archived Opus submissions

Table 11 follows 6,670 archived Opus SQL submissions across two SQLite releases. The archive records 6,342 exact answers and 29 interruptions. Its original engine version is unrecorded. A [full first pass](../../code/vldb_analysis/analysis/release_replay_summary.json) executed the same submissions once per release under a 60-second cap. SQLite 3.37.2 returned 6,339 exact answers with 32 interruptions. SQLite 3.50.4 returned 5,990 with 381 interruptions. In this first pass, 352 submissions were exact only on 3.37.2. In 347 of those cases the plan switched from materializing a common table expression to a co-routine. A materialization hint on 3.50.4 restored the exact rows within 60 seconds in 337 cases.

## Submission selection and initial timing check

Three of the archived matches reached the time limit in the SQLite 3.37.2 first pass. We ran each stored SQL statement once on the same released database with the deadline removed. Each returned its one-row archived answer and matched the gold under both meeting-notation rules.

| Stored query and run | Archive (s) | Capped replay (s) | Follow-up wall time (s) |
|---|---:|---:|---:|
| RAN1, R1-2405514, F | 48.2 | 60.001 | 48.617 |
| RAN1, R1-2002764, F | 47.6 | 60.001 | 48.308 |
| RAN5, R5-198894, D | 58.6 | 60.002 | 59.708 |

The middle column gives the time at interruption. The last column gives the time to fetch the complete answer in a fresh connection. These checks bring the number of submissions observed exact within 60 seconds on 3.37.2 to 6,342.

The [execution record](archived_exact_3_37_2.json) contains the SQL, full native rows, archive and gold rows, file digests, SQLite source ID, and process CPU and wall times. The statements ran sequentially on a single logical CPU. Each received a fresh read-only connection. The runner read the database bytes to verify their checksum before opening each connection, which can warm the operating system file cache. Each completion time describes one execution on this host.

## Repeated timings and Table 11

The [balanced timing study](balanced_timing/README.md) ran each selected query ten times on each pinned runtime with the deadline removed. The [checkpoint record](balanced_timing/measurements/resume.json) identifies 57 completed slots and a launcher interruption. Two unfinished trials were restarted and one pending trial was then run on its assigned CPU and release. The rows below count the 60 completed scheduled measurements of those three submissions. Per-query medians, ranges and individual times are in the [timing summary](balanced_timing/summary.json).

| SQLite | Timed executions | Exact at completion | Exact within 60 seconds |
|---|---:|---:|---:|
| 3.37.2 | 30 | 30 | 30 |
| 3.50.4 | 30 | 30 | 0 |

Across the available measurements, 6,342 distinct submissions returned the reference rows within 60 seconds on SQLite 3.37.2 and 5,990 on SQLite 3.50.4 (Table 11). A submission counts once per release if it met the deadline in the full first pass, the initial timing check or the balanced study. Only the three selected submissions received additional measurements. Use the first-pass columns to compare one execution per submission on each release.

The [Table 11 verifier](table11.py) joins the archived outcomes, the full replay, the timing receipts and the execution-plan records. Run it from the artifact root.

```sh
python3 -B studies/sqlite_timeout_followup/table11.py
```

## Check the saved results

From the release root, copy the saved record to a temporary directory and verify it against the original queries, released gold and scoring rules.

```bash
study=studies/sqlite_timeout_followup
run_dir=$(mktemp -d)
cp "$study/archived_exact_3_37_2.json" "$run_dir/saved.json"
python3 -B "$study/verify_receipt.py" --artifact . --receipt "$run_dir/saved.json"
```

Each output line gives the item ID, row count, recorded wall time, exact match under recorded meeting notation, and exact match under meeting identity.

## Replay the SQL

Use CPython 3.10.12 linked to SQLite 3.37.2 on Linux. The run used logical CPU 10. Select an available logical CPU on your machine. The output path must be new.

```bash
study=studies/sqlite_timeout_followup
run_dir=$(mktemp -d)
cp sqlite/RAN1.sqlite "$run_dir/RAN1.sqlite"
gzip -dc sqlite/RAN5.sqlite.gz > "$run_dir/RAN5.sqlite"
cpu_id=$(python3.10 -c 'import os; print(min(os.sched_getaffinity(0)))')
taskset -c "$cpu_id" python3.10 -B "$study/replay_archived_exact.py" \
    --artifact . --database-dir "$run_dir" --out "$run_dir/fresh.json"
python3.10 -B "$study/verify_receipt.py" --artifact . --receipt "$run_dir/fresh.json"
```

The [60-second replay summary](../../code/vldb_analysis/analysis/release_replay_summary.json) gives both SQLite releases' results for the full workload. Its `oldReplayDiffersFromStored` array identifies the three executions followed here.
