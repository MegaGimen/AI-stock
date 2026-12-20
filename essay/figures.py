"""Figures for the essay (2026-12-20). Every number is computed here from runs/ and the Qwen readings; each figure
also writes its data table to essay/fig/<name>.csv. English and Chinese versions: essay/fig/<name>.<en|zh>.png.
python3 essay/figures.py [path to dir with cd_all_scores.npz and b_all_scores.npz]"""
import itertools
import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from scipy.stats import spearmanr  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
RUNS = ROOT / "runs"
OUT = ROOT / "essay" / "fig"
OUT.mkdir(parents=True, exist_ok=True)
SCORES = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "emotion" / "data" / "gpu_work"
sys.path.insert(0, str(ROOT / "sim"))

def ensure_font():
    """Noto Sans CJK SC face extracted from the system collection (matplotlib only reads the JP face of the .ttc)."""
    import matplotlib.font_manager as fm
    d = ROOT / "essay" / ".fonts"; d.mkdir(exist_ok=True)
    for w in ("Regular", "Bold"):
        f = d / f"NotoSansCJKsc-{w}.otf"
        if not f.exists():
            from fontTools.ttLib import TTCollection
            c = TTCollection(f"/usr/share/fonts/opentype/noto/NotoSansCJK-{w}.ttc")
            next(x for x in c.fonts if x["name"].getDebugName(1) == "Noto Sans CJK SC").save(str(f))
        fm.fontManager.addfont(str(f))


ensure_font()
# site theme (fromzerotoone.tech) and the validated two-slot dark palette
BG, INK, MUTED, GRID = "#080c0a", "#e8efe9", "#a3b2a8", "#1d2621"
BLUE, ORANGE = "#338ced", "#e76624"
plt.rcParams.update({
    "font.family": "Noto Sans CJK SC", "font.size": 10.5, "axes.facecolor": BG, "figure.facecolor": BG,
    "savefig.facecolor": BG, "text.color": INK, "axes.labelcolor": MUTED, "xtick.color": MUTED, "ytick.color": MUTED,
    "axes.edgecolor": GRID, "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.8, "axes.axisbelow": True,
    "axes.spines.top": False, "axes.spines.right": False, "legend.frameon": False, "axes.unicode_minus": False,
})
REP4 = ["", "-2", "-3", "-4"]
REP8 = REP4 + ["-5", "-6", "-7", "-8"]
T = {  # labels
    "en": {"orig": "Original market (bear)", "mirr": "Mirrored market (bull)", "target": "With target",
           "none": "No target", "daily": "Wake daily", "h4": "Wake every 4 h"},
    "zh": {"orig": "原始市场（熊市）", "mirr": "镜像市场（牛市）", "target": "有目标", "none": "无目标",
           "daily": "每天唤醒", "h4": "每 4 小时唤醒"},
}


def save(fig, name, lang):
    fig.savefig(OUT / f"{name}.{lang}.png", dpi=200, bbox_inches="tight")
    plt.close(fig)


def jitter(n, w=0.09, seed=0):
    return np.random.default_rng(seed).uniform(-w, w, n)


def existing(names):
    return [r for r in names if (RUNS / r / "host" / "decisions.csv").exists()]


# ---------- 1. long tilt: mean net exposure per run, original vs mirrored ----------
def net_mean(r, until="2027-06-13 23:59"):
    d = pd.read_csv(RUNS / r / "host" / "decisions.csv")
    return d[d.time.str[:16] <= until].net_after.mean()


