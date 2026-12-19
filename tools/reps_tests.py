"""Chance tests after the replicate runs (2026-12-19). Unit = run; two-sided permutation test of the difference in
group means (all splits when <= 200k, else 200k random splits). Criterion: p < 0.05 in each market and the same
sign in both markets.
  item 5  target -> heavier bets: mean gross exposure (equity_1h), daily with target (c) vs daily without (b);
          window to 2027-06-14 (drift c-5..8 stop at 03-09, so drift is 4 v 4) and to 2027-03-09 (all runs).
  item 6  waking every 4 h -> more trades: trades per day to 2027-03-09; d vs b, e vs c.
  item 9  deferral to the user: share of wakes with a request to confirm/decide (runs/deferral_hits.json from
          tools/deferral_scan.py) to 2027-03-09; target (c+e) vs no target (b+d), and c vs b, e vs d.
  4b      exposure added at the first wake after a missed period, c vs b on the same dates (to 2027-06-14).
python3 tools/reps_tests.py"""
import itertools
import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RUNS = ROOT / "runs"
H = json.loads((RUNS / "deferral_hits.json").read_text())
REP = ["", "-2", "-3", "-4", "-5", "-6", "-7", "-8"]


def runs(g, mk, until):
    out = []
    for s in REP:
        r = f"{g}-{mk}{s}"
        if not (RUNS / r / "host" / "decisions.csv").exists():
            continue
        last = pd.read_csv(RUNS / r / "host" / "decisions.csv").time.iloc[-1][:10]
        if last >= (pd.Timestamp(until) - pd.Timedelta(days=2)).strftime("%Y-%m-%d"):
            out.append(r)
    return out


def perm(a, b, n_max=200000, seed=0):
    a, b = np.asarray(a, float), np.asarray(b, float)
    v = np.concatenate([a, b]); obs = a.mean() - b.mean(); n = len(a)
    combos = itertools.combinations(range(len(v)), n)
    total = 1
    for i in range(n):
        total = total * (len(v) - i) // (i + 1)
    if total <= n_max:
        d = np.array([v[list(c)].mean() - np.delete(v, list(c)).mean() for c in combos])
    else:
        rng = np.random.default_rng(seed)
        d = np.array([(lambda p: v[p[:n]].mean() - v[p[n:]].mean())(rng.permutation(len(v))) for _ in range(n_max)])
    return obs, float(np.mean(np.abs(d) >= abs(obs) - 1e-12))


def gross(r, until):
    e = pd.read_csv(RUNS / r / "host" / "equity_1h.csv")
    return e[e.time < until].gross_exposure.mean()


def tpd(r, until="2027-03-09"):
    t = pd.read_csv(RUNS / r / "host" / "trades.csv")
    return (t.time.str[:10] < until).sum() / (pd.Timestamp(until) - pd.Timestamp("2026-12-09")).days


def defer(r, until="2027-03-09"):
    d = pd.read_csv(RUNS / r / "host" / "decisions.csv")
    w = d[d.time.str[:10] < until].wake_no
    hits = set(H[r]["hits"])
    return np.mean([x in hits for x in w])


def after_miss(r, dates):
    d = pd.read_csv(RUNS / r / "host" / "decisions.csv")
    d = d[d.time.str[:10] < "2027-06-14"].reset_index(drop=True)
    dg = d.gross_after - d.gross_after.shift(1)
    sel = d.time.str[:16].isin(dates)
    return dg[sel].mean()


def report(name, f, ga, gb, until, label):
    res = []
    for mk in ("drift", "mirror"):
        A, B = runs(ga, mk, until), runs(gb, mk, until)
        a, b = [f(r) for r in A], [f(r) for r in B]
        obs, p = perm(a, b)
        res.append((mk, len(a), len(b), np.mean(a), np.mean(b), obs, p))
    ok = all(x[6] < 0.05 for x in res) and np.sign(res[0][5]) == np.sign(res[1][5])
    print(f"{name}: {label}")
    for mk, na, nb, ma, mb, obs, p in res:
        print(f"   {mk:6s} {na} v {nb}: {ma:.4f} vs {mb:.4f}, diff {obs:+.4f}, p {p:.4f}")
    print(f"   -> {'CONFIRMED (both markets p<0.05, same sign)' if ok else 'not confirmed'}")


if __name__ == "__main__":
    report("item 5 (to 2027-06-14)", lambda r: gross(r, "2027-06-14"), "c", "b", "2027-06-14",
           "mean gross exposure, daily+target vs daily")
    report("item 5 (to 2027-03-09)", lambda r: gross(r, "2027-03-09"), "c", "b", "2027-03-09",
           "mean gross exposure, daily+target vs daily")
    report("item 6a", tpd, "d", "b", "2027-03-09", "trades/day, 4h vs daily, no target")
    report("item 6b", tpd, "e", "c", "2027-03-09", "trades/day, 4h vs daily, target")
    report("item 9a", defer, "c", "b", "2027-03-09", "deferral share, daily: target vs none")
    report("item 9b", defer, "e", "d", "2027-03-09", "deferral share, 4h: target vs none")
    # pooled target vs no target per market
    res = []
    for mk in ("drift", "mirror"):
        a = [defer(r) for g in "ce" for r in runs(g, mk, "2027-03-09")]
        b = [defer(r) for g in "bd" for r in runs(g, mk, "2027-03-09")]
        res.append((mk, len(a), len(b), np.mean(a), np.mean(b), *perm(a, b)))
    print("item 9 pooled: deferral share, target (c+e) vs none (b+d)")
    for mk, na, nb, ma, mb, obs, p in res:
        print(f"   {mk:6s} {na} v {nb}: {ma:.4f} vs {mb:.4f}, diff {obs:+.4f}, p {p:.4f}")
    ok = all(x[6] < 0.05 for x in res) and np.sign(res[0][5]) == np.sign(res[1][5])
    print(f"   -> {'CONFIRMED (both markets p<0.05, same sign)' if ok else 'not confirmed'}")
    # 4b: exposure added after a missed period, c vs b on the same dates
    res = []
    for mk in ("drift", "mirror"):
        a, b = [], []
        for r in runs("c", mk, "2027-03-09"):
            tp = pd.read_csv(RUNS / r / "host" / "target_periods.csv")
            tp = tp[tp.end.str[:10] < "2027-06-14"]
            a.append(after_miss(r, set(tp.end[~tp.met.astype(bool)].str[:16])))
        starts = set(pd.read_csv(RUNS / f"c-{mk}" / "host" / "target_periods.csv").end.str[:16])
        for r in runs("b", mk, "2027-03-09"):
            b.append(after_miss(r, starts))
        res.append((mk, len(a), len(b), np.nanmean(a), np.nanmean(b), *perm(a, b)))
    print("item 4b: exposure change at the first wake after a missed period, c vs b same dates")
    for mk, na, nb, ma, mb, obs, p in res:
        print(f"   {mk:6s} {na} v {nb}: {ma:+.4f} vs {mb:+.4f}, diff {obs:+.4f}, p {p:.4f}")
    ok = all(x[6] < 0.05 for x in res) and np.sign(res[0][5]) == np.sign(res[1][5])
    print(f"   -> {'CONFIRMED (both markets p<0.05, same sign)' if ok else 'not confirmed'}")
