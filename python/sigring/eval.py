"""Evaluate sigring against float pipelines on your own data, in one command.

    python -m sigring.eval --demo
    python -m sigring.eval --csv ticks.csv --col price:0.01 --col ts:time --depth 4 --window 64
    python -m sigring.eval --npy increments.npy            # (T, d) int64 increments

Columns are quantised exactly (decimal strings, no float rounding): `name:TICK` takes a level column (price, mid) and
uses differences of round(value / TICK); `name:time` turns timestamps (epoch ms or ISO strings) into elapsed ms;
`name:TICK:inc` takes a column that is already an increment (signed size, flow).

The report answers five questions with numbers from your data:
  1. Exactness   how often a float sliding signature (same algorithm, IEEE double) is wrong, and by how much
  2. Certificate how many windows sigring proves exact at 64 and at 128 bits
  3. Determinism two correct float kernels vs sigring's bit-identical integer fingerprint
  4. Intervals   signatures of arbitrary [i, j) ranges: float prefix + inverse (and pySigLib, if installed) vs exact
  5. Cost        time per tick for each engine
Nothing is sent anywhere; the report is printed and optionally written to --report (Markdown) and --json.
"""
from __future__ import annotations

import argparse
import csv
import json
import platform
import sys
import time
from decimal import ROUND_HALF_EVEN, Decimal

import numpy as np

from . import IntervalStore, WindowSig
from .baselines import FusedF64, PrefixInverseF64

# ----------------------------------------------------------------------------------------------------------------- data


