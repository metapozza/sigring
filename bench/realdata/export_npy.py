"""Export a converted series as (T, d) int64 increments for `python -m sigring.eval --npy`.

    python3 export_npy.py btcusdt_perp_q --events 1000000            # (Δmid, Δt ms) for quotes, (Δprice, Δt ms) for trades
    python -m sigring.eval --npy btcusdt_perp_q_mt.npy --depth 4 --window 64
"""
import argparse
import json

import numpy as np

ap = argparse.ArgumentParser()
ap.add_argument("name")
ap.add_argument("--events", type=int, default=1_000_000)
a = ap.parse_args()
meta = json.load(open(f"data/{a.name}.json"))
cols = 5 if meta["kind"] == "quotes" else 4
raw = np.fromfile(f"data/{a.name}.bin", dtype="<i8", count=cols * (a.events + 1)).reshape(-1, cols)
if meta["kind"] == "quotes":
    px = raw[:, 1] + raw[:, 2]                       # 2 * mid, exact
else:
    px = raw[:, 1]
g = np.gcd.reduce(np.abs(np.diff(px))[np.diff(px) != 0]) or 1
inc = np.stack([np.diff(px) // g, np.diff(raw[:, 0] // 1000)], 1).astype(np.int64)
np.save(f"{a.name}_mt.npy", inc)
print(f"{a.name}_mt.npy", inc.shape, "price tick =", int(g), "units of", meta["units"])
