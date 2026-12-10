"""M7: do float feature errors change trading decisions?
Same windows, same model: signature features (N=4, W=256) from the exact i128 state vs the f64 fused update.
Target: future change of the price level over H samples. Ridge on the first 60%, evaluated on the last 40%.
Two pipelines: z-score, and z-score + winsorising at +-5 (a common defence against outliers)."""
import glob, json
import numpy as np

H = 8  # samples ahead (stride 25 events -> 200 events)
out = open('results/m7_signal.jsonl', 'w')
meta = {(m['series'], m['path']): m for m in map(json.loads, open('results/m7.jsonl'))}

def ridge(X, y, lam):
    A = X.T @ X + lam * np.eye(X.shape[1]); return np.linalg.solve(A, X.T @ y)

for (series, path), m in meta.items():
    dim = m['dim']; ncol = 3 + 2 * dim
    raw = np.fromfile(f"results/m7_{series}_{path}_N{m['N']}_W{m['W']}.bin", dtype='<f8').reshape(-1, ncol)
    level, cert = raw[:, 1], raw[:, 2]
    Xe, Xf = raw[:, 3:3 + dim], raw[:, 3 + dim:]
    n = len(raw) - H
    y = level[H:] - level[:-H]; Xe, Xf, cert = Xe[:n], Xf[:n], cert[:n]
    tr = np.arange(n) < int(0.6 * n); te = ~tr
    # feature-level corruption (relative to each feature's own exact std on the training part)
    sd = Xe[tr].std(0); sd[sd == 0] = 1
    ferr = np.abs(Xf - Xe) / sd
    rec = dict(exp='m7signal', series=series, path=path, d=m['d'], N=m['N'], W=m['W'], samples=int(n), horizon_events=H * m['stride'],
               certified=float(cert.mean()), frac_samples_any_feature_err_gt_0_1sd=float((ferr.max(1) > 0.1).mean()),
               frac_samples_any_feature_err_gt_1sd=float((ferr.max(1) > 1).mean()))
    offs = np.cumsum([0] + [m['d'] ** k for k in range(1, m['N'] + 1)])
    def per_window(X):
        # scale-invariant shape features: each level divided by its own largest entry in the window (as a practitioner would, from the values they have)
        Y = np.empty_like(X)
        for a, b_ in zip(offs[:-1], offs[1:]):
            s_ = np.abs(X[:, a:b_]).max(1, keepdims=True); s_[s_ == 0] = 1; Y[:, a:b_] = X[:, a:b_] / s_
        return Y
    Pe, Pf = per_window(Xe), per_window(Xf)
    pe_sd = Pe[tr].std(0); pe_sd[pe_sd == 0] = 1
    rec['frac_samples_any_shape_feature_err_gt_0_1sd'] = float((np.abs(Pf - Pe) / pe_sd).max(1).__gt__(0.1).mean())
    # rank transform against the exact training distribution
    qs = [np.sort(Xe[tr][:, j]) for j in range(dim)]
    def ranks(X): return np.column_stack([np.searchsorted(qs[j], X[:, j]) / len(qs[j]) for j in range(dim)])
    Re, Rf = ranks(Xe), ranks(Xf)
    for pipe in ('zscore', 'zscore_winsor5', 'per_window_shape', 'rank'):
        if pipe in ('zscore', 'zscore_winsor5'):
            mu = Xe[tr].mean(0); Ze, Zf = (Xe - mu) / sd, (Xf - mu) / sd
            if pipe == 'zscore_winsor5': Ze, Zf = np.clip(Ze, -5, 5), np.clip(Zf, -5, 5)
        elif pipe == 'per_window_shape':
            mu = Pe[tr].mean(0); Ze, Zf = (Pe - mu) / pe_sd, (Pf - mu) / pe_sd
        else:
            mu = Re[tr].mean(0); rs = Re[tr].std(0); rs[rs == 0] = 1; Ze, Zf = (Re - mu) / rs, (Rf - mu) / rs
        Ze1 = np.c_[np.ones(n), Ze]; Zf1 = np.c_[np.ones(n), Zf]
        lam = 1e-2 * tr.sum()
        b = ridge(Ze1[tr], y[tr], lam)            # model fitted on exact features
        bf = ridge(Zf1[tr], y[tr], lam)           # model fitted on float features (what a float user would do)
        pe, pf, pff = Ze1[te] @ b, Zf1[te] @ b, Zf1[te] @ bf
        yt = y[te]
        def ic(p): return float(np.corrcoef(p, yt)[0, 1]) if p.std() > 0 else 0.0
        def pnl(p): return float(np.sum(np.sign(p) * yt))
        thr = np.quantile(np.abs(Ze1[tr] @ b), 0.9)  # trade only on strong signals
        act_e, act_f = np.abs(pe) > thr, np.abs(pf) > thr
        strong_flip = float(np.mean((np.sign(pe) != np.sign(pf)) & (act_e | act_f)) / max(np.mean(act_e | act_f), 1e-12))
        rec[pipe] = dict(
            sign_flip_rate=float(np.mean(np.sign(pe) != np.sign(pf))),
            strong_signal_disagreement=strong_flip,
            trade_set_jaccard=float(np.sum(act_e & act_f) / max(np.sum(act_e | act_f), 1)),
            pred_corr_exact_vs_float=float(np.corrcoef(pe, pf)[0, 1]) if pf.std() > 0 else 0.0,
            max_abs_pred_ratio=float(np.max(np.abs(pf)) / max(np.max(np.abs(pe)), 1e-300)),
            ic_exact=ic(pe), ic_float_same_model=ic(pf), ic_float_trained_on_float=ic(pff),
            pnl_exact=pnl(pe), pnl_float_same_model=pnl(pf), pnl_float_trained_on_float=pnl(pff),
            coef_rel_diff=float(np.linalg.norm(bf - b) / max(np.linalg.norm(b), 1e-300)))
    out.write(json.dumps(rec) + '\n')
    print(f"{series:16s} {path} shape>0.1sd {rec['frac_samples_any_shape_feature_err_gt_0_1sd']:.4f}")
    for pipe in ('zscore', 'per_window_shape', 'rank'):
        z = rec[pipe]
        print(f"   {pipe:17s} flip {z['sign_flip_rate']:.4f} strong {z['strong_signal_disagreement']:.4f} jacc {z['trade_set_jaccard']:.4f} IC e/f/ff {z['ic_exact']:.4f}/{z['ic_float_same_model']:.4f}/{z['ic_float_trained_on_float']:.4f} PnL e/f/ff {z['pnl_exact']:.0f}/{z['pnl_float_same_model']:.0f}/{z['pnl_float_trained_on_float']:.0f}")
