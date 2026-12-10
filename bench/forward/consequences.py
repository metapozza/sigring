"""What float signature errors do downstream: four consequences, measured against the exact integer state.

  5. a sequential test on sliding-window features, run on streams with no change at all (only reversible spikes)
  6. the signature MMD statistic between two samples drawn from the same law with rare out-and-back shocks
  7. Milnor-type invariants of link words (levels 1-3 exactly zero, signal only at level 4) inside a large excursion
  8. float32 log-signatures (pySigLib's native float32 path) on ordinary unit-step walks, no spikes

Float baselines: sigring.baselines.FusedF64 (the standard sliding update in IEEE double), iisignature 0.24,
pySigLib 4.2 (float64 and float32). Exact: sigring WindowSig / IntervalStore, certified by the 128-bit guard.

    python3 consequences.py      # writes consequences.json
"""
import json
import math

import iisignature
import numpy as np
import pysiglib
from sigring import IntervalStore, WindowSig
from sigring.baselines import FusedF64

R = {"versions": {"iisignature": "0.24", "pysiglib": getattr(pysiglib, "__version__", "?")}}


def path(incs, dtype=np.float64):
    return np.vstack([np.zeros((1, incs.shape[1])), np.cumsum(incs.astype(np.float64), 0)]).astype(dtype)


def exact(incs, n):
    st = IntervalStore(incs.shape[1], n, 64, 1.0)
    st.push_batch(np.ascontiguousarray(incs.astype(np.int64)))
    assert st.interval_guard_ok(0, len(incs))
    return st.interval(0, len(incs))


# 5. Sequential test on sliding-window level-4 features. No change in the law; reversible spikes every 40 steps.
#    Statistic on calm windows: z = clip((S4[0101] - S4[1010]) / 5000, +-0.99); two-sided betting mixture
#    E = (prod(1 + 0.1 z) + prod(1 - 0.1 z)) / 2, alarm when E >= 20. Same data, same statistic, two engines.
rng = np.random.default_rng(606)
W, T, runs = 15, 3000, 30
i0101, i1010 = 14 + 5, 14 + 10                           # level-4 offsets for d=2 (words 0101 and 1010)
alarms = {"exact": 0, "float_fused": 0}
for r in range(runs):
    inc = rng.integers(-2, 3, (T, 2))
    for t in range(T):
        if t % 40 == 10:
            inc[t] = [60003, -60001]
        elif t % 40 == 11:
            inc[t] = [-60003, 60001]
    calm = np.array([t for t in range(W - 1, T) if t % 40 >= 28])
    sx, _, _ = WindowSig(2, 4, W, 1.0, 128).push_batch_checked(inc, "sig", 1)
    sf = FusedF64(2, 4, W, 1.0).push_batch(inc, "sig", 1)
    for name, S in (("exact", sx), ("float_fused", sf)):
        z = np.clip((S[calm - (W - 1), i0101] - S[calm - (W - 1), i1010]) / 5000.0, -0.99, 0.99)
        lp, lm = np.cumsum(np.log1p(0.1 * z)), np.cumsum(np.log1p(-0.1 * z))
        e = 0.5 * (np.exp(np.minimum(lp, 50)) + np.exp(np.minimum(lm, 50)))
        alarms[name] += int((e >= 20).any())
R["5_sequential_test_on_null_streams"] = {"streams": runs, "false_alarms": alarms,
                                          "note": "no change in the law; nominal level 5% for a test with independent increments"}

# 6. Signature MMD (level 4) between two samples of the SAME law: 96% short random walks, 4% out-and-back shocks.
def mmd4(M, seed, n=80):
    g = np.random.default_rng(seed)
    def sample():
        out = []
        for _ in range(n):
            if g.random() < 0.04:
                out.append(np.array([[M, -M - 1], [-M, M + 1]]))
            else:
                out.append(g.integers(-2, 3, (4, 2)))
        return out
    X, Y = sample(), sample()
    res = {}
    for name, f in (("iisignature", lambda p: iisignature.sig(path(p), 4)),
                    ("pysiglib", lambda p: np.asarray(pysiglib.sig(path(p), 4)).ravel()),
                    ("sigring", lambda p: exact(p, 4))):
        mx = np.mean([f(p)[14:] for p in X], 0); my = np.mean([f(p)[14:] for p in Y], 0)
        res[name] = float(((mx - my) ** 2).sum())
    return res
