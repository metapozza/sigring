"""T3: manipulation sensitivity of on-chain oracles, on real BTC prices sampled per 12-second block.
Oracles over a window of W blocks:
  TWAP            mean block price                                 (Uniswap-style, level 1)
  RV              sum of squared block price changes                (lead-lag level-2 accumulator, LeadLagVolAccumulator)
  RV clipped      sum of min(|dP|, c)^2, c fixed from day-1 data    (same accumulator fed with clipped integer increments: still exact)
Attack: the pool price is pushed by delta (relative) for m consecutive blocks inside the window, then returns.
Output: relative distortion of each oracle vs its honest value, over every window position of the week."""
import json
import numpy as np

mm = np.memmap('data/btcusdt_spot_t.bin', dtype='<i8', mode='r').reshape(-1, 4)
BLOCK = 12_000_000  # us
last_price = {}
blk_ids, blk_px = [], []
for a in range(0, len(mm), 5_000_000):
    c = np.asarray(mm[a:a + 5_000_000]); b = c[:, 0] // BLOCK
    # last trade price in each block of this chunk
    idx = np.r_[np.nonzero(np.diff(b))[0], len(b) - 1]
    blk_ids.append(b[idx]); blk_px.append(c[idx, 1])
ids = np.concatenate(blk_ids); px = np.concatenate(blk_px)
keep = np.r_[np.diff(ids) != 0, True]; ids, px = ids[keep], px[keep]       # chunk borders: keep the last
full = np.arange(ids[0], ids[-1] + 1); P = np.empty(len(full), dtype=np.int64)
pos = np.searchsorted(ids, full, 'right') - 1; P = px[pos]                  # carry the price forward on empty blocks
tick = np.gcd.reduce(P); P = P // tick
dP = np.diff(P).astype(np.float64)
day = 86400 // 12
c = np.quantile(np.abs(dP[:day]), 0.999)                                    # clip level from the first day only
res = dict(exp='oracle_manipulation', blocks=int(len(P)), tick_usd=float(tick * 1e-8), clip_ticks=float(c),
           median_abs_block_change_ticks=float(np.median(np.abs(dP))), price_ticks_median=float(np.median(P)))
rows = []
for W in (150, 300):  # 30 min, 1 h
    nwin = len(dP) - W
    starts = np.arange(day, nwin, 7)                                        # evaluate after the calibration day
    cs = np.r_[0, np.cumsum(P[1:].astype(np.float64))]
    rv = np.r_[0, np.cumsum(dP ** 2)]; rvc = np.r_[0, np.cumsum(np.minimum(np.abs(dP), c) ** 2)]
    for delta in (0.001, 0.0025, 0.005, 0.01, 0.02):
        for m in (1, 3, 10):
            twap_d, rv_d, rvc_d = [], [], []
            for s in starts:
                e = s + W; mid = s + W // 2
                tw = (cs[e] - cs[s]) / W; r = rv[e] - rv[s]; rc = rvc[e] - rvc[s]
                if r == 0 or rc == 0: continue
                p0 = P[mid]; jump = delta * p0
                # manipulated changes: +jump at the first attacked block, -jump after m blocks
                d1, d2 = dP[mid - 1], dP[mid - 1 + m]
                r_att = r - d1 ** 2 - d2 ** 2 + (d1 + jump) ** 2 + (d2 - jump) ** 2
                cl = lambda x: min(abs(x), c) ** 2
                rc_att = rc - cl(d1) - cl(d2) + cl(d1 + jump) + cl(d2 - jump)
                tw_att = tw + jump * m / W
                twap_d.append(abs(tw_att - tw) / tw); rv_d.append((r_att - r) / r); rvc_d.append((rc_att - rc) / rc)
            q = lambda v: [float(np.quantile(v, p)) for p in (0.1, 0.5, 0.9)]
            rows.append(dict(W=W, delta=delta, m=m, windows=len(twap_d), twap_rel=q(twap_d), rv_rel=q(rv_d), rv_clipped_rel=q(rvc_d)))
res['rows'] = rows
open('results/oracle_manipulation.json', 'w').write(json.dumps(res, indent=1))
print({k: v for k, v in res.items() if k != 'rows'})
for r in rows:
    if r['m'] in (1, 10): print(r['W'], r['delta'], r['m'], 'TWAP %.2e' % r['twap_rel'][1], 'RV %.2e' % r['rv_rel'][1], 'RVclip %.2e' % r['rv_clipped_rel'][1])
