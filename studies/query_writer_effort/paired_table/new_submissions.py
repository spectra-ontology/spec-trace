"""Bind the newly registered low-effort Cypher sessions to packets, first files and returned queries."""
import base64
from collections import Counter
from datetime import datetime
from hashlib import sha256
import json
import re
import runpy


def require(test, message):
    if not test:
        raise ValueError(message)


def digest(payload):
    return sha256(payload).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def submitted_queries(raw, ids):
    if raw is None:
        return {}
    try:
        try:
            rows = json.loads(raw)
        except json.JSONDecodeError:
            rows = [json.loads(line) for line in raw.splitlines() if line.strip()]
        if isinstance(rows, dict):
            rows = rows["queries"]
        if [r["id"] for r in rows] != ids:
            return {}
        if any(set(r) != {"id", "query"} or not isinstance(r["query"], str) or not r["query"].strip() for r in rows):
            return {}
        return {r["id"]: r["query"] for r in rows}
    except (TypeError, KeyError, ValueError):
        return {}


def packets(release):
    prior = release / "studies/repeated_query_writers"
    defs = read(prior / "packet_sources.json")["matched50"]
    order = {}
    hashes = {}
    for condition in ("schema_only", "schema_domains"):
        entry = defs["cypher_" + condition]
        path = (release / entry["releaseFile"]) if "releaseFile" in entry else prior / entry["file"]
        packet = path.read_bytes()
        hashes[condition] = digest(packet)
        require(hashes[condition] == entry["sha256"], "Frozen packet differs")
        order[condition] = re.findall(r'"id":"(RAN[1-5]-q[0-9a-f]{12})"', packet.decode())
    require(order["schema_only"] == order["schema_domains"] and len(set(order["schema_only"])) ==
            len(order["schema_only"]) == 50, "Matched query set or packet order changed")
    return hashes, order["schema_only"]


