"""Reconstruct the matched 50-question table using the designated ten repetitions per setting."""
import argparse
from collections import Counter, defaultdict
import gzip
import json
from pathlib import Path
import runpy

HERE = Path(__file__).resolve().parent
CONDITIONS = ("schema_only", "schema_domains")
SETTING_FIELDS = ("platform", "model", "effort", "language")
NEW_SETTING = ("Codex", "gpt-6-luna", "low", "cypher")
PACK_FAMILIES = {"pack_lookup", "pack_lookup_empty"}


def require(test, reason):
    if not test:
        raise ValueError(reason)


def read_json(path):
    return json.loads(path.read_bytes())


def setting(run):
    return tuple(run[k] for k in SETTING_FIELDS)


def observations(paths):
    for path in paths:
        with gzip.open(path, "rt", encoding="utf-8") as stream:
            for line in stream:
                yield json.loads(line)


def populations(release):
    lib = runpy.run_path(str(release / "studies/repeated_query_writers/verify.py"))
    capture = read_json(release / "studies/repeated_query_writers/items.json")["inputs"]
    for k in ("MATCHED", "SCORER", "IDENTITY"):
        path = lib[k]
        lib["captured_input"](release, path, capture[path])
    scorer, identity_map, all_items = lib["gold_inputs"](release)
    items = {item["id"]: item for item in all_items["matched50"]}
    families = Counter(item["family"] for item in items.values())
    require(len(items) == 50 and len(families) == 10 and set(families.values()) == {5}, "Matched workload changed")
    return scorer, identity_map, items


def extract_scores(runs, records, scorer, identity_map, items):
    gold = {key: scorer.identity_rows(item, item["gold"], identity_map) for key, item in items.items()}
    by_run = defaultdict(dict)
    for row in records:
        rid, key = row["run"], row["id"]
        if rid not in runs:
            continue
        require(key in items and key not in by_run[rid], f"Invalid assignment in {rid}/{key}")
        item = items[key]
        require((row["packetId"], row["wg"], row["family"]) ==
                (scorer.packet_id(item), item["wg"], item["family"]), f"Invalid question metadata in {rid}/{key}")
        valid = {"scored": isinstance(row["rows"], list) and isinstance(row["query"], str),
                 "execution_error": row["rows"] is None and isinstance(row["query"], str),
                 "missing": row["rows"] is None and row["query"] is None}
        require(valid.get(row["status"], False), f"Invalid query status in {rid}/{key}")
        rows = scorer.identity_rows(item, row["rows"], identity_map)
        exact = scorer.score(gold[key], rows)["exact"]
        require(exact == row["identityExact"] and scorer.score(item["gold"], row["rows"])["exact"] == row["recordedExact"],
                f"Exact score differs in {rid}/{key}")
        by_run[rid][key] = exact
    require(set(by_run) == set(runs) and all(set(q) == items.keys() for q in by_run.values()), "Incomplete observations")
    return by_run