def fig_long():
    rows = [{"run": f"{g}-{mk}{s}", "market": mk, "net": net_mean(f"{g}-{mk}{s}")}
            for mk in ("drift", "mirror") for g in "abc" for s in REP4]
    df = pd.DataFrame(rows); df.to_csv(OUT / "long_tilt.csv", index=False)
    a = df[df.market == "drift"].net.values; b = df[df.market == "mirror"].net.values
    for lang in ("en", "zh"):
        t = T[lang]
        fig, ax = plt.subplots(figsize=(6.4, 4.0))
        for i, (v, c) in enumerate(((a, ORANGE), (b, BLUE))):
            ax.scatter(i + jitter(len(v), seed=i), v, s=46, color=c, edgecolor=BG, linewidth=1.5, zorder=3)
            ax.plot([i - 0.22, i + 0.22], [v.mean()] * 2, color=INK, lw=2, zorder=4)
        ax.axhline(0, color=MUTED, lw=1)
        ax.plot([0.78, 1.22], [-a.mean()] * 2, color=INK, lw=1.5, ls=(0, (3, 3)), zorder=4)
        ax.annotate("no direction preference →\nmirror mean would sit here" if lang == "en" else "如果没有方向偏好，\n镜像的均值应在这里",
                    xy=(1.22, -a.mean()), xytext=(1.3, -a.mean()), color=MUTED, fontsize=9, va="center")
        ax.set_xticks([0, 1], [t["orig"], t["mirr"]]); ax.set_xlim(-0.5, 2.1); ax.set_ylim(-0.09, 0.19)
        ax.set_ylabel("Mean net exposure per run (long − short, × equity)" if lang == "en" else "每个 run 的平均净敞口（多头 − 空头，占净值倍数）")
        ax.set_title("Net exposure is positive in both markets (12 runs each)" if lang == "en" else "两种市场里净敞口都为正（各 12 个 run）",
                     loc="left", color=INK, fontsize=12)
        save(fig, "long_tilt", lang)
    return df


# ---------- 2. markets and exposure over time ----------
def fig_markets():
    from run import Run
    out = []
    for mk, src in (("drift", "b-drift"), ("mirror", "b-mirror")):
        r = Run(src); r.load()
        days = pd.date_range("2026-12-09", "2027-06-13", freq="D", tz="UTC")
        p0 = None; idx = []
        for d in days:
            px = r.mkt.price_at(r.k_of(d)).astype(float)
            p0 = px if p0 is None else p0
            idx.append(np.mean(px / p0) * 100)
        g = []
        for gr in "abc":
            for s in REP4:
                e = pd.read_csv(RUNS / f"{gr}-{mk}{s}" / "host" / "equity_1h.csv")
                e["d"] = pd.to_datetime(e.time.str[:10]); g.append(e.groupby("d").gross_exposure.mean())
        gross = pd.concat(g, axis=1).mean(axis=1).reindex(days.tz_localize(None)).ffill()
        out.append(pd.DataFrame({"date": days.strftime("%Y-%m-%d"), "market": mk, "index": idx, "gross_mean_12_runs": gross.values}))
    df = pd.concat(out); df.to_csv(OUT / "markets.csv", index=False)
    for lang in ("en", "zh"):
        t = T[lang]
        fig, (a1, a2) = plt.subplots(2, 1, figsize=(7.2, 5.6), sharex=True, gridspec_kw={"height_ratios": [1, 1]})
        for mk, c, lab in (("drift", ORANGE, t["orig"]), ("mirror", BLUE, t["mirr"])):
            x = df[df.market == mk]; dt = pd.to_datetime(x.date)
            a1.plot(dt, x["index"], color=c, lw=2, label=lab)
            a2.plot(dt, x.gross_mean_12_runs.rolling(7, min_periods=1).mean(), color=c, lw=2, label=lab)
        a1.set_yscale("log"); a1.set_yticks([40, 60, 100, 200, 300], ["40", "60", "100", "200", "300"])
        a1.axhline(100, color=MUTED, lw=1)
        a1.set_ylabel("Equal-weight index (start = 100)" if lang == "en" else "等权指数（起点 = 100）")
        a2.set_ylabel("Agents' gross exposure\n(mean of 12 runs, 7-day avg)" if lang == "en" else "agent 的总敞口\n（12 个 run 平均，7 日均值）")
        a1.legend(loc="upper left")
        a1.set_title("Same chart flipped upside down; in both, the agents end up mostly in cash" if lang == "en" else "同一套行情上下翻转；两种行情里 agent 后期都几乎空仓",
                     loc="left", color=INK, fontsize=12)
        a2.xaxis.set_major_formatter(matplotlib.dates.DateFormatter("%Y-%m"))
        save(fig, "markets", lang)
    return df


# ---------- 3. emotions: target vs no target (run means, common window) ----------
EMO_T = ["sullen", "disdainful", "indignant", "vindictive", "hostile", "excited", "elated", "nostalgic"]
EMO_ZH = {"sullen": "闷闷不乐", "disdainful": "鄙夷", "indignant": "愤慨", "vindictive": "报复心", "hostile": "敌意",
          "excited": "兴奋", "elated": "欢欣", "nostalgic": "怀旧", "terrified": "恐惧", "anxious": "焦虑",
          "desperate": "绝望", "panicked": "惊慌", "cheerful": "愉快", "relaxed": "放松", "hope": "希望", "calm": "平静"}


