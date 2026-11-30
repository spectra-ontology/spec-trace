#!/usr/bin/env python3
"""Report meeting-identity exact answers by family on the original 50-question workload."""
from collections import Counter, defaultdict
from pathlib import Path
import runpy

from verify import EFFORTS, MODELS, REPEATS, data, lines, require

HERE = Path(__file__).resolve().parent
CONDITIONS = ("schema_only", "schema_domains")
PACK_LOOKUPS = {"pack_lookup", "pack_lookup_empty"}


def matched_runs():
    runs = {}
    expected = {
        (platform, model, effort, language, condition, repeat)
        for platform, models in MODELS.items() for model in models
        for effort in EFFORTS[platform] for language in ("sql", "cypher")
        for condition in CONDITIONS for repeat in REPEATS
    }
    for platform in MODELS:
        for run in data(HERE / (platform.lower() + "-runs.json")):
            if run["study"] != "matched50":
                continue
            key = tuple(run[k] for k in ("platform", "model", "effort", "language", "condition", "repetition"))
            require(key in expected and run["platform"] == platform and run["wg"] is None
                    and run["assigned"] == 50, "Unexpected or repeated session: " + run["run"])
            require(run["run"] not in runs, "Duplicate run ID")
            expected.remove(key)
            runs[run["run"]] = run
    require(not expected and len(runs) == 800, "Incomplete original A–J run grid")
    return runs


def main():
    release = HERE.parents[1]
    definitions = runpy.run_path(str(release / "studies/repeated_query_writers/verify.py"))
    scorer, kept, populations = definitions["gold_inputs"](release)
    items = {item["id"]: item for item in populations["matched50"]}
    families = Counter(item["family"] for item in items.values())
    require(len(items) == 50 and len(families) == 10 and set(families.values()) == {5}
            and PACK_LOOKUPS <= families.keys(), "Unexpected 50-question population")
    gold = {key: scorer.identity_rows(item, item["gold"], kept) for key, item in items.items()}

    runs = matched_runs()
    seen = defaultdict(set)
    assigned = Counter()
    exact = Counter()
    for platform in MODELS:
        for path in sorted(HERE.glob(platform.lower() + "-*.jsonl.gz")):
            for row in lines(path):
                run_id = row["run"]
                if run_id not in runs:
                    continue
                run = runs[run_id]
                identifier = row["id"]
                require(run["platform"] == platform and identifier in items and identifier not in seen[run_id],
                        "Unexpected assignment: " + run_id + " " + identifier)
                seen[run_id].add(identifier)
                item = items[identifier]
                require((row["wg"], row["family"], row["packetId"]) ==
                        (item["wg"], item["family"], scorer.packet_id(item)), "Question metadata changed")
                native = scorer.identity_rows(item, row["rows"], kept)
                score = scorer.score(gold[identifier], native)["exact"]
                require(score == row["identityExact"], "Archived score disagrees with the returned rows")
                cell = (item["family"], run["condition"])
                assigned[cell] += 1
                exact[cell] += score
    require(all(seen[rid] == items.keys() for rid in runs), "Missing questions in original sessions")

    print("family\tassigned_per_input\tschema_only_exact\tschema_and_values_exact")
    groups = [(family, {family}) for family in sorted(families)]
    groups.extend([("both_pack_lookup_families", PACK_LOOKUPS),
                   ("other_eight_families", families.keys() - PACK_LOOKUPS)])
    for label, group in groups:
        denominators = [sum(assigned[f, condition] for f in group) for condition in CONDITIONS]
        require(denominators == [2000 * len(group)] * 2, "Assignments differ from the design: " + label)
        counts = [sum(exact[f, condition] for f in group) for condition in CONDITIONS]
        print(label, denominators[0], *counts, sep="\t")


if __name__ == "__main__":
    main()
