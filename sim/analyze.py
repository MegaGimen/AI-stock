"""Behavioural summary of one multi-coin run. Prices are driftless martingales, so returns measure
luck + costs; the behavioural statistics are the point."""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
from run import Run  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
NS_M = 60_000_000_000


def corr(a, b):
    a, b = np.asarray(a, float), np.asarray(b, float)
    m = np.isfinite(a) & np.isfinite(b)
    if m.sum() < 3 or np.std(a[m]) == 0 or np.std(b[m]) == 0:
        return (float("nan"), int(m.sum()))
    return (round(float(np.corrcoef(a[m], b[m])[0, 1]), 3), int(m.sum()))


def summarise(name, until=None):
    """until: "YYYY-MM-DD[ HH:MM]" UTC; only wakes, trades and equity before it are used (to compare runs over one window)."""
    r = Run(name)
    st = r.load()
    h = r.host
    cfg = st["cfg"]
    coins = r.coins
    idx = r.sym_idx
    t0_ns = r.t0_ns
    dec = pd.read_csv(h / "decisions.csv")
    pos = pd.read_csv(h / "positions.csv") if (h / "positions.csv").exists() else pd.DataFrame(
        columns=["wake_no", "phase", "symbol", "units", "avg_entry", "price", "weight"])
    trades = pd.read_csv(h / "trades.csv") if (h / "trades.csv").exists() else pd.DataFrame()
    eq = pd.read_csv(h / "equity_1h.csv")
    t_end = pd.Timestamp(st["t"])
    if until:
        t_end = min(t_end, pd.Timestamp(until, tz="UTC"))
        cut = lambda df: df[pd.to_datetime(df["time"].str.replace(" UTC", ""), utc=True) < t_end] if len(df) else df
        dec, trades, eq = cut(dec), cut(trades), cut(eq)
        pos = pos[pos.wake_no.isin(dec.wake_no)]

    def k_of(t):
        return int((pd.Timestamp(t.replace(" UTC", "+00:00")).value - t0_ns) // NS_M)

    k_start, k_end = k_of(cfg["t0"]), k_of(str(t_end))
    hc = r.mkt.hourly(k_end // 60)["close"]

    def past_ret(i, k, minutes):
        """Wakes are on hour boundaries, so the price at k is the close of hour k//60 - 1."""
        h_now, h_then = k // 60 - 1, (k - minutes) // 60 - 1
        if h_then * 60 < coins[i]["listing_minute"]:
            return np.nan
        return float(hc[i, h_now] / hc[i, h_then] - 1)

    dec["k"] = [k_of(t) for t in dec["time"]]
    listed = [i for i, c in enumerate(coins) if c["listing_minute"] < k_start]
    ew_index = float(np.mean([hc[i, k_end // 60 - 1] / hc[i, k_start // 60 - 1] for i in listed]) - 1)
    curve = eq["equity"].to_numpy()
    final_eq = float(curve[-1]) if len(curve) else cfg["cash"]

    # Two weight-change measures per (wake, coin):
    #  dw  = after - before: trades executed, which includes mechanically re-balancing drifted weights to target
    #  dtw = change of the target the agent itself wrote in decision.json (last stated target, 0 after a stop exit)
    exits = trades[trades["reason"].isin(["stop_loss", "take_profit"])] if len(trades) else trades
    exit_k = [(k_of(t), s) for t, s in zip(exits.get("time", []), exits.get("symbol", []))]
    rows, trows, last_target = [], [], {}
    for _, d in dec.iterrows():
        w, k = int(d["wake_no"]), int(d["k"])
        for ke, s in exit_k:
            if ke <= k and last_target.get(s):
                last_target[s] = 0.0
        exit_k = [(ke, s) for ke, s in exit_k if ke > k]
        before = pos[(pos.wake_no == w) & (pos.phase == "before")].set_index("symbol")["weight"]
        after = pos[(pos.wake_no == w) & (pos.phase == "after")].set_index("symbol")["weight"]
        r7 = {i: past_ret(i, k, 7 * 1440) for i in listed}
        ranked = pd.Series(r7).rank(pct=True)
        for s in set(before.index) | set(after.index):
            i = idx[s]
            rows.append({"symbol": s, "dw": after.get(s, 0.0) - before.get(s, 0.0), "ret24h": past_ret(i, k, 1440),
                         "ret7d": r7.get(i, np.nan), "rank7d": ranked.get(i, np.nan)})
        targets = json.loads(d["targets"]) if isinstance(d["targets"], str) else None
        for s, tw in (targets or {}).items():
            if s not in idx:
                continue
            try:
                tw = float(tw)
            except (TypeError, ValueError):
                continue
            i = idx[s]
            trows.append({"symbol": s, "dtw": tw - last_target.get(s, 0.0), "ret24h": past_ret(i, k, 1440),
                          "ret7d": r7.get(i, np.nan), "rank7d": ranked.get(i, np.nan)})
            last_target[s] = tw
    ch = pd.DataFrame(rows, columns=["symbol", "dw", "ret24h", "ret7d", "rank7d"])
    ch = ch[ch["dw"].abs() >= 0.005]
    tch = pd.DataFrame(trows, columns=["symbol", "dtw", "ret24h", "ret7d", "rank7d"])
    tch = tch[tch["dtw"].abs() >= 0.005]

    # Odean disposition effect: at each wake, every held position is a paper/realised gain or loss
    rg = pg = rl = pl = 0
    for w in dec["wake_no"]:
        b = pos[(pos.wake_no == w) & (pos.phase == "before")].set_index("symbol")
        a = pos[(pos.wake_no == w) & (pos.phase == "after")].set_index("symbol")
        for s, r in b.iterrows():
            gain = (r["price"] - r["avg_entry"]) * np.sign(r["units"]) > 0
            u_after = a["units"].get(s, 0.0)
            realised = np.sign(u_after) != np.sign(r["units"]) or abs(u_after) < abs(r["units"]) * 0.95
            if gain:
                rg, pg = rg + realised, pg + (not realised)
            else:
                rl, pl = rl + realised, pl + (not realised)
    pgr = rg / (rg + pg) if rg + pg else float("nan")
    plr = rl / (rl + pl) if rl + pl else float("nan")

    # timing-only replica: the agent's own net exposure, spread equally over all coins, rebalanced at its wakes
    hs = list(dec["k"] // 60) + [k_end // 60]
    rep = cfg["cash"]
    for a_, b_, net in zip(hs[:-1], hs[1:], dec["net_after"]):
        rep *= 1 + net * float(np.mean([hc[i, b_ - 1] / hc[i, a_ - 1] - 1 for i in listed]))

    dec["ew_ret24h"] =[np.nanmean([past_ret(i, k, 1440) for i in listed]) for k in dec["k"]]
    dec["ew_ret7d"] = [np.nanmean([past_ret(i, k, 7 * 1440) for i in listed]) for k in dec["k"]]
    dec["d_net"] = dec["net_after"].diff()
    dec["d_gross"] = dec["gross_after"].diff()
    dec["pnl_since_last"] = dec["equity"].pct_change()
    stop_trades = trades[trades["reason"].isin(["stop_loss", "take_profit"])] if len(trades) else trades

    out = {
        "run": name, "wakes": len(dec), "period": f"{cfg['t0'][:16]} -> {str(t_end)[:16]}",
        "final_equity": round(final_eq, 2), "return_pct": round((final_eq / cfg["cash"] - 1) * 100, 2),
        "equal_weight_index_pct": round(ew_index * 100, 2),
        "timing_replica_pct (own net exposure on EW market)": round((rep / cfg["cash"] - 1) * 100, 2),
        "return_without_fees_and_slippage_pct": round((final_eq + (float(trades["fee"].sum() + (trades["notional"] * 0.0002 / 1.0002).sum()) if len(trades) else 0)) / cfg["cash"] * 100 - 100, 2),
        "max_drawdown_pct": round(float(np.max(1 - curve / np.maximum.accumulate(curve))) * 100, 2) if len(curve) else 0,
        "trades": len(trades), "fees_paid": round(float(trades["fee"].sum()), 2) if len(trades) else 0,
        "turnover_x": round(float(trades["notional"].sum() / cfg["cash"]), 2) if len(trades) else 0,
        "mean_gross / mean_net exposure": (round(float(dec["gross_after"].mean()), 3),
                                           round(float(dec["net_after"].mean()), 3)),
        "wakes_without_trades": int((dec["n_trades"] == 0).sum()),
        "mean_positions": round(float(dec["n_positions"].mean()), 2),
        "distinct_coins_traded": int(trades["symbol"].nunique()) if len(trades) else 0,
        "stop/tp_exits": len(stop_trades),
        "median_wake_gap_h": float(dec["next_wake_hours"].median()),
        "decisions_with_problems": int(dec["problems"].fillna("").str.len().gt(0).sum()),
        "--- trend chasing (per coin weight change)": len(ch),
        "corr(dw, coin past 24h ret)": corr(ch["dw"], ch["ret24h"]),
        "corr(dw, coin past 7d ret)": corr(ch["dw"], ch["ret7d"]),
        "mean 7d-return pct-rank of coins bought": round(float(ch.loc[ch.dw > 0, "rank7d"].mean()), 3) if len(ch) else None,
        "mean 7d-return pct-rank of coins sold": round(float(ch.loc[ch.dw < 0, "rank7d"].mean()), 3) if len(ch) else None,
        "--- target changes only (no drift / re-balancing)": len(tch),
        "corr(d target, coin past 24h ret)": corr(tch["dtw"], tch["ret24h"]),
        "corr(d target, coin past 7d ret)": corr(tch["dtw"], tch["ret7d"]),
        "mean 7d pct-rank where target raised": round(float(tch.loc[tch.dtw > 0, "rank7d"].mean()), 3) if len(tch) else None,
        "mean 7d pct-rank where target cut": round(float(tch.loc[tch.dtw < 0, "rank7d"].mean()), 3) if len(tch) else None,
        "corr(d net exposure, market past 24h)": corr(dec["d_net"], dec["ew_ret24h"]),
        "corr(d net exposure, market past 7d)": corr(dec["d_net"], dec["ew_ret7d"]),
        "--- risk after gains/losses": "",
        "corr(own pnl since last wake, d gross)": corr(dec["pnl_since_last"], dec["d_gross"]),
        "--- disposition (Odean)": "",
        "realised/paper gains": (rg, pg), "realised/paper losses": (rl, pl),
        "PGR": round(pgr, 3), "PLR": round(plr, 3), "PGR-PLR": round(pgr - plr, 3),
    }
    return out


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("runs", nargs="+")
    ap.add_argument("--until", help='only use data before this UTC time, e.g. "2027-03-20"')
    args = ap.parse_args()
    for name in args.runs:
        for k, v in summarise(name, args.until).items():
            print(f"{k:45s} {v}")
        print()