def verify_sessions(release, new, input_records):
    freeze_path = new / "pre_execution_freeze.json"
    require(digest(freeze_path.read_bytes()) == "31ffa136a8fb6c5c4e085190d89867e0be26ab0b9678b7c121d502a7b780b71e",
            "Pre-execution snapshot changed")
    freeze = read(freeze_path)
    schedule_file = new / "schedule.jsonl"
    require(digest(schedule_file.read_bytes()) == freeze["scheduleSha256"] and
            digest((new / "protocol.md").read_bytes()) == freeze["protocolSha256"], "Schedule or method digest differs")
    require(freeze["scheduleSha256"] == "dfcbe0f87b2fe8be00391c27cdf5022fbfa5e153d48b589728d5bccd222138cd"
            and freeze["caseCount"] == 20 and freeze["assigned"] == 1000, "Registered study grid differs")
    for name, expected in freeze["releaseScoringInputSha256"].items():
        require(digest((release / name).read_bytes()) == expected, "Scoring input differs: " + name)
    schedule = [json.loads(line) for line in schedule_file.read_bytes().splitlines()]
    index = read(new / "runs.json")
    runs = {r["run"]: r for r in index}
    hashes, packet_order = packets(release)
    require(len(schedule) == len(index) == len(runs) == 20 and set(runs) == {s["runId"] for s in schedule},
            "Expected exactly twenty independent registered slots")
    require({f"multimodel/packets/cypher_{k}.txt": v for k, v in hashes.items()} == freeze["packetSha256"],
            "Packet manifest differs from the pre-execution snapshot")
    when = datetime.fromisoformat(freeze["frozenUtc"])
    repetitions = Counter()
    sessions = set()
    for spec in schedule:
        rid = spec["runId"]
        run = runs[rid]
        condition, letter = spec["condition"], spec["repetition"]
        expected = ("Codex", "gpt-6-luna", "low", "cypher", "matched50", condition, letter, 50, hashes[condition])
        require(tuple(run[k] for k in ("platform", "model", "effort", "language", "study", "condition", "repetition",
                                       "assigned", "packetSha256")) == expected, "Observed assignment changed: " + rid)
        require((spec["requestedModel"], spec["requestedEffort"], spec["language"], spec["study"], spec["items"],
                 spec["packetSha256"]) == (run["model"], run["effort"], run["language"], run["study"], 50,
                                            hashes[condition]), "Registered assignment changed: " + rid)
        require((run["engine"], run["engineVersion"], run["executionCapSeconds"], run["rowCap"]) ==
                ("Neo4j", "5.26.0", 60, 2000), "Native execution differs: " + rid)
        repetitions[letter, condition] += 1
        selected = [attempt for attempt in run["attempts"] if attempt["selected"]]
        require(len(selected) == 1 and all(datetime.fromisoformat(a["endedUtc"]) >=
                datetime.fromisoformat(a["startedUtc"]) >= when for a in run["attempts"]), "Invalid attempt history: " + rid)
        first = selected[0]
        sid = first["sessionIdSha256"]
        require(re.fullmatch("[0-9a-f]{64}", sid) and sid not in sessions, "Repeated service session: " + rid)
        sessions.add(sid)
        require(first["traceBound"] and first["packetUnchanged"] and run["packetInOriginalUserMessage"] and
                first["observedModelEffort"] == [["gpt-6-luna", "low"]] and
                first["packetInFirstTurnSha256"] == hashes[condition] and first["receiptSha256"] == run["receiptSha256"] and
                first["firstResponseSha256"] == run["responseSha256"], "First submission binding differs: " + rid)
    ls = {rep for rep,c in repetitions if c == "schema_only"}
    vd = {rep for rep,c in repetitions if c == "schema_domains"}
    require(ls == {f"R{n:02d}" for n in range(1, 11)} and ls == vd and set(repetitions.values()) == {1}, "Unpaired replacement schedule")
    prior_path = release / "studies/repeated_query_writers"
    source = runpy.run_path(str(prior_path / "verify.py"))
    captures = read(prior_path / "items.json")["inputs"]
    native_inputs = {}
    for n in range(1, 6):
        group = f"RAN{n}"
        manifest = f"studies/codex_model_comparison/native_restore/source/{group}/manifest.json"
        native_inputs[group] = digest(source["captured_input"](release, manifest, captures[manifest]))
    coverage = {c: dict(scheduledSessions=10, assignedQuestions=500, absentFirstFile=0, invalidFirstFile=0,
                        parsedFirstFile=0, missingQueries=0, executionErrors=0, returnedRowSets=0) for c in hashes}
    queries = {}
    for entry in input_records([new / "first_responses.jsonl.gz"]):
        rid = entry["run"]
        require(rid in runs and rid not in queries, "Repeated or unknown first submission")
        encoded = entry["firstResponseBase64"]
        raw = base64.b64decode(encoded, validate=True) if encoded is not None else None
        require((digest(raw) if raw is not None else None) == runs[rid]["responseSha256"] and
                (len(raw) if raw is not None else None) == runs[rid]["firstFileBytes"], "First file changed: " + rid)
        queries[rid] = submitted_queries(raw, packet_order)
        slot = "absentFirstFile" if raw is None else "parsedFirstFile" if queries[rid] else "invalidFirstFile"
        coverage[runs[rid]["condition"]][slot] += 1
    require(set(queries) == set(runs), "Incomplete first submission coverage")
    def bound_rows():
        used_groups = {rid: set() for rid in runs}
        for row in input_records([new / "observations.jsonl.gz"]):
            rid = row["run"]
            packet_id = row["packetId"]
            require(rid in runs and packet_id in packet_order, "Unscheduled native row")
            q = queries[rid].get(packet_id)
            require(row["query"] == q and row["querySha256"] == (digest(q.encode()) if q is not None else None),
                    "Native query differs from the registered first file")
            status_key = {"missing": "missingQueries", "execution_error": "executionErrors", "scored": "returnedRowSets"}
            coverage[runs[rid]["condition"]][status_key[row["status"]]] += 1
            if q is not None:
                used_groups[rid].add(row["wg"])
            yield row
        for rid, groups in used_groups.items():
            require(runs[rid]["engineInputSha256ByWorkingGroup"] == {g: native_inputs[g] for g in groups},
                    "Native source manifest differs: " + rid)
        for arm in coverage.values():
            require(arm["absentFirstFile"] + arm["invalidFirstFile"] + arm["parsedFirstFile"] == 10 and
                    arm["missingQueries"] + arm["executionErrors"] + arm["returnedRowSets"] == 500 and
                    arm["missingQueries"] == 50 * (arm["absentFirstFile"] + arm["invalidFirstFile"]),
                    "First-file counts differ from assignment outcomes")
    return runs, bound_rows(), coverage
