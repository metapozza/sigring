"""Prototype: an exact signature index inside DuckDB.

sig_exact(symbol, t0_us, t1_us) returns the depth-4 signature of the (price, time) path of the trades in
[t0, t1), answered from a per-symbol sigring IntervalStore (exact, cost independent of the interval length).
Baseline: sig_recompute(...) fetches the same trades and recomputes with pySigLib (accurate, cost linear in length).
Data: Binance spot trades (6 pairs, first N_PER rows each), converted to exact integers by convert.rs.
"""
import json, sys, time
import numpy as np, pyarrow as pa, duckdb, pysiglib
from sigring import IntervalStore

N_PER = int(sys.argv[1]) if len(sys.argv) > 1 else 3_000_000
SYMS = ['btcusdt', 'ethusdt', 'solusdt', 'xrpusdt', 'dogeusdt', 'bnbusdt']
D, NDEPTH = 2, 4

ts, inc, store, frames = {}, {}, {}, []
t_build = 0.0
for s in SYMS:
    raw = np.fromfile(f'data/{s}_spot_t.bin', dtype='<i8', count=4 * (N_PER + 1)).reshape(-1, 4)
    t_us, price = raw[:, 0], raw[:, 1]
    tick = np.gcd.reduce(price); p_ticks = price // tick
    x = np.stack([np.diff(p_ticks), np.diff(t_us // 1000)], axis=1).astype(np.int64)   # (price ticks, ms)
    ts[s] = t_us[1:]; inc[s] = x
    t0 = time.perf_counter(); st = IntervalStore(d=D, n=NDEPTH, checkpoint=64, scale=1.0, bits=128); st.push_batch(x); t_build += time.perf_counter() - t0
    store[s] = st
    frames.append(pa.table({'symbol': pa.array([s] * len(x)), 't_us': ts[s], 'dp': x[:, 0], 'dt_ms': x[:, 1]}))
rows = sum(len(v) for v in inc.values())
mem = sum(st.memory_bytes() for st in store.values())
con = duckdb.connect()
con.register('trades_arrow', pa.concat_tables(frames)); con.execute('CREATE TABLE trades AS SELECT * FROM trades_arrow')

def bounds(sym, a, b):
    t = ts[sym]; return int(np.searchsorted(t, a, 'left')), int(np.searchsorted(t, b, 'left'))

def sig_exact(sym, a, b):
    out = []
    for s_, a_, b_ in zip(sym.to_pylist(), a.to_pylist(), b.to_pylist()):
        i, j = bounds(s_, a_, b_); out.append(store[s_].interval(i, j).tolist())
    return pa.array(out, type=pa.list_(pa.float64()))

def sig_recompute(sym, a, b):
    out = []
    for s_, a_, b_ in zip(sym.to_pylist(), a.to_pylist(), b.to_pylist()):
        i, j = bounds(s_, a_, b_)
        path = np.vstack([np.zeros((1, D)), np.cumsum(inc[s_][i:j], axis=0)]).astype(np.float64)
        out.append(np.asarray(pysiglib.signature(path, NDEPTH)).ravel()[-30:].tolist() if j > i else [0.0] * 30)
    return pa.array(out, type=pa.list_(pa.float64()))

for name, f in [('sig_exact', sig_exact), ('sig_recompute', sig_recompute)]:
    con.create_function(name, f, ['VARCHAR', 'BIGINT', 'BIGINT'], 'DOUBLE[]', type='arrow')

res = dict(exp='duckdb_index', rows=rows, symbols=len(SYMS), index_build_s=round(t_build, 2), index_bytes=mem)
# Q1: one signature per 1-minute bar per symbol (SQL GROUP BY over bars)
con.execute("CREATE TABLE bars AS SELECT symbol, (t_us // 60000000) * 60000000 AS t0, (t_us // 60000000) * 60000000 + 60000000 AS t1, count(*) AS n FROM trades GROUP BY ALL")
nb, avg = con.execute('SELECT count(*), avg(n) FROM bars').fetchone()
for fn in ('sig_exact', 'sig_recompute'):
    t0 = time.perf_counter(); r = con.execute(f'SELECT symbol, t0, {fn}(symbol, t0, t1) AS s FROM bars ORDER BY symbol, t0').fetchall(); dt = time.perf_counter() - t0
    res[f'q1_{fn}_s'] = round(dt, 3); res[f'q1_{fn}_us_per_bar'] = round(dt / nb * 1e6, 1)
    if fn == 'sig_exact': q1_exact = np.array([x[2] for x in r])
    else: q1_rec = np.array([x[2] for x in r])
sc = np.abs(q1_exact).max(1); sc[sc == 0] = 1
res.update(q1_bars=nb, q1_avg_trades_per_bar=round(avg, 1), q1_max_rel_diff_recompute_vs_exact=float((np.abs(q1_rec - q1_exact).max(1) / sc).max()))
# Q2: arbitrary intervals, log-uniform lengths from 1 second to 1 day, 2,000 queries
rng = np.random.default_rng(5); qs = []
for _ in range(2000):
    s = SYMS[rng.integers(len(SYMS))]; t = ts[s]; L = int(10 ** rng.uniform(6, np.log10(min(86_400e6, (t[-1] - t[0]) * 0.9))))
    a = int(rng.integers(t[0], t[-1] - L)); qs.append((s, a, a + L))
con.execute('CREATE TABLE q2 (symbol VARCHAR, t0 BIGINT, t1 BIGINT)'); con.executemany('INSERT INTO q2 VALUES (?, ?, ?)', qs)
n_in = con.execute('SELECT avg(j - i), max(j - i) FROM (SELECT 0 AS i, 0 AS j) ').fetchone()
lens = np.array([np.diff(bounds(s, a, b))[0] for s, a, b in qs])
for fn in ('sig_exact', 'sig_recompute'):
    t0 = time.perf_counter(); con.execute(f'SELECT {fn}(symbol, t0, t1) FROM q2').fetchall(); dt = time.perf_counter() - t0
    res[f'q2_{fn}_s'] = round(dt, 3); res[f'q2_{fn}_us_per_query'] = round(dt / len(qs) * 1e6, 1)
res.update(q2_queries=len(qs), q2_median_trades=int(np.median(lens)), q2_max_trades=int(lens.max()))
# per-length latency of the two UDF paths, one query at a time
lat = []
for s, a, b in qs[:300]:
    n_ = int(np.diff(bounds(s, a, b))[0])
    for fn in ('sig_exact', 'sig_recompute'):
        t0 = time.perf_counter(); con.execute(f"SELECT {fn}(?, ?, ?)", [s, a, b]).fetchall(); lat.append((fn, n_, (time.perf_counter() - t0) * 1e6))
with open('results/duckdb_latency.csv', 'w') as f:
    f.write('fn,trades,us\n'); [f.write(f'{a},{b},{c:.1f}\n') for a, b, c in lat]
print(json.dumps(res)); open('results/duckdb_index.jsonl', 'w').write(json.dumps(res) + '\n')
