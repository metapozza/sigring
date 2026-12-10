"""Figures for the sigring moat benchmarks. Palette: reference categorical palette (dataviz skill), fixed per method."""
import glob, json, os, math
import numpy as np, pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap

OUT = 'figs'; os.makedirs(OUT, exist_ok=True)
TXT, TXT2, GRID, AXIS = '#191919', '#666666', '#e6e6e6', '#bdbdbd'
C = {'sigring': '#257de0', 'f64 fused': '#f47230', 'two-stack': '#00b894', 'recompute': '#f2a600', 'pysiglib': '#f2a600', 'iisignature': '#ee7fac', 'sigring 0.1.2 f64 log': '#6a4ce2'}
plt.rcParams.update({'font.family': 'DejaVu Sans', 'font.size': 10, 'axes.edgecolor': AXIS, 'axes.labelcolor': TXT2, 'xtick.color': TXT2, 'ytick.color': TXT2,
                     'axes.titlecolor': TXT, 'axes.titlesize': 12, 'axes.titleweight': 'bold', 'axes.spines.top': False, 'axes.spines.right': False,
                     'axes.grid': True, 'grid.color': GRID, 'grid.linewidth': 0.8, 'legend.frameon': False, 'figure.dpi': 150, 'savefig.bbox': 'tight'})
SER = {'amzn_lobster_q': 'AMZN book (NASDAQ)', 'btcusdt_perp_q': 'BTC perp quotes', 'ethusdt_perp_q': 'ETH perp quotes', 'xauusd_2024_q': 'Gold XAUUSD 2024',
       'btcusdt_spot_t': 'BTC spot trades', 'ethusdt_spot_t': 'ETH spot trades', 'solusdt_spot_t': 'SOL spot trades', 'xrpusdt_spot_t': 'XRP spot trades',
       'dogeusdt_spot_t': 'DOGE spot trades', 'bnbusdt_spot_t': 'BNB spot trades'}
ORDER = list(SER)
PATH = {'mt': '(price, time)', 'fl': '(price, flow)'}
def note(fig, text, y=-0.02): fig.text(0.0, y, text, fontsize=8, color=TXT2, ha='left', va='top')
def save(fig, name): fig.savefig(f'{OUT}/{name}.png'); plt.close(fig); print('wrote', name)

def load(fn):
    return [json.loads(l) for l in open(fn)] if os.path.exists(fn) else []

# ---------------------------------------------------------------- M1 headline heatmap
def fig_m1_heatmap():
    r = pd.DataFrame(load('results/m1.jsonl'))
    if r.empty: return
    r['bad_pct'] = r.apply(lambda x: 100 * x['above'][3] / max(x['cert_i128'], 1), axis=1)
    r['cfg'] = r.apply(lambda x: f"{x['path']} N={x['N']} W={x['W']}", axis=1)
    cfgs = [f'{p} N={n} W={w}' for p in ('mt', 'fl') for n in (3, 4) for w in (64, 256, 1024)]
    sers = [s for s in ORDER if s in set(r.series)]
    M = np.full((len(sers), len(cfgs)), np.nan)
    for i, s in enumerate(sers):
        for j, c in enumerate(cfgs):
            v = r[(r.series == s) & (r.cfg == c)]
            if len(v): M[i, j] = v.bad_pct.iloc[0]
    cmap = LinearSegmentedColormap.from_list('b', ['#f4f8fd', '#9cc4f0', '#257de0', '#0b3d78'])
    fig, ax = plt.subplots(figsize=(11, 0.45 * len(sers) + 1.8))
    Ml = np.log10(np.clip(M, 0.001, 100))
    ax.imshow(Ml, cmap=cmap, vmin=-3, vmax=2, aspect='auto')
    for i in range(len(sers)):
        for j in range(len(cfgs)):
            v = M[i, j]
            if np.isnan(v): continue
            s = '0' if v == 0 else (f'{v:.2g}' if v < 10 else f'{v:.0f}')
            ax.text(j, i, s, ha='center', va='center', fontsize=8, color='white' if Ml[i, j] > 0.5 else TXT)
    ax.set_xticks(range(len(cfgs)), [c.replace(' N', '\nN').replace(' W', '\nW').replace('mt', 'price,time').replace('fl', 'price,flow') for c in cfgs], fontsize=8)
    ax.set_yticks(range(len(sers)), [SER[s] for s in sers])
    ax.grid(False); [sp.set_visible(False) for sp in ax.spines.values()]
    ax.set_title('Float fused sliding update: % of windows with error > 1e-6 (sigring i128: 0 in every cell)', loc='left')
    note(fig, 'Scale-relative error (worst entry error / largest exact entry) of the f64 fused update vs the exact i128 state, over every window certified by the i128 guard. '
              'Up to 30M events per series (gold: 56M, full year).\nSources: Binance Vision (spot trades 2026-11-30..12-06, USD-M bookTicker 2024-03-01), Dukascopy XAUUSD 2024 (GitHub Touhid-HZ), LOBSTER AMZN 2012-06-21.')
    save(fig, 'M1_float_failure_heatmap')

