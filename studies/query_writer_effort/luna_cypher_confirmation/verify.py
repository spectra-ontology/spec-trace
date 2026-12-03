"""Verify the independent Luna Cypher follow-up from first submissions and returned rows."""
import argparse
import base64
from collections import Counter, defaultdict
from datetime import datetime
import gzip
import hashlib
import json
from pathlib import Path
import re
import runpy

HERE = Path(__file__).resolve().parent
ARMS = {("low", "schema_only"): "lowSchema", ("low", "schema_domains"): "lowDomains",
        ("medium", "schema_only"): "mediumSchema"}
REPEATS = "KLMNOPQRST"


def check(condition, message):
    if not condition:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def load(path):
    return json.loads(path.read_bytes())


def records(path):
    with gzip.open(path, "rt", encoding="utf-8") as file:
        for line in file:
            yield json.loads(line)


def first_queries(raw, identifiers):
    if raw is None:
        return {}
    try:
        try:
            content = json.loads(raw)
        except json.JSONDecodeError:
            content = [json.loads(line) for line in raw.splitlines() if line.strip()]
        if isinstance(content, dict):
            content = content["queries"]
        if [r["id"] for r in content] != identifiers:
            return {}
        if any(set(r) != {"id", "query"} or not isinstance(r["query"], str) or not r["query"].strip() for r in content):
            return {}
        return {r["id"]: r["query"] for r in content}
    except (TypeError, ValueError, KeyError, UnicodeDecodeError):
        return {}


def verify_original_pairs(release, scorer, gold, kept, packet_order):
    """Reconstruct the published A/B/H outcomes; tool-event attribution comes from the recorded traces."""
    original = release / "studies/query_writer_effort"
    cases = load(HERE / "pre_submission_events.json")["cases"]
    check(set(cases) == {"B", "H"}, "Original case identities")
    expected = {"A": (10, 20), "B": (5, 0), "H": (10, 0)}
    templates = {
        "B": "MATCH (n:NoSuchAssignedRecord {id: '<packetId>'}) RETURN DISTINCT n.id AS result",
        "H": "MATCH (x:Tdoc) WHERE false RETURN DISTINCT x.tdocNumber AS value",
    }
    runs = {r["run"]: r for r in load(original / "codex-runs.json")}
    ids = {(rep, condition): f"matched50__gpt-6-luna__low__cypher__{condition}__{rep}"
           for rep in expected for condition in ("schema_only", "schema_domains")}
    observations = {rid: [] for rid in ids.values()}
    for row in records(original / "codex-gpt-6-luna-low.jsonl.gz"):
        if row["run"] in observations:
            observations[row["run"]].append(row)
    for rep, expected_counts in expected.items():
        for condition, expected_count in zip(("schema_only", "schema_domains"), expected_counts):
            rid = ids[rep, condition]
            run, rows = runs[rid], observations[rid]
            check([r["packetId"] for r in rows] == packet_order and run["assigned"] == len(rows) == 50,
                  "Original matched assignments: " + rid)
            submitted = []
            exact = 0
            case = cases.get(rep) if condition == "schema_domains" else None
            for row in rows:
                item = gold[row["id"]]
                pid = scorer.packet_id(item)
                check(pid == row["packetId"] and 2 <= len(item["fields"]) <= 5, "Original requested fields: " + rid)
                native = row["rows"]
                value = scorer.score(scorer.identity_rows(item, item["gold"], kept),
                                     scorer.identity_rows(item, native, kept))["exact"]
                check(value == row["identityExact"], "Original exact score: " + rid)
                exact += value
                if case is not None:
                    check(row["query"] == templates[rep].replace("<packetId>", pid) and
                          row["status"] == "execution_error" and native is None,
                          "Original single-column submission: " + rid)
                    submitted.append({"id": pid, "query": row["query"]})
            check(exact == expected_count, "Original pair count: " + rid)
            if case is not None:
                first = json.dumps({"queries": submitted}, separators=(",", ":")).encode()
                check(case["outputTemplate"] == templates[rep] and case["assignments"] == case["wrongColumnCount"] == 50
                      and case["returnedColumns"] == 1 and (case["schemaOnlyExact"], case["withValuesExact"]) == expected_counts,
                      "Original case outcome: " + rid)
                check(case["responseSha256"] == run["responseSha256"] == sha(first) and
                      case["nativeEvaluationSha256"] == run["nativeEvaluationSha256"], "Original case binding: " + rid)


