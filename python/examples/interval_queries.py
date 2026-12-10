"""Exact signatures of arbitrary intervals of a long stream, and the exact log-signature readout (sigring >= 0.2).
Synthetic data, so it runs without any market data.

    pip install "sigring>=0.2" numpy
    python interval_queries.py
"""
import time
import numpy as np
from sigring import WindowSig, IntervalStore

rng = np.random.default_rng(1)
T, D, N = 200_000, 2, 4
inc = np.stack([rng.integers(-3, 4, T), rng.integers(50, 150, T)], axis=1).astype(np.int64)  # (price ticks, ms)
inc[100_000, 1] = 23_400_000                                                                 # an overnight gap

store = IntervalStore(d=D, n=N, checkpoint=64, scale=1.0, bits=128)
store.push_batch(inc)
print(f"stored {len(store):,} increments in {store.memory_bytes() / 1e6:.1f} MB")

# any interval [i, j): exact, with a certificate, at a cost that does not depend on j - i
for i, j in [(150_000, 150_100), (10, 190_000), (99_990, 100_020)]:
    t0 = time.perf_counter(); s = store.interval(i, j); us = (time.perf_counter() - t0) * 1e6
    print(f"[{i:>7,}, {j:>7,})  level-1 = {s[:D]}  certified = {store.interval_guard_ok(i, j)}  {us:.0f} us")

# the same window from the sliding engine agrees
W = 100
ws = WindowSig(d=D, n=N, window=W, scale=1.0, bits=128)
ws.ingest_batch(inc[:150_100])
assert np.array_equal(ws.read("sig"), store.interval(150_000, 150_100))

# exact log-signature: the Lie cancellations are done in integers, one rounding per coordinate
exact = ws.read("logsig_brackets_exact"); flt = ws.read("logsig_brackets")
print("log certified:", ws.log_guard_ok(), " max |exact - f64 log| =", float(np.abs(exact - flt).max()))