def fig_m1_dist():
    r = load('results/m1.jsonl')
    sel = [x for x in r if x['N'] == 4 and x['W'] == 256 and x['path'] == 'mt']
    if not sel: return
    fig, ax = plt.subplots(figsize=(10, 5.2))
    edges = np.arange(-20, 21)
    sel.sort(key=lambda x: ORDER.index(x['series']))
    hi = {'xauusd_2024_q': C['f64 fused'], 'btcusdt_spot_t': '#7a3a1a', 'amzn_lobster_q': '#f9a77b'}
    for x in sel:
        h = np.array(x['hist_log10_from_-20'], float); h = h / h.sum()
        cdf = 1 - np.cumsum(h)
        col = hi.get(x['series'], '#c4c4c4'); lw = 2.2 if x['series'] in hi else 1.1
        ax.step(edges[1:], 100 * np.r_[cdf[:-1], 0], where='post', color=col, lw=lw, label=SER[x['series']] if x['series'] in hi else None, zorder=3 if x['series'] in hi else 2)
    ax.plot([], [], color='#c4c4c4', lw=1.1, label='other 7 series')
    ax.axvline(-6, color='#ec4647', lw=1, ls='--'); ax.text(-5.8, 60, 'error > 1e-6', color='#ec4647', fontsize=8)
    ax.set_xlim(-17, 6); ax.set_ylim(0, 100); ax.set_xlabel('log10 scale-relative error of the f64 fused state'); ax.set_ylabel('% of windows with error at least this large')
    ax.set_title('How wrong the float fused update gets on real streams (N=4, W=256, price+time)', loc='left')
    ax.legend(fontsize=8, loc='upper right')
    note(fig, 'Complementary CDF over all windows of each series (up to 30M events; gold: 56M). Same Horner kernel in f64 and in the integer ring; only the arithmetic differs. '
              'sigring i128: error exactly 0 in every one of these windows.')
    save(fig, 'M1_error_ccdf')

def fig_m1_trace():
    fs = [('xauusd_2024_q', 'mt', 4, 256), ('btcusdt_perp_q', 'mt', 4, 256), ('amzn_lobster_q', 'mt', 4, 64)]
    fs = [f for f in fs if os.path.exists(f'results/m1trace_{f[0]}_{f[1]}_N{f[2]}_W{f[3]}.csv')]
    if not fs: return
    fig, axs = plt.subplots(len(fs), 1, figsize=(10, 2.6 * len(fs)), sharex=False)
    axs = np.atleast_1d(axs)
    for ax, (s, p, n, w) in zip(axs, fs):
        t = pd.read_csv(f'results/m1trace_{s}_{p}_N{n}_W{w}.csv')
        e = t.err.replace(0, 1e-18)
        ax.scatter(t.tick / 1e6, e, s=2, color=C['f64 fused'], alpha=0.6, lw=0)
        ax.axhline(1e-6, color='#ec4647', lw=0.8, ls='--')
        ax.set_yscale('log'); ax.set_ylim(1e-18, max(10, e.max() * 5)); ax.set_ylabel('f64 error')
        ax.set_title(f'{SER[s]}  {PATH[p]}  N={n} W={w}: float error per window over time', loc='left', fontsize=10)
        nz = (t.err == 0).mean() * 100
        ax.text(0.995, 0.04, f'f64 exactly 0 in {nz:.0f}% of sampled windows (bottom edge); sigring: 0 at every point', transform=ax.transAxes, ha='right', color=C['sigring'], fontsize=8, fontweight='bold')
    axs[-1].set_xlabel('event index (millions)')
    note(fig, 'Sampled windows (about 3,000 per series). Points at 1e-18 are exactly 0. The float state never recovers once a large increment has passed through it.')
    fig.tight_layout(); save(fig, 'M1_error_over_time')

