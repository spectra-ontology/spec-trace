# Repeated execution times for three stored SQL submissions

This study measures the wall time required to retrieve all rows for the three submissions identified in the [earlier execution record](../archived_exact_3_37_2.json). Each submission runs ten times on SQLite 3.37.2 and ten times on SQLite 3.50.4. The SQL text, released SQLite databases and reference rows are the same on both releases.

The [protocol](protocol.md) fixes the population, CPU assignment, release order, timing interval and outcome measures. The [freeze record](measurements/freeze.json) binds the protocol and [schedule](measurements/schedule.json) to their SHA-256 digests before the first measurement. Each case occupies a pair of logical CPUs. A worker on each CPU alternates releases for ten trials. Its partner starts on the opposite release. The six workers can make progress concurrently. Each trial reads the database bytes into the operating system's file cache, opens a fresh read-only immutable connection, and times query preparation and execution through fetching the last row. Wall time and process CPU time exclude the initial file read and connection setup. Both engines ran with their recorded default build and connection settings on this host.

The original launcher stopped after 57 completed measurements (exit status 143). Two SQLite 3.50.4 queries were still running and produced no final rows or completion times. We resumed those positions and the one outstanding SQLite 3.37.2 position using the original release and CPU assignments. All 57 existing measurements were retained. The [resumption record](measurements/resume.json) identifies the three positions.

## Observed completion times

Seconds are wall times from query submission through the final row. Each row summarizes ten scheduled trials.

| Submission | SQLite | Minimum | Median | Maximum | Exact | Exact in ≤60 s |
|---|---|---:|---:|---:|---:|---:|
| R1-2002764, run F | 3.37.2 | 45.62 | 46.09 | 47.48 | 10/10 | 10/10 |
| R1-2002764, run F | 3.50.4 | 83.77 | 84.92 | 86.81 | 10/10 | 0/10 |
| R1-2405514, run F | 3.37.2 | 45.69 | 46.27 | 47.72 | 10/10 | 10/10 |
| R1-2405514, run F | 3.50.4 | 84.23 | 85.70 | 86.66 | 10/10 | 0/10 |
| R5-198894, run D | 3.37.2 | 54.88 | 55.14 | 58.90 | 10/10 | 10/10 |
| R5-198894, run D | 3.50.4 | 425.17 | 430.34 | 458.00 | 10/10 | 0/10 |

## Recover the measured results

From the artifact root, run the following command with Python 3.

```sh
study=studies/sqlite_timeout_followup/balanced_timing
python3 -B "$study/verify.py" --artifact . --check "$study/summary.json"
```

The verifier joins each trial to its scheduled case, CPU, repetition and engine. It checks the protocol and frozen query and database digests, fetch intervals, runtime source IDs, observed native rows, published reference rows, and the count of exact completions within 60 seconds. [Trial receipts](measurements/) include the wall and CPU times, SQLite compilation options, affinity and timestamps. [Summary](summary.json) reports the ten wall times per case and release, minimum, median and maximum, and both exact counts. The timing distribution describes these three queries on this host. The separate full-workload replay covers all 6,670 submissions.

## Repeat the executions

Use six available logical CPUs on Linux and Python interpreters linked to the same two SQLite source builds. The measured runtimes used CPython 3.10 with SQLite 3.37.2 and CPython 3.11 with SQLite 3.50.4. Verify each interpreter with `python3.10 -c "import sqlite3; print(sqlite3.sqlite_version)"` and its 3.11 equivalent. The runner also checks each worker's actual SQLite version and writes its source identifier and compile options to the receipt.

```sh
study=studies/sqlite_timeout_followup/balanced_timing
scratch=$(mktemp -d)
mkdir "$scratch/db"
cp sqlite/RAN1.sqlite "$scratch/db/RAN1.sqlite"
gzip -dc sqlite/RAN5.sqlite.gz > "$scratch/db/RAN5.sqlite"
python3 -B "$study/run.py" --artifact . --database-dir "$scratch/db" \
    --cpus 8,9,10,11,12,13 --old-python python3.10 --new-python python3.11 \
    --out "$scratch/results"
python3 -B "$study/verify.py" --artifact . --receipts "$scratch/results"
```

Adapt the six CPU numbers to the available affinity mask. Each output directory is new for each experiment. Repetition positions and failed executions are retained. The saved and fresh measurement summaries can be compared directly by case and release.