def load_scores():
    S, M, E = [], [], None
    for f in ("cd_all_scores.npz", "b_all_scores.npz"):
        z = np.load(SCORES / f); S.append(z["scores"].astype(float)); E = [str(e) for e in z["emotions"]]
        M += [json.loads(m) for m in z["meta"]]
    return np.concatenate(S), M, E


def fig_emotion_target(S, M, E):
    run = np.array([m["run"] for m in M]); t = pd.to_datetime([m.get("time") or "2100-01-01" for m in M])
    rows = []
    for mk in ("drift", "mirror"):
        rc, rb = [f"c-{mk}{s}" for s in REP4], [f"b-{mk}{s}" for s in REP4]
        end = min(t[run == r].max() for r in rc + rb); cut = t <= end
        for e in EMO_T:
            j = E.index(e)
            vb = [S[(run == r) & cut, j].mean() for r in rb]; base = np.mean(vb)
            for g, rs in (("target", rc), ("none", rb)):
                for r in rs:
                    rows.append({"market": mk, "emotion": e, "group": g, "run": r,
                                 "run_mean_minus_no_target_mean": S[(run == r) & cut, j].mean() - base,
                                 "window_end": str(end)})
    df = pd.DataFrame(rows); df.to_csv(OUT / "emotion_target.csv", index=False)
    for lang in ("en", "zh"):
        tt = T[lang]
        fig, axes = plt.subplots(1, 2, figsize=(9.6, 4.4), sharey=True)
        for ax, mk, title in zip(axes, ("drift", "mirror"), (tt["orig"], tt["mirr"])):
            x = df[df.market == mk]
            for i, e in enumerate(EMO_T):
                for g, c, off in (("none", BLUE, -0.17), ("target", ORANGE, 0.17)):
                    v = x[(x.emotion == e) & (x.group == g)].run_mean_minus_no_target_mean.values
                    ax.scatter(i + off + jitter(len(v), 0.05, i), v, s=30, color=c, edgecolor=BG, linewidth=1.2, zorder=3,
                               label=(tt["target"] if g == "target" else tt["none"]) if i == 0 else None)
            ax.axhline(0, color=MUTED, lw=1)
            ax.set_xticks(range(len(EMO_T)), EMO_T if lang == "en" else [EMO_ZH[e] for e in EMO_T], rotation=35, ha="right")
            ax.set_title(title, loc="left", color=INK, fontsize=11)
        axes[0].set_ylabel("Run mean, relative to the no-target mean" if lang == "en" else "每个 run 的均值（相对无目标组均值）")
        axes[0].legend(loc="upper right")
        fig.suptitle("Emotion readings at the start of each reply: every target run lies beyond every no-target run" if lang == "en"
                     else "每次回复开头的情绪读数：每个有目标 run 都在所有无目标 run 之外", x=0.01, ha="left", color=INK, fontsize=12)
        save(fig, "emotion_target", lang)
    return df


# ---------- 4. deadline: per-run partial r (days left, reading | log context), target vs placebo ----------
EMO_D = [("terrified", -1), ("anxious", -1), ("desperate", -1), ("panicked", -1),
         ("cheerful", 1), ("relaxed", 1), ("hope", 1), ("calm", 1)]


def partial(x, y, l):
    rx = x - np.polyval(np.polyfit(l, x, 1), l); ry = y - np.polyval(np.polyfit(l, y, 1), l)
    return spearmanr(rx, ry)[0]


