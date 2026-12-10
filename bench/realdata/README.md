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

The data are not redistributed here. `fetch_data.py --all` downloads and converts all of them (Binance files checked against Binance's SHA-256 checksums). The converter is deterministic; the BTC perpetual file it produces was checked byte for byte against the one used here. `export_npy.py` turns a series into increments for `python -m sigring.eval --npy`.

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

## Do float errors change decisions under the literature's normalisations? (`m7b_norm.py`, `M7b_normalisations.png`)

Setup:
- The same windows (N=4, W=256, about 200,000 samples per series) with exact and with f64-fused features.
- Six feature pipelines: raw z-score, log-signature z-score, path-length scaling (level m / L1^m), log-signature with path-length scaling, the Chevyrev-Oberhauser tensor normalisation (psi with C=4, a=1), and per-window shape.
- Two models (ridge, gradient boosting), fitted on the first 60% with exact features.
- Metric: the share of strong-signal trades (|prediction| above the 90th percentile) that change on the last 40%.

| Series | raw z | log-sig z | path-length | log-sig path-length | tensor norm | shape |
|---|---|---|---|---|---|---|
| Gold 2024 (price, time), ridge / GBM | 0 / 8% | 0 / 24% | 67% / 25% | 25% / 44% | 72% / 77% | 56% / 65% |
| BTC spot (price, flow), ridge / GBM | 0 / <1% | 0 / <1% | 41% / 5% | 54% / 8% | 41% / 11% | 44% / 8% |
| ETH perp (price, flow), ridge / GBM | 0 / <1% | 0 / <1% | 0 / 22% | 0 / <1% | 5% / 2% | <1% / 1% |
| BTC perp, ETH spot, AMZN | about 0 | about 0 | about 0 | about 0 | about 0 | about 0 |

The float errors matter wherever the standard signature normalisations meet heavy-tailed increments. In those cases the information coefficient can collapse: BTC spot path-length IC fell from 0.47 to 0.10, and ETH spot path-length from 0.15 to 0.0006. They do not matter for z-scored raw or log-signature features on most series. This measures disagreement between pipelines, not tradable alpha.

## Compact interval store (`m9`, `results/m9.jsonl`)

30M events per series, 5,000 random intervals (log-uniform lengths), N=4. Every query is compared with `CheckpointPrefixStore<i128>` and gives 0 mismatches.

| Series | Store | Bytes per event | Query p50 / p99 |
|---|---|---|---|
| BTC spot (price, time) | CheckpointPrefixStore<i128>, k=64 | 39.5 | 4.5 / 14.0 µs |
| BTC spot (price, time) | Compact, 64/64 | 13.7 | 6.0 / 27.2 µs |
| BTC spot (price, time) | Compact, 64/256 | 8.1 | 9.9 / 39.7 µs |
| BTC perp (price, time) | CheckpointPrefixStore<i128>, k=64 | 39.5 | 8.8 / 26.0 µs |
| BTC perp (price, time) | Compact, 64/64 | 13.6 | 6.5 / 15.7 µs |
| Gold 2024 (price, time) | Compact, 64/64 | 14.6 | 19.0 / 49.1 µs (base 17.5 / 56.5) |
| BTC spot (price, flow), d=3 | Compact, 64/64 | 48.6 | 25.2 / 57.7 µs (base 70.0 B, 39.7 / 99.7 µs) |

Sparser 128-bit checkpoints (1,024-8,192) go down to 3-7 bytes per event, but the median query climbs to 20-1,000 µs, because 60-70% of long random intervals need 128 bits.

## Prototype: exact signature index inside DuckDB (`duckdb_index.py`, `results/duckdb_*`)

`sig_exact(symbol, t0, t1)` is a SQL function backed by one sigring `IntervalStore` per symbol. It is compared with `sig_recompute(...)`, which fetches the trades of the range and recomputes them with pySigLib. Data: 18M Binance spot trades (3M per pair), path (price ticks, ms), N=4.

| Query | sigring index | fetch + pySigLib |
|---|---|---|
| one signature per 1-minute bar (29,683 bars, avg 606 trades) | 18.0 µs per bar | 56.4 µs per bar |
| 2,000 random ranges, 1 s to 1 day (median 2,605 trades, max 2.67M) | 18.0 µs per query | 4,335 µs per query |

- **Accuracy:** recompute agrees with the exact index to 4e-15.
- **Index cost:** 247 MB (13.7 bytes per trade, `CompactIntervalStore`), built in 1.6 s. The first version used `CheckpointPrefixStore` and took 711 MB.
- **Limits:** this is a Python UDF prototype, not a native DuckDB extension. A single query pays about 0.5 ms of DuckDB call overhead (`DuckDB_exact_index.png`).

## Rings tried (BTC spot (price, flow), d=3, N=4, W=256, mean ns per tick; `results/m2_rings.jsonl`)

| i64 | i128 | Goldilocks (0.2.0 fast reduction) | Mersenne 2^61-1 | two-prime CRT (~124 bits) | f64 fused |
|---|---|---|---|---|---|
| 451 | 845 | 1,179 | 1,557 | 2,178 | 490 |

The CRT ring was meant to give about 126 bits of headroom at i64 speed. It is exact but slower than i128 here, so it is not shipped; the code is in `rejected/crt_rings.rs`.

## Reproduce

```bash
cargo build --release
python3 fetch_data.py --all     # downloads (checksums verified) and converts every series below; or convert by hand:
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

## pySigLib 4.2 SigStream interval queries

`pysiglib_sigstream_check.py` compares pySigLib 4.2.0 `SigStream` (stored f64 prefix signatures and their inverses,
interval = inverse prefix x prefix via Chen's identity) with sigring's exact `IntervalStore`, d=2, N=4, 2,000 random
intervals per series (log-uniform length), relative max-abs error per query. Results in `results/pysiglib_sigstream.jsonl`.

| series | points | queries wrong > 1e-6 | same, intervals <= 1,000 events | worst relative error | median query (pySigLib / sigring) |
|---|---|---|---|---|---|
| BTCUSDT perp mid | 300,001 | 52.7% | 93.8% | 4.3e9 | 24.8 / 6.1 us |
| XAUUSD 2024 mid | 300,001 | 57.1% | 95.3% | 1.5e9 | 25.4 / 11.9 us |
| AMZN LOBSTER mid | 155,935 | 43.2% | 86.1% | 1.9e14 | 25.2 / 9.3 us |

sigring memory for these stores: 2.2-4.4 MB; pySigLib keeps two dense f64 tensors per point (about 75-144 MB here).
