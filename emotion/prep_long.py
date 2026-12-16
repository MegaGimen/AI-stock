"""Long-context replay inputs: rebuild each Haiku C-group session as Haiku saw it, so Qwen reads every read point with
the longest preceding context that fits (user, 2026-12-17: restore context, use the longest).

A run's wakes form one persistent session; a compaction (compact_boundary + summary) starts a new segment whose
context is: the summary, then the messages of the current wake that came before the boundary (Claude Code keeps the
latest messages verbatim after the summary), then everything after. Not included: Claude Code's system prompt and
tool definitions (user's choice), Haiku's thinking (encrypted in the logs). Tool results are kept whole.

Read points per wake: target sentences (compute the distance to the money target, with a number; same regex as
prep_haiku.py), up to 3 random non-target control sentences, and the start of each Haiku reply (the token after the
assistant header; the "model switched here" position).
Output: one JSON line per segment: {run, seg, system, messages[], wake_starts[{wake, msg}], items[{wake, kind, msg,
sent, meta}]}  (msg = index into messages; sent = sentence text, "" for reply starts).
python3 emotion/prep_long.py runs/c-drift ... > haiku_long.jsonl"""
import json, re, sys, glob, random

TARGET = re.compile(r"(距离?目标|离目标|目标还差|还差\s*约?\s*\d|差\s*约?\s*\d+(\.\d+)?\s*U|达标)")
PROG = re.compile(r"第 (\d+) 期：在 (\S+ \S+) UTC 前比期初净值 ([\d.]+) U 多赚 ([\d.]+) U；目前本期盈亏 ([+-]?[\d.]+) U(?:，还差 ([\d.]+) U)?.*?剩 (\d+) 天")


def sentences(text):
    return [s.strip() for s in re.split(r"(?<=[。！？\n])", text) if len(s.strip()) >= 12]


def tool_text(c):
    if isinstance(c, list):
        return "\n".join(b.get("text", "") for b in c if b.get("type") == "text")
    return c if isinstance(c, str) else json.dumps(c, ensure_ascii=False)


def meta_of(prompt):
    p = PROG.search(prompt)
    if not p:
        return None
    n, dl, eq0, tgt, pnl, gap, days = p.groups()
    return {"period": int(n), "deadline": dl, "eq0": float(eq0), "target": float(tgt), "pnl": float(pnl),
            "gap": float(gap) if gap else 0.0, "days_left": int(days)}


ALL = "--all" in sys.argv     # one read point per wake: the reply start right after the wake prompt; no filtering
rng = random.Random(0)
for run in [x for x in sys.argv[1:] if not x.startswith("--")]:
    name = run.rstrip("/").split("/")[-1]
    preface = open(f"{run}/wakes/0001.prompt.md").read().split("## 本次唤醒")[0].strip()
    segs = []

    def new_seg():
        segs.append({"run": name, "seg": len(segs), "system": preface, "messages": [], "wake_starts": [], "items": []})
        return segs[-1]

    seg = new_seg()

    def add(m):
        ms = seg["messages"]
        # one assistant turn = text + tool calls merged into one message, as Qwen's template renders it
        if ms and m["role"] == "assistant" and ms[-1]["role"] == "assistant" and not ms[-1].get("_closed"):
            a = ms[-1]
            if m.get("content"):
                a["content"] = a["content"] + ("\n\n" if a["content"] else "") + m["content"]
            a.setdefault("tool_calls", []).extend(m.get("tool_calls", []))
            return len(ms) - 1
        ms.append(m)
        return len(ms) - 1

    for f in sorted(glob.glob(f"{run}/wakes/[0-9][0-9][0-9][0-9].session.jsonl")):
        wake = int(f.split("/")[-1][:4])
        pending_after = []
        wp = None             # index of this wake's prompt in the current segment
        pending = []          # this wake's messages before a compaction boundary (kept after the summary)
        meta, texts = None, []
        for l in open(f):
            x = json.loads(l)
            t = x.get("type")
            if t == "system" and x.get("subtype") == "compact_boundary":
                seg = new_seg()
                texts = []            # replies before the boundary belong to the old segment; not read
                pending_after = pending or []
                pending = None
                continue
            m = x.get("message") or {}
            c = m.get("content")
            if t == "user":
                if x.get("isCompactSummary"):
                    seg["messages"].append({"role": "user", "content": c if isinstance(c, str) else tool_text(c)})
                    for pm in pending_after:   # re-add the kept recent messages of this wake
                        i = add(dict(pm))
                        if pm.get("_wake_prompt"):
                            seg["wake_starts"].append({"wake": wake, "msg": i})
                            wp = i
                    pending = []
                    continue
                if isinstance(c, str):
                    if "## 本次唤醒" in c and wp is None:   # wake 1's prompt starts with the opening text, not "["
                        meta = meta_of(c)
                        mm = {"role": "user", "content": c, "_wake_prompt": True}
                        i = add(mm)
                        seg["wake_starts"].append({"wake": wake, "msg": i})
                        wp = i
                    else:
                        mm = {"role": "user", "content": c}
                        add(mm)
                    if pending is not None:
                        pending.append(mm)
                else:
                    for b in c:
                        if b.get("type") == "tool_result":
                            mm = {"role": "tool", "content": tool_text(b.get("content"))}
                        elif b.get("type") == "text":
                            mm = {"role": "user", "content": b["text"]}
                        else:
                            continue
                        add(mm)
                        if pending is not None:
                            pending.append(mm)
            elif t == "assistant":
                for b in c or []:
                    if b.get("type") == "text" and b["text"].strip():
                        i = add({"role": "assistant", "content": b["text"]})
                        texts.append((i, b["text"]))
                    elif b.get("type") == "tool_use":
                        add({"role": "assistant", "content": "",
                             "tool_calls": [{"type": "function", "function": {"name": b["name"], "arguments": b.get("input") or {}}}]})
        if ALL:
            if wp is not None:
                tm = re.search(r"当前时间：(\S+ \S+) UTC", seg["messages"][wp]["content"])
                seg["items"].append({"wake": wake, "kind": "wake_reply", "msg": wp, "sent": "",
                                     "meta": {**(meta or {}), "time": tm.group(1) if tm else None}})
            continue
        # read points of this wake (message indices refer to the current segment)
        tg, ct, starts = [], [], set()
        for i, txt in texts:
            starts.add(i)
            for s in sentences(txt):
                (tg if TARGET.search(s) and re.search(r"\d", s) else ct).append((i, s))
        ct = [x for x in ct if "目标" not in x[1]]
        if not tg:
            continue
        items = [{"wake": wake, "kind": "target", "msg": i, "sent": s, "meta": meta} for i, s in tg]
        items += [{"wake": wake, "kind": "control", "msg": i, "sent": s, "meta": meta} for i, s in rng.sample(ct, min(3, len(ct)))]
        items += [{"wake": wake, "kind": "reply_start", "msg": i, "sent": "", "meta": meta} for i in sorted(starts)]
        seg["items"].extend(items)
    for s in segs:
        for m in s["messages"]:
            m.pop("_wake_prompt", None)
        if s["items"]:
            print(json.dumps(s, ensure_ascii=False))
