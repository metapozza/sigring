"""Float signatures fail even without a sliding window.

Forward-only computations (iisignature 0.24, pySigLib 4.2, plain f64 Chen products) against sigring's exact integer
state, on paths with a large excursion that comes back and a small signal that remains:

  1. out-and-back paths whose true signature is exactly 0, and a unit loop hidden inside them
  2. expected signature of 495 unit loops + 5 out-and-back shocks (the shocks contribute exactly 0)
  3. recovering a small step after a big one: S(v2) = exp(-v1) (x) S(v1 v2)
  4. figure-8 motifs (levels 1 and 2 are exactly 0) classified with the same features in both pipelines

    pip install "sigring>=0.2" numpy iisignature pysiglib
    python3 forward_cancellation.py          # writes results.json
"""
import json
import math

import iisignature
import numpy as np
import pysiglib
from sigring import IntervalStore

rng = np.random.default_rng(5)
D, N = 2, 4
OFF = [0, 2, 6, 14, 30]


def path(incs):
    return np.vstack([np.zeros((1, incs.shape[1])), np.cumsum(incs.astype(np.float64), 0)])


def f_iis(incs, n=N):
    return iisignature.sig(path(incs), n)


def f_psl(incs, n=N):
    return np.asarray(pysiglib.sig(path(incs), n)).ravel()


def exact(incs, n=N):
    st = IntervalStore(incs.shape[1], n, 64, 1.0)
    st.push_batch(np.ascontiguousarray(incs.astype(np.int64)))
    assert st.interval_guard_ok(0, len(incs)), "outside the 128-bit certificate"
    return st.interval(0, len(incs))


def out_and_back(M, k):
    u = rng.integers(-M, M + 1, (k, D))
    return np.vstack([u, -u[::-1]])


LOOP = np.array([[1, 0], [0, 1], [-1, 0], [0, -1]])
R = {"versions": {"iisignature": "0.24", "pysiglib": getattr(pysiglib, "__version__", "?")}}

# 1. out-and-back paths (true S = 0) and a unit loop hidden inside them (Levy area S12 - S21 = 2 when present)
for M in [10**4, 10**6, 10**8]:
    mx = {"iisignature": 0.0, "pysiglib": 0.0, "sigring": 0.0}
    acc = {"iisignature": 0, "pysiglib": 0, "sigring": 0}
    for t in range(50):
        z = out_and_back(M, 8)
        for name, f in (("iisignature", f_iis), ("pysiglib", f_psl), ("sigring", exact)):
            mx[name] = max(mx[name], float(np.abs(f(z)).max()))
        has = t % 2 == 0
        h = len(z) // 2
        x = np.vstack([z[:h], LOOP, z[h:]]) if has else z
        for name, f in (("iisignature", f_iis), ("pysiglib", f_psl), ("sigring", exact)):
            s = f(x)
            acc[name] += int((abs((s[3] - s[4]) - 2) < 0.5) == has)
    R[f"1_out_and_back_M{M:.0e}"] = {"true_signature_max_abs": 0, "computed_max_abs": mx, "loop_detected_correctly_of_50": acc}

# 2. expected signature with 1% out-and-back shocks
for M in [10_003, 50_003, 100_003, 500_003]:
    paths = [LOOP] * 495 + [out_and_back(M, 6) for _ in range(5)]
    true = np.mean([exact(LOOP)] * 495 + [np.zeros(30)] * 5, 0)
    err = lambda m: float(np.abs(m[14:] - true[14:]).max() / np.abs(true[14:]).max())
    R[f"2_expected_signature_M{M}"] = {
        "level4_relative_error": {"iisignature": err(np.mean([f_iis(p) for p in paths], 0)),
                                  "pysiglib": err(np.mean([f_psl(p) for p in paths], 0)),
                                  "sigring": err(np.mean([exact(p) for p in paths], 0))}}


# 3. small step after a big one, recovered with a plain f64 Chen product (exp(-v1) (x) S(v1 v2)) and exactly
def chen_f64(a, b):
    out = a + b
    for m in range(2, 4):
        for j in range(1, m):
            A, B = a[OFF[j - 1]:OFF[j]], b[OFF[m - j - 1]:OFF[m - j]]
            out[OFF[m - 1]:OFF[m]] += np.outer(A, B).ravel()
    return out


def exp_f64(v):
    l1 = np.array(v, dtype=np.float64)
    l2 = np.outer(l1, l1).ravel() / 2
    l3 = np.outer(l2, l1).ravel() / 3
    return np.concatenate([l1, l2, l3])


for M in [10**4, 10**6, 10**7]:
    v1, v2 = [M, M], [3, -7]
    full = exp_f64(v1)
    full = chen_f64(full, exp_f64(v2))                       # S(v1 v2) in f64
    rec = chen_f64(exp_f64([-M, -M]), full)                   # exp(-v1) (x) S(v1 v2)
    true3 = exp_f64(v2)[6:14]
    st = IntervalStore(2, 3, 64, 1.0)
    st.push_batch(np.array([v1, v2], dtype=np.int64))
    ex3 = st.interval(1, 2)[6:14]                             # exact: interval query, no float inverse
    R[f"3_small_step_recovery_M{M:.0e}"] = {"true_level3_max_abs": float(np.abs(true3).max()),
                                             "f64_level3_error": float(np.abs(rec[6:14] - true3).max()),
                                             "sigring_level3_error": float(np.abs(ex3 - true3).max())}


# 4. figure-8 motifs inside a big out-and-back excursion; same features (signature, levels 1-4) in both pipelines
def fig8(sgn, M):
    ccw = [[1, 0], [0, 1], [-1, 0], [0, -1]]
    cw = [[0, 1], [1, 0], [0, -1], [-1, 0]]
    core = (ccw + [[5, -3]] + cw + [[-5, 3]]) if sgn == 1 else (cw + [[5, -3]] + ccw + [[-5, 3]])
    return np.array([[M, M]] + core + [[-M, -M]])


def ridge_acc(X, y, ntr):
    mu, sd = X[:ntr].mean(0), X[:ntr].std(0) + 1e-12
    Xn = (X - mu) / sd
    w = np.linalg.solve(Xn[:ntr].T @ Xn[:ntr] + 1e-2 * np.eye(X.shape[1]), Xn[:ntr].T @ y[:ntr])
    return float(np.mean((Xn[ntr:] @ w) * y[ntr:] > 0))


for M in [10**5, 10**6, 10**7]:
    accs = {"iisignature": [], "sigring": []}
    for seed in range(5):
        r = np.random.default_rng(1000 + seed)
        P = [fig8(1 if k % 2 == 0 else -1, M + int(r.integers(-10, 11))) for k in range(400)]
        y = np.array([1.0 if k % 2 == 0 else -1.0 for k in range(400)])
        accs["iisignature"].append(ridge_acc(np.array([f_iis(p) for p in P]), y, 200))
        accs["sigring"].append(ridge_acc(np.array([exact(p) for p in P]), y, 200))
    assert np.abs(exact(fig8(1, M))[:6]).max() == 0  # levels 1 and 2 exactly zero
    R[f"4_figure8_M{M:.0e}"] = {k: {"mean_test_accuracy": float(np.mean(v)), "min": float(np.min(v))} for k, v in accs.items()}

print(json.dumps(R, indent=1))
json.dump(R, open("results.json", "w"), indent=1)
