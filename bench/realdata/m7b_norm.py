"""M7b: do float errors change decisions under the normalisations used in the signature literature?
Same windows (N=4, W=256), exact (i128) vs f64-fused signatures. Pipelines:
  raw_z            z-scored raw signature (baseline from M7)
  pathlen          level m divided by L1^m (path-length scaling), then z-scored
  tensor_norm      Chevyrev-Oberhauser tensor normalisation (psi with C=4, a=1), then z-scored
  logsig_z         log-signature (exact integer-first vs f64 log of the f64-fused signature), z-scored
  logsig_pathlen   log-signature level m divided by L1^m, z-scored
  shape            each level divided by its own largest entry in the window (M7)
Models fitted on the first 60% with EXACT features, applied to exact and to float features on the last 40%:
ridge regression and gradient boosting (sklearn HistGradientBoostingRegressor).
Target: change of the price level over the next 200 events. Measures disagreement, not tradable alpha."""
import json, sys, time
import numpy as np
from sklearn.ensemble import HistGradientBoostingRegressor

H = 4  # samples ahead (stride 50 events -> 200 events)
meta = [json.loads(l) for l in open('results/m7b.jsonl')]
out = open('results/m7b_norm.jsonl', 'w')

def ridge(X, y, lam):
    A = X.T @ X + lam * np.eye(X.shape[1]); return np.linalg.solve(A, X.T @ y)

def levels(d, n):
    o = np.cumsum([0] + [d ** k for k in range(1, n + 1)]); return list(zip(o[:-1], o[1:]))

def tensor_norm(S, lv, C=4.0, a=1.0):
    # find lambda with 1 + sum_m lambda^(2m) |S_m|^2 = psi(1 + |S|^2); return delta_lambda S
    sq = np.stack([np.sum(S[:, a_:b_] ** 2, 1) for a_, b_ in lv], 1)  # (n_samples, N)
    x = 1 + sq.sum(1)
    psi = np.where(x <= C, x, C + C ** (1 + a) * (C ** (-a) - x ** (-a)) / a)
    lo = np.full(len(S), -60.0); hi = np.full(len(S), 5.0)  # bisection on log(lambda)
    for _ in range(80):
        mid = (lo + hi) / 2; lam = np.exp(mid)
        val = 1 + sum(lam ** (2 * (m + 1)) * sq[:, m] for m in range(len(lv)))
        big = val > psi; hi = np.where(big, mid, hi); lo = np.where(big, lo, mid)
    lam = np.exp((lo + hi) / 2); Y = np.empty_like(S)
    for m, (a_, b_) in enumerate(lv): Y[:, a_:b_] = S[:, a_:b_] * (lam ** (m + 1))[:, None]
    return Y

def per_level(S, lv, scale):  # level m / scale^m
    Y = np.empty_like(S)
    for m, (a_, b_) in enumerate(lv): Y[:, a_:b_] = S[:, a_:b_] / (scale ** (m + 1))[:, None]
    return Y

def shape(S, lv):
    Y = np.empty_like(S)
    for a_, b_ in lv:
        s = np.abs(S[:, a_:b_]).max(1, keepdims=True); s[s == 0] = 1; Y[:, a_:b_] = S[:, a_:b_] / s
    return Y

for m in meta:
    d, N, dim = m['d'], m['N'], m['dim']
    raw = np.fromfile(f"results/m7b_{m['series']}_{m['path']}_N{N}_W{m['W']}.bin", dtype='<f8').reshape(-1, 5 + 4 * dim)
    level, L1 = raw[:, 1], np.maximum(raw[:, 4], 1.0)
    Se, Sf, Le, Lf = (raw[:, 5 + i * dim:5 + (i + 1) * dim] for i in range(4))
    n = len(raw) - H; y = level[H:] - level[:-H]
    lv = levels(d, N); tr = np.arange(n) < int(0.6 * n)
    pipes = {
        'raw_z': (Se, Sf), 'pathlen': (per_level(Se, lv, L1), per_level(Sf, lv, L1)),
        'tensor_norm': (tensor_norm(Se, lv), tensor_norm(Sf, lv)),
        'logsig_z': (Le, Lf), 'logsig_pathlen': (per_level(Le, lv, L1), per_level(Lf, lv, L1)),
        'shape': (shape(Se, lv), shape(Sf, lv)),
    }
    rec = dict(exp='m7b', series=m['series'], path=m['path'], d=d, N=N, samples=int(n), log_certified=m['log_certified'] / m['rows'])
    for name, (Xe, Xf) in pipes.items():
        Xe, Xf = Xe[:n], Xf[:n]
        mu = Xe[tr].mean(0); sd = Xe[tr].std(0); sd[sd == 0] = 1
        Ze, Zf = np.nan_to_num((Xe - mu) / sd), np.nan_to_num((Xf - mu) / sd)
        feat_err = float((np.abs(Zf - Ze).max(1) > 0.1).mean())
        r = dict(frac_samples_feature_err_gt_0_1sd=feat_err)
        for model in ('ridge', 'gbm'):
            t0 = time.perf_counter()
            if model == 'ridge':
                Ze1, Zf1 = np.c_[np.ones(n), Ze], np.c_[np.ones(n), Zf]
                b = ridge(Ze1[tr], y[tr], 1e-2 * tr.sum()); pe, pf, ptr = Ze1[~tr] @ b, Zf1[~tr] @ b, Ze1[tr] @ b
            else:
                g = HistGradientBoostingRegressor(max_iter=150, learning_rate=0.05, max_leaf_nodes=31, early_stopping=False, random_state=0).fit(Ze[tr], y[tr])
                pe, pf, ptr = g.predict(Ze[~tr]), g.predict(Zf[~tr]), g.predict(Ze[tr])
            yt = y[~tr]
            thr = np.quantile(np.abs(ptr), 0.9); ae, af = np.abs(pe) > thr, np.abs(pf) > thr
            ic = lambda p: float(np.corrcoef(p, yt)[0, 1]) if p.std() > 0 else 0.0
            r[model] = dict(sign_flip=float(np.mean(np.sign(pe) != np.sign(pf))), strong_trades_differ=float(1 - np.sum(ae & af) / max(np.sum(ae | af), 1)),
                            ic_exact=ic(pe), ic_float=ic(pf), fit_s=round(time.perf_counter() - t0, 1))
        rec[name] = r
        print(f"{m['series']:15s} {m['path']} {name:15s} feat>0.1sd {feat_err:.3f} | ridge differ {r['ridge']['strong_trades_differ']:.3f} IC {r['ridge']['ic_exact']:.4f}->{r['ridge']['ic_float']:.4f} | gbm differ {r['gbm']['strong_trades_differ']:.3f} IC {r['gbm']['ic_exact']:.4f}->{r['gbm']['ic_float']:.4f}", flush=True)
    out.write(json.dumps(rec) + '\n'); out.flush()
