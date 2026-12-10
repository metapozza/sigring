"""Direct check of pySigLib SigStream (cumulative f64 signatures + stored inverses, Chen's identity) against
sigring IntervalStore (exact) on real data. Interval [i, j] of points = increments i..j-1."""
import json, sys, time
import numpy as np, pysiglib
from sigring import IntervalStore

def run(name, n_pts, n_q=2000, seed=3):
    raw = np.fromfile(f'data/{name}.bin', dtype='<i8', count=5 * (n_pts + 1)).reshape(-1, 5)
    g = np.gcd.reduce(np.concatenate([raw[:, 1], raw[:, 2]]))
    mid = (raw[:, 1] + raw[:, 2]) // g; t = raw[:, 0] // 1000
    inc = np.stack([np.diff(mid), np.diff(t)], 1).astype(np.int64)
    path = np.vstack([np.zeros((1, 2)), np.cumsum(inc, 0)]).astype(np.float64)
    assert np.abs(path).max() < 2 ** 53
    st = pysiglib.SigStream(2, 4); t0 = time.perf_counter()
    for x in np.ascontiguousarray(path): st.push(x.copy())
    b_ps = time.perf_counter() - t0
    ex = IntervalStore(d=2, n=4, checkpoint=64, scale=1.0); t0 = time.perf_counter(); ex.push_batch(inc); b_ex = time.perf_counter() - t0
    rng = np.random.default_rng(seed); errs, lens, us_ps, us_ex = [], [], [], []
    for _ in range(n_q):
        L = int(10 ** rng.uniform(1, np.log10(len(inc) - 1))); i = int(rng.integers(0, len(inc) - L)); j = i + L
        if not ex.interval_guard_ok(i, j): continue
        t0 = time.perf_counter(); a = np.asarray(st.sig(i, j)).ravel(); us_ps.append((time.perf_counter() - t0) * 1e6)
        t0 = time.perf_counter(); b = ex.interval(i, j); us_ex.append((time.perf_counter() - t0) * 1e6)
        sc = np.abs(b).max(); errs.append(np.abs(a - b).max() / sc if sc else 0.0); lens.append(L)
    errs = np.array(errs); lens = np.array(lens)
    r = dict(exp='pysiglib_sigstream', pysiglib_version='4.2.0', series=name, points=len(path), queries=len(errs),
             frac_err_gt_1e6=float((errs > 1e-6).mean()), frac_err_gt_1e6_len_le_1000=float((errs[lens <= 1000] > 1e-6).mean()),
             err_p50=float(np.median(errs)), err_p99=float(np.quantile(errs, .99)), err_max=float(errs.max()),
             build_s_pysiglib_perpoint=round(b_ps, 2), build_s_sigring=round(b_ex, 2), us_query_p50_pysiglib=float(np.median(us_ps)), us_query_p50_sigring=float(np.median(us_ex)),
             memory_bytes_sigring=ex.memory_bytes(), memory_bytes_pysiglib_estimate=int(len(path) * 30 * 8 * 2))
    print(json.dumps(r)); return r

out = [run(s, n) for s, n in [('btcusdt_perp_q', 300_000), ('xauusd_2024_q', 300_000), ('amzn_lobster_q', 155_934)]]
open('results/pysiglib_sigstream.jsonl', 'w').write('\n'.join(json.dumps(r) for r in out) + '\n')