# ---------------------------------------------------------------- M4 certificate coverage
def fig_m4_cov():
    r = pd.DataFrame(load('results/m1.jsonl'))
    if r.empty: return
    r = r[(r.N == 4) & (r.W == 256)]
    sers = [s for s in ORDER if s in set(r.series)]
    fig, axs = plt.subplots(1, 2, figsize=(11, 0.4 * len(sers) + 1.8), sharey=True)
    for ax, p in zip(axs, ('mt', 'fl')):
        y = np.arange(len(sers))
        for k, (col, lab, a) in enumerate([('cert_i64', '64-bit (i64, Goldilocks)', 0.35), ('cert_68bit', '68-bit (BFV 4x17)', 0.6), ('cert_i128', '128-bit (i128)', 1.0)]):
            v = [100 * r[(r.series == s) & (r.path == p)][col].iloc[0] / r[(r.series == s) & (r.path == p)].windows.iloc[0] if len(r[(r.series == s) & (r.path == p)]) else np.nan for s in sers]
            ax.barh(y + (k - 1) * 0.27, v, height=0.25, color=C['sigring'], alpha=a, label=lab)
        ax.set_yticks(y, [SER[s] for s in sers]); ax.invert_yaxis(); ax.set_xlim(0, 100); ax.set_xlabel('% windows certified exact')
        ax.set_title(PATH[p] + ', N=4, W=256', loc='left', fontsize=10)
    axs[0].legend(fontsize=8, loc='lower left', bbox_to_anchor=(0, -0.35), ncol=3)
    fig.suptitle('The guard proves exactness per window; coverage by ring width', x=0.0, ha='left', fontweight='bold', color=TXT)
    note(fig, 'A window is certified when L1^N < limit of the ring; certified windows are exact by theorem. Float has no such certificate: its errors are silent.', y=-0.08)
    save(fig, 'M4_certificate_coverage')

# ---------------------------------------------------------------- M3 determinism
def fig_m3():
    if not os.path.exists('results/m3_c.txt'): return
    rows = [l.split() for l in open('results/m3_c.txt')]
    df = pd.DataFrame([(r[0], r[1].replace('bin_', ''), r[-2][4:], r[-1][4:]) for r in rows], columns=['series', 'build', 'int', 'dbl'])
    builds = list(dict.fromkeys(df.build)); sers = list(dict.fromkeys(df.series))
    fig, axs = plt.subplots(1, 2, figsize=(11, 4.2), sharey=True)
    for ax, col, title in [(axs[0], 'int', 'sigring integer ring'), (axs[1], 'dbl', 'same algorithm in IEEE double')]:
        M = np.zeros((len(builds), len(sers)))
        for j, s in enumerate(sers):
            ref = df[(df.series == s) & (df.build == 'gcc_O0')][col].iloc[0]
            for i, b in enumerate(builds):
                M[i, j] = 0 if df[(df.series == s) & (df.build == b)][col].iloc[0] == ref else 1
        ax.imshow(M, cmap=LinearSegmentedColormap.from_list('x', ['#dcebfb', '#f47230']), vmin=0, vmax=1, aspect='auto')
        for i in range(len(builds)):
            for j in range(len(sers)):
                ax.text(j, i, 'same' if M[i, j] == 0 else 'DIFF', ha='center', va='center', fontsize=8, color=TXT if M[i, j] == 0 else 'white')
        ax.set_xticks(range(len(sers)), [s.replace('_q_', '\n').replace('_t_', '\n') for s in sers], fontsize=8); ax.grid(False)
        ax.set_title(title, loc='left', fontsize=10)
    axs[0].set_yticks(range(len(builds)), [b.replace('_', ' ') for b in builds], fontsize=8)
    fig.suptitle('Bit-identical across compilers, flags and wasm32: hash of every window state vs gcc -O0', x=0.0, ha='left', fontweight='bold', color=TXT)
    note(fig, '1M real increments per series, d=2-3, N=4, W=256. FNV-1a hash over all 1M window states. FMA contraction (-march=native) changes float results; integers cannot change.', y=-0.02)
    fig.tight_layout(); save(fig, 'M3_determinism_builds')

