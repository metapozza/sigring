# sigring (Python)

Exact, streaming, sliding-window truncated path signatures. Python bindings for the Rust crate [sigring](https://github.com/metapozza/sigring).

Source-available under the PolyForm Noncommercial License 1.0.0 (free for personal, research, educational and non-profit use; commercial use needs a licence, see the repository's `COMMERCIAL.md`).

```python
import numpy as np
from sigring import WindowSig

K = 1024                                   # scale: real increments * K -> integers
inc = np.random.default_rng(0).integers(-100, 101, (5000, 2)).astype(np.int64)
ws = WindowSig(d=2, n=4, window=64, scale=float(K), bits=64)   # bits=128 for headroom
sigs = ws.push_batch(inc, "sig", 1)        # one signature row per tick
print(sigs.shape, ws.guard_ok())           # guard_ok(): rigorous overflow certificate
```

Readouts: `"sig"`, `"logsig_expanded"`, `"logsig_words"`, `"logsig_brackets"`, and since 0.2.0 the exact variants `"logsig_expanded_exact"`, `"logsig_words_exact"`, `"logsig_brackets_exact"` (the log is computed in integers; certify with `log_guard_ok()`). See the repository README for guarantees, benchmarks and limitations.

Exact signatures of any interval of a stored stream (0.2.0):

```python
from sigring import IntervalStore
st = IntervalStore(d=2, n=4, checkpoint=64, scale=1.0, bits=128)
st.push_batch(inc)                       # (T, d) int64 increments
sig = st.interval(1000, 1500)            # levels 1..n of increments [1000, 1500)
ok = st.interval_guard_ok(1000, 1500)    # rigorous exactness certificate
```

Full example: `python/examples/interval_queries.py`.

## Quant use, support, licensing

- Example with a per-window exactness check: `python/examples/quant_ticks.py` in the repository.
- Check `guard_ok()` for every window you use; `bits=128` gives headroom for clock gaps and large increments.
- Questions: https://github.com/metapozza/sigring/discussions . Evaluation help, commercial licences, roles: metapozza@proton.me
