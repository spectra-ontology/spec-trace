# Replaying three interrupted Opus queries in SQLite 3.37.2

Three of the 6,670 archived Opus SQL executions had returned the exact answer and then reached the 60-second limit in the SQLite 3.37.2 replay reported in Table 14. We ran each stored SQL statement once on the same released database, with the deadline removed. Each returned its one-row archived answer and matched the gold under both meeting-notation rules.

| Stored query and run | Archive (s) | Capped replay (s) | Follow-up wall time (s) |
|---|---:|---:|---:|
| RAN1, R1-2405514, F | 48.2 | 60.001 | 48.617 |
| RAN1, R1-2002764, F | 47.6 | 60.001 | 48.308 |
| RAN5, R5-198894, D | 58.6 | 60.002 | 59.708 |

The middle timing column records interruption. The last column records completion in a separate execution. The three cases account for the change from 6,342 archived exact answers to 6,339 exact answers under the published cap. The SQLite version is documented for the two replays only.

The [execution record](archived_exact_3_37_2.json) contains the SQL, full native rows, archive and gold rows, file digests, SQLite source ID, and process CPU and wall times. The statements ran sequentially on a single logical CPU. Each received a fresh read-only connection. The runner read the database bytes to verify their checksum before opening each connection, which can warm the operating system file cache. Each completion time describes one execution on this host.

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
