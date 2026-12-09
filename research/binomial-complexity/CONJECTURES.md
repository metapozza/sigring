# Results and conjectures

Everything below is produced by `make reproduce` and recorded in `data/` (checksums in `data/SHA256SUMS`).
Each **verified** statement is a theorem for the stated finite range, by the argument in `METHOD.md`. Each
**conjecture** extends a verified statement to all `n`. None of the conjectures is proved here.

Notation: `p(n)` is the factor complexity and `b_k(n)` the k-binomial complexity (see `METHOD.md`).

## Rudin–Shapiro word `r = 0001001000011101...` (`r_i` = parity of the number of `11` blocks in binary `i`)

`p(n) = 8n - 8` for `n >= 8` (Allouche; re-derived here for `n <= 2048`).

**Verified.** For every `8 <= n <= 4096`, and for `n` in `{16383, ..., 16385, 65535, ..., 65537}`:

* `b_4(n) = p(n)`;
* `b_3(n) = p(n)`, except `b_3(12) = p(12) - 1` and `b_3(4^j) = p(4^j) - 2` for `j = 3, ..., 8`
  (`n = 64, 256, 1024, 4096, 16384, 65536`).
  Every power of 4 in the range from 64 up is an exception; 16 is not, and neither are the odd powers of 2.

Exact computation (factor-level deduplication, witnesses) covers `n <= 2048`. Beyond that, `bcx classes` counts
classes exactly and compares them with the theorem `p(n) = 8n - 8`.

**Witnesses** (`data/witnesses.csv`, each re-checked by dynamic programming):

* `n = 12`: `010111000101 ~_3 101000111010`. The second word is both the complement and the reversal of the first.
* `n = 64, 256, 1024`: exactly two pairs of distinct 3-binomially equivalent factors. In every pair the two words
  differ in exactly `n/2` positions. Neither word is the complement, reversal or reverse-complement of the other.

**Conjecture R1.** `b_4(n) = 8n - 8` for all `n >= 8`. The 4-binomial complexity of the Rudin–Shapiro word equals its
factor complexity.

**Conjecture R2.** For `n >= 8`: `b_3(n) = 8n - 8`, except `b_3(12) = 87` and `b_3(4^j) = 8*4^j - 10` for all `j >= 3`.

## Regular paperfolding word `0010011000110110...`

`p(n) = 4n` for `n >= 7` (Allouche 1992; re-derived here for `n <= 2048`).

**Verified.** `b_4(n) = p(n)` for every `1 <= n <= 4096` and for `n` in `{16383, ..., 16385, 65535, ..., 65537}`.
`b_3(n) < p(n)` for 1810 of the `n <= 2048`.

**Conjecture P1.** `b_4(n) = p(n)` for all `n`: the 4-binomial complexity of the regular paperfolding word equals its
factor complexity, and 4 is the least such `k`.

## Period-doubling word `0100010101000100...`

**Verified.** `b_4(n) = p(n)` for every `1 <= n <= 2048`. `b_3(n) < p(n)` for 2008 of these `n`.

**Conjecture D1.** `b_4(n) = p(n)` for all `n`, and 4 is the least such `k`.

## Context

Words whose k-binomial complexity coincides with the factor complexity for a small `k` are studied in
*New examples of words for which binomial complexities and subword complexity coincide* (arXiv:2509.11172).
There the known examples are Sturmian-like (Sturmian, Tribonacci, Arnoux–Rauzy, billiard words and colorings).
R1, P1 and D1 would add three classical 2-automatic words that collapse at `k = 4`.

## Status of novelty

A literature search (December 2026) found no published value of the k-binomial complexity, for `k >= 2`, of the
Rudin–Shapiro, regular paperfolding or period-doubling words. That is absence of evidence. Before these are stated as
new, a specialist should confirm them.

## Reproduce

    make test && make reproduce && make verify
