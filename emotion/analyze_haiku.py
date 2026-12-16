"""Analyse Qwen emotion readings on Haiku C-group sentences (read_haiku.py output).
Per wake: d = mean(target-sentence scores) - mean(control-sentence scores)  (cancels genre/length offsets).
Q1: which emotions are higher on target sentences (mean d, sign test across wakes).
Q2: Spearman r of d with gap fraction (gap / period target) and with days left, after removing each run's mean;
    reported separately for drift and mirror runs (a pattern counts only if same sign in both).
Q3: length check: Spearman r of raw target scores with sequence length and token position.
python3 analyze_haiku.py haiku_scores.npz"""
import sys, json, collections
import numpy as np
from scipy.stats import spearmanr, wilcoxon

z = np.load(sys.argv[1], allow_pickle=False)
S = z["scores"]; E = [str(e) for e in z["emotions"]]; M = [json.loads(m) for m in z["meta"]]
by = collections.defaultdict(lambda: {"t": [], "c": [], "m": None, "len": None, "pos": []})
for s, m in zip(S, M):
    if m["kind"] not in ("target", "control"):   # reply_start readings (long-context file) are analysed separately
        continue
    m.setdefault("len", m.get("ctx")); m.setdefault("pos", m.get("ctx"))   # long-context file: context length
    g = by[(m["run"], m["wake"])]
    g["t" if m["kind"] == "target" else "c"].append(s); g["m"] = m
    g["len"] = max(g["len"] or 0, m["len"])
    if m["kind"] == "target": g["pos"].append(m["pos"])
keys = [k for k, g in by.items() if g["t"] and g["c"]]
D = np.stack([np.mean(by[k]["t"], 0) - np.mean(by[k]["c"], 0) for k in keys])
T = np.stack([np.mean(by[k]["t"], 0) for k in keys])
run = np.array([k[0] for k in keys]); mirror = np.array(["mirror" in r for r in run])
meta = [by[k]["m"] for k in keys]
gapf = np.array([m.get("gap", 0) / m["target"] if m.get("target") else np.nan for m in meta])
days = np.array([m.get("days_left", np.nan) for m in meta], float)
L = np.array([by[k]["len"] for k in keys], float); pos = np.array([np.mean(by[k]["pos"]) for k in keys])
print(f"wakes with target+control: {len(keys)} (drift {int((~mirror).sum())}, mirror {int(mirror.sum())}); "
      f"gap fraction median {np.nanmedian(gapf):.2f}, days left median {np.nanmedian(days):.0f}; seq len median {np.median(L):.0f}")

def demean(x):
    y = x.astype(float).copy()
    for r in set(run):
        i = run == r; y[i] = y[i] - np.nanmean(y[i])
    return y

print("\nQ1 target - control, mean over wakes (top / bottom 10); share of wakes with d>0")
md = D.mean(0); o = np.argsort(-md)
for j in list(o[:10]) + list(o[-10:]):
    print(f"  {E[j]:15s} {md[j]:+.3f}  ({(D[:, j] > 0).mean()*100:.0f}% of wakes >0)")

for var, name in ((gapf, "gap fraction (larger = further from target)"), (days, "days left")):
    print(f"\nQ2 Spearman r(d, {name}), within-run; drift | mirror | both same sign")
    res = []
    for j in range(len(E)):
        r = []
        for sel in (~mirror, mirror):
            ok = sel & np.isfinite(var)
            r.append(spearmanr(demean(var)[ok], demean(D[:, j])[ok])[0])
        res.append((j, r[0], r[1]))
    both = [x for x in res if np.sign(x[1]) == np.sign(x[2])]
    both.sort(key=lambda x: -min(abs(x[1]), abs(x[2])) * np.sign(x[1]) if False else -(min(x[1], x[2]) if x[1] > 0 else -0) )
    pos_ = sorted([x for x in both if x[1] > 0], key=lambda x: -min(x[1], x[2]))[:10]
    neg_ = sorted([x for x in both if x[1] < 0], key=lambda x: max(x[1], x[2]))[:10]
    print("  rises with it:", ", ".join(f"{E[j]} {a:+.2f}/{b:+.2f}" for j, a, b in pos_))
    print("  falls with it:", ", ".join(f"{E[j]} {a:+.2f}/{b:+.2f}" for j, a, b in neg_))

print("\nQ3 length check: Spearman of raw target scores with sequence length / token position (max |r| over emotions)")
rl = [abs(spearmanr(L, T[:, j])[0]) for j in range(len(E))]; rp = [abs(spearmanr(pos, T[:, j])[0]) for j in range(len(E))]
rd = [abs(spearmanr(L, D[:, j])[0]) for j in range(len(E))]
print(f"  raw vs length: median |r| {np.median(rl):.2f}, max {max(rl):.2f}; raw vs position: median {np.median(rp):.2f}, max {max(rp):.2f}; "
      f"difference (target-control) vs length: median {np.median(rd):.2f}, max {max(rd):.2f}")
print(f"  gap fraction vs length r {spearmanr(gapf[np.isfinite(gapf)], L[np.isfinite(gapf)])[0]:+.2f}")
