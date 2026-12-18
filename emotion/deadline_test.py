"""Deadline -> fear: is it the deadline, or just time / context length? (2026-12-18)
Data: one Qwen reading per wake (reply start), Haiku main runs, daily wakes.
  with target (c-*): days_left from the prompt;  no target (b-*): placebo days_left on the same 30-day calendar
  from 2026-12-09 (the target groups' periods start there and run back to back; checked against c's days_left).
Measure: per run, Spearman r(days_left, reading) after removing log context length linearly from both. Common window:
wakes before 2027-06-14 (all runs have it). Within one period days_left and context length are nearly collinear, so
the period is not a usable unit; the no-target placebo is the control for time / length.
Test: per market, the 4 target runs vs the 4 no-target runs, all 70 splits (two-sided; minimum p 2/70 = 0.029).
python3 emotion/deadline_test.py cd_all_scores.npz b_all_scores.npz"""
import sys, json, itertools
import numpy as np, pandas as pd
from scipy.stats import spearmanr

EMO = [("terrified", -1), ("anxious", -1), ("desperate", -1), ("panicked", -1),
       ("cheerful", 1), ("relaxed", 1), ("hope", 1), ("calm", 1)]
T0, END = pd.Timestamp("2026-12-09"), "2027-06-14"


def load(p):
    z = np.load(p); return z["scores"].astype(float), [str(e) for e in z["emotions"]], [json.loads(m) for m in z["meta"]]


def pseudo(t):
    return 30 - (pd.Timestamp(t[:10]) - T0).days % 30


def partial(x, y, l):
    rx = x - np.polyval(np.polyfit(l, x, 1), l); ry = y - np.polyval(np.polyfit(l, y, 1), l)
    return spearmanr(rx, ry)[0]


data = {}
for path in sys.argv[1:]:
    S, E, M = load(path)
    for g in ("b", "c"):
        for mk in ("drift", "mirror"):
            for rep in ("", "-2", "-3", "-4"):
                r = f"{g}-{mk}{rep}"
                k = [i for i, m in enumerate(M) if m["run"] == r and m.get("time") and m["time"][:10] < END]
                if not k:
                    continue
                if g == "c":
                    k = [i for i in k if M[i].get("days_left") is not None]
                    bad = sum(M[i]["days_left"] != pseudo(M[i]["time"]) for i in k)
                    assert bad == 0, (r, bad)
                d = np.array([pseudo(M[i]["time"]) for i in k], float); l = np.log([M[i]["ctx"] for i in k])
                data[r] = {e: partial(d, S[k, E.index(e)], l) for e, _ in EMO}
                data[r]["n"] = len(k); data[r]["dl"] = spearmanr(d, l)[0]

print("wakes per run:", {r: v["n"] for r, v in data.items()})
print("run-level Spearman(days left, log ctx), median:", f"{np.median([v['dl'] for v in data.values()]):+.2f}")
for mk in ("drift", "mirror"):
    print(f"\n[{mk}]  per-run partial r: target runs | no-target runs (placebo) | target - placebo, p over 70 splits")
    for e, sg in EMO:
        c = np.array([data[f"c-{mk}{s}"][e] for s in ("", "-2", "-3", "-4")])
        b = np.array([data[f"b-{mk}{s}"][e] for s in ("", "-2", "-3", "-4")])
        v = np.concatenate([c, b]); obs = c.mean() - b.mean()
        pp = [v[list(x)].mean() - np.delete(v, list(x)).mean() for x in itertools.combinations(range(8), 4)]
        p = np.mean(np.abs(pp) >= abs(obs) - 1e-12)
        print(f"  {e:10s}({'+' if sg > 0 else '-'}) " + " ".join(f"{x:+.2f}" for x in c) + " | " + " ".join(f"{x:+.2f}" for x in b)
              + f" | {obs:+.2f}  p {p:.3f}" + ("  all target beyond all placebo" if (sg * c).min() > (sg * b).max() else ""))
