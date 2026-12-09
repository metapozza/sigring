#!/usr/bin/env python3
"""Summarise data/table.csv (+ optional extended CSVs): for each word and k, where b_k(n) differs from p(n).

Writes Markdown to stdout. Everything printed is a finite statement about the verified range.
Usage: python3 scripts/summarize.py data/table.csv [data/extended_*.csv ...]
"""
import csv
import sys
from collections import defaultdict


def runs(ns):
    """Compress a sorted list of integers into 'a..b' ranges."""
    out, i = [], 0
    while i < len(ns):
        j = i
        while j + 1 < len(ns) and ns[j + 1] == ns[j] + 1:
            j += 1
        out.append(str(ns[i]) if i == j else f"{ns[i]}..{ns[j]}")
        i = j + 1
    return out


def main():
    table = sys.argv[1]
    rows = defaultdict(dict)  # word -> n -> (p, {k: b})
    kmax = 0
    with open(table) as fh:
        for r in csv.DictReader(fh):
            ks = {int(c[1:]): int(v) for c, v in r.items() if c.startswith("b") and c[1:].isdigit()}
            kmax = max(kmax, max(ks))
            rows[r["word"]][int(r["n"])] = (int(r["p"]), ks)
    ext = defaultdict(dict)
    for path in sys.argv[2:]:
        with open(path) as fh:
            for r in csv.DictReader(fh):
                if not r["p_theorem"]:
                    continue
                ks = {int(c[1:]): int(v) for c, v in r.items() if c.startswith("b") and c[1:].isdigit()}
                ext[r["word"]][int(r["n"])] = (int(r["p_theorem"]), ks)

    print("| word | k | verified n (exact table) | n where b_k(n) != p(n) | largest such n | extended check |")
    print("|---|---|---|---|---|---|")
    for word in rows:
        ns = sorted(rows[word])
        for k in range(1, kmax + 1):
            bad = [n for n in ns if rows[word][n][1][k] != rows[word][n][0]]
            if len(bad) > 12:
                shown = f"{len(bad)} values (" + ", ".join(runs(bad)[:3]) + ", ...)"
            else:
                shown = ", ".join(f"{n} (deficit {rows[word][n][0] - rows[word][n][1][k]})" for n in bad) or "none"
            e = ext.get(word, {})
            ek = [n for n in sorted(e) if k in e[n][1]]
            if ek:
                ebad = [n for n in ek if e[n][1][k] != e[n][0]]
                ext_s = f"{len(ek)} further n up to {ek[-1]}; differs at: " + (", ".join(f"{n} (deficit {e[n][0] - e[n][1][k]})" for n in ebad[:12]) or "none")
            else:
                ext_s = ""
            print(f"| {word} | {k} | 1..{ns[-1]} | {shown} | {bad[-1] if bad else '-'} | {ext_s} |")


if __name__ == "__main__":
    main()
