# Evaluate sigring

Three levels, from two minutes to a full reproduction. A free 30-day evaluation is allowed inside a company (see [COMMERCIAL.md](../COMMERCIAL.md)).

## 1. Your own data, one command (2 minutes)

```bash
pip install "sigring>=0.2" numpy          # or, from this repository: make wheel && pip install dist/*.whl
python -m sigring.eval --demo             # synthetic ticks with session gaps, no data needed
python -m sigring.eval --csv ticks.csv --col price:0.01 --col ts:time --depth 4 --window 64 --report report.md
python -m sigring.eval --npy increments.npy   # any (T, d) int64 array of increments
```

Column specs: `name:TICK` is a level column (price, mid) quantised exactly as round(value / TICK) from the decimal string; `name:time` turns epoch milliseconds or ISO timestamps into elapsed ms; `name:TICK:inc` is a column that is already an increment (signed size, order flow). Add `pip install pysiglib` to include pySigLib's SigStream and recompute in the comparison.

The report answers five questions on your data:

| # | Question | Compared with |
|---|---|---|
| 1 | How often is a float sliding signature wrong? | the same fused algorithm in IEEE double (`sigring.baselines.FusedF64`) |
| 2 | How many windows does sigring prove exact? | the guard at 64 and 128 bits |
| 3 | Do two correct implementations give the same bits? | two f64 kernels (Horner, naive); sigring's fingerprint |
| 3b | Is the log-signature right? | float log of the float state vs sigring's integer-first exact log |
| 4 | Are interval queries [i, j) right? | float prefix + inverse; pySigLib SigStream if installed |
| 5 | What does it cost per tick? | f64 fused; pySigLib recompute if installed |

It ends with a verdict. If floats are fine on your data and units, it says so. The report is a measurement on your data and machine, not a warranty.

### Example: gold ticks (Dukascopy 2024, first 1M quotes, N=4, W=64)

| # | Question | Float pipeline | sigring |
|---|---|---|---|
| 1 | Sliding windows wrong by more than 1e-6 | 61.55% (>100%: 25.98%) | 0 |
| 2 | Windows proven exact | none | 100% at 128 bits, 80.94% at 64 bits |
| 3 | Two correct implementations give different bits | 100% of windows | same fingerprint everywhere |
| 3b | Log-signature wrong by more than 1e-6 | 84.80% | 0 |
| 4 | Interval queries wrong by more than 1e-6 | prefix + inverse 52.85%; pySigLib 4.2 58.15% (95.29% up to 1,000 events) | 0, 11.4 µs, 14.7 B/event |
| 5 | ns per tick | f64 fused 214 | i64 192, i128 291 |

The same command on BTC perpetual quotes in whole price ticks finds the float sliding update accurate (row 1: 0%), but interval queries still wrong in 47-55% of cases. That is why the evaluation runs on your data: the answer depends on the data and the units.

## 2. Determinism across your machines (5 minutes)

Run the same command on two machines, operating systems or CPUs, for example a research laptop and a production server. The `fingerprint_i128` value in `--json` output must be identical. The f64 fingerprints usually are not identical across compilers, CPUs or kernels. For a compiled-language check, `cargo run --release --example det_hash -- 2 4 64 200000 50000 64` and the independent C port in `det/` must print lines present in `det/ref.txt`.

## 3. Full reproduction of the published study (hours)

```bash
cd bench/realdata
cargo build --release
python3 fetch_data.py --quick     # 1 day of BTC perp quotes, ~400 MB, Binance checksums verified
python3 fetch_data.py --all       # all 10 series used in the README, ~6 GB
xargs -L1 ./target/release/sigring-realdata-bench < jobs_m1.txt >> results/m1.jsonl   # every mode: bench/realdata/README.md
```

`fetch_data.py` fetches the same public files and converts them with the same deterministic converter (the BTC perpetual output was checked byte for byte against the published run). `export_npy.py` turns any converted series into an `.npy` for `python -m sigring.eval`.
