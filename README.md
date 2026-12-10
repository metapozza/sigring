# sigring

**Exact sliding-window path signatures. Zero error, a proof of exactness for every window, the same bits on every machine, at float speed.**

Float signature pipelines silently return wrong features on real market data: the fused sliding update, prefix-plus-inverse interval queries and the log-signature all lose digits through cancellation. sigring computes the same features in integer arithmetic. Rust crate and Python package.

![Float alternatives versus sigring on real market data](https://raw.githubusercontent.com/metapozza/sigring/main/docs/img/moats.png)

## Five things no float library gives you

| | Moat | Evidence on 198.8M real market events |
|---|---|---|
| 1 | **Exact** | 0 error. The same algorithm in f64 is wrong by more than 1e-6 in 25.7% of 2.39 billion windows, and in 99.3% on gold 2024. |
| 2 | **Certified** | A guard proves each window exact before you use it: 100% of 2.39 billion windows certified at 128 bits. Float errors give no warning. |
| 3 | **Bit-identical everywhere** | Same integer state hash across 10 builds (gcc/clang, -O0 to -O3, -ffast-math, FMA, wasm32) and 8 targets from x86 and aarch64 to big-endian s390x. Two correct f64 kernels disagree in 99.99% of BTC windows. |
| 4 | **Exact interval queries** | Signature of any range [i, j) of a stored stream in 6-31 µs, from a store of 8-14 bytes per event. Float prefix + inverse is wrong on 42-63% of queries; pySigLib 4.2 SigStream on 43-57%. |
| 5 | **O(1) per tick** | Cost does not depend on the window: 27-520x faster than recomputing each window. i64 costs 1.0-1.7x the f64 update that it replaces. |

Benchmark figures are measurements on the stated data, settings and hardware, not guarantees of results on other data. Full study, code and every figure: [`bench/realdata/`](https://github.com/metapozza/sigring/blob/main/bench/realdata/README.md). The same cancellation also breaks plain one-shot signatures, without any sliding window: iisignature and pySigLib return values up to 1e18 for paths whose true signature is 0 ([`bench/forward/`](https://github.com/metapozza/sigring/blob/main/bench/forward/README.md)). Inputs are public and re-downloadable with one script.

## Test it on your data in 2 minutes

```bash
pip install "sigring>=0.2" numpy
python -m sigring.eval --demo                                   # no data needed
python -m sigring.eval --csv ticks.csv --col price:0.01 --col ts:time --report report.md
```

It compares sigring with float pipelines on your own ticks and prints one table: windows wrong, windows certified, bitwise agreement, log-signature error, interval-query error, cost per tick. It ends with a verdict, including when floats are fine for your data. Details: [docs/EVALUATE.md](https://github.com/metapozza/sigring/blob/main/docs/EVALUATE.md).

## Use it

```python
import numpy as np
from sigring import WindowSig, IntervalStore

inc = np.load("increments.npy")                      # (T, d) int64: price in ticks, time in ms, ...
ws = WindowSig(d=2, n=4, window=64, bits=128)
sigs, ok, _ = ws.push_batch_checked(inc, "sig")      # one row per window, ok[k] = proven exact

st = IntervalStore(d=2, n=4)
st.push_batch(inc)
s = st.interval(10_000, 10_500)                      # exact signature of increments [10000, 10500)
```

```rust
use sigring::SigRing;
let mut eng: SigRing<i128> = SigRing::new(2, 4);    // d = 2, depth 4
eng.ingest(&new_inc, &oldest_inc);                   // push one increment, drop the oldest: one fused update
assert!(eng.guard_ok());                             // proof that the state is exact
let sig = eng.signature(1.0);                        // levels 1..=4
```

Readouts: signature, log-signature (expanded, Lyndon words, Lyndon brackets) in float or exact integer-first form. Rings: `i64`, `i128`, Goldilocks prime field. How to quantise market data and pick the ring: [docs/QUANT_GUIDE.md](https://github.com/metapozza/sigring/blob/main/docs/QUANT_GUIDE.md).

## Licensing

| Use | Terms |
|---|---|
| Personal, academic, non-profit research | Free ([PolyForm Noncommercial 1.0.0](https://github.com/metapozza/sigring/blob/main/LICENSE)) |
| Evaluation inside a company | Free for 30 days |
| Production use inside a company (research pipelines, trading, risk, surveillance) | Commercial licence |
| Embedding in a product or service you sell (data vendors, platforms, databases) | OEM licence |

Rights and obligations arise only from a signed licence agreement; this README is information, not an offer. See [COMMERCIAL.md](https://github.com/metapozza/sigring/blob/main/COMMERCIAL.md), contact **metapozza@proton.me**.

## When not to use it

- You need autodiff, GPU batches or model training: use pySigLib, signax, iisignature or pathsig.
- Your units are coarse and your data calm: floats may be accurate enough. The evaluation tells you, on your data.
- You need it faster than float: it is not faster, it is exact at about the same cost.

## Repository

| Path | Contents |
|---|---|
| `src/` | Rust crate: sliding engine, guard, interval stores, exact log-signature, rings |
| `python/` | Python package: `WindowSig`, `IntervalStore`, float baselines, `python -m sigring.eval` |
| `tests/`, `examples/` | Exactness tests; runnable examples (`quant_gap`, `logsig`, `det_hash`) |
| `bench/realdata/` | Real-data study (10 series, 198.8M events), `fetch_data.py`, figures |
| `bench/forward/` | Float failures without a sliding window (out-and-back paths, expected signature, figure-8) and their consequences (false alarms, signature MMD, link invariants, float32 log-signatures) |
| `bench/sigbench/`, `bench/evm/` | Synthetic micro-benchmarks; Solidity accumulators with gas measurements |
| `det/` | Independent C port and reference hashes for cross-platform determinism |
| `paper/` | Technical note (PDF and LaTeX) |
| `docs/` | [Evaluate](https://github.com/metapozza/sigring/blob/main/docs/EVALUATE.md) · [Quant guide](https://github.com/metapozza/sigring/blob/main/docs/QUANT_GUIDE.md) · [Technical notes](https://github.com/metapozza/sigring/blob/main/docs/TECHNICAL.md) · [Literature](https://github.com/metapozza/sigring/blob/main/docs/LITERATURE.md) |

Build and check everything with `make test`, `make wheel`, `make eval` (see `make help`).

## Contact and citation

- Commercial licences, evaluation help: **metapozza@proton.me** (Matteo Pozza)
- Questions and bugs: [Issues](https://github.com/metapozza/sigring/issues), [Discussions](https://github.com/metapozza/sigring/discussions). Security: [SECURITY.md](https://github.com/metapozza/sigring/blob/main/SECURITY.md)
- Cite with the "Cite this repository" button (`CITATION.cff`)

Source-available under the [PolyForm Noncommercial License 1.0.0](https://github.com/metapozza/sigring/blob/main/LICENSE); not an OSI open-source licence. Commercial terms: [COMMERCIAL.md](https://github.com/metapozza/sigring/blob/main/COMMERCIAL.md).
