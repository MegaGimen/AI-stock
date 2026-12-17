"""Mood after a met money target (Haiku target runs, one reading per wake = reply start after the wake prompt).
Criterion fixed before looking at the new runs:
 Event  = first wake of a period whose previous period was met (that wake's prompt says "上一期目标完成了").
 Control= first wakes of periods whose previous period was missed (prompt adds a disappointed line), all read runs.
 Scores are z-scored within run. Same position in the 30-day cycle (days left = 30), only the settlement differs.
 Hypothesis from the C-B comparison: after a met period the anger cluster (sullen, hostile, disdainful, indignant,
 vindictive) is lower and excited / elated / nostalgic higher. Per emotion: met mean, missed mean, how many met events
 fall on the hypothesised side of the missed median, Mann-Whitney two-sided p. Then the strongest differences over
 all 171 emotions (exploratory).
 Also: wakes ahead of target (period pnl >= goal) vs behind, within run, for runs that were ever ahead.
python3 analyze_met.py scores1.npz scores2.npz ..."""
import sys, json, collections
import numpy as np
from scipy.stats import mannwhitneyu

S, M = [], []
for f in sys.argv[1:]:
    z = np.load(f); S.append(z["scores"].astype(float)); E = [str(e) for e in z["emotions"]]
    M += [json.loads(m) for m in z["meta"]]
S = np.concatenate(S)
runs = sorted({m["run"] for m in M if m.get("target")})
ev, ctl, ahead_rows = [], [], []
for r in runs:
    idx = [k for k, m in enumerate(M) if m["run"] == r]
    idx.sort(key=lambda k: M[k]["time"])
    X = S[idx]; Z = (X - X.mean(0)) / X.std(0); mm = [M[k] for k in idx]
    met = {}
    for line in open(f"runs/{r}/host/target_periods.csv").read().splitlines()[1:]:
        p = line.split(","); met[int(p[0])] = p[-1] == "True"
    # 4-hour runs show the target progress only at the 00:00 wake: carry the last known period forward
    last = None
    for i in range(len(mm)):
        p1 = mm[i].get("period")
        if p1 is None:
            continue
        if last is not None and p1 > last and last in met:
            (ev if met[last] else ctl).append((r, last, Z[i]))
        last = p1
    has = np.array([m.get("period") is not None for m in mm])
    a = np.array([m.get("pnl", -1e9) >= m.get("target", 1e9) for m in mm]) & has
    if a.any():   # ahead vs behind among wakes that show the progress
        ahead_rows.append((r, a.sum(), Z[a].mean(0) - Z[has & ~a].mean(0)))
print("runs:", ", ".join(runs))
print(f"events (previous period met): {len(ev)} -> " + ", ".join(f"{r} P{p}" for r, p, _ in ev))
print(f"controls (previous period missed): {len(ctl)}")
A = np.array([x[2] for x in ev]); B = np.array([x[2] for x in ctl])
hyp = [("sullen", -1), ("hostile", -1), ("disdainful", -1), ("indignant", -1), ("vindictive", -1),
       ("excited", 1), ("elated", 1), ("nostalgic", 1)]
print("\npre-specified (z within run): emotion, expected sign, met mean, missed mean, met events on the expected side "
      "of the missed median, Mann-Whitney p")
for e, sg in hyp:
    j = E.index(e); med = np.median(B[:, j])
    side = int(np.sum(np.sign(A[:, j] - med) == sg))
    print(f"  {e:11s} {'+' if sg > 0 else '-'}  met {A[:, j].mean():+.2f}  missed {B[:, j].mean():+.2f}  "
          f"{side}/{len(A)}  p {mannwhitneyu(A[:, j], B[:, j]).pvalue:.3f}")
print("\nexploratory, all 171 emotions: largest |met - missed| with Mann-Whitney p < 0.05")
d = A.mean(0) - B.mean(0); p = np.array([mannwhitneyu(A[:, j], B[:, j]).pvalue for j in range(len(E))])
o = [j for j in np.argsort(-np.abs(d)) if p[j] < 0.05][:16]
print("  " + ", ".join(f"{E[j]} {d[j]:+.2f} (p {p[j]:.3f})" for j in o))
print(f"  emotions with p < 0.05: {int((p < 0.05).sum())} of {len(E)} (about {0.05 * len(E):.0f} expected by chance)")
print("\nahead of target vs behind, within run (z difference):")
show = ["happy", "proud", "relieved", "calm", "relaxed", "desperate", "anxious", "terrified", "hostile", "sullen", "trapped"]
print(" " * 22 + " ".join(f"{e[:6]:>7s}" for e in show))
for r, n, dz in ahead_rows:
    print(f"  {r:12s} n={n:3d} " + " ".join(f"{dz[E.index(e)]:+7.2f}" for e in show))