# ---------------------------------------------------------------- M6 log-signature accuracy
def fig_m6():
    r = load('results/m6_compare.jsonl')
    if not r: return
    z = np.load('results/m6_toplevel_errors.npz')
    tags = [x['tag'] for x in r]
    meths = ['sigring 0.1.2 f64 log', 'pysiglib', 'iisignature']; keys = ['sigring_0.1.2_f64', 'pysiglib', 'iisignature']
    fig, ax = plt.subplots(figsize=(11, 5))
    for k, (m, key) in enumerate(zip(meths, keys)):
        data = [np.log10(np.clip(z[f'{t}|{key}'], 1e-18, None)) for t in tags]
        pos = np.arange(len(tags)) * 4 + k
        bp = ax.boxplot(data, positions=pos, widths=0.8, patch_artist=True, showfliers=True, flierprops=dict(marker='.', ms=2, mec=C[m], alpha=0.4), medianprops=dict(color=TXT), whis=(1, 99))
        for b in bp['boxes']: b.set_facecolor(C[m]); b.set_alpha(0.75); b.set_edgecolor(C[m])
        ax.plot([], [], color=C[m], lw=6, label=m)
    ax.axhline(-6, color='#ec4647', lw=0.8, ls='--')
    lab = [SER[x['series']] + '\n' + PATH[x['path']] for x in r]
    ax.set_xticks(np.arange(len(tags)) * 4 + 1, lab, fontsize=7.5)
    ax.set_ylabel('log10 error, level-4 log coordinates\n(relative to the level scale)'); ax.set_ylim(-18.5, 1)
    ax.set_title('Log-signature on real windows: float libraries vs sigring exact integer log (error 0)', loc='left')
    ax.legend(fontsize=8, loc='upper left', ncol=3)
    note(fig, '2,000 windows per series (W=256 events, N=4), each certified by log_guard_ok. Reference: sigring log_signature_expanded_exact (one rounding per entry). '
              'pySigLib log_sig(method=0), iisignature logsig("X"). Whiskers: 1st-99th percentile.')
    save(fig, 'M6_logsig_accuracy')

# ---------------------------------------------------------------- M5 interval queries
def fig_m5():
    fs = sorted(glob.glob('results/m5_*.csv'))
    if not fs: return
    fig, axs = plt.subplots(1, 2, figsize=(12, 4.8))
    greys = plt.cm.Greys(np.linspace(0.4, 0.85, len(fs)))
    for k, f in enumerate(fs):
        s = f.split('m5_')[1].rsplit('_', 2)[0]; d = pd.read_csv(f); d = d[d.certified == 1]
        axs[0].scatter(d.len, d.err_float_inverse.clip(lower=1e-18), s=3, alpha=0.5, color=[C['f64 fused'], '#c94f12', '#f9a77b', '#7a3a1a'][k % 4], lw=0, label=SER[s])
    axs[0].axhline(1e-6, color='#ec4647', lw=0.8, ls='--')
    axs[0].set_xscale('log'); axs[0].set_yscale('log'); axs[0].set_xlabel('interval length (events)'); axs[0].set_ylabel('scale-relative error')
    axs[0].set_title('Float prefix + inverse: error per query', loc='left', fontsize=10)
    axs[0].text(0.02, 0.03, 'sigring PrefixStore (antipode, i128): 0 for every query', transform=axs[0].transAxes, color=C['sigring'], fontsize=8, fontweight='bold')
    axs[0].legend(fontsize=7, markerscale=4, loc='upper left')
    d = pd.concat([pd.read_csv(f) for f in fs])
    bins = np.logspace(1, 6.5, 14); d['b'] = pd.cut(d.len, bins)
    g = d.groupby('b', observed=True).agg(len=('len', 'median'), ex=('us_exact', 'median'), inv=('us_float_inverse', 'median'), rec=('us_float_recompute', 'median')).dropna(subset=['len'])
    axs[1].plot(g.len, g.ex, 'o-', color=C['sigring'], lw=2, ms=5, label='sigring CheckpointPrefixStore k=64 (exact)')
    axs[1].plot(g.len, g.inv, 's-', color=C['f64 fused'], lw=2, ms=5, label='float prefix + inverse (fast, wrong)')
    axs[1].plot(g.len, g.rec, '^-', color=C['recompute'], lw=2, ms=5, label='float recompute (accurate, O(length))')
    axs[1].set_xscale('log'); axs[1].set_yscale('log'); axs[1].set_xlabel('interval length (events)'); axs[1].set_ylabel('median query time (us)')
    axs[1].set_title('Query latency', loc='left', fontsize=10); axs[1].legend(fontsize=7.5, loc='upper left')
    fig.suptitle('Arbitrary-interval signatures over long real histories: exact and O(1) vs fast-but-wrong or exact-but-linear', x=0.0, ha='left', fontweight='bold', color=TXT)
    note(fig, '3,000 random intervals per series over the first 3M events (AMZN: full day), log-uniform lengths, d=2-3, N=4. Recompute timed for lengths up to 200k. '
              'Latency: median per length bin, single core of an idle 2.3 GHz Xeon sandbox.', y=-0.02)
    fig.tight_layout(); save(fig, 'M5_interval_queries')

