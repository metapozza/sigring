# Real-data benchmarks

These benchmarks compare sigring with the alternatives a quant would use today, on 198.8 million real market events (2.385 billion sliding windows). Every number below comes from the files in `results/`, and every figure in `figs/` is generated from them by `plots.py`.

## Data

| Series | Events used | Period | Source |
|---|---|---|---|
| BTC spot trades | 30,000,000 of 60.6 M | 2026-11-30 .. 2026-12-06 | [Binance Vision](https://data.binance.vision) spot `trades` |
| ETH / SOL / XRP / DOGE / BNB spot trades | 29.0 M / 8.4 M / 5.5 M / 3.5 M / 6.0 M | same week | Binance Vision spot `trades` |
| BTC / ETH perpetual best bid/ask | 30,000,000 each (of 39.0 M / 38.1 M) | 2024-03-01 | Binance Vision USD-M `bookTicker` |
| Gold XAUUSD bid/ask ticks | 56,217,144 | all of 2024 | Dukascopy, via [Touhid-HZ/xauusd-tick-data-2024](https://github.com/Touhid-HZ/xauusd-tick-data-2024) |
| AMZN 5-level book | 155,934 | 2012-06-21 | LOBSTER sample, via [ryaniamfs/HFT-in-a-Limit-Order-Book](https://github.com/ryaniamfs/HFT-in-a-Limit-Order-Book) |

The data are not redistributed here. The 44 Binance files were checked against their official SHA-256 checksums.

`src/bin/convert.rs` parses every price and quantity from its decimal string straight to an integer, with no floating point involved. Ticks and lots are the gcd of the values in each series. Each series gives two paths:

- **(price, time)**, d = 2: change in mid or trade price, and elapsed time in ms.
- **(price, flow)**, d = 3: (Δmid, Δbid size, Δask size) for quotes, and (Δprice, signed size, Δt) for trades.

## Results

| Moat | Alternative | Result on real data | Figure |
|---|---|---|---|
| Exactness | f64 fused update: same Horner kernel, same speed | f64 wrong by more than 1e-6 in 25.7% of 2,385,059,664 windows (35% at depth 4), and by more than 100% in 4.25%. Gold 2024, N=4, W=64: wrong in 99.3% of windows. sigring: 0 error. | `M1_float_failure_heatmap.png`, `M1_error_ccdf.png`, `M1_error_over_time.png` |
| Certificate | none: float errors are silent | The i128 guard certifies all 2,385,059,664 windows. 64-bit rings (i64, Goldilocks) certify 78.6%, a 68-bit budget 84.4%. | `M4_certificate_coverage.png` |
| Determinism | the same algorithm in IEEE double | Integer state hash identical across 10 builds (gcc/clang -O0..-O3, -ffast-math, -march=native with FMA, wasm32 in node) and the Rust kernels, on 1M real increments per series. Double: different results under FMA in 3 of 4 series. Two correct f64 kernels disagree bitwise in 99.99% of BTC spot windows, by up to 76%. | `M3_determinism_builds.png` |
| Interval queries | float prefix + inverse (Signatory style); float recompute | Prefix + inverse is wrong (>1e-6) on 42-63% of 3,000 random queries per series, and on 83-99% of queries up to 1,000 events. Recompute is accurate but linear: about 20 ms at 200k events. `CheckpointPrefixStore`: exact, 6-31 µs median at any length, 118 MB vs 720 MB for 3M events. | `M5_interval_queries.png` |
| Log-signature | pySigLib `log_sig` (method 0), iisignature `logsig('X')`, sigring 0.1.2 f64 log | On BTC perpetual (price, time) the float libraries miss level 4 by more than 1e-6 in 33-34% of windows, by up to 16-23%. On the other series they stay within 1e-15..1e-3. Exact integer log: 0 error. | `M6_logsig_accuracy.png` |
| Cost and memory | f64 recompute per window; f64 two-stack (SWAG) | sigring cost per tick does not depend on W. Recompute is 27-520x slower. Two-stack has 99.9th-percentile spikes up to 57 µs and uses up to 74x the memory (1.9 MB vs 27 KB). | `M2_latency_memory_*.png` |
| Decisions (does it matter?) | the same ridge model on f64-fused features | With global z-scored features: no change at all (0 sign flips on 400,000 samples per series). With per-window (scale-invariant) features: 59% of strong-signal trades differ on gold and 43% on BTC spot flow; gold IC 0.046 -> 0.0007. With rank features: ETH perp IC -0.013. Other series: negligible. Disagreement, not tradable alpha (no costs, bid-ask bounce included). | `M7_decision_impact.png` |
| Where sigring does not win | f64 fused | Mean speed: i64 1.0-1.7x, i128 1.2-4x, Goldilocks (unoptimised reduction) 2-5x. i128 99.9th-percentile latency 13-16 µs on d=3. | `M8_scaling_dimension.png` |

**Error metric:** scale-relative, i.e. the worst entry error divided by the largest exact entry of the window. The reference is the exact i128 state wherever its guard certifies it.

**Timings:** one core of an otherwise idle 2-core 2.3 GHz Xeon sandbox. The time per tick includes push, pop and reading the state. Treat absolute numbers as indicative (±25%).

## Prototype: exact signature index inside DuckDB (`duckdb_index.py`, `results/duckdb_*`)

`sig_exact(symbol, t0, t1)` is a SQL function backed by one sigring `IntervalStore` per symbol. It is compared with `sig_recompute(...)`, which fetches the trades of the range and recomputes them with pySigLib. Data: 18M Binance spot trades (3M per pair), path (price ticks, ms), N=4.

| Query | sigring index | fetch + pySigLib |
|---|---|---|
| one signature per 1-minute bar (29,683 bars, avg 606 trades) | 15.0 µs per bar | 54.4 µs per bar |
| 2,000 random ranges, 1 s to 1 day (median 2,605 trades, max 2.67M) | 15.1 µs per query | 4,231 µs per query |

- **Accuracy:** recompute agrees with the exact index to 4e-15.
- **Index cost:** 711 MB, built in 1.9 s. That is about 40 bytes per trade, more than the raw columns; it can be compressed.
- **Limits:** this is a Python UDF prototype, not a native DuckDB extension. A single query pays about 0.5 ms of DuckDB call overhead (`DuckDB_exact_index.png`).

## Rings tried (BTC spot (price, flow), d=3, N=4, W=256, mean ns per tick; `results/m2_rings.jsonl`)

| i64 | i128 | Goldilocks (0.2.0 fast reduction) | Mersenne 2^61-1 | two-prime CRT (~124 bits) | f64 fused |
|---|---|---|---|---|---|
| 451 | 845 | 1,179 | 1,557 | 2,178 | 490 |

The CRT ring was meant to give about 126 bits of headroom at i64 speed. It is exact but slower than i128 here, so it is not shipped; the code is in `rejected/crt_rings.rs`.

## Reproduce

```bash
cargo build --release
# convert (examples; files from data.binance.vision and the two GitHub repos above)
./target/release/convert trades btcusdt_spot_t BTCUSDT-trades-2026-1*.zip     # writes data/btcusdt_spot_t.{bin,json}
./target/release/convert bookticker btcusdt_perp_q BTCUSDT-bookTicker-2024-03-01.zip
./target/release/convert gold xauusd_2024_q data/tick/XAUUSD_2024_w*.csv.gz
# experiments (one line of jobs_*.txt per run)
xargs -L1 ./target/release/sigring-realdata-bench < jobs_m1.txt >> results/m1.jsonl
xargs -L1 ./target/release/sigring-realdata-bench < jobs_m2.txt >> results/m2.jsonl
./target/release/sigring-realdata-bench m5 btcusdt_perp_q mt 4 3000000 3000
./target/release/sigring-realdata-bench m6 btcusdt_perp_q mt 4 256 3000000 2000 && python3 m6_compare.py
# determinism: export increments, build det/det_real.c with several compilers and for wasm32
./target/release/sigring-realdata-bench export btcusdt_spot_t fl 1000000 det/inc.bin
gcc -O3 -march=native det/det_real.c -o det/bin_gcc && det/bin_gcc det/inc.bin 3 4 256 1000000
clang --target=wasm32 -O3 -DWASM -nostdlib -Wl,--no-entry -Wl,--export-all -o det/det_real.wasm det/det_real.c && node det/run_wasm.js det/inc.bin 3 4 256 1000000
python3 plots.py
```

## Limits

- One NASDAQ day only (AMZN, 2012). LOBSTER samples now require accepting terms before download.
- Crypto spot covers a single week, and the perpetual quotes a single day.
- Timings come from one sandbox. Determinism was checked on x86-64 and wasm32 here; the cross-architecture results for 0.1.2 are in `det/README.md`.
- These are feature-computation benchmarks only. They make no claim about trading performance.
