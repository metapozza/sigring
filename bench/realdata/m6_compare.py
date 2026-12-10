"""M6: log-signature accuracy on real windows. Reference = sigring exact integer-first log (one rounding per entry).
Compared: sigring 0.1.2 f64 log, pySigLib log_sig(method=0, expanded), iisignature logsig('X', expanded)."""
import glob, json, sys, time
import numpy as np, pysiglib, iisignature

out = open('results/m6_compare.jsonl', 'w')
per = {}
for inc_f in sorted(glob.glob('results/m6_*.incs')):
    tag = inc_f[len('results/m6_'):-len('.incs')]
    meta = [json.loads(l) for l in open('results/m6.jsonl')]
    series, path = tag.split('_N')[0].rsplit('_', 1)
    m = next(r for r in meta if r['series'] == series and r['path'] == path)
    d, N, W, nw = m['d'], m['N'], m['W'], m['windows']
    dim = sum(d**k for k in range(1, N + 1))
    inc = np.fromfile(inc_f, dtype='<i8').reshape(nw, W, d)
    logs = np.fromfile(inc_f.replace('.incs', '.logs'), dtype='<f8').reshape(nw, 2, dim)
    exact, old = logs[:, 0, :], logs[:, 1, :]
    cs = np.cumsum(inc, axis=1)
    assert np.abs(cs).max() < 2**53, 'path not exactly representable in f64'
    paths = np.concatenate([np.zeros((nw, 1, d)), cs.astype(np.float64)], axis=1)
    t0 = time.perf_counter(); ps = np.asarray(pysiglib.log_sig(paths, N, method=0)); t_ps = time.perf_counter() - t0
    if ps.shape[-1] == dim + 1: ps = ps[:, 1:]
    s = iisignature.prepare(d, N, 'X')
    t0 = time.perf_counter(); ii = np.stack([iisignature.logsig(p, s, 'X') for p in paths]); t_ii = time.perf_counter() - t0
    offs = np.cumsum([0] + [d**k for k in range(1, N + 1)])
    def err(a):
        sc = np.abs(exact).max(axis=1); sc[sc == 0] = 1
        tot = np.abs(a - exact).max(axis=1) / sc
        lv = []
        for k in range(N):
            lo, hi = offs[k], offs[k + 1]
            s_ = np.abs(exact[:, lo:hi]).max(axis=1); s_[s_ == 0] = 1
            lv.append(np.abs(a[:, lo:hi] - exact[:, lo:hi]).max(axis=1) / s_)
        return tot, lv
    res = {}
    for name, arr in [('sigring_0.1.2_f64', old), ('pysiglib', ps), ('iisignature', ii)]:
        tot, lv = err(arr)
        res[name] = dict(p50=float(np.median(tot)), p99=float(np.quantile(tot, .99)), max=float(tot.max()),
                         top_level_p50=float(np.median(lv[-1])), top_level_p99=float(np.quantile(lv[-1], .99)), top_level_max=float(lv[-1].max()),
                         frac_top_gt_1e6=float((lv[-1] > 1e-6).mean()), frac_top_gt_1e2=float((lv[-1] > 1e-2).mean()))
        per[(tag, name)] = lv[-1]
    rec = dict(exp='m6cmp', tag=tag, series=series, path=path, d=d, N=N, W=W, windows=nw, us_per_window_pysiglib=t_ps / nw * 1e6, us_per_window_iisignature=t_ii / nw * 1e6, **res)
    out.write(json.dumps(rec) + '\n'); print(tag, {k: (round(v['top_level_p50'], 20), v['top_level_max'], v['frac_top_gt_1e6']) for k, v in res.items()})
np.savez('results/m6_toplevel_errors.npz', **{f'{t}|{n}': v for (t, n), v in per.items()})