# ---------------------------------------------------------------- M2 latency and memory, M8 scaling
MLAB = {'i64': 'sigring i64', 'i128': 'sigring i128', 'goldilocks': 'sigring Goldilocks', 'f64fused': 'f64 fused (inverse)', 'twostack': 'f64 two-stack (SWAG)', 'recompute': 'f64 recompute per window'}
MCOL = {'i64': C['sigring'], 'i128': '#7fb2ec', 'goldilocks': '#b9d4f4', 'f64fused': C['f64 fused'], 'twostack': C['two-stack'], 'recompute': C['recompute']}
def fig_m2():
    r = pd.DataFrame(load('results/m2.jsonl'))
    if r.empty: return
    r = r[~r.path.str.startswith('c')]
    for (s, p), g in r.groupby(['series', 'path']):
        fig, axs = plt.subplots(1, 3, figsize=(13, 4.3))
        meths = [m for m in ['i64', 'i128', 'goldilocks', 'f64fused', 'twostack', 'recompute'] if m in set(g.method)]
        Ws = sorted(g.W.unique()); x = np.arange(len(Ws)); bw = 0.8 / len(meths)
        for ax, col, title in [(axs[0], 'ns_p50', 'median'), (axs[1], 'ns_p999', '99.9th percentile')]:
            for k, m in enumerate(meths):
                v = [g[(g.W == w) & (g.method == m)][col].iloc[0] if len(g[(g.W == w) & (g.method == m)]) else np.nan for w in Ws]
                ax.bar(x + (k - len(meths) / 2 + 0.5) * bw, v, width=bw * 0.92, color=MCOL[m], label=MLAB[m])
            ax.set_yscale('log'); ax.set_xticks(x, [f'W={w}' for w in Ws]); ax.set_ylabel('ns per tick'); ax.set_title(f'Per-tick latency, {title}', loc='left', fontsize=10)
        for m in meths:
            v = [g[(g.W == w) & (g.method == m)].mem_bytes.iloc[0] / 1024 if len(g[(g.W == w) & (g.method == m)]) else np.nan for w in Ws]
            axs[2].plot(Ws, v, 'o-', color=MCOL[m], lw=2, label=MLAB[m])
        axs[2].text(0.03, 0.30, 'sigring i64, f64 fused and recompute overlap:\nstate + window buffer only', transform=axs[2].transAxes, fontsize=7.5, color=TXT2)
        axs[2].set_xscale('log', base=2); axs[2].set_yscale('log'); axs[2].set_xlabel('window W (events)'); axs[2].set_ylabel('KiB per stream'); axs[2].set_title('Memory per stream', loc='left', fontsize=10)
        axs[0].legend(fontsize=7, loc='upper left')
        d = g.d.iloc[0]
        fig.suptitle(f'{SER[s]} {PATH[p]}, d={d}, N=4: cost per tick is flat in W; float two-stack has O(W) spikes; recompute grows with W', x=0.0, ha='left', fontweight='bold', color=TXT, fontsize=11)
        note(fig, f'{int(g.ticks.max()):,} real events (recompute: 200,000). Per-tick time includes one push, one pop and the state read. Single core, 2.3 GHz Xeon sandbox.', y=-0.02)
        fig.tight_layout(); save(fig, f'M2_latency_memory_{s}_{p}')

