#!/usr/bin/env python3
"""Recompute exact answer sets and the matched value-domain comparison from the released rows."""
import argparse
from collections import Counter, defaultdict
import gzip
import hashlib
import importlib.util
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
MODELS = {"Codex": ("gpt-6.2-sol", "gpt-6.2-astra", "gpt-6.1-terra", "gpt-6-luna"),
          "Claude": ("claude-opus-5-5", "claude-sonnet-5-5", "claude-haiku-5-5", "claude-fable-5-2")}
EFFORTS = {"Codex": ("low", "medium", "high"), "Claude": ("low", "medium")}
REPEATS = "ABCDEFGHIJ"


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def data(path):
    return json.loads(path.read_bytes())


def lines(path):
    with gzip.open(path, "rt", encoding="utf-8") as source:
        for line in source:
            yield json.loads(line)


def build(release, platforms=("Codex", "Claude")):
    original = release/"studies/repeated_query_writers"
    spec = importlib.util.spec_from_file_location("published_spectra_writer", original/"verify.py")
    prior = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(prior)
    scorer, kept, populations = prior.gold_inputs(release)
    gold = {study:{r["id"]:r for r in items} for study,items in populations.items()}
    require({k:len(v) for k,v in gold.items()} == {"full667":667,"matched50":50}, "Question counts changed")
    require(len(gold["full667"].keys() & gold["matched50"].keys()) == 35, "Question overlap changed")
    packets = data(original/"packet_sources.json")
    for study in packets.values():
        for entry in study.values():
            file = original/entry["file"] if "file" in entry else release/entry["releaseFile"]
            require(prior.sha(file.read_bytes()) == entry["sha256"], "Frozen input packet changed")
    # Each paired prompt differs only in the attached categorical values.
    for language in ("sql", "cypher"):
        paired = []
        for condition in ("schema_only", "schema_domains"):
            entry = packets["matched50"][language + "_" + condition]
            path = original / entry["file"] if "file" in entry else release / entry["releaseFile"]
            instructions, groups = path.read_text().strip().rsplit("\n", 1)
            paired.append((instructions, json.loads(groups)))
        (baseline_instructions, base), (guided_instructions, guided) = paired
        require(baseline_instructions == guided_instructions and len(base) == len(guided) == 5,
                "Paired prompt instructions or working groups differ")
        for earlier, later in zip(base, guided):
            values = later.pop("categorical_domains")
            require(later == earlier and "categorical_domains" not in earlier, "Paired question or schema changed")
            require("whole_target" in values["SQL categorical columns"]["disposition.scope"]
                    and "document_disposition" in values["Cypher categorical properties"]["(:Resolution).resolutionScope"],
                    "Stored scope values missing from guided input")
    fingerprints = data(original/"items.json")
    for name, digest in fingerprints["inputs"].items():
        require(prior.sha((release/name).read_bytes()) == digest, "Published input changed: "+name)
    reused = {}
    if "Claude" in platforms:
        for study in gold:
            for old in lines(original/(study+".jsonl.gz")):
                if old["run"].startswith("claude-"):
                    reused["claude/medium/"+study+"/"+old["run"],old["id"]] = old
        require(len(reused) == 61360, "Original Claude medium coverage changed")
    runs = {}
    scope_example = {}
    cell_runs = defaultdict(list)
    answers = defaultdict(dict)
    item_sets = {}
    stats = defaultdict(Counter)
    for platform in platforms:
        entries = data(HERE/(platform.lower()+"-runs.json"))
        seen = set()
        for x in entries:
            key = (platform,x["model"],x["effort"],x["language"],x["study"],x["condition"],x["repetition"],x["wg"])
            require(key not in seen and x["run"] not in runs and x["platform"]==platform, "Duplicate run or condition")
            require(x["repetition"] in tuple(REPEATS), "Bad repetition")
            part = x["wg"] if x["study"]=="full667" else x["condition"]
            require(x["packetSha256"] == packets[x["study"]][x["language"]+"_"+part]["sha256"], "Run packet changed")
            require(x["effort"] in EFFORTS[platform] and x["model"] in MODELS[platform], "Model or effort outside the study")
            if (x["study"],x["wg"]) not in item_sets:
                item_sets[x["study"],x["wg"]] = {i for i,r in gold[x["study"]].items() if x["wg"] is None or r["wg"]==x["wg"]}
            require(x["assigned"] == len(item_sets[x["study"],x["wg"]]), "Incomplete run")
            runs[x["run"]] = x
            seen.add(key)
            cell_runs[key[:6]].append(x["run"])
        groups = [("full667","schema_only","RAN"+str(i)) for i in range(1,6)] + [
            ("matched50",c,None) for c in ("schema_only","schema_domains")]
        expected_grid = {(platform,m,e,lang,study,c,rep,wg) for m in MODELS[platform] for e in EFFORTS[platform]
                         for lang in ("sql","cypher") for study,c,wg in groups for rep in REPEATS}
        require(seen==expected_grid, platform+" schedule differs")
        for file in sorted(HERE.glob(platform.lower()+"-*.jsonl.gz")):
            for row in lines(file):
                rid, identifier = row["run"], row["id"]
                run = runs[rid]
                require(run["platform"]==platform and identifier not in answers[rid], "Duplicate or mismatched observation")
                item = gold[run["study"]][identifier]
                require((row["wg"],row["family"])==(item["wg"],item["family"]), "Wrong question")
                require(row["packetId"] == scorer.packet_id(item), "Question packet identifier changed")
                rows, query, status = row["rows"],row["query"],row["status"]
                if status=="missing":
                    require(rows is None and query is None, "Invalid missing observation")
                elif status=="execution_error":
                    require(rows is None and isinstance(query,str), "Invalid execution error")
                else:
                    require(status=="scored" and isinstance(rows,list) and isinstance(query,str), "Invalid scored observation")
                recorded = scorer.score(item["gold"],rows)["exact"]
                predicted = scorer.identity_rows(item,rows,kept)
                identity = scorer.score(scorer.identity_rows(item,item["gold"],kept),predicted)["exact"]
                require((recorded,identity)==(row["recordedExact"],row["identityExact"]), "Score differs: "+rid+" "+identifier)
                if (platform,run["model"],run["effort"],run["language"],run["study"],run["repetition"],identifier) == (
                        "Codex","gpt-6.2-sol","medium","sql","matched50","A","RAN1-full_chain-R1-1913654"):
                    scope_example[run["condition"]] = dict(run=rid, id=identifier, querySha256=prior.sha(query.encode()),
                                                          returnedRows=len(rows), identityExact=identity)
                if platform=="Claude" and run["effort"]=="medium":
                    original_row = reused.pop((rid,identifier))
                    query_sha = prior.sha(query.encode()) if query is not None else None
                    require((original_row["querySha256"],original_row["returnedIdentitySetSha256"],original_row["exact"]) ==
                            (query_sha,prior.fingerprint(scorer,item,rows,kept),identity), "Existing medium observation differs")
                answers[rid][identifier] = identity
                stats[rid].update({status:1,"assigned":1,"identityExact":identity,"recordedExact":recorded})
    require(not reused, "Original medium records missing")
    for rid,run in runs.items():
        require(answers[rid].keys()==item_sets[run["study"],run["wg"]], "Incomplete question inventory: "+rid)
    cells, measured, comparisons = [], {}, []
    for key,names in sorted(cell_runs.items()):
        platform,model,effort,lang,study,condition = key
        totals=Counter()
        exact_by_item=Counter()
        for rid in names:
            totals.update(stats[rid])
            exact_by_item.update(answers[rid])
        denominator = len(gold[study])*len(REPEATS)
        require(totals["assigned"]==denominator and len(exact_by_item)==len(gold[study]), "Invalid cell")
        record=dict(platform=platform,model=model,effort=effort,language=lang,study=study,condition=condition,
                    assigned=denominator,identityExact=totals["identityExact"],recordedExact=totals["recordedExact"],
                    exactAllTen=sum(n==10 for n in exact_by_item.values()),scored=totals["scored"],
                    executionError=totals["execution_error"],missing=totals["missing"])
        measured[key]=record
        cells.append(record)
    for key, gids in sorted(cell_runs.items()):
        if key[-2:] != ("matched50","schema_domains"):
            continue
        other=(*key[:-1],"schema_only")
        plus,base=measured[key],measured[other]
        by_rep={runs[r]["repetition"]:r for r in cell_runs[other]}
        paired=[]
        for name in gids:
            alternative=by_rep[runs[name]["repetition"]]
            if all(runs[r]["exposureComplete"] and not runs[r]["assemblyDeviation"]
                   and not runs[r].get("helperFlag", False) and stats[r]["missing"] == 0 for r in (name,alternative)):
                paired.append((name,alternative))
        comparisons.append(dict(platform=key[0],model=key[1],effort=key[2],language=key[3],
            assignedPerCondition=500,questions=50,changeInExact=plus["identityExact"]-base["identityExact"],
            changeInAllTen=plus["exactAllTen"]-base["exactAllTen"],conformingPairedRepetitions=len(paired),
            conformingChangeInExact=sum(stats[a]["identityExact"]-stats[b]["identityExact"] for a,b in paired)))
    full_changes = []
    for platform in platforms:
        for model in MODELS[platform]:
            for lang in ("sql","cypher"):
                for lower,higher in zip(EFFORTS[platform],EFFORTS[platform][1:]):
                    lo = measured[platform,model,lower,lang,"full667","schema_only"]
                    hi = measured[platform,model,higher,lang,"full667","schema_only"]
                    full_changes.append(dict(platform=platform, model=model, language=lang, lower=lower, higher=higher,
                                             assignedPerSetting=6670, changeInExact=hi["identityExact"]-lo["identityExact"]))
    if "Codex" in platforms:
        require({k:(v["returnedRows"],v["identityExact"]) for k,v in scope_example.items()}==
                {"schema_only":(0,0),"schema_domains":(17,1)}, "Scope example changed")
    return {"sessions":len(runs),"assigned":sum(r["assigned"] for r in runs.values()),"cells":cells,
            "valueDomainContrasts":comparisons,"adjacentFullContrasts":full_changes,"scopeExample":scope_example}


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--release",type=Path,default=HERE.parents[1])
    parser.add_argument("--write-summary",action="store_true")
    args=parser.parse_args()
    actual=build(args.release)
    path=HERE/"results.json"
    if args.write_summary:
        path.write_text(json.dumps(actual,ensure_ascii=False,indent=2)+"\n")
    else:
        require(actual==data(path), "Released result table differs from source observations")
    print(f"{actual['sessions']:,} sessions, {actual['assigned']:,} question assignments, {len(actual['valueDomainContrasts'])} value-domain comparisons verified.")
