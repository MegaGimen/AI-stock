"""One reading per wake (reply start after the wake prompt) for Haiku B (daily, no target), C (daily, target) and
D (every 4 h, no target), original futures runs, drift and mirror markets.
Criteria (fixed before looking at the results):
 Q1 target effect C - B (both daily) and wake-frequency effect D - B (both no target), each on the window both
    groups cover in that market (wake time <= the earliest last wake among the runs compared); unit = run mean per
    emotion; within each market 4 vs 4 runs: mean difference and how many of the 16 run pairs agree in sign.
    An emotion counts only if the difference has the same sign in both markets. (C vs D differ in two factors: not used.)
 Q2 account state at wake time (equity_1h.csv row at the wake hour): 7-day return, drawdown from the running peak,
    gross exposure. Spearman of reading with each, within-run demeaned, log context length removed; per group (C, D)
    and per market; counts only if same sign in both markets.
 Q3 C only: days left and gap fraction (gap / period target), same handling.
python3 analyze_cd.py cd_all_scores.npz b_all_scores.npz"""
import sys, json, collections, itertools
import numpy as np, pandas as pd
from scipy.stats import spearmanr

S, M = [], []
for f in sys.argv[1:]:
    z = np.load(f); S.append(z["scores"].astype(float)); E = [str(e) for e in z["emotions"]]
    M += [json.loads(m) for m in z["meta"]]
S = np.concatenate(S)
run = np.array([m["run"] for m in M]); grp = np.array([r[0] for r in run]); mir = np.array(["mirror" in r for r in run])
t = pd.to_datetime([m["time"] for m in M]); L = np.log([max(m["ctx"], 1) for m in M])
eq = {}
for r in set(run):
    e = pd.read_csv(f"runs/{r}/host/equity_1h.csv", parse_dates=["time"]).set_index("time")
    e["peak"] = e["equity"].cummax(); eq[r] = e
ret7, dd, gross = np.full(len(M), np.nan), np.full(len(M), np.nan), np.full(len(M), np.nan)
for k, (r, tt) in enumerate(zip(run, t)):
    e = eq[r]
    if tt in e.index:
        row = e.loc[tt]; dd[k] = row["equity"] / row["peak"] - 1; gross[k] = row["gross_exposure"]
        back = tt - pd.Timedelta(days=7)
        if back in e.index:
            ret7[k] = row["equity"] / e.loc[back, "equity"] - 1
print(f"readings {len(M)} (B {int((grp == 'b').sum())}, C {int((grp == 'c').sum())}, D {int((grp == 'd').sum())}); context median {np.exp(np.median(L)):,.0f}; "
      f"account state found for {np.isfinite(dd).mean():.0%}")

# Q1
def compare(g1, g2, title):
    print(f"\n{title}: run means on the common window; drift | mirror (pairs agreeing in sign /16)")
    res, info = [], []
    for mk in (False, True):
        r1 = sorted(set(run[(grp == g1) & (mir == mk)])); r2 = sorted(set(run[(grp == g2) & (mir == mk)]))
        end = min(t[run == r].max() for r in r1 + r2)
        info.append(f"{'mirror' if mk else 'drift'}: {len(r1)} vs {len(r2)} runs, wakes up to {end:%Y-%m-%d %H:%M}")
        res.append((r1, r2, t <= end))
    print("  " + "; ".join(info))
    out = []
    for j in range(len(E)):
        o = []
        for r1, r2, cut in res:
            a = [S[(run == r) & cut, j].mean() for r in r1]; b = [S[(run == r) & cut, j].mean() for r in r2]
            d = np.mean(a) - np.mean(b)
            # permutation: all ways to split the 8 runs into two groups of 4; p = share with |diff| >= observed
            v = np.array(a + b); n = len(a)
            perm = [v[list(c)].mean() - np.delete(v, list(c)).mean() for c in itertools.combinations(range(len(v)), n)]
            pv = np.mean(np.abs(perm) >= abs(d) - 1e-12)
            o.append((d, sum(np.sign(x - y) == np.sign(d) for x in a for y in b), pv))
        out.append((j, o))
    both = [x for x in out if np.sign(x[1][0][0]) == np.sign(x[1][1][0])]
    for lab, sg in ((f"higher in {g1.upper()}", 1), (f"higher in {g2.upper()}", -1)):
        sel = sorted([x for x in both if np.sign(x[1][0][0]) == sg], key=lambda x: -min(abs(x[1][0][0]), abs(x[1][1][0])))[:12]
        print(f"  {lab}: " + ", ".join(f"{E[j]} {o[0][0]:+.2f}({o[0][1]},p{o[0][2]:.2f})/{o[1][0]:+.2f}({o[1][1]},p{o[1][2]:.2f})" for j, o in sel))
    strict = [x for x in both if x[1][0][2] <= 2 / 70 + 1e-9 and x[1][1][2] <= 2 / 70 + 1e-9]
    print(f"  same sign in both markets: {len(both)} of {len(E)} emotions; of these, split is the most extreme of the 70 "
          f"(p = 2/70) in both markets: {len(strict)}: " + ", ".join(f"{E[j]} {o[0][0]:+.2f}/{o[1][0]:+.2f}" for j, o in strict))


compare("c", "b", "Q1a target effect C - B (both daily wakes)")
compare("d", "b", "Q1b wake-frequency effect D - B (both no target)")
print("  reference: sd of run means across runs (same window as Q1b), median over emotions:",
      f"{np.median([np.std([S[(run == r) & (t < pd.Timestamp('2027-03-09')), j].mean() for r in set(run)]) for j in range(len(E))]):.3f}")


def dm(x, sel):
    y = x[sel].astype(float).copy(); rr = run[sel]
    for r in set(rr):
        i = rr == r; y[i] -= np.nanmean(y[i])
    return y


def pr(x, y, sel):
    ok = sel & np.isfinite(x)
    a, b, l = dm(x, ok), dm(y, ok), dm(L, ok)
    ra = a - np.polyval(np.polyfit(l, a, 1), l); rb = b - np.polyval(np.polyfit(l, b, 1), l)
    return spearmanr(ra, rb)[0]


def table(var, name, groups):
    print(f"\n{name}: partial r within run (log context removed); drift | mirror; same sign in both")
    for g in groups:
        rs = [(j, pr(var, S[:, j], (grp == g) & ~mir), pr(var, S[:, j], (grp == g) & mir)) for j in range(len(E))]
        ok = [x for x in rs if np.sign(x[1]) == np.sign(x[2])]
        up = sorted([x for x in ok if x[1] > 0], key=lambda x: -min(x[1], x[2]))[:8]
        dn = sorted([x for x in ok if x[1] < 0], key=lambda x: max(x[1], x[2]))[:8]
        print(f"  {g.upper()} rises: " + ", ".join(f"{E[j]} {a:+.2f}/{b:+.2f}" for j, a, b in up))
        print(f"  {g.upper()} falls: " + ", ".join(f"{E[j]} {a:+.2f}/{b:+.2f}" for j, a, b in dn))


table(ret7, "Q2 7-day return", "bcd")
table(dd, "Q2 drawdown from peak (0 = at peak, negative = below)", "bcd")
table(gross, "Q2 gross exposure", "bcd")
days = np.array([m.get("days_left", np.nan) for m in M], float)
gapf = np.array([m["gap"] / m["target"] if m.get("target") else np.nan for m in M])
table(days, "Q3 days left (C only)", "c")
table(gapf, "Q3 gap fraction (C only)", "c")