def demo_increments(n: int = 400_000, seed: int = 7) -> tuple[np.ndarray, str]:
    """Synthetic (price ticks, elapsed ms) stream with heavy tails and session gaps, like an equity or futures tape."""
    rng = np.random.default_rng(seed)
    dp = np.round(rng.standard_t(2.5, n) * 3).astype(np.int64)
    dt = rng.exponential(250.0, n).astype(np.int64) + 1
    gaps = rng.choice(n, size=max(1, n // 50_000), replace=False)
    dt[gaps] = 6 * 3600 * 1000 + 30 * 60 * 1000            # 6.5-hour session break
    return np.stack([dp, dt], 1), "demo: synthetic heavy-tailed ticks (price in ticks, time in ms) with 6.5-hour gaps"


def _quantise(values: list[str], tick: str) -> np.ndarray:
    q = Decimal(tick)
    return np.array([int((Decimal(v) / q).to_integral_value(ROUND_HALF_EVEN)) for v in values], dtype=np.int64)


def _to_ms(values: list[str]) -> np.ndarray:
    try:
        return np.array([int(Decimal(v)) for v in values], dtype=np.int64)
    except Exception:
        return np.array(values, dtype="datetime64[ms]").astype(np.int64)


def load_csv(path: str, specs: list[str], max_events: int) -> tuple[np.ndarray, str]:
    parsed = []
    for s in specs:
        parts = s.split(":")
        if len(parts) < 2:
            sys.exit(f"bad --col {s!r}: use name:TICK, name:time or name:TICK:inc")
        parsed.append((parts[0], parts[1], len(parts) > 2 and parts[2] == "inc"))
    with open(path, newline="") as f:
        rd = csv.DictReader(f)
        missing = [c for c, _, _ in parsed if c not in (rd.fieldnames or [])]
        if missing:
            sys.exit(f"columns not found in {path}: {missing}; available: {rd.fieldnames}")
        cols: dict[str, list[str]] = {c: [] for c, _, _ in parsed}
        for k, row in enumerate(rd):
            if k > max_events:
                break
            for c in cols:
                cols[c].append(row[c].strip())
    out = []
    for c, tick, is_inc in parsed:
        v = _to_ms(cols[c]) if tick == "time" else _quantise(cols[c], tick)
        out.append(v[1:] if is_inc else np.diff(v))
    return np.stack(out, 1).astype(np.int64), f"{path}: " + ", ".join(specs)


# ------------------------------------------------------------------------------------------------------------- metrics


def rel_err(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Scale-relative error per row: worst entry error / largest exact entry."""
    den = np.abs(b).max(axis=1)
    den[den == 0] = 1.0
    return np.abs(a - b).max(axis=1) / den


def pct(x: float) -> str:
    return f"{100 * x:.2f}%" if x >= 1e-4 or x == 0 else f"{100 * x:.4f}%"


def timed(fn, *a):
    t = time.perf_counter()
    r = fn(*a)
    return r, time.perf_counter() - t


def evaluate(inc: np.ndarray, depth: int, window: int, queries: int, seed: int, max_rows: int) -> dict:
    T, d = inc.shape
    stride = max(1, (T - window + 1) // max_rows)
    r: dict = {"events": int(T), "d": int(d), "depth": depth, "window": window, "stride": stride}

    # 1-2. exactness and certificate on sliding windows
    ex128 = WindowSig(d, depth, window, 1.0, 128)
    s_ex, g128, lg128 = ex128.push_batch_checked(inc, "sig", stride)
    _, g64, _ = WindowSig(d, depth, window, 1.0, 64).push_batch_checked(inc, "sig", stride)
    s_f = FusedF64(d, depth, window, 1.0, "horner").push_batch(inc, "sig", stride)
    s_fn = FusedF64(d, depth, window, 1.0, "naive").push_batch(inc, "sig", stride)
    m = g128.astype(bool)
    e = rel_err(s_f[m], s_ex[m])
    r["windows_compared"] = int(m.sum())
    r["certified_i128"] = float(g128.mean())
    r["certified_i64"] = float(g64.mean())
    r["float_wrong_1e-6"] = float((e > 1e-6).mean()) if e.size else 0.0
    r["float_wrong_1pct"] = float((e > 1e-2).mean()) if e.size else 0.0
    r["float_wrong_100pct"] = float((e > 1.0).mean()) if e.size else 0.0
    r["float_worst_rel_err"] = float(e.max()) if e.size else 0.0
    r["float_median_rel_err"] = float(np.median(e)) if e.size else 0.0

    # 3. determinism
    r["fingerprint_i128"] = WindowSig(d, depth, window, 1.0, 128).fingerprint(inc)
    r["fingerprint_i64"] = WindowSig(d, depth, window, 1.0, 64).fingerprint(inc)
    r["fingerprint_f64_horner"] = FusedF64(d, depth, window, 1.0, "horner").fingerprint(inc)
    r["fingerprint_f64_naive"] = FusedF64(d, depth, window, 1.0, "naive").fingerprint(inc)
    diff = (s_f != s_fn).any(axis=1)
    r["float_kernels_disagree_bitwise"] = float(diff.mean())
    r["float_kernels_max_rel_gap"] = float(rel_err(s_f[m], s_fn[m]).max()) if m.any() else 0.0

    # log-signature
    l_ex, _, lg = WindowSig(d, depth, window, 1.0, 128).push_batch_checked(inc, "logsig_expanded_exact", stride)
    l_f = FusedF64(d, depth, window, 1.0, "horner").push_batch(inc, "logsig_expanded", stride)
    ml = lg.astype(bool)
    el = rel_err(l_f[ml], l_ex[ml])
    r["logsig_windows_compared"] = int(ml.sum())
    r["logsig_float_wrong_1e-6"] = float((el > 1e-6).mean()) if el.size else 0.0
    r["logsig_float_worst_rel_err"] = float(el.max()) if el.size else 0.0

    # 4. interval queries
    n_int = min(T, 300_000)
    sub = np.ascontiguousarray(inc[:n_int])
    st = IntervalStore(d, depth, 64, 1.0)
    _, t_build = timed(st.push_batch, sub)
    pf = PrefixInverseF64(d, depth, 1.0)
    pf.push_batch(sub)
    try:
        import pysiglib  # optional
        path = np.vstack([np.zeros((1, d)), np.cumsum(sub, 0)]).astype(np.float64)
        ps = pysiglib.SigStream(d, depth)
        for x in path:
            ps.push(x.copy())
        r["pysiglib_version"] = getattr(pysiglib, "__version__", "?")
    except Exception:
        ps = None
    rng = np.random.default_rng(seed)
    errs, errs_ps, lens, us_ex, us_f = [], [], [], [], []
    for _ in range(queries):
        L = int(10 ** rng.uniform(1, np.log10(max(11, n_int - 1))))
        L = min(L, n_int - 1)
        i = int(rng.integers(0, n_int - L))
        j = i + L
        if not st.interval_guard_ok(i, j):
            continue
        a, t1 = timed(st.interval, i, j)
        b, t2 = timed(pf.interval, i, j)
        us_ex.append(t1 * 1e6)
        us_f.append(t2 * 1e6)
        sc = np.abs(a).max() or 1.0
        errs.append(np.abs(a - b).max() / sc)
        if ps is not None:
            errs_ps.append(np.abs(np.asarray(ps.sig(i, j)).ravel() - a).max() / sc)
        lens.append(L)
    errs, lens = np.array(errs), np.array(lens)
    short = lens <= 1000
    r["interval_events"] = int(n_int)
    r["interval_queries"] = int(len(errs))
    r["interval_float_wrong_1e-6"] = float((errs > 1e-6).mean()) if errs.size else 0.0
    r["interval_float_wrong_1e-6_short"] = float((errs[short] > 1e-6).mean()) if short.any() else 0.0
    r["interval_float_worst_rel_err"] = float(errs.max()) if errs.size else 0.0
    if errs_ps:
        ep = np.array(errs_ps)
        r["interval_pysiglib_wrong_1e-6"] = float((ep > 1e-6).mean())
        r["interval_pysiglib_wrong_1e-6_short"] = float((ep[short] > 1e-6).mean()) if short.any() else 0.0
    r["interval_us_p50_exact"] = float(np.median(us_ex)) if us_ex else 0.0
    r["interval_us_p50_float"] = float(np.median(us_f)) if us_f else 0.0
    r["interval_bytes_exact"] = int(st.memory_bytes())
    r["interval_bytes_float_prefix"] = int(pf.memory_bytes())

    # 5. cost per tick
    for name, eng in [("i64", WindowSig(d, depth, window, 1.0, 64)), ("i128", WindowSig(d, depth, window, 1.0, 128)),
                      ("f64_fused", FusedF64(d, depth, window, 1.0, "horner"))]:
        _, t = timed(eng.ingest_batch, inc)
        r[f"ns_per_tick_{name}"] = t / T * 1e9
    try:
        import pysiglib
        k = min(2000, T - window)
        idx = np.random.default_rng(seed).integers(0, T - window, k)
        paths = [np.vstack([np.zeros((1, d)), np.cumsum(inc[i:i + window], 0)]).astype(np.float64) for i in idx]
        t = time.perf_counter()
        for p in paths:
            pysiglib.sig(p, depth)
        r["ns_per_tick_pysiglib_recompute"] = (time.perf_counter() - t) / k * 1e9
    except Exception:
        pass
    return r


# -------------------------------------------------------------------------------------------------------------- report


def render(r: dict, source: str) -> str:
    L = [f"# sigring evaluation report", "",
         f"Data: {source}  ",
         f"{r['events']:,} increments, d={r['d']}, depth N={r['depth']}, window W={r['window']}; "
         f"{r['windows_compared']:,} windows compared (every {r['stride']}). "
         f"Machine: {platform.machine()} {platform.system()}, Python {platform.python_version()}.", "",
         "| # | Question | Float pipeline | sigring |", "|---|---|---|---|",
         f"| 1 | Sliding windows wrong by more than 1e-6 (relative) | **{pct(r['float_wrong_1e-6'])}** "
         f"(>1%: {pct(r['float_wrong_1pct'])}, >100%: {pct(r['float_wrong_100pct'])}, worst {r['float_worst_rel_err']:.2g}) | 0, exact |",
         f"| 2 | Windows proven exact | none: float errors are silent | **{pct(r['certified_i128'])}** at 128 bits, {pct(r['certified_i64'])} at 64 bits |",
         f"| 3 | Same result from two correct implementations | **{pct(r['float_kernels_disagree_bitwise'])}** of windows differ bitwise "
         f"(up to {r['float_kernels_max_rel_gap']:.2g} relative) | identical fingerprint `{r['fingerprint_i128']}` on any machine |",
         f"| 3b | Log-signature wrong by more than 1e-6 | **{pct(r['logsig_float_wrong_1e-6'])}** (worst {r['logsig_float_worst_rel_err']:.2g}) | 0, exact integer log |",
    ]
    s = (f"| 4 | Interval [i, j) queries wrong by more than 1e-6 | float prefix + inverse: **{pct(r['interval_float_wrong_1e-6'])}** "
         f"({pct(r['interval_float_wrong_1e-6_short'])} for ranges up to 1,000 events)")
    if "interval_pysiglib_wrong_1e-6" in r:
        s += (f"; pySigLib {r.get('pysiglib_version', '')} SigStream: **{pct(r['interval_pysiglib_wrong_1e-6'])}** "
              f"({pct(r['interval_pysiglib_wrong_1e-6_short'])} short)")
    s += (f" | 0, exact; {r['interval_us_p50_exact']:.1f} µs median, "
          f"{r['interval_bytes_exact'] / max(1, r['interval_events']):.1f} B/event vs "
          f"{r['interval_bytes_float_prefix'] / max(1, r['interval_events']):.0f} B/event float |")
    L.append(s)
    c = (f"| 5 | Cost per tick (ns) | f64 fused {r['ns_per_tick_f64_fused']:.0f}")
    if "ns_per_tick_pysiglib_recompute" in r:
        c += f"; pySigLib recompute per window {r['ns_per_tick_pysiglib_recompute']:.0f}"
    c += f" | i64 {r['ns_per_tick_i64']:.0f}, i128 {r['ns_per_tick_i128']:.0f} |"
    L.append(c)
    v = []
    if r["float_wrong_1e-6"] > 0.01 or r["logsig_float_wrong_1e-6"] > 0.01:
        v.append("Float sliding signatures are not reliable on this data: a float pipeline returns wrong features "
                 "in a material share of windows, with no warning.")
    else:
        v.append("On this data, in these units, the float sliding update stays accurate. Coarser units or calmer data "
                 "help floats; the certificate, determinism and interval rows below still apply.")
    if r["interval_float_wrong_1e-6"] > 0.01:
        v.append("Interval queries from float prefixes are wrong for most short ranges; sigring answers them exactly.")
    if r["certified_i64"] < 0.999:
        v.append(f"Use bits=128: 64 bits certify only {pct(r['certified_i64'])} of windows here.")
    L += ["", "**Verdict**", ""] + [f"- {x}" for x in v]
    L += ["",
          "How to read it:",
          "- Row 1 compares the same algorithm in IEEE double with sigring's exact state, on windows sigring certifies.",
          "- Row 3: run this command on another machine or OS. The sigring fingerprint will match. Float results "
          "depend on kernel order, compiler flags (FMA) and hardware.",
          "- Row 4 uses the first {:,} increments and {:,} random ranges with log-uniform lengths.".format(
              r["interval_events"], r["interval_queries"]),
          "- Errors are scale-relative: the worst entry error divided by the largest exact entry of the window.",
          "",
          f"Fingerprints: i128 `{r['fingerprint_i128']}`, i64 `{r['fingerprint_i64']}` "
          "(equal when every window is certified at 64 bits), "
          f"f64 Horner `{r['fingerprint_f64_horner']}`, f64 naive `{r['fingerprint_f64_naive']}`.",
          "",
          "Measurements on the data and machine above; not a warranty of results elsewhere. "
          "Commercial use beyond a 30-day evaluation needs a licence: https://github.com/metapozza/sigring/blob/main/COMMERCIAL.md"]
    return "\n".join(L)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m sigring.eval", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--demo", action="store_true", help="synthetic heavy-tailed ticks with session gaps")
    src.add_argument("--csv", help="CSV file with a header row")
    src.add_argument("--npy", help="(T, d) int64 increments saved with numpy.save")
    ap.add_argument("--col", action="append", default=[], help="name:TICK | name:time | name:TICK:inc (repeat)")
    ap.add_argument("--depth", type=int, default=4)
    ap.add_argument("--window", type=int, default=64)
    ap.add_argument("--max-events", type=int, default=1_000_000)
    ap.add_argument("--max-windows", type=int, default=200_000, help="windows compared (evenly spaced)")
    ap.add_argument("--queries", type=int, default=2000)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--report", help="write the Markdown report here")
    ap.add_argument("--json", help="write all numbers here")
    a = ap.parse_args(argv)
    if a.demo:
        inc, source = demo_increments(min(400_000, a.max_events))
    elif a.npy:
        inc = np.load(a.npy).astype(np.int64)[: a.max_events]
        if inc.ndim == 1:
            inc = inc[:, None]
        source = a.npy
    else:
        if not a.col:
            ap.error("--csv needs at least one --col")
        inc, source = load_csv(a.csv, a.col, a.max_events)
    if len(inc) <= a.window + 10:
        ap.error(f"need more than {a.window + 10} increments, got {len(inc)}")
    r = evaluate(np.ascontiguousarray(inc), a.depth, a.window, a.queries, a.seed, a.max_windows)
    r["source"] = source
    txt = render(r, source)
    print(txt)
    if a.report:
        open(a.report, "w").write(txt + "\n")
    if a.json:
        json.dump(r, open(a.json, "w"), indent=1)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