out6 = {}
for M in [10_003, 100_003, 500_003, 1_000_003]:
    runs6 = [mmd4(M, 9000 + s) for s in range(20)]
    for name in ("iisignature", "pysiglib"):
        ratio = np.array([r[name] / r["sigring"] for r in runs6])
        out6.setdefault(f"M={M}", {})[name] = {"median_ratio_to_exact": float(np.median(ratio)), "max_ratio": float(ratio.max()),
                                               "runs_inflated_over_2x": f"{int((ratio > 2).sum())}/20"}
R["6_sig_mmd_same_law"] = out6

# 7. Link words with levels 1-3 exactly zero: [w,[x,[y,z]]] (4 strands). Conjugated by a random excursion g of size M,
#    the true level-4 coordinate S4[0123] - S4[0132] stays +-1/12 (word sign); floats must recover its sign.
def inv(w):
    return "".join(c.lower() if c.isupper() else c.upper() for c in reversed(w))
def comm(u, v):
    return u + v + inv(u) + inv(v)
E = {c: np.eye(4, dtype=np.int64)[i] for i, c in enumerate("wxyz")}
E.update({c.upper(): -E[c] for c in "wxyz"})
word = comm("w", comm("x", comm("y", "z")))
i0123 = 4 + 16 + 64 + ((0 * 4 + 1) * 4 + 2) * 4 + 3
i0132 = 4 + 16 + 64 + ((0 * 4 + 1) * 4 + 3) * 4 + 2
rng = np.random.default_rng(808)
out7 = {}
for M in [10**3, 10**4, 2 * 10**4, 5 * 10**4, 10**5]:
    ok = {"iisignature": 0, "pysiglib": 0, "sigring": 0}
    trials = 20
    for t in range(trials):
        w = word if t % 2 == 0 else inv(word)
        g = rng.integers(-M, M + 1, (2, 4))
        full = np.vstack([g, np.array([E[c] for c in w]), -g[::-1]])
        truth = exact(np.array([E[c] for c in w]), 4)
        tv = truth[i0123] - truth[i0132]
        for name, f in (("iisignature", lambda p: iisignature.sig(path(p), 4)),
                        ("pysiglib", lambda p: np.asarray(pysiglib.sig(path(p), 4)).ravel()),
                        ("sigring", lambda p: exact(p, 4))):
            s = f(full)
            ok[name] += int(abs((s[i0123] - s[i0132]) - tv) < abs(tv) / 2)
    out7[f"M={M}"] = {k: f"{v}/{trials}" for k, v in ok.items()}
R["7_level4_link_invariant_under_conjugation"] = {"true_value": "+-1/12 (levels 1-3 exactly 0)", "correct": out7}

# 8. float32 log-signature (pySigLib native float32, Lyndon words) on ordinary unit-step walks, against the exact log.
rng = np.random.default_rng(900)
pysiglib.prepare_log_sig(2, 4, method=1)
out8 = {}
for Wl in [100, 300, 600, 1200]:
    inc = np.stack([rng.integers(0, 3, Wl), rng.integers(-1, 2, Wl)], 1)
    ws = WindowSig(2, 4, Wl, 1.0, 128)
    ex, _, lg = ws.push_batch_checked(inc, "logsig_words_exact", 1)
    assert lg[-1]
    ex = ex[-1]
    f64 = np.asarray(pysiglib.log_sig(path(inc), 4, method=1), dtype=np.float64).ravel()
    f32 = np.asarray(pysiglib.log_sig(path(inc, np.float32), 4, method=1), dtype=np.float64).ravel()
    rel = lambda a: float(np.abs(a - ex).max() / np.abs(ex).max())
    out8[f"W={Wl}"] = {"pysiglib_float64_rel_err": rel(f64), "pysiglib_float32_rel_err": rel(f32),
                       "exact_then_float32_rel_err": rel(ex.astype(np.float32).astype(np.float64))}
R["8_float32_logsig_ordinary_walks"] = out8

print(json.dumps(R, indent=1))
json.dump(R, open("consequences.json", "w"), indent=1)
