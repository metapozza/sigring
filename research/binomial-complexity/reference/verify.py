#!/usr/bin/env python3
"""Independent reference check for data/table.csv and data/witnesses.csv.

Shares no code with the Rust pipeline and does not use sigring or the morphisms:
  * words come from their direct arithmetic definitions;
  * factors are read from a long prefix (2^18 letters);
  * k-binomial vectors are computed by plain dynamic programming on Python integers.

It recomputes p(n) and b_k(n) for small n and checks every witness pair.
Exit status is non-zero on any disagreement.

Usage: python3 reference/verify.py [--table data/table.csv] [--witnesses data/witnesses.csv]
                                   [--nmax 40] [--kmax 4] [--prefix-log2 18]
"""
import argparse
import csv
import sys
from itertools import product

# ---------------------------------------------------------------- words (direct definitions)


def thue_morse(L):
    return [bin(i).count("1") % 2 for i in range(L)]


def period_doubling(L):
    out = []
    for i in range(L):
        m, t = i + 1, 0
        while m % 2 == 0:
            m //= 2
            t += 1
        out.append(t % 2)
    return out


def rudin_shapiro(L):
    out = []
    for i in range(L):
        c, x = 0, i
        while x:
            if x & 3 == 3:
                c += 1
            x >>= 1
        out.append(c % 2)
    return out


def paperfolding(L):
    out = []
    for i in range(L):
        m = i + 1
        while m % 2 == 0:
            m //= 2
        out.append(1 if m % 4 == 3 else 0)
    return out


def fibonacci(L):
    a, b = "0", "01"
    while len(b) < L:
        a, b = b, b + a
    return [int(c) for c in b[:L]]


def tribonacci(L):
    a, b, c = "0", "01", "0102"
    while len(c) < L:
        a, b, c = b, c, c + b + a
    return [int(x) for x in c[:L]]


WORDS = {
    "thue-morse": (thue_morse, 2),
    "period-doubling": (period_doubling, 2),
    "rudin-shapiro": (rudin_shapiro, 2),
    "paperfolding": (paperfolding, 2),
    "fibonacci": (fibonacci, 2),
    "tribonacci": (tribonacci, 3),
}

# ---------------------------------------------------------------- binomial coefficients of words


def binomial_vector(u, d, k):
    """Counts of every word x with 1 <= |x| <= k as a scattered subword of u, in a fixed order."""
    counts = {(): 1}
    for a in u:
        # extend longer words first so each occurrence of `a` is used once per subword
        for x in sorted(counts, key=len, reverse=True):
            if len(x) < k:
                y = x + (a,)
                counts[y] = counts.get(y, 0) + counts[x]
    return tuple(counts.get(x, 0) for L in range(1, k + 1) for x in product(range(d), repeat=L))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--table", default="data/table.csv")
    ap.add_argument("--witnesses", default="data/witnesses.csv")
    ap.add_argument("--nmax", type=int, default=40)
    ap.add_argument("--kmax", type=int, default=4)
    ap.add_argument("--prefix-log2", type=int, default=18)
    a = ap.parse_args()

    L = 1 << a.prefix_log2
    prefixes = {name: (f(L), d) for name, (f, d) in WORDS.items()}
    errors = 0
    checked = 0

    rows = {}
    with open(a.table) as fh:
        for r in csv.DictReader(fh):
            rows[(r["word"], int(r["n"]))] = r

    for name, (w, d) in prefixes.items():
        nmax = a.nmax if d == 2 else a.nmax // 2
        for n in range(1, nmax + 1):
            if (name, n) not in rows:
                continue
            facs = {tuple(w[i:i + n]) for i in range(L - n + 1)}
            vecs = {f: binomial_vector(f, d, a.kmax) for f in facs}
            r = rows[(name, n)]
            if int(r["p"]) != len(facs):
                print(f"MISMATCH p {name} n={n}: table {r['p']} reference {len(facs)}")
                errors += 1
            for k in range(1, a.kmax + 1):
                ln = sum(d ** m for m in range(1, k + 1))
                bk = len({v[:ln] for v in vecs.values()})
                if int(r[f"b{k}"]) != bk:
                    print(f"MISMATCH b{k} {name} n={n}: table {r[f'b{k}']} reference {bk}")
                    errors += 1
                checked += 1
    print(f"table: {checked} (word, n, k) values re-derived independently, {errors} mismatches")

    werr = 0
    nw = 0
    pref_str = {name: "".join(map(str, w)) for name, (w, d) in prefixes.items()}
    with open(a.witnesses) as fh:
        for r in csv.DictReader(fh):
            name, n, k, u, v = r["word"], int(r["n"]), int(r["k"]), r["u"], r["v"]
            d = WORDS[name][1]
            uu, vv = [int(c) for c in u], [int(c) for c in v]
            ok = (u != v and len(u) == n == len(v)
                  and binomial_vector(uu, d, k) == binomial_vector(vv, d, k)
                  and u in pref_str[name] and v in pref_str[name])
            if not ok:
                print(f"BAD WITNESS {name} n={n} k={k}")
                werr += 1
            nw += 1
    print(f"witnesses: {nw} checked (distinct, k-binomially equivalent, both factors of the word), {werr} bad")
    sys.exit(1 if errors or werr else 0)


if __name__ == "__main__":
    main()