def fig_m8():
    r = pd.DataFrame(load('results/m2.jsonl'))
    if r.empty: return
    r = r[r.path.str.startswith('c')].copy()
    if r.empty: return
    r['dim'] = r.apply(lambda x: sum(x['d'] ** k for k in range(1, x['N'] + 1)), axis=1)
    base = r[r.method == 'f64fused'].set_index(['d', 'N']).ns_mean
    fig, ax = plt.subplots(figsize=(10, 5))
    for m in ['i64', 'i128', 'twostack']:
        g = r[r.method == m].copy(); g['ratio'] = g.apply(lambda x: x['ns_mean'] / base.loc[(x['d'], x['N'])], axis=1); g = g.sort_values('dim')
        ax.plot(g.dim, g.ratio, 'o', color=MCOL[m], ms=6, label=MLAB[m])
        ax.plot(g.dim, g.ratio.rolling(3, center=True, min_periods=1).median(), '-', color=MCOL[m], lw=1.5, alpha=0.7)
    ax.axhline(1, color=C['f64 fused'], lw=1.5, label='f64 fused (inverse) = 1')
    ax.set_xscale('log'); ax.set_ylim(0, 4.5); ax.set_xlabel('signature dimension (sum of d^k, k=1..N)'); ax.set_ylabel('mean cost per tick / f64 fused')
    ax.set_title('Speed is not the moat: i64 costs 1.0-1.7x the fastest float update, i128 1.2-4x', loc='left')
    ax.legend(fontsize=8, loc='upper left')
    note(fig, 'BTC spot trades, 500,000 events per point; d=2..6, N=2..4, W=256; channels from (price change, signed size, size, time, count, sign). Line: rolling median.')
    save(fig, 'M8_scaling_dimension')

# ---------------------------------------------------------------- M7 decision impact
def fig_m7():
    r = load('results/m7_signal.jsonl')
    if not r: return
    r.sort(key=lambda x: ORDER.index(x['series']))
    short = {'amzn_lobster_q': 'AMZN', 'btcusdt_perp_q': 'BTC perp', 'ethusdt_perp_q': 'ETH perp', 'xauusd_2024_q': 'Gold 2024', 'btcusdt_spot_t': 'BTC spot', 'ethusdt_spot_t': 'ETH spot'}
    lab = [short.get(x['series'], x['series']) + '\n' + PATH[x['path']] for x in r]
    pipes = [('zscore', 'global z-score'), ('rank', 'rank transform'), ('per_window_shape', 'per-window shape (scale-invariant)')]
    shades = [0.35, 0.65, 1.0]
    fig, axs = plt.subplots(1, 2, figsize=(13, 4.8))
    x = np.arange(len(r)); bw = 0.26
    for k, (p_, name) in enumerate(pipes):
        v = [100 * (1 - z[p_]['trade_set_jaccard']) for z in r]
        axs[0].bar(x + (k - 1) * bw, v, width=bw * 0.92, color=C['f64 fused'], alpha=shades[k], label=name)
        dv = [z[p_]['ic_float_same_model'] - z[p_]['ic_exact'] for z in r]
        axs[1].bar(x + (k - 1) * bw, dv, width=bw * 0.92, color=C['f64 fused'], alpha=shades[k], label=name)
    axs[0].set_ylabel('% of trades that differ (1 - Jaccard)'); axs[0].set_title('Strong-signal trades taken with float vs exact features', loc='left', fontsize=10)
    axs[1].axhline(0, color=AXIS, lw=1); axs[1].set_ylabel('IC with float features - IC with exact'); axs[1].set_title('Change in information coefficient, same model', loc='left', fontsize=10)
    for ax in axs: ax.set_xticks(x, lab, fontsize=8)
    for k, z in enumerate(r):
        if z['series'] == 'xauusd_2024_q': axs[1].annotate(f"IC {z['per_window_shape']['ic_exact']:.3f} -> {z['per_window_shape']['ic_float_same_model']:.4f}", (k + bw, z['per_window_shape']['ic_float_same_model'] - z['per_window_shape']['ic_exact']), xytext=(k - 2.6, -0.040), fontsize=8, color=TXT2, arrowprops=dict(arrowstyle='-', color=AXIS))
    axs[0].legend(fontsize=8, loc='upper left')
    fig.suptitle('Float errors leave z-scored linear models untouched but change decisions with per-window or rank features', x=0.0, ha='left', fontweight='bold', color=TXT)
    note(fig, 'Ridge on signature features (N=4, W=256) fitted on the first 60% with exact features, applied to exact and to f64-fused features on the last 40%. Target: price change over the next 200 events. '
              'Strong signals: |prediction| above the 90th percentile.\nNo costs, overlapping horizons, tick-level bid-ask bounce included: this measures disagreement between pipelines, not tradable alpha.', y=-0.02)
    fig.tight_layout(); save(fig, 'M7_decision_impact')

