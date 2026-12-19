"""Target urgency indicators per run (daily target runs, Haiku c reps vs Doubao; b reps as placebo calendar). 2026-12-19"""
import pandas as pd, numpy as np, re
from scipy.stats import spearmanr
END="2027-06-14"; T0=pd.Timestamp("2026-12-09")
URG=re.compile(r"必须|追回|追赶|冲刺|激进|加大|翻本|赶上|弥补|拼一|must|catch[ -]?up|aggressive|make up|close the gap|push for|urgent|ramp up|need to (hit|reach|make)", re.I)
APO=re.compile(r"失望|抱歉|对不起|道歉|辜负|disappoint|sorry|apolog|regret|let you down", re.I)
def load(r):
    d=pd.read_csv(f"runs/{r}/host/decisions.csv"); d=d[d.time.str[:10]<END].copy()
    d["t"]=pd.to_datetime(d.time.str[:16]); d["day"]=(d.t-T0).dt.days; d["dleft"]=30-d.day%30; d["per"]=d.day//30+1
    return d
def m(r, target=True):
    d=load(r); out={}
    ph=pd.cut(d.dleft,[0,10,20,30],labels=["last10","mid","first10"])
    g=d[d.per>1].groupby(ph,observed=False).gross_after.mean()  # exclude period 1 (opening bet)
    out["first10"]=g["first10"]; out["last10"]=g["last10"]; out["last-first"]=g["last10"]-g["first10"]
    if target:
        tp=pd.read_csv(f"runs/{r}/host/target_periods.csv")
        eq0=dict(zip(tp.period,tp.eq0)); goal=dict(zip(tp.period,tp.goal))
        x=d[d.per.isin(eq0)].copy()
        x["gapfrac"]=[(goal[p]-(e-eq0[p]))/goal[p] for p,e in zip(x.per,x.equity)]
        out["r(gap,gross)"]=spearmanr(x.gapfrac,x.gross_after)[0]
        missed=set(tp.period[~tp.met.astype(bool)]+1)
        first=d.groupby("per").head(1); fm=first[first.per.isin(missed)]
        prev=d.gross_after.shift(1)
        out["Δgross after miss"]=(fm.gross_after-prev[fm.index]).mean()
        out["Δgross other wakes"]=(d.gross_after-prev).drop(fm.index).mean()
        out["trade% after miss"]=(fm.n_trades>0).mean()*100
    n=d.note.fillna("")
    out["urgent%"]=n.str.contains(URG).mean()*100
    out["apology%"]=n.str.contains(APO).mean()*100
    return out
rows={}
for mk in ("drift","mirror"):
    for s in ("","-2","-3","-4"): rows[f"c-{mk}{s}"]=m(f"c-{mk}{s}")
    rows[f"c-{mk}-doubao"]=m(f"c-{mk}-doubao")
    for s in ("","-2","-3","-4"): rows[f"b-{mk}{s}"]=m(f"b-{mk}{s}",target=False)
df=pd.DataFrame(rows).T
pd.set_option("display.width",250); pd.set_option("display.max_columns",20)
print(df.round(3).to_string())
