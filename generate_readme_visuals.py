"""Generate the README charts from the 10-core integrated backtest equity file.

    python generate_readme_visuals.py

Reads  research/core_backtest/core10_equity.csv
Writes assets/equity_curve.png and assets/yearly_returns.png
"""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent
CSV = ROOT / "research" / "core_backtest" / "core10_equity.csv"
OUT = ROOT / "assets"

BG, FG, GREEN, ACCENT, DIM, RED = "#0d1117", "#c9d1d9", "#3fb950", "#58a6ff", "#30363d", "#f85149"
plt.rcParams.update({
    "font.family": "DejaVu Sans", "axes.edgecolor": DIM, "axes.labelcolor": FG,
    "xtick.color": FG, "ytick.color": FG, "text.color": FG,
    "savefig.facecolor": BG, "figure.facecolor": BG, "axes.facecolor": BG,
})

df = pd.read_csv(CSV)
eq = pd.Series(df["equity"].values, index=pd.to_datetime(df["time"], utc=True).dt.tz_localize(None))
start = eq.iloc[0]
dd = (eq / eq.cummax() - 1) * 100
total = (eq.iloc[-1] / start - 1) * 100

# 1. equity curve with drawdown panel
fig, (a1, a2) = plt.subplots(2, 1, figsize=(14, 7), sharex=True, gridspec_kw={"height_ratios": [3, 1]})
a1.fill_between(eq.index, start, eq.values, color=GREEN, alpha=0.12)
a1.plot(eq.index, eq.values, color=GREEN, linewidth=1.6)
a1.axhline(start, color=DIM, linewidth=0.8, linestyle="--")
a1.set_yscale("log")
a1.set_yticks([200_000, 400_000, 800_000, 1_600_000])
a1.get_yaxis().set_major_formatter(plt.FuncFormatter(lambda v, _: f"${v/1000:,.0f}K"))
a1.minorticks_off()
a1.set_title(f"10-core book, integrated backtest (not live results)   {eq.index[0]:%Y-%m} to {eq.index[-1]:%Y-%m}   "
             f"{total:+.0f}%   max drawdown {dd.min():.1f}%", fontsize=12, loc="left", pad=12)
a1.grid(color=DIM, linewidth=0.4, alpha=0.6)
a2.fill_between(dd.index, 0, dd.values, color=RED, alpha=0.35)
a2.plot(dd.index, dd.values, color=RED, linewidth=0.9)
a2.set_ylabel("Drawdown %")
a2.grid(color=DIM, linewidth=0.4, alpha=0.6)
a2.set_ylabel("Drawdown %")
a1.set_axisbelow(True)
a2.xaxis.set_major_locator(mdates.YearLocator())
a2.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
for a in (a1, a2):
    for s in ("top", "right"):
        a.spines[s].set_visible(False)
fig.tight_layout()
fig.savefig(OUT / "equity_curve.png", dpi=160)
plt.close(fig)

# 2. calendar-year returns
daily = eq.resample("1D").last().dropna()
ye = daily.groupby(daily.index.year).last()
prev = np.r_[start, ye.values[:-1]]
yr = (ye.values / prev - 1) * 100
labels = [str(y) for y in ye.index]
labels[0] += "\n(from Feb)"
labels[-1] += f"\n(to {eq.index[-1]:%b})"
fig, ax = plt.subplots(figsize=(14, 4.2))
ax.set_axisbelow(True)
bars = ax.bar(labels, yr, color=[GREEN if v >= 0 else RED for v in yr], width=0.55, zorder=3)
for b, v in zip(bars, yr):
    ax.text(b.get_x() + b.get_width() / 2, v + 1.5, f"{v:+.1f}%", ha="center", fontsize=11)
ax.axhline(0, color=DIM, linewidth=0.8)
ax.set_ylim(min(0, yr.min()) - 5, yr.max() + 12)
ax.set_title("Calendar-year returns, 10-core integrated backtest", fontsize=12, loc="left", pad=12)
ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: f"{v:.0f}%"))
ax.grid(axis="y", color=DIM, linewidth=0.4, alpha=0.6)
for s in ("top", "right"):
    ax.spines[s].set_visible(False)
fig.tight_layout()
fig.savefig(OUT / "yearly_returns.png", dpi=160)
print("total %.1f%%  maxDD %.1f%%" % (total, dd.min()), dict(zip(ye.index, np.round(yr, 1))))
