# Reproduce Figure 2

Figure 2 counts questions for which the retrieved context contains every field of every gold row. The script joins the two sets of 667 item records by question ID, checks the question and gold hashes, and recounts the 581 questions with nonempty gold answers. It compares these counts with the released route and dense-retrieval summaries before drawing each bar. [Per-item route data](../../responses/final/text_route_ceiling/items.jsonl) · [Route summary](../../responses/final/text_route_ceiling/ceiling.json) · [Per-item dense data](../../responses/final/dense_ceiling_by_k_items.jsonl) · [Dense summary](../../responses/final/dense_ceiling_by_k.json)

From the repository root, run the Python 3 standard-library script to write the TikZ figure, caption and accessibility description.

```sh
python3 studies/evidence_access_figure/make_figure.py > figure2.tex
```

To compare the output byte for byte with the figure labeled `fig:access` in a manuscript, supply its source path.

```sh
python3 studies/evidence_access_figure/make_figure.py --check-paper /path/to/main.tex > figure2.tex
```

Each dark bar ends at the smallest count for its access path. The pale extension reaches the largest. One identifier hop follows the document and pack numbers visible in the initial chunks. Matching by key covers 554 items at both body lengths. Also matching identifiers mentioned in text or metadata covers 573 with the first 1,500 body characters per chunk and 575 with full bodies. [Retrieval and coverage definitions](../../code/scripts/publication/paper/ongoing/vldb-2027-experiment-analysis-benchmark/measure_text_route_ceiling.py)
