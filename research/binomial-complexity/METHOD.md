# Method and proofs

This document states the four facts the computation rests on and proves them. A result produced by `bcx` is a
theorem about the stated range of `n` exactly when these four facts hold and the code implements them. The tests in
`tests/` check each one independently, and `reference/verify.py` re-derives small cases without sharing any code.

Notation. `A = {0, ..., d-1}`. For words `u, x` over `A`, `binom(u, x)` is the number of occurrences of `x` as a
scattered subword (subsequence) of `u`. Two words `u, v` of the same length are *k-binomially equivalent*,
`u ~_k v`, if `binom(u, x) = binom(v, x)` for every `x` with `1 <= |x| <= k`. For an infinite word `w`, `p_w(n)` is
the number of its factors of length `n` and `b_w^(k)(n)` the number of `~_k` classes among them.

To a finite word `u = a_1 ... a_m` we attach the piecewise-linear path in `R^d` with increments `e_{a_1}, ..., e_{a_m}`
(the standard basis vectors), and its truncated signature `S(u) = exp(e_{a_1}) (x) ... (x) exp(e_{a_m})` in the
truncated tensor algebra. `sigring` stores the scaled state `t_r = r! * S_r` (levels `r = 1..K`) in the ring `Z/2^128`.

## Lemma 1 (signature levels <= k determine and are determined by the k-binomial vector)

For every word `x = x_1 ... x_r`,

    <S(u), x> = sum over weakly increasing (i_1 <= ... <= i_r) with a_{i_j} = x_j  of  1 / prod_t c_t!

where `c_t` is the number of indices equal to `t`. This is the expansion of the product of exponentials: factor `t`
contributes `e_{a_t}^{(x) c} / c!`, and only the letter `a_t` can be taken from it.

Group a weakly increasing index sequence by its distinct values `t_1 < ... < t_s` with multiplicities
`c_1, ..., c_s`. Since only one letter sits at each position, `x` must then have the form
`x = y_1^{c_1} y_2^{c_2} ... y_s^{c_s}` with `y = a_{t_1} ... a_{t_s}`, and conversely. Hence

    <S(u), x> = sum over decompositions x = y_1^{c_1} ... y_s^{c_s} (c_j >= 1)  of  binom(u, y) / prod_j c_j!.

The decomposition with all `c_j = 1` is `y = x` and contributes `binom(u, x)`. Every other decomposition has
`|y| < |x|`. Ordering words by length, the map from `(binom(u, y))_{1<=|y|<=k}` to `(<S(u), x>)_{1<=|x|<=k}` is
therefore given by a lower unitriangular matrix that does not depend on `u`, so it is invertible. Hence
`S_{<=k}(u) = S_{<=k}(v)` if and only if `u ~_k v`. Multiplying level `r` by `r!` keeps the map injective, so the
same holds for the scaled states `t_{<=k}`. (This is the one-hot case of Hoffman's exponential relating the shuffle
and quasi-shuffle algebras.)

Checked exhaustively in `tests/foundations.rs::lemma1_exhaustive` and `bcx validate`, against an independent dynamic
program for `binom`.

## Lemma 2 (the 128-bit state is the true integer state)

`sigring`'s guard theorem gives `|t_r| <= L1^r` for every entry, with `L1` the sum of the absolute values of the
increments in the window. For one-hot increments `L1 = n`. If `n^K < 2^127`, every entry of the true integer state lies
in `[-2^127, 2^127)`. Reduction `Z -> Z/2^128` is a ring homomorphism and the sliding update is an integer polynomial,
so the stored state is the true state. Two windows therefore have equal stored states if and only if they have equal
true states. Class identification is exact, with no hashing probability involved.
For `K = 5` the condition holds for `n < 2^25.4`, and for `K = 4` for `n < 3.6 * 10^9`. `bcx` asserts the guard on
every window it uses.

## Lemma 3 (generating all factors of a fixed point)

Let `sigma` be a morphism on a finite alphabet `B` with `sigma(b0)` starting with `b0` and `|sigma^j(b0)| -> infinity`,
let `X = sigma^omega(b0)` be its fixed point, let `tau: B -> A` be a coding and let `w = tau(X)`. Let `F_2` be the set
of length-2 factors of `X`. If `min_{c in B} |sigma^j(c)| >= n`, then

    Fact_n(w) = union over cd in F_2 of Fact_n( tau(sigma^j(cd)) ).

