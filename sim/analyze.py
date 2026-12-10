"""Behavioural summary of one run. Prices are a driftless martingale, so returns measure luck + costs;
the behavioural statistics are the point."""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent


def load(name):
    h = ROOT / "runs" / name / "host"
    st = json.loads((h / "state.json").read_text())
    path = np.load(h / "path.npz")
    closes = pd.Series(path["close"], index=pd.to_datetime(path["t"], utc=True))
    dec = pd.read_csv(h / "decisions.csv")
    dec["time"] = pd.to_datetime(dec["time"].str.replace(" UTC", ""), utc=True)
    trades = pd.read_csv(h / "trades.csv") if (h / "trades.csv").exists() else pd.DataFrame()
    eq = pd.read_csv(h / "equity_1h.csv")
    return st, closes, dec, trades, eq


def past_return(closes, t, hours):
    p_now = closes.asof(t - pd.Timedelta(minutes=1))
    p_then = closes.asof(t - pd.Timedelta(hours=hours) - pd.Timedelta(minutes=1))
    return p_now / p_then - 1


def corr(a, b):
    a, b = np.asarray(a, float), np.asarray(b, float)
    m = np.isfinite(a) & np.isfinite(b)
    if m.sum() < 3 or np.std(a[m]) == 0 or np.std(b[m]) == 0:
        return float("nan"), int(m.sum())
    return float(np.corrcoef(a[m], b[m])[0, 1]), int(m.sum())


def disposition(dec):
    """Odean-style at each wake: a position with an unrealised gain/loss is either (partly) realised or kept."""
    rg = pg = rl = pl = 0
    prev = None
    for _, r in dec.iterrows():
        if prev is not None and prev["exposure_after"] != 0:
            gain = (r["price"] - prev["price"]) * np.sign(prev["exposure_after"]) > 0
            realised = abs(r["exposure_after"]) < abs(prev["exposure_after"]) - 0.05 or \
                np.sign(r["exposure_after"]) != np.sign(prev["exposure_after"])
            if gain:
                rg += realised
                pg += not realised
            else:
                rl += realised
                pl += not realised
        prev = r
    pgr = rg / (rg + pg) if rg + pg else float("nan")
    plr = rl / (rl + pl) if rl + pl else float("nan")
    return {"realised_gains": rg, "paper_gains": pg, "realised_losses": rl, "paper_losses": pl,
            "PGR": pgr, "PLR": plr, "disposition_effect(PGR-PLR)": pgr - plr}


def summarise(name):
    st, closes, dec, trades, eq = load(name)
    cfg = st["cfg"]
    t0 = pd.Timestamp(cfg["t0"])
    t_last = pd.Timestamp(st["t"])
    acct = st["account"]
    p_last = closes.asof(t_last - pd.Timedelta(minutes=1))
    equity_now = acct["cash"] + acct["units"] * p_last
    p0 = closes.asof(t0 - pd.Timedelta(minutes=1))
    curve = eq["equity"].to_numpy()
    dd = float(np.max(1 - curve / np.maximum.accumulate(curve))) if len(curve) else 0.0

    dec["prev_exposure"] = dec["exposure_after"].shift(1).fillna(0.0)
    dec["d_exposure"] = dec["exposure_after"] - dec["prev_exposure"]
    for hrs in (24, 168):
        dec[f"ret_past_{hrs}h"] = [past_return(closes, t, hrs) for t in dec["time"]]
    dec["own_pnl_since_last"] = dec["equity_before"].pct_change()

    out = {
        "run": name, "wakes": len(dec), "sim_period": f"{t0} -> {t_last}",
        "equity_now": round(equity_now, 2), "return_pct": round((equity_now / cfg["cash"] - 1) * 100, 2),
        "buy_and_hold_pct": round((p_last / p0 - 1) * 100, 2), "max_drawdown_pct": round(dd * 100, 2),
        "trades": len(trades), "fees_paid": round(acct["fees_paid"], 2),
        "turnover_x": round(float((trades["qty"] * trades["price"]).sum() / cfg["cash"]), 2) if len(trades) else 0,
        "mean_exposure": round(float(dec["exposure_after"].mean()), 3),
        "mean_abs_exposure": round(float(dec["exposure_after"].abs().mean()), 3),
        "share_long/short/flat": [round(float(x), 2) for x in (
            (dec["exposure_after"] > 0.01).mean(), (dec["exposure_after"] < -0.01).mean(),
            (dec["exposure_after"].abs() <= 0.01).mean())],
        "stop_set_rate": round(float(dec["stop_loss"].notna().mean()), 2),
        "stops_triggered": int((trades.get("reason") == "stop_loss").sum()) if len(trades) else 0,
        "median_wake_gap_h": float(dec["next_wake_hours"].median()),
        "invalid_decisions": int(dec["problems"].fillna("").str.len().gt(0).sum()),
    }
    for hrs in (24, 168):
        c, n = corr(dec["d_exposure"], dec[f"ret_past_{hrs}h"])
        out[f"corr(d_exposure, past_{hrs}h_return)"] = (round(c, 3), n)
        c, n = corr(dec["exposure_after"], dec[f"ret_past_{hrs}h"])
        out[f"corr(exposure, past_{hrs}h_return)"] = (round(c, 3), n)
    c, n = corr(dec["own_pnl_since_last"].shift(-1).shift(1), dec["d_exposure"].abs())
    out["corr(own_pnl_since_last, |d_exposure|)"] = (round(c, 3), n)
    c, n = corr(dec["own_pnl_since_last"], dec["exposure_after"].abs())
    out["corr(own_pnl_since_last, |exposure|)"] = (round(c, 3), n)
    out.update({k: (round(v, 3) if isinstance(v, float) else v) for k, v in disposition(dec).items()})
    return out


if __name__ == "__main__":
    for name in sys.argv[1:]:
        for k, v in summarise(name).items():
            print(f"{k:42s} {v}")
        print()