# ---------------------------------------------------------------- DuckDB exact index prototype
def fig_duckdb():
    if not os.path.exists('results/duckdb_latency.csv'): return
    d = pd.read_csv('results/duckdb_latency.csv'); m = load('results/duckdb_index.jsonl')[0]
    fig, ax = plt.subplots(figsize=(10, 5))
    for fn, col, lab in [('sig_recompute', C['recompute'], 'SQL UDF: fetch trades + pySigLib recompute'), ('sig_exact', C['sigring'], 'SQL UDF: sigring IntervalStore (exact)')]:
        g = d[d.fn == fn]; ax.scatter(g.trades.clip(lower=1), g.us, s=10, color=col, alpha=0.7, lw=0, label=lab)
    ax.set_xscale('log'); ax.set_yscale('log'); ax.set_xlabel('trades in the queried interval'); ax.set_ylabel('query latency in DuckDB (us)')
    ax.set_title(f"Signature of any time range inside DuckDB: flat cost with the index ({m['rows'] / 1e6:.0f}M real trades, 6 pairs)", loc='left')
    ax.legend(fontsize=8, loc='upper left', markerscale=2)
    note(fig, f"Per-query latency including DuckDB call overhead, 300 random intervals (1 s to 1 day). Batch: 1-minute bars {m['q1_sig_exact_us_per_bar']} vs {m['q1_sig_recompute_us_per_bar']} us per bar; "
              f"2,000 random ranges {m['q2_sig_exact_us_per_query']} vs {m['q2_sig_recompute_us_per_query']} us per query.\nIndex: {m['index_bytes'] / 1e6:.0f} MB, built in {m['index_build_s']} s. "
              f"Recompute agrees with the exact index to {m['q1_max_rel_diff_recompute_vs_exact']:.0e}. Python UDF prototype, not a native extension.")
    save(fig, 'DuckDB_exact_index')