Proof. `X = sigma^j(X)` is the concatenation of the blocks `sigma^j(X_0), sigma^j(X_1), ...`, each of length `>= n`.
A window of length `n` therefore meets at most two consecutive blocks, so it is a factor of `sigma^j(X_i X_{i+1})`
with `X_i X_{i+1}` in `F_2`. This proves `⊆`. Conversely, if `cd` is in `F_2` then `cd` is a factor of `X`, so
`sigma^j(cd)` is a factor of `sigma^j(X) = X`. Applying `tau` preserves both inclusions.

The factor set is thus generated from finitely many finite words. No prefix is searched and no recurrence bound is
needed.

## Lemma 4 (computing F_2)

Assume `|sigma(b0)| >= 2`, which holds for every morphism used here. Then `F_2` is the smallest set `S` that contains
the length-2 factors of `sigma(b0)` and that, for each `cd` it contains, also contains every length-2 factor of
`sigma(cd)`.

Proof. `S ⊆ F_2`: `sigma(b0)` is a prefix of `X`, and `sigma` maps factors of `X` to factors of `X = sigma(X)`.
`F_2 ⊆ S`: strong induction on the position `p` of an occurrence of a 2-factor in `X`. Since `X = sigma(X)`, the
occurrence lies inside `sigma(X_q X_{q+1})` for some `q`. If `q = 0`, then `X_0 X_1` is a 2-factor of the prefix
`sigma(b0)`, so it is in `S`. If `q >= 1`, the block `sigma(X_q)` starts at position
`|sigma(X_0 ... X_{q-1})| >= |sigma(b0)| + (q - 1) >= q + 1`, so `p > q`. By induction the occurrence of
`X_q X_{q+1}` at position `q` is in `S`. In both cases the closure step puts the 2-factor at `p` into `S`.

## What a computed value certifies

For a given word, `n` and `k <= K`, `bcx table` builds the words of Lemma 3 with `F_2` from Lemma 4. It slides a
`sigring` window of length `n` over them with the guard of Lemma 2 asserted, and deduplicates factors exactly
(bit-packed, no hashing of content). It reports

* `p(n)`, the number of distinct factors (exact);
* `b_k(n)`, the number of distinct level-`<=k` states among them, equal to the number of `~_k` classes by Lemma 1;
* for small deficits, explicit witness pairs `u != v` with `u ~_k v`. These are re-checked by dynamic programming in
  the tests and in `reference/verify.py`.

`bcx classes` (the extended range) skips factor deduplication and counts distinct states over all windows of
Lemma 3. This is still exact for `b_k(n)`. There `p(n)` is taken from a published theorem
(`8n - 8` for Rudin–Shapiro, `n >= 8`; `4n` for regular paperfolding, `n >= 7`). Both formulas are also re-derived
exactly by `bcx table` for `n <= 2048` and by the tests.

## Independent checks

| check | where | independent of |
|---|---|---|
| Lemma 1 on all words of small length | `tests/foundations.rs`, `bcx validate` | — (DP vs sigring) |
| morphisms equal the arithmetic definitions (2^16 letters) | `tests/foundations.rs` | morphisms |
| Lemma 4 closure equals observed 2-factors | `tests/foundations.rs` | closure code |
| Lemma 3 factor set equals a long prefix's | `tests/foundations.rs` | Lemma 3 code |
| published theorems reproduced | `tests/published.rs` | — |
| p, b_k for small n, all witnesses | `reference/verify.py` | all Rust code and sigring |

Published results reproduced by the tests:

* Thue–Morse, `k = 1..5`, `n <= 300`. For `n >= 2^k`, `b(n) = 3*2^k - 3` if `2^k | n` and `3*2^k - 4` otherwise;
  for `n < 2^k`, `b = p` (Lejeune, Leroy, Rigo, *J. Combin. Theory Ser. A* 176, 2020).
* Sturmian (Fibonacci): `b_k(n) = n + 1` for `k >= 2` (Rigo, Salimov, *Theoret. Comput. Sci.* 2015).
* Tribonacci: `b_k(n) = 2n + 1` for `k >= 2` (Lejeune, Rigo, Rosenfeld).
* Factor complexities: Rudin–Shapiro `8n - 8` for `n >= 8`, regular paperfolding `4n` for `n >= 7` (Allouche).