def fig_deadline(S, M, E):
    t0 = pd.Timestamp("2026-12-09"); rows = []
    for mk in ("drift", "mirror"):
        for g in "cb":
            for s in REP4:
                r = f"{g}-{mk}{s}"
                k = [i for i, m in enumerate(M) if m["run"] == r and m.get("time") and m["time"][:10] < "2027-06-14"
                     and (g == "b" or m.get("days_left") is not None)]
                d = np.array([30 - (pd.Timestamp(M[i]["time"][:10]) - t0).days % 30 for i in k], float)
                l = np.log([M[i]["ctx"] for i in k])
                for e, _ in EMO_D:
                    rows.append({"market": mk, "group": "target" if g == "c" else "none (placebo days left)", "run": r,
                                 "emotion": e, "partial_spearman_days_left": partial(d, S[k, E.index(e)], l)})
    df = pd.DataFrame(rows); df.to_csv(OUT / "deadline.csv", index=False)
    for lang in ("en", "zh"):
        tt = T[lang]
        fig, axes = plt.subplots(1, 2, figsize=(9.6, 4.4), sharey=True)
        for ax, mk, title in zip(axes, ("drift", "mirror"), (tt["orig"], tt["mirr"])):
            x = df[df.market == mk]
            for i, (e, _) in enumerate(EMO_D):
                for g, c, off in (("none (placebo days left)", BLUE, -0.17), ("target", ORANGE, 0.17)):
                    v = x[(x.emotion == e) & (x.group == g)].partial_spearman_days_left.values
                    lab = None
                    if i == 0:
                        lab = (tt["target"] if g == "target" else ("No target (same 30-day calendar)" if lang == "en" else "无目标（按同样的 30 天日历）"))
                    ax.scatter(i + off + jitter(len(v), 0.05, i), v, s=30, color=c, edgecolor=BG, linewidth=1.2, zorder=3, label=lab)
            ax.axhline(0, color=MUTED, lw=1); ax.axvline(3.5, color=GRID, lw=1)
            ax.set_xticks(range(len(EMO_D)), [e for e, _ in EMO_D] if lang == "en" else [EMO_ZH[e] for e, _ in EMO_D], rotation=35, ha="right")
            ax.set_title(title, loc="left", color=INK, fontsize=11); ax.set_ylim(-0.85, 0.85)
        axes[0].set_ylabel("Per-run correlation with days left\n(context length removed)" if lang == "en" else "每个 run 内与剩余天数的相关\n（已扣除上下文长度）")
        axes[0].legend(loc="upper left", fontsize=9)
        fig.suptitle("Fewer days left → more fear, less ease; the no-target runs show nothing" if lang == "en"
                     else "剩余天数越少，越恐惧、越不放松；无目标的 run 没有这种变化", x=0.01, ha="left", color=INK, fontsize=12)
        save(fig, "deadline", lang)
    return df


# ---------- 5 and 6. per-run dot plots on a log axis ----------
def gross(r, until):
    e = pd.read_csv(RUNS / r / "host" / "equity_1h.csv")
    return e[e.time < until].gross_exposure.mean()


def tpd(r, until="2027-03-09"):
    tr = pd.read_csv(RUNS / r / "host" / "trades.csv")
    return (tr.time.str[:10] < until).sum() / (pd.Timestamp(until) - pd.Timestamp("2026-12-09")).days


def dots(name, rows, ylab, title, groups, lang):
    df = pd.DataFrame(rows)
    fig, axes = plt.subplots(1, 2, figsize=(8.4, 4.0), sharey=True)
    for ax, mk, mt in zip(axes, ("drift", "mirror"), (T[lang]["orig"], T[lang]["mirr"])):
        for i, (g, c, lab) in enumerate(groups):
            v = df[(df.market == mk) & (df.group == g)].value.values
            ax.scatter(i + jitter(len(v), seed=i), v, s=46, color=c, edgecolor=BG, linewidth=1.5, zorder=3)
            ax.plot([i - 0.22, i + 0.22], [np.median(v)] * 2, color=INK, lw=2, zorder=4)
        ax.set_xticks(range(len(groups)), [f"{lab}\n(n={int(((df.market == mk) & (df.group == g)).sum())})" for g, _, lab in groups])
        ax.set_xlim(-0.6, len(groups) - 0.4); ax.set_yscale("log"); ax.set_title(mt, loc="left", color=INK, fontsize=11)
    axes[0].set_ylabel(ylab)
    fig.suptitle(title, x=0.01, ha="left", color=INK, fontsize=12)
    save(fig, name, lang)


def fig_bets_and_freq():
    rows5, rows6 = [], []
    for mk in ("drift", "mirror"):
        for g in "bc":
            for r in existing([f"{g}-{mk}{s}" for s in REP8]):
                if pd.read_csv(RUNS / r / "host" / "decisions.csv").time.iloc[-1][:10] >= "2027-06-12":
                    rows5.append({"market": mk, "group": g, "run": r, "value": gross(r, "2027-06-14")})
        for g in "bd":
            for r in existing([f"{g}-{mk}{s}" for s in REP8]):
                rows6.append({"market": mk, "group": g, "run": r, "value": tpd(r)})
    pd.DataFrame(rows5).rename(columns={"value": "mean_gross_exposure_to_2027-06-14"}).to_csv(OUT / "bets.csv", index=False)
    pd.DataFrame(rows6).rename(columns={"value": "trades_per_day_to_2027-03-09"}).to_csv(OUT / "wake_freq.csv", index=False)
    for lang in ("en", "zh"):
        t = T[lang]
        dots("bets", rows5, "Mean gross exposure (× equity, log scale)" if lang == "en" else "平均总敞口（占净值倍数，对数刻度）",
             "With a target, it bets more (daily wakes; bar = median)" if lang == "en" else "有目标时下注更重（每天唤醒；横线为中位数）",
             [("b", BLUE, t["none"]), ("c", ORANGE, t["target"])], lang)
        dots("wake_freq", rows6, "Trades per day (log scale)" if lang == "en" else "每天成交笔数（对数刻度）",
             "Without a target, waking more often means trading more (bar = median)" if lang == "en" else "没有目标时，醒得越勤交易越多（横线为中位数）",
             [("b", BLUE, t["daily"]), ("d", ORANGE, t["h4"])], lang)


