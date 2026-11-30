"""Run the frozen two-release schedule on Linux; all output paths must be fresh."""
import argparse
import concurrent.futures
import hashlib
import json
import os
import platform
import shutil
import sqlite3
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

VERSIONS = ("3.37.2", "3.50.4")
SOURCE = Path("studies/sqlite_timeout_followup/archived_exact_3_37_2.json")
SOURCE_HASH = "8da6bdc575e6ec6b00ab457588788acd67a0239863ee1bbd33573a8cc38365b0"
BASE = Path(__file__).resolve().parent


def sha(path):
    with path.open("rb") as f:
        h = hashlib.sha256()
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
        return h.hexdigest()


def save(path, obj):
    with path.open("x") as out:
        json.dump(obj, out, ensure_ascii=False, indent=2)
        out.write("\n")


def utc():
    return datetime.now(timezone.utc).isoformat()


def schedule():
    rows = []
    for case in range(3):
        for side in range(2):
            for rep in range(1, 11):
                version = VERSIONS[(case + side + rep - 1) % 2]
                rows.append(dict(case=case, lane=2*case+side, repetition=rep, release=version))
    return rows


def cases(artifact):
    src = artifact / SOURCE
    if sha(src) != SOURCE_HASH:
        raise ValueError("Unexpected SQL and reference receipt")
    return json.loads(src.read_text())["rows"]


def trial(args):
    batch = json.loads((args.out / "schedule.json").read_text())
    slot = next(r for r in batch if r["lane"] == args.lane and r["repetition"] == args.rep)
    case = cases(args.artifact)[slot["case"]]
    os.sched_setaffinity(0, {slot["cpu"]})
    db = (args.database_dir / (case["wg"] + ".sqlite")).resolve()
    if sha(db) != case["databaseSha256"]:
        raise ValueError("Database differs from the frozen partition")
    sql = case["sql"]
    sql_hash = hashlib.sha256(sql.encode()).hexdigest()
    if sql_hash != case["sqlSha256"] or sqlite3.sqlite_version != slot["release"]:
        raise ValueError("Runtime or query mismatches plan")
    mem = sqlite3.connect(":memory:")
    source_id = mem.execute("SELECT sqlite_source_id()").fetchone()[0]
    options = [r[0] for r in mem.execute("PRAGMA compile_options")]
    mem.close()
    conn = sqlite3.connect(db.as_uri() + "?mode=ro&immutable=1", uri=True)
    record = dict(slot, item=case["id"], condition=case["condition"], sqlSha256=sql_hash,
                  databaseSha256=case["databaseSha256"], python=platform.python_version(),
                  sqliteSourceId=source_id, sqliteOptions=options, affinity=sorted(os.sched_getaffinity(0)),
                  startUtc=utc(), loadAverageAtStart=os.getloadavg())
    rows, error = None, None
    start = time.perf_counter_ns()
    start_cpu = time.process_time_ns()
    try:
        rows = conn.execute(sql).fetchall()
    except sqlite3.Error as exc:
        error = str(exc)
    end_cpu = time.process_time_ns()
    end = time.perf_counter_ns()
    record.update(endUtc=utc(), wallNs=end-start, cpuNs=end_cpu-start_cpu, nativeRows=rows,
                  monotonicStartNs=start, monotonicEndNs=end, nativeError=error)
    conn.close()
    expected = sorted(tuple(r) for r in case["goldRows"])
    record["exact"] = rows is not None and sorted(set(rows)) == expected
    record["exactWithin60s"] = record["exact"] and record["wallNs"] <= 60_000_000_000
    save(args.out / ("lane%d-r%02d.json" % (args.lane, args.rep)), record)
    print(slot["release"], case["id"], args.rep, round(record["wallNs"]/1e9,3), record["exact"], flush=True)


def run(args):
    args.out.mkdir(parents=True, exist_ok=False)
    cpus = [int(c) for c in args.cpus.split(",")]
    if len(set(cpus)) != 6 or len(cpus) != 6 or not set(cpus) <= os.sched_getaffinity(0):
        raise ValueError("Supply six distinct CPUs within affinity")
    cases(args.artifact)
    plan = [dict(r, cpu=cpus[r["lane"]]) for r in schedule()]
    save(args.out/"schedule.json", plan)
    meta = dict(createdUtc=utc(), platform=platform.platform(), machine=platform.machine(),
                cpuModel=next(l.split(":",1)[1].strip() for l in Path("/proc/cpuinfo").read_text().splitlines() if l.startswith("model name")),
                memTotal=next(l for l in Path("/proc/meminfo").read_text().splitlines() if l.startswith("MemTotal")),
                systemLogicalCpus=os.cpu_count(), runnerAffinity=sorted(os.sched_getaffinity(0)),
                loadAverage=os.getloadavg(), inputReceiptSha256=SOURCE_HASH,
                protocolSha256=sha(BASE/"protocol.md"), runnerSha256=sha(BASE/"run.py"),
                scheduleSha256=sha(args.out/"schedule.json"), clocks=["perf_counter_ns", "process_time_ns"])
    save(args.out/"freeze.json", meta)
    paths = {ver: shutil.which(name) for ver,name in zip(VERSIONS,[args.old_python,args.new_python])}
    if None in paths.values():
        raise ValueError("Requested Python runtime not found")
    def lane(number):
        for row in (s for s in plan if s["lane"] == number):
            cmd=[paths[row["release"]], "-B", str(BASE/"run.py"), "--artifact", str(args.artifact),
                 "--database-dir", str(args.database_dir), "--out", str(args.out),
                 "--lane",str(number),"--rep",str(row["repetition"])]
            subprocess.run(cmd,check=True)
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        list(pool.map(lane, range(6)))


if __name__ == "__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    for key in ("artifact","database-dir","out"):
        ap.add_argument("--"+key,type=Path,required=True)
    ap.add_argument("--cpus",default="8,9,10,11,12,13")
    ap.add_argument("--old-python",default="python3.10")
    ap.add_argument("--new-python",default="python3.11")
    ap.add_argument("--lane",type=int)
    ap.add_argument("--rep",type=int)
    args=ap.parse_args()
    if args.lane is None:
        run(args)
    else:
        trial(args)
