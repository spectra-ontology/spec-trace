"""Validate the measured slots and calculate per-case, per-release score and time summaries."""
import argparse
import hashlib
import json
import runpy
import statistics
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

BASE = Path(__file__).resolve().parent
SOURCE = "studies/sqlite_timeout_followup/archived_exact_3_37_2.json"
VERSIONS = {
    "3.37.2": "2022-01-06 13:25:41 872ba256cbf61d9290b571c0e6d82a20c224ca3ad82971edc46b29818d5dalt1",
    "3.50.4": "2025-07-30 19:33:53 4d8adfb30e03f9cf27f800a2c1ba3c48fb4ca1b08b0f5ed59a4d5ecbf45e20a3",
}


def read(path):
    return json.loads(path.read_text())


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def verify_resumption(receipts, freeze, schedule, lanes):
    path = receipts / "resume.json"
    if not path.exists():
        return
    resumed = read(path)
    require(resumed["scheduleSha256"] == freeze["scheduleSha256"], "Resumption schedule changed")
    cutoff = datetime.fromisoformat(resumed["recordedUtc"])
    entries = {(entry["lane"], entry["repetition"]): entry for entry in resumed["positions"]}
    all_slots = {(slot["lane"], slot["repetition"]): slot for slot in schedule}
    require(len(entries) == len(resumed["positions"]) == 3, "Unexpected number of resumed slots")
    require(resumed["completedBeforeInterruption"] == len(schedule) - len(entries) == 57,
            "Inconsistent count before resumption")
    expected_attempt = {
        (4, 10): "Interrupted before completed row or timing receipt",
        (5, 9): "Interrupted before completed row or timing receipt",
        (5, 10): "Unstarted",
    }
    require({pos: entry["priorAttempt"] for pos, entry in entries.items()} == expected_attempt,
            "Unexpected prior attempt history")
    for pos, entry in entries.items():
        require(all(entry[k] == v for k, v in all_slots[pos].items()), "Resumed slot changed")
    for records in lanes.values():
        for rec in records:
            pos = (rec["lane"], rec["repetition"])
            if pos in entries:
                require(datetime.fromisoformat(rec["startUtc"]) >= cutoff,
                        "Resumed slot started before the resumption record")
            else:
                require(datetime.fromisoformat(rec["endUtc"]) <= cutoff,
                        "Existing receipt extends past resumption")


def summarize(artifact, receipts):
    freeze = read(receipts / "freeze.json")
    for name, path in (("inputReceipt", artifact / SOURCE), ("runner", BASE / "run.py"),
                       ("protocol", BASE / "protocol.md"), ("schedule", receipts / "schedule.json")):
        require(digest(path) == freeze[name + "Sha256"], "Digest mismatch for " + name)
    archive = read(artifact / SOURCE)
    # Verify stored SQL, packet gold, historical classifications and raw source digests.
    runpy.run_path(str(artifact / "studies/sqlite_timeout_followup/verify_receipt.py"))["annotate"](archive, artifact)
    by_id = {entry["id"]: entry for entry in archive["rows"]}
    schedule = read(receipts / "schedule.json")
    require(len(schedule) == 60 and len(list(receipts.glob("lane*-r*.json"))) == 60, "Expected 60 run slots")
    slots = set()
    groups = defaultdict(list)
    lanes = defaultdict(list)
    release_ids = defaultdict(set)
    for slot in schedule:
        lane, rep, version = slot["lane"], slot["repetition"], slot["release"]
        require(0 <= lane < 6 and 1 <= rep <= 10 and (lane, rep) not in slots, "Duplicate or invalid slot")
        slots.add((lane, rep))
        require(slot["case"] == lane // 2, "Case/lane assignment mismatch")
        expected_release = list(VERSIONS)[(slot["case"] + lane % 2 + rep - 1) % 2]
        require(version == expected_release, "Order differs from the counterbalance rule")
        rec = read(receipts / f"lane{lane}-r{rep:02}.json")
        case = archive["rows"][slot["case"]]
        for k,v in slot.items():
            require(rec[k] == v, "Wrong slot binding for " + k)
        require(rec["affinity"] == [slot["cpu"]], "Affinity mismatch")
        require(rec["sqliteSourceId"] == VERSIONS[version], "SQLite source identity mismatch")
        release_ids[version].add((rec["python"], tuple(rec["sqliteOptions"])))
        require(rec["item"] == case["id"] and rec["condition"] == case["condition"], "Wrong source execution")
        require(rec["sqlSha256"] == case["sqlSha256"] and rec["databaseSha256"] == case["databaseSha256"],
                "Different query or partition")
        start, end = rec["monotonicStartNs"], rec["monotonicEndNs"]
        require(end - start == rec["wallNs"] > 0 and rec["cpuNs"] > 0, "Invalid native clocks")
        require(datetime.fromisoformat(freeze["createdUtc"]) < datetime.fromisoformat(rec["startUtc"]) <=
                datetime.fromisoformat(rec["endUtc"]), "Invalid chronology")
        got = rec["nativeRows"]
        require((got is None) == (rec["nativeError"] is not None), "Conflicting native outcome")
        exact = got is not None and {tuple(row) for row in got} == {tuple(row) for row in case["goldRows"]}
        require(exact == rec["exact"] and (exact and rec["wallNs"] <= 60_000_000_000) == rec["exactWithin60s"],
                "Gold or deadline mismatch")
        groups[case["id"],version].append(rec)
        lanes[lane].append(rec)
    require(len(groups) == 6, "Missing case/release group")
    require(all(len(records)==1 for records in release_ids.values()), "Runtime changed within release")
    require(len({rows[0]["cpu"] for rows in lanes.values()}) == 6, "CPU lanes collide")
    for records in lanes.values():
        seq = sorted(records,key=lambda r:r["repetition"])
        require(len({r["cpu"] for r in seq})==1, "Lane changed CPUs")
        require(all(prev["monotonicEndNs"] <= nxt["monotonicStartNs"] for prev,nxt in zip(seq,seq[1:])),
                "Overlapping trials in one lane")
    verify_resumption(receipts, freeze, schedule, lanes)
    result = []
    for (item,ver), records in sorted(groups.items()):
        seq=sorted(records,key=lambda r:r["repetition"])
        require([r["repetition"] for r in seq] == list(range(1,11)), "Missing repetition")
        require(sorted(Counter(r["cpu"] for r in seq).values())==[5,5], "Unbalanced CPU assignment")
        wall = [r["wallNs"]/1e9 for r in seq]
        cpu = [r["cpuNs"]/1e9 for r in seq]
        result.append(dict(item=item, condition=by_id[item]["condition"], sqlite=ver, n=len(seq),
                           exact=sum(r["exact"] for r in seq), exactWithin60s=sum(r["exactWithin60s"] for r in seq),
                           wallSeconds=wall, medianWallSeconds=statistics.median(wall),
                           minWallSeconds=min(wall), maxWallSeconds=max(wall), medianCpuSeconds=statistics.median(cpu)))
    return {"measurements":sum(r["n"] for r in result), "timing": "uncapped wall seconds", "groups":result}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--artifact", type=Path, required=True)
    parser.add_argument("--receipts", type=Path, default=BASE / "measurements")
    parser.add_argument("--check", type=Path, help="Compare recomputed JSON to the saved summary")
    args = parser.parse_args()
    result = summarize(args.artifact, args.receipts)
    if args.check:
        require(result == read(args.check), "Stored summary differs")
    print(json.dumps(result,indent=2))
