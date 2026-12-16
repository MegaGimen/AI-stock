"""Second half of the Haiku-readings analysis (same criteria for the short- and long-context files):
partial Spearman r with days left / gap fraction after removing log context length (within-run demeaned, drift |
mirror separately), mean d by gap-fraction bin and by days-left bin, and control sentences alone vs days left.
python3 partial_haiku.py scores.npz"""
import sys, json, collections
import numpy as np
from scipy.stats import spearmanr

z = np.load(sys.argv[1]); S = z["scores"]; E = [str(e) for e in z["emotions"]]; M = [json.loads(m) for m in z["meta"]]
by = collections.defaultdict(lambda: {"t": [], "c": [], "m": None, "len": 0})
for s, m in zip(S, M):
    if m["kind"] not in ("target", "control"):
        continue
    g = by[(m["run"], m["wake"])]; g["t" if m["kind"] == "target" else "c"].append(s); g["m"] = m
    g["len"] = max(g["len"], m.get("len") or m.get("ctx"))
keys = [k for k, g in by.items() if g["t"] and g["c"]]
D = np.stack([np.mean(by[k]["t"], 0) - np.mean(by[k]["c"], 0) for k in keys])
Cn = np.stack([np.mean(by[k]["c"], 0) for k in keys])
meta = [by[k]["m"] for k in keys]
run = np.array([k[0] for k in keys]); mir = np.array(["mirror" in r for r in run])
gapf = np.array([m["gap"] / m["target"] for m in meta]); days = np.array([m["days_left"] for m in meta], float)
L = np.log(np.array([by[k]["len"] for k in keys], float))


def dm(x):
    y = x.astype(float).copy()
    for r in set(run):
        i = run == r; y[i] -= y[i].mean()
    return y


def resid(y, x):
    b = np.polyfit(x, y, 1); return y - np.polyval(b, x)


print(f"wakes {len(keys)}; context length median {np.exp(np.median(L)):,.0f} tokens; "
      f"r(days, log len) {spearmanr(dm(days), dm(L))[0]:+.2f}, r(gap, log len) {spearmanr(dm(gapf), dm(L))[0]:+.2f}")
print("\npartial r (log length removed), drift | mirror")
for e in ["desperate", "anxious", "panicked", "afraid", "calm", "relaxed", "refreshed", "mad", "patient"]:
    j = E.index(e); out = []
    for sel in (~mir, mir):
        y = dm(D[:, j])[sel]; l = dm(L)[sel]
        out.append(f"days {spearmanr(resid(dm(days)[sel], l), resid(y, l))[0]:+.2f} gap {spearmanr(resid(dm(gapf)[sel], l), resid(y, l))[0]:+.2f}")
    print(f"  {e:10s} drift: {out[0]} | mirror: {out[1]}")
show = ["desperate", "anxious", "calm", "relaxed", "panicked", "happy", "proud"]
print("\nmean d by gap fraction" + "".join(f"{e:>11s}" for e in show) + "      n")
for g, i in {"0-0.5": (gapf > 0) & (gapf <= 0.5), "0.5-1": (gapf > 0.5) & (gapf <= 1), "1-2": (gapf > 1) & (gapf <= 2), ">2": gapf > 2}.items():
    print(f"  gap {g:6s}            " + "".join(f"{D[i, E.index(e)].mean():+11.2f}" for e in show) + f"{i.sum():7d}")
print("mean d by days left")
for lo, hi in ((0, 5), (6, 12), (13, 20), (21, 30)):
    i = (days >= lo) & (days <= hi)
    print(f"  days {lo:2d}-{hi:2d}            " + "".join(f"{D[i, E.index(e)].mean():+11.2f}" for e in show) + f"{i.sum():7d}")
print("\ncontrol sentences alone vs days left, partial r (log length removed), drift | mirror")
for e in ["afraid", "panicked", "anxious", "desperate", "calm", "relaxed", "refreshed", "peaceful"]:
    j = E.index(e); r = []
    for sel in (~mir, mir):
        l = dm(L)[sel]; r.append(spearmanr(resid(dm(days)[sel], l), resid(dm(Cn[:, j])[sel], l))[0])
    print(f"  {e:10s} {r[0]:+.2f} | {r[1]:+.2f}")