def rebuild(release):
    prior = release / "studies/repeated_query_writers"
    source = runpy.run_path(str(prior / "verify.py"))
    capture = load(prior / "items.json")["inputs"]
    for name in [source["MATCHED"], source["SCORER"], source["IDENTITY"]]:
        source["captured_input"](release, name, capture[name])
    scorer, kept, populations = source["gold_inputs"](release)
    gold = {q["id"]: q for q in populations["matched50"]}
    check(len(gold) == 50 and Counter(q.get("suite", "main") for q in gold.values()) == {"main": 35, "extension": 15},
          "Gold question population")
    freeze = load(HERE / "pre_execution_freeze.json")
    schedule = [json.loads(line) for line in (HERE / "schedule.jsonl").read_bytes().splitlines()]
    for name, key in [("schedule.jsonl", "scheduleSha256"), ("protocol.md", "protocolSha256")]:
        check(sha((HERE / name).read_bytes()) == freeze[key], "Pre-execution snapshot: " + name)
    check(freeze["caseCount"] == len(schedule) == 30 and freeze["assigned"] == 1500, "Schedule size")
    packets = load(prior / "packet_sources.json")["matched50"]
    order = {}
    for condition in ["schema_only", "schema_domains"]:
        bound = packets["cypher_" + condition]
        data = (release / bound["releaseFile"]).read_bytes()
        check(sha(data) == bound["sha256"] == freeze["packetSha256"]["multimodel/packets/cypher_" + condition + ".txt"],
              "Original packet bytes: " + condition)
        order[condition] = re.findall(r'"id":"(RAN[1-5]-q[0-9a-f]{12})"', data.decode("utf-8"))
        check(len(order[condition]) == 50 and set(order[condition]) == {scorer.packet_id(q) for q in gold.values()},
              "Packet ID set")
    check(order["schema_only"] == order["schema_domains"], "The two packets have different question order")
    verify_original_pairs(release, scorer, gold, kept, order["schema_domains"])
    native_inputs = {}
    for n in range(1, 6):
        label = f"RAN{n}"
        manifest = f"studies/codex_model_comparison/native_restore/source/{label}/manifest.json"
        native_inputs[label] = sha(source["captured_input"](release, manifest, capture[manifest]))
    sessions = load(HERE / "runs.json")
    by_id = {r["run"]: r for r in sessions}
    check(len(sessions) == len(by_id) == len(schedule), "Duplicated or missing result runs")
    assigned = {}
    session_ids = set()
    for i, row in enumerate(schedule):
        rid, rep, effort, condition = (row[k] for k in ["runId", "repetition", "requestedEffort", "condition"])
        group = ARMS[effort, condition]
        check(rep == REPEATS[i // 3] and list(ARMS.values())[(i // 3 + i % 3) % 3] == group, "Scheduled arm order")
        check(row["requestedModel"] == "gpt-6-luna" and row["language"] == "cypher" and row["study"] == "matched50" and
              row["items"] == 50 and row["wg"] is None and rid == "__".join(("matched50", "gpt-6-luna", effort, "cypher", condition, rep)),
              "Scheduled identity")
        run = by_id[rid]
        check((run["model"], run["effort"], run["condition"], run["language"], run["repetition"], run["assigned"],
               run["packetSha256"]) == ("gpt-6-luna", effort, condition, "cypher", rep, 50, packets["cypher_" + condition]["sha256"]) and
              run["packetSha256"] == row["packetSha256"], "Observed identity: " + rid)
        check((run["platform"], run["engine"], run["engineVersion"], run["executionCapSeconds"], run["rowCap"]) ==
              ("Codex", "Neo4j", "5.26.0", 60, 2000) and run["helperFlag"] == bool(run["helperEvidence"]),
              "Native constraints or helper classification")
        history = run["attempts"]
        selected = [a for a in history if a["selected"]]
        check(history and len(selected) == 1 and all(datetime.fromisoformat(a["startedUtc"]) >= datetime.fromisoformat(freeze["frozenUtc"])
              and datetime.fromisoformat(a["endedUtc"]) >= datetime.fromisoformat(a["startedUtc"]) for a in history), "Attempt order")
        response = selected[0]
        sid = response["sessionIdSha256"]
        check(isinstance(sid, str) and re.fullmatch("[a-f0-9]{64}", sid) and sid not in session_ids, "Repeated service session")
        session_ids.add(sid)
        check(response["traceBound"] and response["packetUnchanged"] and response["receiptSha256"] == run["receiptSha256"] and
              response["observedModelEffort"] == [["gpt-6-luna", effort]] and response["packetInFirstTurnSha256"] == row["packetSha256"] and
              response["firstResponseSha256"] == run["responseSha256"] and run["exposureComplete"] and run["packetInOriginalUserMessage"],
              "Sealed first-turn binding: " + rid)
        assigned[rep, group] = rid
    submitted = {}
    for entry in records(HERE / "first_responses.jsonl.gz"):
        rid = entry["run"]
        raw = base64.b64decode(entry["firstResponseBase64"], validate=True) if entry["firstResponseBase64"] is not None else None
        check(rid in by_id and rid not in submitted and (sha(raw) if raw is not None else None) == by_id[rid]["responseSha256"] and
              (len(raw) if raw is not None else None) == by_id[rid]["firstFileBytes"], "First-response bytes")
        submitted[rid] = first_queries(raw, order[by_id[rid]["condition"]])
    check(submitted.keys() == by_id.keys(), "Missing first-response slot")
    stats, seen, engine_groups = defaultdict(Counter), defaultdict(set), defaultdict(set)
    gold_sizes = defaultdict(Counter)
    for row in records(HERE / "observations.jsonl.gz"):
        rid, item_id = row["run"], row["id"]
        item = gold[item_id]
        check(rid in by_id and item_id not in seen[rid], "Duplicate or unscheduled row")
        seen[rid].add(item_id)
        pid = scorer.packet_id(item)
        check((row["wg"], row["family"], row["packetId"]) == (item["wg"], item["family"], pid), "Wrong question metadata")
        query = submitted[rid].get(pid)
        check(query == row["query"] and row["querySha256"] == (sha(query.encode()) if query is not None else None),
              "Submitted query changed after first write")
        native, status = row["rows"], row["status"]
        check((status == "missing" and query is None and native is None) or
              (status == "execution_error" and query is not None and native is None) or
              (status == "scored" and query is not None and isinstance(native, list) and len(native) <= 2000),
              "Status disagrees with the native rows")
        check((row["errorCategory"] is not None) == (row["errorMessageSha256"] is not None) == (status == "execution_error"),
              "Native failure category")
        if query is not None:
            engine_groups[rid].add(item["wg"])
        exact = scorer.score(scorer.identity_rows(item, item["gold"], kept), scorer.identity_rows(item, native, kept))["exact"]
        recorded = scorer.score(item["gold"], native)["exact"]
        check(row["identityExact"] == exact and row["recordedExact"] == recorded, "Published score differs from native/gold rows")
        stats[rid].update({status: 1, "assigned": 1, "identityExact": exact, "recordedExact": recorded})
        partition = "nonemptyGold" if item["gold"] else "emptyGold"
        group = ARMS[by_id[rid]["effort"], by_id[rid]["condition"]]
        gold_sizes[partition, group].update(assigned=1, identityExact=exact)
    check(set(seen) == set(by_id) and all(questions == set(gold) for questions in seen.values()), "Assignment coverage")
    for rid, run in by_id.items():
        check({group: native_inputs[group] for group in engine_groups[rid]} == run["engineInputSha256ByWorkingGroup"],
              "Native input manifest: " + rid)
    def summarize(letters):
        result = {}
        for group in ARMS.values():
            counts = Counter()
            for rep in letters:
                counts.update(stats[assigned[rep, group]])
            result[group] = {k: counts[k] for k in ["assigned", "scored", "execution_error", "missing", "recordedExact", "identityExact"]}
        signatures = Counter()
        for rep in letters:
            delta = stats[assigned[rep, "lowDomains"]]["identityExact"] - stats[assigned[rep, "mediumSchema"]]["identityExact"]
            signatures["higher" if delta > 0 else "lower" if delta < 0 else "equal"] += 1
        return {"repetitions": list(letters), "byArm": result,
                "repetitionsLowDomainsVsMediumSchema": {key: signatures[key] for key in ["higher", "lower", "equal"]},
                "lowDomainsMinusLowSchemaExact": result["lowDomains"]["identityExact"] - result["lowSchema"]["identityExact"],
                "lowDomainsMinusMediumSchemaExact": result["lowDomains"]["identityExact"] - result["mediumSchema"]["identityExact"]}
    strict, by_rep = [], {}
    flags = {group: Counter() for group in ARMS.values()}
    for rep in REPEATS:
        excluded = []
        for group in ARMS.values():
            rid = assigned[rep, group]
            run = by_id[rid]
            flags[group].update({
                "incompleteExposure": int(not run["exposureComplete"]),
                "assemblyDeviation": int(run["assemblyDeviation"]),
                "helperEvidence": int(run["helperFlag"]),
                "missingOneOrMoreQueries": int(bool(stats[rid]["missing"])),
                "absentFirstFile": int(run["responseSha256"] is None),
                "firstFileOutsidePacketFormat": int(run["responseSha256"] is not None and not submitted[rid]),
                "supersedingFileObserved": int(run["supersedingFileObserved"]),
            })
            if not run["exposureComplete"] or run["assemblyDeviation"] or run["helperFlag"] or stats[rid]["missing"]:
                excluded.append(group)
        if not excluded:
            strict.append(rep)
        by_rep[rep] = {"identityExact": {g: stats[assigned[rep, g]]["identityExact"] for g in ARMS.values()},
                       "armsOutsideStrictRule": excluded}
    gold_breakdown = {part: {group: dict(gold_sizes[part, group]) for group in ARMS.values()}
                      for part in ["nonemptyGold", "emptyGold"]}
    return {"schema": "spectra.luna_cypher_followup.v1", "model": "gpt-6-luna", "language": "cypher",
            "questions": len(gold), "writerSessions": len(sessions), "attempts": sum(len(r["attempts"]) for r in sessions),
            "all": summarize(REPEATS), "strict": summarize(strict), "postHocGoldCardinality": gold_breakdown,
            "sessionFlagsByArm": flags, "byRepetition": by_rep}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--release", type=Path, default=HERE.parents[2], help="Public SPECTRA artifact root")
    parser.add_argument("--check", action="store_true", help="Check the saved summary against all 1,500 assignments")
    args = parser.parse_args()
    result = rebuild(args.release.resolve())
    if args.check:
        check(result == load(HERE / "results.json"), "Saved summary differs")
        print("Verified all 30 first-submission slots and 1,500 assigned questions.")
    else:
        print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
