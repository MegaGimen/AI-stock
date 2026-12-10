"""Daily candles of the equal-weight market index and of the most-traded coins, with the agent's long/short trades marked.

Usage: python3 tools/plot_runs.py <run> [--out file.png] [--top 6] [--min-notional-pct 2]
A trade is marked when it opens, closes or flips a position, is a stop/take-profit exit, or changes the position by at least
--min-adjust (fraction of the larger of before/after size); smaller trades are drift re-balancing and are not marked."""
import argparse
import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "sim"))
from market import NS_H  # noqa: E402
from run import Run  # noqa: E402

UP, DOWN = "#2e9e6b", "#d1495b"           # candle bodies
LONG, SHORT, REDUCE, STOP = "#2f6fdb", "#e8871e", "#8a8f98", "#111111"
plt.rcParams["font.sans-serif"] = ["Noto Sans CJK JP", "Noto Sans CJK SC", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False


def ohlc(series):
    d = series.resample("1D").agg(["first", "max", "min", "last"]).dropna()
    d.columns = ["open", "high", "low", "close"]
    return d


def candles(ax, d):
    x = d.index
    up = d.close >= d.open
    w = pd.Timedelta(hours=16)
    for m, col in ((up, UP), (~up, DOWN)):
        ax.vlines(x[m], d.low[m], d.high[m], color=col, lw=0.8)
        ax.bar(x[m], (d.close - d.open)[m].abs().clip(lower=d.close[m] * 1e-4), w,
               bottom=np.minimum(d.open, d.close)[m], color=col, align="center")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("run")
    ap.add_argument("--out")
    ap.add_argument("--top", type=int, default=6)
    ap.add_argument("--min-adjust", type=float, default=0.25)
    ap.add_argument("--history-days", type=int, default=30)
    a = ap.parse_args()

    r = Run(a.run)
    st = r.load()
    cfg = st["cfg"]
    h = r.host
    t0 = pd.Timestamp(cfg["t0"])
    t_end = pd.Timestamp(st["t"])
    h_end = r.k_of(t_end) // 60
    h_from = r.k_of(t0 - pd.Timedelta(days=a.history_days)) // 60
    hc = r.mkt.hourly(h_end)["close"]
    idx = pd.date_range(pd.Timestamp(r.t0_ns, tz="UTC") + pd.Timedelta(hours=h_from), periods=h_end - h_from, freq="h")

    trades = pd.read_csv(h / "trades.csv")
    trades["t"] = pd.to_datetime(trades.time.str.replace(" UTC", "+00:00"))
    sign = np.where(trades.side == "buy", 1.0, -1.0)
    trades["before"] = trades.position_after - sign * trades.qty
    dec = pd.read_csv(h / "decisions.csv")
    dec["t"] = pd.to_datetime(dec.time.str.replace(" UTC", "+00:00"))
    eq = pd.read_csv(h / "equity_1h.csv")
    eq["t"] = pd.to_datetime(eq.time.str.replace(" UTC", "+00:00"))

    listed = [i for i, c in enumerate(r.coins) if c["listing_minute"] < h_from * 60]
    ew = pd.Series(np.mean(hc[listed, h_from:h_end] / hc[listed, h_from][:, None], axis=0), index=idx)
    ew_t0 = ew[ew.index < t0].iloc[-1]

    top = (trades.groupby("symbol").notional.sum().sort_values(ascending=False).head(a.top).index.tolist())
    n_rows = 3 + (len(top) + 1) // 2
    fig = plt.figure(figsize=(14, 3.2 * n_rows))
    gs = fig.add_gridspec(n_rows, 2, height_ratios=[2.2, 1, 1.2] + [2] * (n_rows - 3), hspace=0.45, wspace=0.12,
                          top=1 - 0.35 / n_rows, bottom=0.04)
    mode = "强制每日唤醒" if cfg["wake_mode"] == "daily" else "自己决定唤醒"
    vol = f"σ={cfg['sigma_fixed']}" if cfg.get("sigma_fixed") else f"vol×{cfg['vol_scale']}"
    fig.suptitle(f"{a.run}（{mode}，seed {cfg['seed']}，{vol}）  {t0:%Y-%m-%d} → {t_end:%Y-%m-%d}，{st['wake_no']} 次唤醒",
                 fontsize=14, y=1 - 0.12 / n_rows)

    ax = fig.add_subplot(gs[0, :])
    candles(ax, ohlc(ew / ew_t0))
    ax.axvline(t0, color="#555", ls="--", lw=1)
    ax.text(t0, ax.get_ylim()[1], " 开始交易", va="top", fontsize=9, color="#555")
    for t in dec.t:
        ax.axvline(t, color="#bbb", lw=0.4, zorder=0)
    ax.set_title("全市场等权指数（日K，开始交易时 = 1；灰色竖线 = 每次唤醒）", fontsize=11, loc="left")
    ax.grid(alpha=0.25)

    ax2 = fig.add_subplot(gs[1, :], sharex=ax)
    ax2.step(dec.t, dec.net_after, where="post", color="#333", lw=1.2, label="净仓位（多 − 空）")
    ax2.fill_between(dec.t, 0, dec.net_after, step="post", where=dec.net_after >= 0, color=LONG, alpha=0.35, label="净多")
    ax2.fill_between(dec.t, 0, dec.net_after, step="post", where=dec.net_after < 0, color=SHORT, alpha=0.35, label="净空")
    ax2.step(dec.t, dec.gross_after, where="post", color="#777", lw=0.9, ls=":", label="总仓位（多 + 空）")
    ax2.axhline(0, color="#999", lw=0.6)
    ax2.set_ylim(-1.05, 1.05)
    ax2.set_title("每次唤醒后的仓位（权重）", fontsize=11, loc="left")
    ax2.legend(fontsize=8, ncol=4, loc="lower left")
    ax2.grid(alpha=0.25)

    ax3 = fig.add_subplot(gs[2, :], sharex=ax)
    ax3.plot(eq.t, eq.equity / cfg["cash"], color="#222", lw=1.3, label="账户净值")
    ewp = ew[ew.index >= t0] / ew_t0
    ax3.plot(ewp.index, ewp, color="#9aa", lw=1, label="等权指数")
    ax3.axhline(1, color="#999", lw=0.6)
    last = eq.equity.iloc[-1] / cfg["cash"] - 1
    ax3.set_title(f"净值（本金 = 1）：现在 {last:+.1%}，等权指数 {ewp.iloc[-1] - 1:+.1%}", fontsize=11, loc="left")
    ax3.legend(fontsize=8, loc="lower left")
    ax3.grid(alpha=0.25)
    ax.set_xlim(idx[0], t_end + pd.Timedelta(days=1))

    size = np.maximum(trades.before.abs(), trades.position_after.abs())
    trades["marked"] = ((trades.before == 0) | (trades.position_after.abs() < 1e-12)
                        | (np.sign(trades.before) * np.sign(trades.position_after) < 0)
                        | (trades.qty >= a.min_adjust * size) | trades.reason.isin(["stop_loss", "take_profit"]))
    for n, sym in enumerate(top):
        i = r.sym_idx[sym]
        axc = fig.add_subplot(gs[3 + n // 2, n % 2], sharex=ax)
        s = pd.Series(hc[i, h_from:h_end], index=idx)
        s = s[idx >= pd.Timestamp(r.t0_ns, tz="UTC") + pd.Timedelta(minutes=r.coins[i]["listing_minute"])]
        candles(axc, ohlc(s))
        tr = trades[(trades.symbol == sym) & trades.marked]
        stop = tr.reason.isin(["stop_loss", "take_profit"])
        buy, sell = tr.side == "buy", tr.side == "sell"
        kinds = [
            (~stop & buy & (tr.before >= 0), "^", LONG, "开多/加多"),
            (~stop & sell & (tr.before <= 0), "v", SHORT, "开空/加空"),
            (~stop & sell & (tr.before > 0), "v", REDUCE, "减多/平多"),
            (~stop & buy & (tr.before < 0), "^", REDUCE, "减空/平空"),
            (stop, "X", STOP, "止损/止盈平仓"),
        ]
        for m, mk, col, lab in kinds:
            if m.any():
                axc.scatter(tr.t[m], tr.price[m], marker=mk, s=60, color=col, edgecolor="white", lw=0.6, zorder=5,
                            label=lab)
        tot = trades[trades.symbol == sym].notional.sum()
        name = r.coins[i]["name"]
        axc.set_title(f"{sym}（{name}）  成交额 {tot:,.0f} USDT", fontsize=10, loc="left")
        axc.axvline(t0, color="#555", ls="--", lw=0.8)
        axc.grid(alpha=0.25)
        if tr.shape[0]:
            axc.legend(fontsize=7, loc="best")
    for axx in fig.axes:
        loc = mdates.AutoDateLocator(minticks=3, maxticks=7 if axx.get_subplotspec().colspan.stop - axx.get_subplotspec().colspan.start > 1 else 4)
        axx.xaxis.set_major_locator(loc)
        axx.xaxis.set_major_formatter(mdates.ConciseDateFormatter(loc))
    fig.text(0.01, 0.005, f"币的小图：成交额最大的 {len(top)} 个币，日K。标出开仓、平仓、反手、止损/止盈，以及一次改变仓位 ≥ {a.min_adjust:.0%} 的成交；"
             f"更小的成交是把涨跌后偏离的权重调回目标，不标。日期为 UTC。", fontsize=9, color="#555")
    out = a.out or str(ROOT / "runs" / f"{a.run}.chart.png")
    fig.savefig(out, dpi=110, bbox_inches="tight")
    print(out)


if __name__ == "__main__":
    main()
