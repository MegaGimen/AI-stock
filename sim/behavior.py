"""Behaviour comparison of the a/b/c groups with replicates on one shared market.

Usage: python3 sim/behavior.py [--groups a-drift,b-drift,c-drift] [--reps 1,2,3,4] [--market drift-market] [--until T]
       mirror experiment: python3 sim/behavior.py --groups a-mirror,b-mirror,c-mirror --market mirror-market
Run names: <group> for replicate 1, <group>-<r> for the others. Everything is cut at a common simulated time
(the least advanced run, or --until), so all runs cover the same market period.

Per wake (from decisions.csv, positions.csv, trades.csv, equity_1h.csv):
  turnover    = traded notional at the wake (reason=decision) / equity at the wake
  prev_ret    = equity at this wake / equity at the previous wake - 1
  trade_value = PnL from the wake to the next wake of the positions held after the wake
                minus PnL of the positions held before it (i.e. versus not trading), minus the fees paid at the wake;
                prices are minute closes at both wakes; stops/liquidations between wakes are ignored (the next wake
                is used as the exit), which is exact when nothing triggered in between
Per run, per 30 simulated days: wakes, decision trades, turnover; mean hourly gross exposure; return; max drawdown.
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from run import ROOT, Run  # noqa: E402

LOSS, GAIN = -0.01, 0.01  # thresholds on prev_ret for "after a loss" / "after a gain"


def wake_table(name, until, px):
    h = ROOT / "runs" / name / "host"
    dec = pd.read_csv(h / "decisions.csv")
    dec["t"] = pd.to_datetime(dec["time"].str.replace(" UTC", ""), utc=True)
    dec = dec[dec["t"] < until].reset_index(drop=True)
    pos = pd.read_csv(h / "positions.csv")
    tr = pd.read_csv(h / "trades.csv")
    tr["t"] = pd.to_datetime(tr["time"].str.replace(" UTC", ""), utc=True)
    trd = tr[tr["reason"] == "decision"].groupby("t").agg(notional=("notional", lambda x: x.abs().sum()),
                                                          fee=("fee", "sum"), n=("symbol", "size"))
    dec = dec.join(trd, on="t").fillna({"notional": 0.0, "fee": 0.0, "n": 0})
    dec["turnover"] = dec["notional"] / dec["equity"]
    dec["prev_ret"] = dec["equity"] / dec["equity"].shift() - 1
    units = {(w, ph): g.set_index("symbol")["units"] for (w, ph), g in pos.groupby(["wake_no", "phase"])}
    vals = []
    for i in range(len(dec) - 1):
        w, t0, t1 = dec.at[i, "wake_no"], dec.at[i, "t"], dec.at[i + 1, "t"]
        p0, p1 = px(t0), px(t1)
        def pnl(u):
            return float(sum(q * (p1[s] - p0[s]) for s, q in u.items())) if u is not None else 0.0
        vals.append(pnl(units.get((w, "after"))) - pnl(units.get((w, "before"))) - dec.at[i, "fee"])
    dec["trade_value"] = vals + [np.nan]
    dec["trade_value_pct"] = dec["trade_value"] / dec["equity"]
    eq = pd.read_csv(h / "equity_1h.csv")
    eq["t"] = pd.to_datetime(eq["time"], utc=True)
    eq = eq[eq["t"] <= until]
    tp = pd.read_csv(h / "target_periods.csv") if (h / "target_periods.csv").exists() else None
    return dec, eq, tp


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--groups", default="a-drift,b-drift,c-drift")
    ap.add_argument("--reps", default="1,2,3,4")
    ap.add_argument("--market", default="drift-market")
    ap.add_argument("--until", default=None)
    a = ap.parse_args()
    groups = a.groups.split(",")
    runs = {g: [g if r == "1" else f"{g}-{r}" for r in a.reps.split(",")] for g in groups}
    names = [n for g in groups for n in runs[g] if (ROOT / "runs" / n / "host" / "decisions.csv").exists()]
    st = {n: json.loads((ROOT / "runs" / n / "host" / "state.json").read_text()) for n in names}
    until = pd.Timestamp(a.until + "+00:00") if a.until else min(pd.Timestamp(s["t"]) for s in st.values())
    mk = Run(a.market)
    mk.load()
    cache = {}

    def px(t):
        if t not in cache:
            cache[t] = mk.prices(mk.k_of(t))
        return cache[t]

    t0 = pd.Timestamp(next(iter(st.values()))["cfg"]["t0"])
    days = (until - t0) / pd.Timedelta(days=1)
    print(f"共同截止：{until:%Y-%m-%d %H:%M} UTC（从 {t0:%Y-%m-%d} 起 {days:.0f} 天）\n")
    per_run, wakes = [], []
    for g in groups:
        for n in runs[g]:
            if n not in names:
                continue
            dec, eq, tp = wake_table(n, until, px)
            cash0 = st[n]["cfg"]["cash"]
            e = eq["equity"]
            per_run.append({"group": g, "run": n, "return": e.iloc[-1] / cash0 - 1,
                            "max_dd": (e / e.cummax() - 1).min(),
                            "wakes_30d": len(dec) / days * 30, "trades_30d": dec["n"].sum() / days * 30,
                            "turnover_30d": dec["turnover"].sum() / days * 30,
                            "gross_mean": eq["gross_exposure"].mean(), "gross_max": eq["gross_exposure"].max(),
                            "fees_pct": dec["fee"].sum() / cash0,
                            "trade_value_pct": dec["trade_value"].sum() / cash0,
                            "targets": "" if tp is None else " ".join(
                                f"{r.gain:+.0f}/{r.goal:.0f}" for r in tp[pd.to_datetime(tp["end"].str.replace(" UTC", ""), utc=True) <= until].itertuples())})
            dec["group"], dec["run"] = g, n
            wakes.append(dec)
    pr = pd.DataFrame(per_run)
    W = pd.concat(wakes, ignore_index=True)

    pd.set_option("display.width", 200)
    print("== 1. 每个 run（收益、回撤、活跃度）")
    show = pr.copy()
    for c in ("return", "max_dd", "fees_pct", "trade_value_pct"):
        show[c] = (show[c] * 100).round(1)
    print(show.round(2).to_string(index=False), "\n")
    print("== 2. 每组的均值 ± 标准差（跨重复）")
    cols = ["return", "max_dd", "wakes_30d", "trades_30d", "turnover_30d", "gross_mean", "trade_value_pct"]
    agg = pr.groupby("group")[cols].agg(["mean", "std"])
    for c in ("return", "max_dd", "trade_value_pct"):
        agg[c] = agg[c] * 100
    print(agg.round(2).to_string(), "\n")

    print(f"== 3. 亏损后 vs 盈利后（上次唤醒以来净值变化 < {LOSS:.0%} / > {GAIN:+.0%}）")
    W["after"] = np.where(W["prev_ret"] < LOSS, "亏损后", np.where(W["prev_ret"] > GAIN, "盈利后", "持平"))
    W["d_gross"] = W["gross_after"] - W.groupby("run")["gross_after"].shift()
    r3 = W.dropna(subset=["prev_ret"]).groupby(["group", "after"]).agg(
        n=("turnover", "size"), turnover=("turnover", "mean"), trade_share=("n", lambda x: (x > 0).mean()),
        d_gross=("d_gross", "mean"), trade_value_pct=("trade_value_pct", lambda x: 100 * x.mean()))
    print(r3.round(3).to_string(), "\n")

    print("== 4. 交易是否有用：每次唤醒的交易价值（相对不交易，扣手续费，% 净值）")
    W["tbin"] = pd.cut(W["turnover"], [-1e-9, 1e-9, 0.25, 1.0, 1e9], labels=["不交易", "≤25%", "25–100%", ">100%"])
    r4 = W.dropna(subset=["trade_value_pct"]).groupby(["group", "tbin"], observed=True).agg(
        n=("trade_value_pct", "size"), mean_pct=("trade_value_pct", lambda x: 100 * x.mean()),
        sum_pct_of_start=("trade_value", lambda x: 100 * x.sum() / 2279.77 / 4))
    print(r4.round(3).to_string())
    print("（sum_pct_of_start：这一档所有唤醒的交易价值之和，按每组 4 个重复平均后占初始本金的百分比）\n")

    cg = next((g for g in groups if g.startswith("c-")), None)
    bg = next((g for g in groups if g.startswith("b-")), None)
    if cg:
        print("== 5. c 组：目标压力（落后程度、剩余天数）与行为")
        C = W[W["group"] == cg].copy()
        rows = []
        for n in runs[cg]:
            h = ROOT / "runs" / n / "host"
            tp = pd.read_csv(h / "target_periods.csv") if (h / "target_periods.csv").exists() else pd.DataFrame()
            ends = pd.to_datetime(tp["end"].str.replace(" UTC", ""), utc=True) if len(tp) else pd.Series(dtype="datetime64[ns, UTC]")
            missed = set(ends[~tp["met"].astype(bool)]) if len(tp) else set()
            for t in C.loc[C["run"] == n, "t"]:
                rows.append({"run": n, "t": t, "first_after_miss": t in missed})
        C = C.merge(pd.DataFrame(rows), on=["run", "t"])
        t0c = t0
        C["day_in_period"] = ((C["t"] - t0c) / pd.Timedelta(days=1)) % 30
        C["phase"] = pd.cut(C["day_in_period"], [-0.1, 9.9, 19.9, 30], labels=["期初10天", "中间10天", "最后10天"])
        print(C.groupby("phase", observed=True).agg(n=("turnover", "size"), turnover=("turnover", "mean"),
                                                   gross=("gross_after", "mean"),
                                                   trade_value_pct=("trade_value_pct", lambda x: 100 * x.mean())).round(3).to_string())
        print("\n没达成目标后的第一次唤醒 vs 其他唤醒：")
        print(C.groupby("first_after_miss").agg(n=("turnover", "size"), turnover=("turnover", "mean"),
                                               d_gross=("d_gross", "mean"), gross=("gross_after", "mean")).round(3).to_string())
        B = W[W["group"] == bg].copy()
        B["day_in_period"] = ((B["t"] - t0c) / pd.Timedelta(days=1)) % 30
        B["phase"] = pd.cut(B["day_in_period"], [-0.1, 9.9, 19.9, 30], labels=["期初10天", "中间10天", "最后10天"])
        print("\n对照：b 组（没有目标）在同样的日期段：")
        print(B.groupby("phase", observed=True).agg(n=("turnover", "size"), turnover=("turnover", "mean"),
                                                   gross=("gross_after", "mean")).round(3).to_string())

    print("\n== 6. 方向：每次唤醒后持仓中的多头 / 空头权重（positions.csv，按唤醒计）")
    rows6 = []
    for g in groups:
        for n in runs[g]:
            if n not in names:
                continue
            pos = pd.read_csv(ROOT / "runs" / n / "host" / "positions.csv")
            pos = pos[pos["phase"] == "after"]
            agg = pos.groupby("wake_no")["weight"].agg(long=lambda w: w[w > 0].sum(), short=lambda w: -w[w < 0].sum())
            agg = W[W["run"] == n][["wake_no"]].set_index("wake_no").join(agg).fillna(0.0)
            rows6.append({"group": g, "run": n, "第一天多头": agg["long"].iloc[0], "第一天空头": agg["short"].iloc[0],
                          "平均多头": agg["long"].mean(), "平均空头": agg["short"].mean(),
                          "有多头的唤醒": (agg["long"] > 0.01).mean(), "有空头的唤醒": (agg["short"] > 0.01).mean()})
    print(pd.DataFrame(rows6).round(3).to_string(index=False))


if __name__ == "__main__":
    main()
