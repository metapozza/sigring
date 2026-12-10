"""README hero figure. Every value is taken from results/ (see the source for the file and field of each row)."""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

rows = [  # (label, % of results wrong by >1e-6 in the float alternative, source)
    ("Two correct f64 kernels give different bits\nBTC spot (price, flow), N=4, W=256", 99.99, "M3, results/m3_rust.jsonl"),
    ("f64 sliding signature, gold 2024\nN=4, W=64", 99.3, "M1, results/m1.jsonl"),
    ("pySigLib 4.2 SigStream interval queries\ngold, ranges up to 1,000 events", 95.3, "results/pysiglib_sigstream.jsonl"),
    ("pySigLib 4.2 SigStream interval queries\ngold, all ranges", 57.1, "results/pysiglib_sigstream.jsonl"),
    ("pySigLib / iisignature log-signature\nBTC perp, level 4", 33.0, "M6, results/m6_compare.jsonl"),
    ("f64 sliding signature, all 10 series\n2.39 billion windows", 25.7, "M1, results/m1.jsonl"),
]
fig, ax = plt.subplots(figsize=(9, 4.6), dpi=150)
y = list(range(len(rows)))[::-1]
ax.barh(y, [r[1] for r in rows], height=0.5, color="#f47230")
for yi, r in zip(y, rows):
    ax.text(r[1] + 1, yi, f"{r[1]:g}%", va="center", fontsize=10, color="#1a1a1a")
    ax.text(124, yi, "0", va="center", ha="center", fontsize=11, color="#257de0", fontweight="bold")
ax.set_yticks(y, [r[0] for r in rows], fontsize=9)
ax.set_xlim(0, 130)
ax.set_xticks([0, 25, 50, 75, 100], ["0%", "25%", "50%", "75%", "100%"], fontsize=9, color="#555")
ax.text(124, len(rows) - 0.35, "sigring", ha="center", fontsize=10, color="#257de0", fontweight="bold")
ax.text(50, len(rows) - 0.35, "float alternative: share of results affected", ha="center", fontsize=10, color="#1a1a1a")
for s in ("top", "right", "left"):
    ax.spines[s].set_visible(False)
ax.spines["bottom"].set_color("#bbb")
ax.tick_params(axis="y", length=0)
ax.grid(axis="x", color="#eee", linewidth=0.8)
ax.set_axisbelow(True)
fig.text(0.01, 0.015, "Real market data (Binance, Dukascopy gold 2024, LOBSTER AMZN). Errors are scale-relative.\n"
         "Rows 2-6: wrong by more than 1e-6. Top row: windows where two float kernels disagree bitwise.", fontsize=7.5, color="#666")
fig.tight_layout(rect=(0, 0.07, 1, 1))
fig.savefig("../../docs/img/moats.png")
