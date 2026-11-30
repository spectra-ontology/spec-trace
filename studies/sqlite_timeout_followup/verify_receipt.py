"""Check the saved native rows and source hashes without re-executing the workload."""
import argparse
import hashlib
import json
import os
import platform
import runpy
from datetime import datetime, timezone
from pathlib import Path


def digest(data):
    return hashlib.sha256(data).hexdigest()


def host_sample():
    proc = Path("/proc")
    cpu = next((line.split(":", 1)[1].strip() for line in (proc / "cpuinfo").read_text().splitlines()
                if line.startswith("model name")), None)
    memory = (proc / "meminfo").read_text().splitlines()[0]
    return {"sampleUtc": datetime.now(timezone.utc).isoformat(), "phase": "After completion; single host-load sample.",
            "cpuModel": cpu, "memoryTotal": memory, "loadAverage1m5m15m": list(os.getloadavg()),
            "kernelRelease": platform.release(), "logicalCpuCount": os.cpu_count()}


def annotate(receipt, artifact):
    sources = receipt["sha256Inputs"]
    for path, expected in sources.items():
        if digest((artifact / path).read_bytes()) != expected:
            raise ValueError(f"Source SHA-256 differs for {path}")
    verify = "studies/matched_domains/rescore.py"
    rules = "studies/matched_domains/evidence/meeting_identity_source.json"
    recorded = "code/scripts/publication/paper/ongoing/vldb-2027-experiment-analysis-benchmark/score_chain_eval.py"
    for path in (verify, rules, recorded):
        sources[path] = digest((artifact / path).read_bytes())
    score = runpy.run_path(str(artifact / recorded))["score"]
    identity = runpy.run_path(str(artifact / verify))["identity_rows"]
    kept = set(json.loads((artifact / rules).read_text())["rules"]["keptElectronicSpellings"])
    items = {}
    for group in ("core", "ran5"):
        for line in (artifact / f"benchmark/items_final/gate/{group}/chain_items_admitted.jsonl").read_text().splitlines():
            item = json.loads(line)
            items[item["id"]] = item
    assert len(receipt["rows"]) == receipt["selected"] == 3
    for row in receipt["rows"]:
        item = items[row["id"]]
        stored_path = artifact / f"responses/chain_eval/text2sql/{row['wg']}_text2sql_run{row['condition'][-1]}.jsonl"
        archived, = [entry for entry in map(json.loads, stored_path.read_text().splitlines()) if entry["id"] == row["id"]]
        assert archived["attempts"][-1]["sql"] == row["sql"]
        assert digest(row["sql"].encode()) == row["sqlSha256"]
        assert archived["rows"] == row["archivedRows"] and item["gold"] == row["goldRows"]
        native = row["nativeRows"]
        assert digest(json.dumps(native, ensure_ascii=False, separators=(",", ":")).encode()) == row["nativeRowsSha256"]
        shown = [[None if v is None else str(v) for v in record] for record in native[:2000]]
        observed = score(item["gold"], shown)
        assert row.get("recordedNotationScore", row.get("identityScore")) == observed
        assert row["equalsArchivedRowsInOrder"] == (shown == archived["rows"])
        row.pop("identityScore", None)
        identity_score = score(identity(item, item["gold"], kept), identity(item, shown, kept))
        assert row.get("meetingIdentityScore", identity_score) == identity_score
        row.update({"fields": item["fields"], "nativeRowCount": len(native),
                    "scoredRows": len(shown), "recordedNotationScore": observed,
                    "meetingIdentityScore": identity_score})
    receipt["scoring"] = {"rowPresentation": "Return all native rows; score the first 2,000, casting non-null cells to strings per replay_stored_sql.py.",
                          "recordedNotation": recorded + ":score",
                          "meetingIdentity": verify + ":identity_rows then recorded-notation score",
                          "keptElectronicSpellings": sorted(kept)}
    receipt.pop("command", None)
    cpu_list = ",".join(map(str, receipt["cpuAffinity"]))
    receipt["reproductionCommand"] = ("taskset -c " + cpu_list + " python3.10 -B studies/sqlite_timeout_followup/"
        "replay_archived_exact.py --artifact . --database-dir sqlite --out /tmp/archived-exact-3-37-2.json")
    receipt["cachePolicy"] = "No explicit SQLite or OS cache flush or priming. Before each connection, SHA-256 verification reads the database file; this can warm the OS file cache. Each statement gets a new SQLite connection with library defaults."
    return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--artifact", type=Path, required=True)
    parser.add_argument("--receipt", type=Path, required=True)
    parser.add_argument("--capture-post-run-host", action="store_true",
                        help="Attach a dated sample taken after the run when finalizing its receipt on the measured host.")
    args = parser.parse_args()
    receipt = json.loads(args.receipt.read_text())
    if args.capture_post_run_host and "postRunHostSample" not in receipt:
        receipt["postRunHostSample"] = host_sample()
    checked = annotate(receipt, args.artifact)
    serialized = json.dumps(checked, ensure_ascii=False, indent=2) + "\n"
    if args.receipt.read_text() != serialized:
        scratch = args.receipt.with_suffix(".tmp")
        scratch.write_text(serialized)
        scratch.replace(args.receipt)
    for row in checked["rows"]:
        print(row["id"], row["nativeRowCount"], row["wallNs"] / 1e9, row["recordedNotationScore"]["exact"],
              row["meetingIdentityScore"]["exact"])


if __name__ == "__main__":
    main()