def derive(runs, by_run, items):
    grid = defaultdict(lambda: defaultdict(dict))
    for rid, run in runs.items():
        s = setting(run)
        condition = run["condition"]
        letter = run["repetition"]
        require(letter not in grid[s][condition], f"Duplicate run in {s} {condition} {letter}")
        grid[s][condition][letter] = rid
    family_exact = {i["family"]: Counter() for i in items.values()}
    group_status = defaultdict(Counter)
    table = []
    for s, inputs in sorted(grid.items()):
        require(set(inputs) == set(CONDITIONS) and len(inputs[CONDITIONS[0]]) == 10 and
                inputs[CONDITIONS[0]].keys() == inputs[CONDITIONS[1]].keys(), f"Incomplete ten-pair grid: {s}")
        cells = {}
        for condition in CONDITIONS:
            counts = Counter()
            for rid in inputs[condition].values():
                counts.update(by_run[rid])
            require(len(counts) == 50, f"Wrong question count in {s}")
            for key, w in counts.items():
                family_exact[items[key]["family"]][condition] += w
            cells[condition] = {
                "assigned": 500, "exact": sum(counts.values()), "exactAllTen": sum(w == 10 for w in counts.values())}
        gains = {}
        for metric in ("exact", "exactAllTen"):
            change = cells["schema_domains"][metric] - cells["schema_only"][metric]
            gains[metric] = change
            outcome = "higher" if change > 0 else "lower" if change < 0 else "equal"
            group_status[s[0], metric][outcome] += 1
        table.append({**dict(zip(SETTING_FIELDS, s)), "cohort": "replacement" if s == NEW_SETTING else "original",
                      "repetitions": sorted(inputs[CONDITIONS[0]]),
                      "runIds": {c: [inputs[c][rep] for rep in sorted(inputs[c])] for c in CONDITIONS},
                      "conditions": cells, "change": gains})
    settings = len(grid)
    families = {}
    defs = [(name, {name}) for name in sorted(family_exact)]
    defs += [("both_pack_lookup_families", PACK_FAMILIES),
             ("other_eight_families", set(family_exact) - PACK_FAMILIES)]
    for name, members in defs:
        families[name] = {"assignedPerInput": sum(i["family"] in members for i in items.values()) * settings * 10,
                          **{c: sum(family_exact[g][c] for g in members) for c in CONDITIONS}}
    require(all(sum(families[g][c] for g in family_exact) ==
                sum(row["conditions"][c]["exact"] for row in table) for c in CONDITIONS), "Family totals disagree")
    summaries = {p: {metric: {outcome: counts[outcome] for outcome in ("higher", "equal", "lower")}
                     for (platform, metric), counts in group_status.items() if platform == p}
                 for p, _ in sorted(group_status)}
    return {"settings": settings, "sessions": len(runs), "assignments": len(runs) * len(items),
            "contrasts": table, "byPlatform": summaries, "byFamily": families}


def original(release, scorer, identity_map, items):
    original_dir = release / "studies/query_writer_effort"
    definitions = runpy.run_path(str(original_dir / "verify.py"))
    indexes = [entry for platform in definitions["MODELS"]
               for entry in read_json(original_dir / (platform.lower() + "-runs.json")) if entry["study"] == "matched50"]
    expected = {(p, m, e, lang, c, rep) for p, models in definitions["MODELS"].items() for m in models
                for e in definitions["EFFORTS"][p] for lang in ("cypher", "sql") for c in CONDITIONS
                for rep in definitions["REPEATS"]}
    actual = {setting(r) + (r["condition"], r["repetition"]) for r in indexes}
    require(actual == expected and len(indexes) == len(expected) == 800, "Original ten-pair schedule changed")
    packets = read_json(release / "studies/repeated_query_writers/packet_sources.json")["matched50"]
    require(all(r["wg"] is None and r["assigned"] == 50 and
                r["packetSha256"] == packets[r["language"] + "_" + r["condition"]]["sha256"] for r in indexes),
            "Original batch or packet binding differs")
    require(len({r["run"] for r in indexes}) == len(indexes), "Repeated original run")
    runs = {r["run"]: r for r in indexes if setting(r) != NEW_SETTING}
    paths = sorted(original_dir.glob("*.jsonl.gz"))
    return runs, extract_scores(runs, observations(paths), scorer, identity_map, items)


def build(release, new):
    from new_submissions import verify_sessions
    scorer, kept, items = populations(release)
    original_runs, original_scores = original(release, scorer, kept, items)
    fresh_runs, bound, coverage = verify_sessions(release, new, observations)
    require(not (original_runs.keys() & fresh_runs.keys()), "Reused original run identifiers")
    fresh_scores = extract_scores(fresh_runs, bound, scorer, kept, items)
    report = derive(original_runs | fresh_runs, original_scores | fresh_scores, items)
    require((report["settings"], report["sessions"], report["assignments"]) == (40, 800, 40000), "Incomplete grid")
    report["replicationCoverage"] = coverage
    baseline = read_json(release / "studies/query_writer_effort/results.json")
    orig = {setting(row): row for row in baseline["valueDomainContrasts"]}
    for row in report["contrasts"]:
        if row["cohort"] == "original":
            old = orig[setting(row)]
            require((row["change"]["exact"], row["change"]["exactAllTen"]) ==
                    (old["changeInExact"], old["changeInAllTen"]), "Original cell differs")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--release", type=Path, default=HERE.parents[2])
    parser.add_argument("--check", action="store_true", help="Compare the reconstructed table with results.json")
    args = parser.parse_args()
    result = build(args.release.resolve(), HERE)
    if args.check:
        require(result == read_json(HERE / "results.json"), "Paper grid disagrees with the source observations")
        print("Verified 800 scheduled sessions and 40,000 assignments across 40 settings.")
    else:
        print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