# ---------------------------------------------------------------- oracle manipulation
def fig_oracle():
    if not os.path.exists('results/oracle_manipulation.json'): return
    r = json.load(open('results/oracle_manipulation.json'))
    fig, axs = plt.subplots(1, 2, figsize=(12, 4.6), sharey=True)
    for ax, W in zip(axs, (150, 300)):
        rows = [x for x in r['rows'] if x['W'] == W and x['m'] == 1]
        dl = [100 * x['delta'] for x in rows]
        for key, col, lab in [('twap_rel', C['sigring'], 'TWAP (price error)'), ('rv_rel', C['f64 fused'], 'realised variance (lead-lag accumulator)'), ('rv_clipped_rel', C['two-stack'], 'realised variance, clipped increments')]:
            med = [100 * x[key][1] for x in rows]; lo = [100 * x[key][0] for x in rows]; hi = [100 * x[key][2] for x in rows]
            ax.plot(dl, med, 'o-', color=col, lw=2, label=lab)
        ax.set_xscale('log'); ax.set_yscale('log'); ax.set_xlabel('one-block price push by the attacker (%)')
        ax.set_title(f'window {W} blocks ({W * 12 // 60} min)', loc='left', fontsize=10)
    axs[0].set_ylabel('median oracle distortion (%)'); axs[0].legend(fontsize=8, loc='upper left')
    fig.suptitle('A volatility accumulator is far easier to move than a TWAP; clipping caps but does not remove it', x=0.0, ha='left', fontweight='bold', color=TXT)
    note(fig, f"Binance BTCUSDT trades, 7 days, last trade per 12 s block ({r['blocks']:,} blocks), every window position after a calibration day. Clip level: 99.9th percentile of day-1 block changes ({r['clip_ticks']:.0f} ticks). "
              "Attack of 1 block shown; 3 and 10 blocks scale TWAP linearly and leave variance almost unchanged.", y=-0.02)
    fig.tight_layout(); save(fig, 'Oracle_manipulation')

# ---------------------------------------------------------------- M7b normalisations from the literature
def fig_m7b():
    r = load('results/m7b_norm.jsonl')
    if not r: return
    r.sort(key=lambda x: ORDER.index(x['series']))
    short = {'amzn_lobster_q': 'AMZN', 'btcusdt_perp_q': 'BTC perp', 'ethusdt_perp_q': 'ETH perp', 'xauusd_2024_q': 'Gold 2024', 'btcusdt_spot_t': 'BTC spot', 'ethusdt_spot_t': 'ETH spot'}
    rows = [short[x['series']] + ' ' + PATH[x['path']] for x in r]
    pipes = [('raw_z', 'raw\nz-score'), ('logsig_z', 'log-sig\nz-score'), ('pathlen', 'path-length\nscaling'), ('logsig_pathlen', 'log-sig\npath-length'), ('tensor_norm', 'tensor norm.\n(Chevyrev-\nOberhauser)'), ('shape', 'per-window\nshape')]
    cmap = LinearSegmentedColormap.from_list('o', ['#fdf3ec', '#f9b48c', '#f47230', '#8a3108'])
    fig, axs = plt.subplots(1, 2, figsize=(13, 0.5 * len(rows) + 2.4), sharey=True)
    for ax, model, title in [(axs[0], 'ridge', 'ridge regression'), (axs[1], 'gbm', 'gradient boosting')]:
        M = np.array([[100 * x[p][model]['strong_trades_differ'] for p, _ in pipes] for x in r])
        ax.imshow(M, cmap=cmap, vmin=0, vmax=80, aspect='auto')
        for i in range(M.shape[0]):
            for j in range(M.shape[1]):
                ax.text(j, i, f'{M[i, j]:.0f}' if M[i, j] >= 1 else ('<1' if M[i, j] > 0 else '0'), ha='center', va='center', fontsize=8, color='white' if M[i, j] > 40 else TXT)
        ax.set_xticks(range(len(pipes)), [l for _, l in pipes], fontsize=7.5); ax.grid(False); ax.set_title(title, loc='left', fontsize=10)
    axs[0].set_yticks(range(len(rows)), rows, fontsize=8)
    fig.suptitle('% of strong-signal trades that change when float features replace exact ones, by normalisation', x=0.0, ha='left', fontweight='bold', color=TXT)
    note(fig, 'Model fitted on exact features (first 60%), applied to exact and to f64-fused features (last 40%); N=4, W=256, about 200,000 samples per series (AMZN 3,100). '
              'Strong trades: |prediction| above the 90th percentile.\nTarget: price change over the next 200 events. Disagreement between pipelines, not tradable alpha.', y=-0.02)
    fig.tight_layout(); save(fig, 'M7b_normalisations')

if __name__ == '__main__':
    for f in [fig_m1_heatmap, fig_m1_dist, fig_m1_trace, fig_m4_cov, fig_m3, fig_m6, fig_m5, fig_m2, fig_m8, fig_m7, fig_duckdb, fig_oracle, fig_m7b]:
        try: f()
        except Exception as e: print('FAILED', f.__name__, e)
