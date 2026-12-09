# k-binomial complexity of morphic words, computed exactly with sigring

This folder is **MIT-licensed** (see `LICENSE`). The rest of the repository keeps its own licence.

Two words are *k-binomially equivalent* if every word of length at most `k` occurs in both as a scattered subword
the same number of times. The *k-binomial complexity* `b_k(n)` of an infinite word counts the equivalence classes
among its factors of length `n`. This folder computes `b_k(n)`, the factor complexity `p(n)` and explicit witness
pairs exactly, for Thue–Morse, period-doubling, Rudin–Shapiro, regular paperfolding, Fibonacci and Tribonacci.

How `sigring` enters: for a word read as a path of one-hot steps, the level-`<=k` signature determines and is
determined by the k-binomial vector (Lemma 1 in `METHOD.md`). `sigring` maintains that state exactly for a sliding
window at a cost independent of `n`. Its overflow guard certifies that the 128-bit state is the true integer vector,
so equal states mean equal classes, with no probabilistic hashing. The factors themselves are generated exactly from
the morphism (Lemma 3), not sampled from a prefix.

* `METHOD.md`: the four lemmas the computation relies on, with proofs, and the list of independent checks.
* `CONJECTURES.md`: verified ranges, witnesses and the resulting conjectures.
* `data/`: all results (`table.csv`, `witnesses.csv`, `extended_*.csv`, `summary.md`) and `SHA256SUMS`.

## Reproduce

    make test        # lemmas, published theorems, witnesses (cargo test)
    make small       # quick end-to-end run plus the independent Python check
    make reproduce   # regenerate data/ (about 15 minutes on 2 cores)
    make verify      # independent Python re-derivation and checksums

Requirements: Rust (stable), Python 3.9+ (standard library only).

## Layout

    src/lib.rs            words (morphisms), coverage (Lemmas 3-4), exact classes, witnesses
    src/bin/bcx.rs        CLI: table | classes | validate
    tests/published.rs    published theorems reproduced (Thue–Morse k<=5, Sturmian, Tribonacci, p(n) formulas)
    tests/foundations.rs  Lemma 1 exhaustive, morphisms vs direct definitions, coverage, witnesses by DP
    reference/verify.py   independent re-derivation (no sigring, no morphisms, plain DP)
    scripts/summarize.py  data/summary.md
