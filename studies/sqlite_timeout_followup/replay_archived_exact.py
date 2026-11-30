"""Replay the complete archived-exact/3.37.2-interrupted cohort without a time limit."""
import argparse
import hashlib
import json
import os
import platform
import runpy
import shlex
import sqlite3
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from verify_receipt import annotate, host_sample


def sha(data):
    return hashlib.sha256(data).hexdigest()


def native_hash(rows):
    return sha(json.dumps(rows, separators=(",", ":"), ensure_ascii=False).encode())


def utc():
    return datetime.now(timezone.utc).isoformat()


def run():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--artifact", type=Path, required=True)
    parser.add_argument("--database-dir", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if (sqlite3.sqlite_version, platform.python_version()) != ("3.37.2", "3.10.12"):
        parser.error("Requires SQLite 3.37.2 and CPython 3.10.12.")
    if args.out.exists():
        parser.error("Choose a fresh output path so an earlier observation is preserved.")
    root = args.artifact
    scorer = root / "code/scripts/publication/paper/ongoing/vldb-2027-experiment-analysis-benchmark/score_chain_eval.py"
    score = runpy.run_path(str(scorer))["score"]
    paths = [root / f"benchmark/items_final/gate/{part}/chain_items_admitted.jsonl" for part in ("core", "ran5")]
    gold = {item["id"]: item["gold"] for source in paths for line in source.read_text().splitlines()
            for item in (json.loads(line),)}
    checks = {name: digest for digest, name in (line.split() for line in
              (root / "sqlite/SHA256SUMS.txt").read_text().splitlines())}
    sources = {}
    def record_file(source):
        rel = source.relative_to(root).as_posix()
        if rel not in sources:
            sources[rel] = sha(source.read_bytes())
    for source in [*paths, scorer, root / "sqlite/SHA256SUMS.txt"]:
        record_file(source)
    cohort = []
    screened = 0
    for wg in ("RAN1", "RAN2", "RAN3", "RAN4", "RAN5"):
        replay = root / f"code/vldb_analysis/analysis/replay/{wg}_old.json"
        record_file(replay)
        entries = json.loads(replay.read_text())
        assert (entries["sqliteLibrary"], entries["capSeconds"]) == ("3.37.2", 60)
        for row in entries["results"]:
            if not row["condition"].startswith("opus_run"):
                continue
            screened += 1
            if row["storedExact"] and row["error"] == "interrupted":
                cohort.append((wg, row))
    assert screened == 6670 and len(cohort) == 3
    result = {"cohort": "Complete set of archived exact Opus executions interrupted in the 60 s SQLite 3.37.2 replay.",
              "screened": screened, "selected": len(cohort), "capSeconds": None, "execution": "Sequential; one fresh read-only, immutable connection per stored query; no warm-up or progress handler.",
              "startedUtc": utc(), "python": platform.python_version(), "sqlite": sqlite3.sqlite_version,
              "sqliteSourceId": sqlite3.connect(":memory:").execute("SELECT sqlite_source_id()").fetchone()[0],
              "command": shlex.join(["taskset", "-c", ",".join(map(str, sorted(os.sched_getaffinity(0)))), sys.executable, "-B", *sys.argv]),
              "sha256Inputs": sources, "fullNativeRowHash": "SHA-256 of UTF-8 compact JSON retaining SQLite scalar types and returned order.",
              "cpuAffinity": sorted(os.sched_getaffinity(0)), "platform": platform.platform(), "rows": []}
    def save():
        scratch = args.out.with_suffix(".tmp")
        scratch.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
        scratch.replace(args.out)

    for wg, row in cohort:
        case = row["id"]
        stored = root / f"responses/chain_eval/text2sql/{wg}_text2sql_run{row['condition'][-1]}.jsonl"
        record_file(stored)
        candidates = [json.loads(line) for line in stored.read_text().splitlines()]
        candidates = [item for item in candidates if item["id"] == case]
        assert len(candidates) == 1
        archived = candidates[0]
        sql = archived["attempts"][-1]["sql"]
        assert score(gold[case], archived["rows"])["exact"] == 1
        database = (args.database_dir / f"{wg}.sqlite").resolve()
        db_hash = sha(database.read_bytes())
        assert db_hash == checks[database.name]
        entry = {"wg": wg, "id": case, "condition": row["condition"], "databaseSha256": db_hash,
                 "sql": sql, "sqlSha256": sha(sql.encode()), "goldRows": gold[case],
                 "archivedRows": archived["rows"], "archivedSeconds": row["storedSeconds"],
                 "cappedSeconds": row["seconds"], "cappedError": row["error"], "startedUtc": utc()}
        result["rows"].append(entry)
        save()
        print("START", case, entry["startedUtc"], flush=True)
        connection = sqlite3.connect(database.as_uri() + "?mode=ro&immutable=1", uri=True)
        try:
            start = time.perf_counter_ns()
            cpu = time.process_time_ns()
            returned = connection.execute(sql).fetchall()
            entry["wallNs"] = time.perf_counter_ns() - start
            entry["cpuNs"] = time.process_time_ns() - cpu
        finally:
            connection.close()
        native = [list(record) for record in returned]
        shown = [[None if cell is None else str(cell) for cell in record] for record in native[:2000]]
        entry.update({"finishedUtc": utc(), "nativeRows": native, "nativeRowsSha256": native_hash(native),
                      "recordedNotationScore": score(gold[case], shown), "equalsArchivedRowsInOrder": shown == archived["rows"]})
        save()
        print("DONE", case, entry["wallNs"] / 1e9, "exact", entry["recordedNotationScore"]["exact"], flush=True)
    result["finishedUtc"] = utc()
    result["postRunHostSample"] = host_sample()
    annotate(result, root)
    save()


if __name__ == "__main__":
    run()
