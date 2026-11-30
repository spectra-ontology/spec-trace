"""Compare two changes from the same matched-50 baseline using archived native rows."""
import argparse
from collections import Counter, defaultdict
import gzip
import hashlib
import itertools
import json
from pathlib import Path
import runpy
import sys

HERE = Path(__file__).resolve().parent
ARMS = {("low", "schema_only"): "lowSchema", ("low", "schema_domains"): "lowDomains",
        ("medium", "schema_only"): "mediumSchema"}
REPETITIONS = "ABCDEFGHIJ"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read_json(file):
    return json.loads(file.read_bytes())


def add_counts(summary, counts):
    summary.update({arm: counts[arm]["exact"] for arm in ARMS.values()})


def results(release):
    effort = release / "studies/query_writer_effort"
    original = release / "studies/repeated_query_writers"
    library = runpy.run_path(str(effort / "verify.py"))
    scorer, kept, populations = runpy.run_path(str(original / "verify.py"))["gold_inputs"](release)
    gold = {x["id"]: x for x in populations["matched50"]}
    require(len(gold) == 50, "Matched question set differs")
    packets = read_json(original / "packet_sources.json")["matched50"]
    for packet in packets.values():
        payload = release / packet["releaseFile"] if "releaseFile" in packet else original / packet["file"]
        require(hashlib.sha256(payload.read_bytes()).hexdigest() == packet["sha256"], f"Packet changed: {payload}")
    index = {}
    schedule = {}
    for platform, models in library["MODELS"].items():
        for run in read_json(effort / (platform.lower() + "-runs.json")):
            arm = ARMS.get((run["effort"], run["condition"]))
            if run["study"] != "matched50" or arm is None:
                continue
            key = (platform, run["model"], run["language"], run["repetition"], arm)
            require(run["model"] in models and run["platform"] == platform, "Unknown model/platform")
            require(key not in schedule and run["run"] not in index and run["assigned"] == 50, "Run index differs")
            require(run["packetSha256"] == packets[run["language"] + "_" + run["condition"]]["sha256"],
                    f"Unexpected prompt for {run['run']}")
            index[run["run"]] = run
            schedule[key] = run["run"]

    stats = defaultdict(Counter)
    seen = defaultdict(set)
    for path in sorted(effort.glob("*.jsonl.gz")):
        if path.name.endswith("-high.jsonl.gz"):
            continue
        with gzip.open(path, "rt", encoding="utf-8") as stream:
            for line in stream:
                row = json.loads(line)
                rid, question = row["run"], row["id"]
                if rid not in index:
                    continue
                require(question in gold and question not in seen[rid], f"Unknown or duplicate item in {rid}")
                item = gold[question]
                require(row["packetId"] == scorer.packet_id(item) and (row["wg"], row["family"]) ==
                        (item["wg"], item["family"]), f"Question identity differs for {rid}/{question}")
                seen[rid].add(question)
                native, query, status = row["rows"], row["query"], row["status"]
                valid = {"missing": native is None and query is None,
                         "execution_error": native is None and isinstance(query, str),
                         "scored": isinstance(native, list) and isinstance(query, str)}
                require(valid.get(status, False), f"Invalid status for {rid}/{question}")
                observed = scorer.identity_rows(item, native, kept)
                wanted = scorer.identity_rows(item, item["gold"], kept)
                exact = scorer.score(wanted, observed)["exact"]
                require(exact == row["identityExact"], f"Row score differs for {rid}/{question}")
                stats[rid].update({"exact": exact, status: 1})
    require(len(index) == 480 and set(seen) == set(index) and all(ids == gold.keys() for ids in seen.values()),
            "Expected 480 runs with the same 50 questions")

    measured = {(c["platform"], c["model"], c["language"], ARMS[c["effort"], c["condition"]]): c
                for c in read_json(effort / "results.json")["cells"] if c["study"] == "matched50"
                and (c["effort"], c["condition"]) in ARMS}
    groups = []
    for platform, models in sorted(library["MODELS"].items()):
        for model, language in itertools.product(sorted(models), ("cypher", "sql")):
            full, strict = Counter(), Counter()
            statuses = {arm: Counter() for arm in ARMS.values()}
            retained = []
            for rep in REPETITIONS:
                runs = {arm: schedule[platform, model, language, rep, arm] for arm in ARMS.values()}
                counts = {arm: stats[rid] for arm, rid in runs.items()}
                add_counts(full, counts)
                for arm, counts_for_run in counts.items():
                    statuses[arm].update({s: counts_for_run[s] for s in ("scored", "missing", "execution_error")})
                if all(index[rid]["exposureComplete"] and not index[rid]["assemblyDeviation"]
                       and not index[rid].get("helperFlag", False) and stats[rid]["missing"] == 0
                       for rid in runs.values()):
                    add_counts(strict, counts)
                    retained.append(rep)
            for arm in ARMS.values():
                published = measured[platform, model, language, arm]
                require(full[arm] == published["identityExact"] and published["assigned"] == 500 and
                        statuses[arm] == Counter({"scored": published["scored"], "missing": published["missing"],
                                                  "execution_error": published["executionError"]}),
                        f"Published arm totals differ for {platform}/{model}/{language}/{arm}")
            groups.append({"platform": platform, "model": model, "language": language,
                           "allAssignedPerArm": 500, "allExact": dict(full), "allStatusCounts": statuses,
                           "strictRepetitions": retained, "strictAssignedPerArm": 50 * len(retained),
                           "strictExact": dict(strict)})
    summary = {}
    for kind in ("all", "strict"):
        totals = {arm: sum(g[kind + "Exact"][arm] for g in groups) for arm in ARMS.values()}
        summary[kind] = {"assignedPerArm": sum(g[kind + "AssignedPerArm"] for g in groups),
                         "exact": totals, "lowDomainsMinusLowSchema": totals["lowDomains"] - totals["lowSchema"],
                         "mediumSchemaMinusLowSchema": totals["mediumSchema"] - totals["lowSchema"],
                         "groupsLowDomainsExceedsMediumSchema": sum(g[kind + "Exact"]["lowDomains"]
                                                                    > g[kind + "Exact"]["mediumSchema"] for g in groups),
                         "modelLanguageGroups": len(groups)}
    return {"questions": len(gold), "arms": {name: {"effort": e, "condition": c} for (e, c), name in ARMS.items()},
            "scheduledTriples": len(groups) * len(REPETITIONS),
            "retainedTriples": sum(len(g["strictRepetitions"]) for g in groups),
            "summary": summary, "groups": groups}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--release", type=Path, default=HERE.parents[2])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true", help="Verify results.json against all selected native outputs.")
    mode.add_argument("--write", action="store_true", help="Regenerate results.json from the release.")
    args = parser.parse_args()
    calculated = results(args.release.resolve())
    target = HERE / "results.json"
    if args.write:
        target.write_text(json.dumps(calculated, ensure_ascii=False, indent=2) + "\n")
    else:
        require(calculated == read_json(target), "results.json differs from the native observations")
    print(json.dumps(calculated["summary"], indent=2))


if __name__ == "__main__":
    sys.dont_write_bytecode = True
    main()
