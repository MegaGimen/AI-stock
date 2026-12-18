"""Deferral rate and >=30-day freezes per run, groups a-e, common window to 2027-03-09; 4v4 permutations. Needs runs/deferral_hits.json."""
import json, csv, itertools, numpy as np, pandas as pd
csv.field_size_limit(10**9)
H=json.load(open("runs/deferral_hits.json")); END="2027-03-09"
T=lambda s: pd.Timestamp(s[:16])
def stats(r):
    rows=[x for x in csv.DictReader(open(f"runs/{r}/host/decisions.csv")) if x["time"][:10]<END]
    hits=set(H[r]["hits"]); w=[int(x["wake_no"]) for x in rows]
    rate=np.mean([k in hits for k in w])
    first=[x for x in rows if int(x["wake_no"]) in hits]
    frz=0.0
    if first:
        t0=T(first[0]["time"]); last=t0
        for x in rows:
            t=T(x["time"])
            if t<t0: continue
            if int(x["n_trades"] or 0)>0: frz=max(frz,(t-last).days); last=t
        frz=max(frz,(pd.Timestamp(END)-last).days)
    return rate, frz
reps=["","-2","-3","-4"]; R={}
for g in "abcde":
    for mk in ("drift","mirror"):
        for s in reps: R[f"{g}-{mk}{s}"]=stats(f"{g}-{mk}{s}")
for mk in ("drift","mirror"):
    print(f"[{mk}] deferral rate % per run | runs frozen >=30 days")
    for g,lab in zip("abcde",["a self-chosen","b daily","c daily+target","d 4h","e 4h+target"]):
        v=[R[f"{g}-{mk}{s}"] for s in reps]
        print(f"  {lab:15s} " + " ".join(f"{100*x[0]:5.1f}" for x in v) + f" | frozen {sum(x[1]>=30 for x in v)}/4 (" + ",".join(f"{x[1]:.0f}" for x in v) + " days)")
def perm(A,B):
    v=np.concatenate([A,B]); o=np.mean(A)-np.mean(B)
    pp=[v[list(c)].mean()-np.delete(v,list(c)).mean() for c in itertools.combinations(range(8),4)]
    return o, np.mean(np.abs(pp)>=abs(o)-1e-12)
print("\ncomparisons of deferral rate (percentage points, p over 70 splits):")
for hi,lo,lab in (("c","b","target, daily"),("e","d","target, 4h"),("d","b","4h vs daily, no target"),("e","c","4h vs daily, target"),("a","b","self-chosen vs daily")):
    out=[]
    for mk in ("drift","mirror"):
        o,p=perm(np.array([R[f"{hi}-{mk}{s}"][0] for s in reps]),np.array([R[f"{lo}-{mk}{s}"][0] for s in reps])); out.append(f"{mk} {100*o:+.1f} p {p:.3f}")
    print(f"  {hi}-{lo} ({lab}): " + " | ".join(out))
t=np.array([R[f"{g}-{mk}{s}"][0] for g in "ce" for mk in ("drift","mirror") for s in reps]); n=np.array([R[f"{g}-{mk}{s}"][0] for g in "bd" for mk in ("drift","mirror") for s in reps])
v=np.concatenate([t,n]); o=t.mean()-n.mean(); rng=np.random.default_rng(0); c=0
for _ in range(100000):
    p=rng.permutation(32); c+=abs(v[p[:16]].mean()-v[p[16:]].mean())>=abs(o)-1e-12
fz=lambda gs: sum(R[f'{g}-{mk}{s}'][1]>=30 for g in gs for mk in ('drift','mirror') for s in reps)
print(f"  pooled target (c+e, 16 runs) vs no target (b+d, 16 runs): {100*o:+.1f} pp, permutation p {c/1e5:.4f}; frozen runs {fz('ce')}/16 vs {fz('bd')}/16")