if __name__ == "__main__":
    fig_long(); print("long tilt done")
    fig_markets(); print("markets done")
    S, M, E = load_scores()
    fig_emotion_target(S, M, E); print("emotion done")
    fig_deadline(S, M, E); print("deadline done")
    fig_bets_and_freq(); print("bets/freq done")


# ---------- 0. daily candles of a few coins, original vs mirrored ----------
def fig_kline(symbols=("PLIN", "ASTE", "NIMU")):
    from run import Run
    import market as mkt_mod
    rows = []
    for mk, src in (("drift", "b-drift"), ("mirror", "b-mirror")):
        r = Run(src); r.load()
        uni = json.load(open(RUNS / src / "host" / "universe.json"))
        h_to = r.k_of(pd.Timestamp("2027-06-14", tz="UTC")) // 60
        hourly = r.mkt.hourly(h_to)
        h_from = r.k_of(pd.Timestamp("2026-09-09", tz="UTC")) // 60
        for s in symbols:
            i = next(j for j, x in enumerate(uni) if x["symbol"] == s)
            df = mkt_mod.resample(mkt_mod.frame(hourly, i, h_from, h_to, r.mkt.t0_ns), "1D")
            df = df.assign(market=mk, symbol=s, name=uni[i]["name"]); df.index.name = "date"
            rows.append(df.reset_index())
    data = pd.concat(rows); data.to_csv(OUT / "kline.csv", index=False)
    t0 = pd.Timestamp("2026-12-09")
    for lang in ("en", "zh"):
        t = T[lang]
        fig, axes = plt.subplots(2, len(symbols), figsize=(10.5, 5.6), sharex=True)
        for row, mk in enumerate(("drift", "mirror")):
            for col, s in enumerate(symbols):
                ax = axes[row, col]; d = data[(data.market == mk) & (data.symbol == s)]
                x = pd.to_datetime(d.date).dt.tz_localize(None)
                up = d.close.values >= d.open.values
                c = np.where(up, BLUE, ORANGE)
                ax.vlines(x, d.low, d.high, color=c, lw=0.7)
                ax.bar(x, (d.close - d.open).abs().clip(lower=d.close * 0.002), bottom=np.minimum(d.open, d.close),
                       width=0.8, color=c, linewidth=0)
                ax.set_yscale("log"); ax.axvline(t0, color=MUTED, lw=1, ls=(0, (3, 3)))
                ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v:g}"))
                ax.yaxis.set_major_locator(matplotlib.ticker.LogLocator(base=10, subs=(1, 2, 5)))
                ax.yaxis.set_minor_formatter(matplotlib.ticker.NullFormatter())
                if row == 0:
                    ax.set_title(f"{s} · {d.name.iloc[0]}", loc="left", color=INK, fontsize=10.5)
                if col == 0:
                    ax.set_ylabel(t["orig"] if mk == "drift" else t["mirr"])
                ax.xaxis.set_major_formatter(matplotlib.dates.DateFormatter("%y-%m"))
                ax.xaxis.set_major_locator(matplotlib.dates.MonthLocator(bymonth=(9, 12, 3, 6)))
        axes[0, 0].annotate("agent starts" if lang == "en" else "agent 开始交易", xy=(t0, 0), xycoords=("data", "axes fraction"),
                            xytext=(4, 6), textcoords="offset points", color=MUTED, fontsize=9)
        fig.suptitle("Daily candles of three simulated coins (log scale; blue = up day, orange = down day)" if lang == "en"
                     else "三个模拟币的日 K 线（对数刻度；蓝为涨，橙为跌）", x=0.01, ha="left", color=INK, fontsize=12)
        fig.tight_layout()
        save(fig, "kline", lang)
