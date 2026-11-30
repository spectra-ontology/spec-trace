"""Reconstruct the archive, first-pass and observed-within-60-second counts in Table 11."""
import json
import runpy
from pathlib import Path

STUDY = Path(__file__).resolve().parent
ARTIFACT = STUDY.parents[1]
ANALYSIS = ARTIFACT / "code/vldb_analysis/analysis"
RELEASES = ("3.37.2", "3.50.4")


def read(path):
    return json.loads(path.read_text())


def first_pass(version, suffix):
    results = {}
    for group in range(1, 6):
        wg = f"RAN{group}"
        batch = read(ANALYSIS / "replay" / f"{wg}_{suffix}.json")
        assert batch["wg"] == wg and batch["sqliteLibrary"] == version and batch["capSeconds"] == 60
        for row in batch["results"]:
            if row["condition"].startswith("opus_run"):
                key = (wg, row["condition"], row["id"])
                assert key not in results
                results[key] = row
    assert len(results) == 6670
    return results


def exact_in_time(row, score, seconds):
    return row[score] == 1 and row[seconds] is not None and row[seconds] <= 60


def original_plan_cohort(keys):
    hints = {}
    for group in range(1, 6):
        batch = read(ANALYSIS / "materialize" / f"RAN{group}.json")
        for row in batch["results"]:
            key = tuple(row["key"].split("|"))
            assert key not in hints
            hints[key] = row
    switches = [hints[key] for key in keys if hints[key]["flippedCtes"]]
    restored = sum(exact_in_time(row, "exact", "seconds") and bool(row["appliedCtes"]) for row in switches)
    return {"exact_only_on_3.37.2": len(keys), "plans_with_switched_cte": len(switches),
            "exact_with_materialized_hint_within_60s": restored}


def main():
    old, new = RELEASES
    passes = {old: first_pass(old, "old"), new: first_pass(new, "new")}
    assert passes[old].keys() == passes[new].keys()
    archive_fields = ("storedExact", "storedSeconds", "storedError")
    for key in passes[old]:
        assert all(passes[old][key][f] == passes[new][key][f] for f in archive_fields)
    archive = {key for key, row in passes[old].items() if exact_in_time(row, "storedExact", "storedSeconds")}
    exact = {version: {key for key, row in records.items() if exact_in_time(row, "exact", "seconds")}
             for version, records in passes.items()}
    observed = {version: set(keys) for version, keys in exact.items()}

    # The verification cohort contains all archive matches interrupted in the old first pass.
    selected = {key for key in archive if passes[old][key]["error"] == "interrupted"}
    initial = read(STUDY / "archived_exact_3_37_2.json")
    assert initial["sqlite"] == old and len(selected) == len(initial["rows"]) == 3
    keys_by_item = {}
    for row in initial["rows"]:
        key = (row["wg"], row["condition"], row["id"])
        keys_by_item[row["id"]] = key
        if row["recordedNotationScore"]["exact"] == 1 and row["wallNs"] <= 60_000_000_000:
            observed[old].add(key)
    assert set(keys_by_item.values()) == selected

    # This verifier also binds the initial verification to the submitted SQL and reference rows.
    balanced = STUDY / "balanced_timing"
    summarize = runpy.run_path(str(balanced / "verify.py"))["summarize"]
    trials = summarize(ARTIFACT, balanced / "measurements")
    for group in trials["groups"]:
        key = keys_by_item[group["item"]]
        assert key[1] == group["condition"] and group["n"] == 10
        if group["exactWithin60s"]:
            observed[group["sqlite"]].add(key)

    archive_counts = {"submissions": len(passes[old]), "exact_within_60s": len(archive),
                      "interrupted": sum(row["storedError"] == "interrupted" for row in passes[old].values())}
    counts = {}
    for version, records in passes.items():
        counts[version] = {"submissions": len(records), "first_pass_exact_within_60s": len(exact[version]),
                           "first_pass_interrupted": sum(row["error"] == "interrupted" for row in records.values()),
                           "distinct_exact_observed_within_60s": len(observed[version])}
    original_old_only = exact[old] - exact[new]
    assert all(passes[new][key]["error"] == "interrupted" for key in original_old_only)
    print(json.dumps({"archive": archive_counts, "sqlite_releases": counts,
                      "first_pass_plan_comparison": original_plan_cohort(original_old_only)}, indent=2))


if __name__ == "__main__":
    main()
