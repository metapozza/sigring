# Changelog

## Unreleased

- bench/forward/consequences.py: false alarms of a sequential test on sliding-window features, signature MMD between samples of the same law, level-4 link invariants inside large excursions, float32 log-signatures on ordinary walks.

## 0.2.0

- Evaluation kit: `python -m sigring.eval` compares sigring with float pipelines on the user's own data (CSV with exact decimal quantisation, `.npy`, or `--demo`) and prints one report with a verdict.
- Python: `WindowSig.push_batch_checked` (readouts plus per-window `guard_ok` / `log_guard_ok`), `WindowSig.fingerprint` (cross-machine hash of every window state), float baselines `sigring.baselines.FusedF64` and `PrefixInverseF64` for side-by-side measurement.
- bench/realdata: `fetch_data.py` downloads (checksums verified) and converts every public input; `export_npy.py`; `hero.py` draws the README figure.
- Repository: README rewritten around the five measured advantages; details moved to `docs/TECHNICAL.md`, `docs/QUANT_GUIDE.md`, `docs/EVALUATE.md`; `Makefile` (`make test`, `make wheel`, `make eval`); licence types in `COMMERCIAL.md`.
- bench/forward: float failures in one-shot signatures (iisignature, pySigLib, plain f64 Chen) on out-and-back paths, expected signatures with shocks, small-step recovery and figure-8 motifs.
- bench/realdata: direct comparison with pySigLib 4.2.0 `SigStream` interval queries on real data (43-57% of queries wrong by more than 1e-6; 86-95% for intervals up to 1,000 events).
- New: `CompactIntervalStore`: 128-bit checkpoints every k increments, 64-bit dense checkpoints (the i64 truncation of the i128 state), varint-coded increments; intervals certified at 64 bits are answered in i64. On 30M real BTC trades (d=2, N=4) it uses 13.7 bytes per event (64/64) or 8.0 (64/256), against 39.5 for `CheckpointPrefixStore<i128>`, with equal or lower median latency at 64/64. Python's `IntervalStore` is backed by it (the `bits` argument is gone; certification is at 128 bits and `interval()` raises on uncertified intervals).
- Python: `WindowSig` readouts `logsig_expanded_exact`, `logsig_words_exact`, `logsig_brackets_exact` and `log_guard_ok()`; new `IntervalStore` (exact signatures of arbitrary intervals, backed by `CheckpointPrefixStore`, with `interval_guard_ok`). Example: `python/examples/interval_queries.py`.
- Faster `Goldilocks` multiplication (division-free reduction): 1.6-1.7x faster per tick on real data; tested against `%` on 200,000 random products and edge cases.
- `CheckpointPrefixStore` no longer holds a `RefCell` scratch, so it is `Send + Sync` (shareable across threads); queries allocate their own scratch.
- New: exact integer-first log-signature (`log_scaled_exact`, `SigRing::log_signature_expanded_exact`) with its own certificate (`SigRing::log_guard_ok`, `log_guard_factor`). The 0.1.2 f64 log (`log_signature_expanded`, unchanged) loses the Lie cancellations once entries exceed 2^53: on a real NASDAQ book (AMZN, LOBSTER sample) its relative error reached 7.5e5 on a (mid, time in µs) path at depth 4; coordinates that must be 0 came out as -2.8e14 on a synthetic path. The new function returns them exactly.
- New: `CheckpointPrefixStore` keeps a prefix state every `k` increments plus the raw increments; queries equal `PrefixStore` bit for bit. One AMZN day (d=3, N=4, i128): 302 MB dense vs 10.9 MB at k=64 (11.7 µs mean query).
- New: `Goldilocks` prime-field ring (p = 2^64 - 2^32 + 1); the existing kernel, `PrefixStore` and the exact log run in it unchanged.
- Changed: `guard_ok` / `interval_guard_ok` are now computed in exact integer arithmetic against `Ring::guard_limit()` (default `2^(BITS-1)`, `(p+1)/2` for a prime field). Results agree with the previous f64 check on all tested inputs; `Ring` gains a provided method, so existing implementations still compile.
- Tests: `tests/ext.rs` (9 tests).
- Benchmarks: `bench/realdata/` (see also `M7_decision_impact.png`: float errors do not change z-scored linear models but do change decisions with per-window or rank features; and `rejected/crt_rings.rs`: a two-prime CRT ring was exact but slower than i128, so it is not shipped) (real-data moat benchmarks on 198.8M events: exactness vs f64 fused, certificate coverage, determinism across compilers/FMA/wasm32, interval queries, log-signature vs pySigLib and iisignature, latency and memory vs recompute and two-stack). Not part of the published crate.

## 0.1.2
- Docs: new "For quant and systematic-trading use" README section (units, guard sizing table, checklist), contact block, absolute links so the crates.io page renders correctly.
- Examples: `examples/quant_gap.rs` (float vs exact on a stream with clock gaps), `python/examples/quant_ticks.py` (per-window guard, i64 vs i128).
- Project hygiene: `SECURITY.md`, `CONTRIBUTING.md`, issue templates, Python and examples jobs in CI.
- No change to the library code or results.

## 0.1.1
- README: install section, reproducible benchmark and determinism instructions (`bench/sigbench`, `det/`).
- Python: `WindowSig` reports module `sigring`; removed an unused import; wheel depends on `sigring = "0.1"`.
- Package no longer ships `det/`, `bench/` or CI files.
- No functional change to the Rust API or results.

## 0.1.0
First public release.
