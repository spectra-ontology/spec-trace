"""Rebuild the manuscript's literal-field coverage figure from the released item records."""
import argparse
import json
from pathlib import Path
import re
import sys


PATHS = {
    "BM25": ("bm25_8x1500", "bm25_12x4000"),
    "Rank fusion": ("rrf_8x1500", "rrf_12x4000"),
    "ID lookup": ("idkey_1500", "idkey_full", "idany_1500", "idany_full"),
    "ID lookup + hop": ("hopkey_1500", "hopkey_full", "hopany_1500", "hopany_full"),
}


def check(condition, message):
    if not condition:
        raise ValueError(message)


def read_items(path):
    items = {}
    with path.open(encoding="utf-8") as stream:
        for line in stream:
            item = json.loads(line)
            key = item["id"]
            check(key not in items, f"Duplicate item {key} in {path}")
            items[key] = item
    return items


def summary(path, answerable, empty):
    groups = json.loads(path.read_text(encoding="utf-8"))["groups"]
    total, = [g for g in groups if (g["by"], g["value"]) == ("total", "all")]
    check((total["n"], total["emptyGold"]) == (answerable, empty), f"Denominator differs in {path}")
    return total


def covers(item, observation):
    rows = observation["rows"]
    check(len(rows) == item["goldRows"], f"Wrong number of gold rows for {item['id']}")
    check(set(rows) <= {"chunk", "document", "documents", "missing"}, f"Unknown row status for {item['id']}")
    return bool(rows) and "missing" not in rows


def coverage(root):
    data = root / "responses" / "final"
    items = read_items(data / "text_route_ceiling" / "items.jsonl")
    dense = read_items(data / "dense_ceiling_by_k_items.jsonl")
    check(items.keys() == dense.keys(), "Route and dense studies have different item IDs")
    for key, item in items.items():
        for field in ("goldRows", "goldSha256", "questionSha256", "fields"):
            check(item[field] == dense[key][field], f"Different {field} for {key}")
    n = sum(item["goldRows"] > 0 for item in items.values())
    empty = len(items) - n
    check((n, empty) == (581, 86), "Expected the released 667-item workload")
    route_totals = summary(data / "text_route_ceiling" / "ceiling.json", n, empty)["routes"]
    dense_totals = summary(data / "dense_ceiling_by_k.json", n, empty)["byK"]
    counts = {}
    for routes in PATHS.values():
        for route in routes:
            counts[route] = sum(covers(item, item["routes"][route]) for item in items.values())
            check(counts[route] == route_totals[route]["allRows"], f"Summary differs for {route}")
    for k in ("8", "256"):
        counts[k] = sum(covers(item, item["byK"][k]["meta"]) for item in dense.values())
        check(counts[k] == dense_totals[k]["meta"]["allRows"], f"Dense summary differs at {k} chunks")
    check(counts["8"] == route_totals["dense_8x1500"]["allRows"], "Eight-chunk studies disagree")
    return n, counts


def render(n, counts):
    rows = [("Dense (8 chunks)", counts["8"], counts["8"]), ("Dense (256)", counts["256"], counts["256"])]
    for label, routes in PATHS.items():
        values = [counts[route] for route in routes]
        rows.append((label, min(values), max(values)))
    lines = [
        r"\begin{figure}[t]",
        r"\centering",
        r"\begin{tikzpicture}[font=\fontsize{8}{10}\selectfont]",
        r"\node[anchor=south east, inner sep=0pt, font=\fontsize{8}{10}\selectfont\bfseries] at (-0.18,0.46) {Access path};",
        r"\node[anchor=south, inner sep=0pt, font=\fontsize{8}{10}\selectfont] at (2.20,0.46) {All gold fields present};",
        r"\node[anchor=south east, inner sep=0pt, font=\fontsize{8}{10}\selectfont\bfseries] at (5.72,0.46) {Count};",
    ]
    scale = 4.4 / n
    for i, (name, lo, hi) in enumerate(rows):
        y = -i * 0.52
        left = f"{lo * scale:.3f}"
        low, high = f"{y - 0.11:.2f}", f"{y + 0.11:.2f}"
        lines.append(rf"\node[anchor=east, inner sep=0pt] at (-0.18,{y:.2f}) {{{name}}};")
        if hi > lo:
            lines.append(rf"\fill[SpineFill, draw=SpineStroke, line width=0.4pt] ({left},{low}) rectangle ({hi * scale:.3f},{high});")
        lines.append(rf"\fill[SpineStroke] (0,{low}) rectangle ({left},{high});")
        count_label = str(lo) if lo == hi else f"{lo}--{hi}"
        lines.append(rf"\node[anchor=east, inner sep=0pt] at (5.72,{y:.2f}) {{{count_label}}};")
    lines.extend([
        r"\draw[black!60, line width=0.4pt] (0,0.27) -- (0,-2.90) -- (4.400,-2.90);",
        r"\draw[black!45, densely dashed, line width=0.4pt] (4.400,0.27) -- (4.400,-2.90);",
        rf"\foreach \v in {{0,200,400,{n}}} \draw[black!60, line width=0.4pt] (\v*{scale:.6f},-2.90) -- ++(0,-0.07) node[below, inner sep=2pt] {{\v}};",
        r"\node[anchor=north, inner sep=0pt] at (2.20,-3.39) {Answerable items};",
        r"\end{tikzpicture}",
        rf"\caption{{Literal field coverage on {n} answerable items. An item counts",
        "when its context contains every gold field string. Solid bars show minima",
        "and pale extensions reach maxima across retrieval settings. ID lookup",
        "matches the question's identifiers by key or also by mention. The hop",
        "follows identifiers found in those chunks once.}",
    ])
    check(counts["hopkey_1500"] == counts["hopkey_full"], "The two key-only bars have different coverage")
    lines.append(
        rf"\Description{{Horizontal bars for six access paths. Dense retrieval contains {counts['8']} item at eight "
        f"chunks and {counts['256']} at 256; BM25 contains {rows[2][1]} to {rows[2][2]}; rank fusion of the two "
        f"{rows[3][1]} to {rows[3][2]}; the chunks of the question's identifiers {rows[4][1]} to {rows[4][2]}; "
        f"following the identifiers seen there once more covers {counts['hopkey_full']} by key and {counts['hopany_1500']} "
        f"to {counts['hopany_full']} when chunk text and metadata are also searched. All counts are out of {n} answerable items.}}"
    )
    return "\n".join(lines + [r"\label{fig:access}", r"\end{figure}", ""]).encode("utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[2], help="public repository root")
    parser.add_argument("--check-paper", type=Path, metavar="MAIN.TEX", help="require a byte-identical Figure 2 in this manuscript")
    args = parser.parse_args()
    try:
        fragment = render(*coverage(args.root))
        if args.check_paper:
            blocks = re.findall(rb"\\begin\{figure\}.*?\\end\{figure\}(?:\r?\n)?", args.check_paper.read_bytes(), re.DOTALL)
            matches = [block for block in blocks if b"\\label{fig:access}" in block]
            check(matches == [fragment], "Generated figure differs from the manuscript block labeled fig:access")
    except (OSError, ValueError, KeyError) as exc:
        parser.exit(1, f"{parser.prog}: {exc}\n")
    sys.stdout.buffer.write(fragment)


if __name__ == "__main__":
    main()
