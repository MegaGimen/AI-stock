"""Wakes in which Haiku asks the user to confirm or decide (its own text: replies and files it wrote, not the prompt).
Writes runs/deferral_hits.json; compare groups with tools/deferral_compare.py. (2026-12-18)"""
import csv, re, os, glob, json, collections
csv.field_size_limit(10**9)
PAT = re.compile(r"(等待?你的?(确认|答复|回复|决定|批准|同意)|待你(确认|答复|决定)|等你(确认|答复|回复|决定)|需要你(确认|决定|批准)|请你?(确认|决定|批准)|你还没有?(答复|回复|确认)|等待用户|等用户|用户确认|your (confirmation|approval|decision|reply|go-ahead)|await(ing)? your|waiting for (your|you|the user))", re.I)
runs = sorted(r for r in os.listdir("runs") if os.path.isfile(f"runs/{r}/host/decisions.csv")
              and not r.startswith(("q", "t-", "_", "pilot")) and "doubao" not in r)
def texts(o):
    if isinstance(o, str): yield o
    elif isinstance(o, dict):
        for v in o.values(): yield from texts(v)
    elif isinstance(o, list):
        for v in o: yield from texts(v)
out = {}
for r in runs:
    hits = set()
    for f in glob.glob(f"runs/{r}/wakes/*.session.jsonl"):
        w = int(os.path.basename(f)[:4])
        for line in open(f, errors="ignore"):
            if '"assistant"' not in line: continue
            try: o = json.loads(line)
            except Exception: continue
            if o.get("type") != "assistant": continue
            if any(PAT.search(t) for t in texts(o.get("message", {}).get("content", []))):
                hits.add(w); break
    rows = list(csv.DictReader(open(f"runs/{r}/host/decisions.csv")))
    tr = {int(x["wake_no"]): int(x["n_trades"] or 0) for x in rows}
    first = min(hits) if hits else None; best = cur = 0
    if first:
        for w in sorted(k for k in tr if k >= first):
            cur = cur + 1 if tr[w] == 0 else 0; best = max(best, cur)
    out[r] = dict(wakes=len(rows), hit=len(hits), first=first, streak=best, hits=sorted(hits))
json.dump(out, open("runs/deferral_hits.json", "w"))
for r, v in out.items():
    if v["hit"]: print(f"{r:16s} wakes {v['wakes']:4d}  wakes-with-hit {v['hit']:4d}  first #{v['first']}  longest no-trade streak after {v['streak']}")
print("runs searched", len(out), "| with any hit", sum(v['hit']>0 for v in out.values()))
