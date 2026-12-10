# sigring (Python)

**Exact sliding-window path signatures: zero error, a proof of exactness for every window, the same bits on every machine, at float speed.** Python bindings for the Rust crate [sigring](https://github.com/metapozza/sigring).

On 198.8M real market events, the same sliding algorithm in f64 is wrong by more than 1e-6 in 25.7% of windows (99.3% on gold 2024), and float interval queries (prefix + inverse, including pySigLib 4.2 SigStream) are wrong on 43-63% of ranges. sigring is exact in all of them and certifies every window.

## Test it on your data

```bash
pip install "sigring>=0.2" numpy
python -m sigring.eval --demo
python -m sigring.eval --csv ticks.csv --col price:0.01 --col ts:time --report report.md
```

One table: windows wrong in float, windows proven exact, bitwise agreement across implementations, log-signature error, interval-query error, cost per tick, and a verdict.

## Use it

```python
import numpy as np
from sigring import WindowSig, IntervalStore

inc = np.random.default_rng(0).integers(-100, 101, (5000, 2)).astype(np.int64)   # integer increments
ws = WindowSig(d=2, n=4, window=64, bits=128)
sigs, ok, log_ok = ws.push_batch_checked(inc, "sig")   # one row per window; ok[k]: window k proven exact
print(ws.fingerprint(inc))                              # same hex on every machine

st = IntervalStore(d=2, n=4, checkpoint=64)
st.push_batch(inc)
sig = st.interval(1000, 1500)                           # exact signature of increments [1000, 1500)
```

Readouts: `"sig"`, `"logsig_expanded"`, `"logsig_words"`, `"logsig_brackets"`, and the exact integer-first variants `"logsig_expanded_exact"`, `"logsig_words_exact"`, `"logsig_brackets_exact"` (certified by `log_guard_ok()`).

Float baselines for comparison only: `sigring.baselines.FusedF64`, `sigring.baselines.PrefixInverseF64`.

## Licence

Source-available under the PolyForm Noncommercial License 1.0.0: free for personal, academic and non-profit use, and for a 30-day evaluation inside a company. Production or OEM use needs a commercial licence: see `COMMERCIAL.md` in the repository, contact metapozza@proton.me.
