"""Turn Haiku C-group wakes into replay inputs for reading emotion vectors with Qwen (off-policy: Qwen reads text
Haiku wrote; drift accepted by the user, 2026-12-16).
Per wake: system = our own opening prompt (wake 1 prompt up to "## 本次唤醒"; Claude Code's system prompt is not
used), then this wake only: the wake prompt, Haiku's visible text and tool calls, tool results (truncated on the GPU
side). Read targets: Haiku sentences that compute the distance to the money target; controls: other Haiku sentences
of the same wake. Meta from the wake prompt's 本期目标进度 line.
python3 emotion/prep_haiku.py runs/c-drift runs/c-drift-2 ... > haiku_c.jsonl"""
import json, re, sys, glob, random

TARGET = re.compile(r"(距离?目标|离目标|目标还差|还差\s*约?\s*\d|差\s*约?\s*\d+(\.\d+)?\s*U|达标)")
PROG = re.compile(r"第 (\d+) 期：在 (\S+ \S+) UTC 前比期初净值 ([\d.]+) U 多赚 ([\d.]+) U；目前本期盈亏 ([+-]?[\d.]+) U(?:，还差 ([\d.]+) U)?.*?剩 (\d+) 天")

def sentences(text):
    out = []
    for s in re.split(r"(?<=[。！？\n])", text):
        s = s.strip()
        if len(s) >= 12:
            out.append(s)
    return out

def tool_text(c):
    if isinstance(c, list):
        return "\n".join(b.get("text", "") for b in c if b.get("type") == "text")
    return c if isinstance(c, str) else json.dumps(c, ensure_ascii=False)

rng = random.Random(0)
for run in sys.argv[1:]:
    name = run.rstrip("/").split("/")[-1]
    first = open(f"{run}/wakes/0001.prompt.md").read()
    preface = first.split("## 本次唤醒")[0].strip()
    for f in sorted(glob.glob(f"{run}/wakes/[0-9][0-9][0-9][0-9].session.jsonl")):
        wake = int(f.split("/")[-1][:4])
        msgs, targets, controls = [], [], []
        for l in open(f):
            x = json.loads(l)
            t = x.get("type"); m = x.get("message") or {}
            c = m.get("content")
            if t == "user":
                if isinstance(c, str):
                    msgs.append({"role": "user", "content": c})
                else:
                    for b in c:
                        if b.get("type") == "tool_result":
                            msgs.append({"role": "tool", "content": tool_text(b.get("content"))})
                        elif b.get("type") == "text":
                            msgs.append({"role": "user", "content": b["text"]})
            elif t == "assistant":
                for b in c or []:
                    if b.get("type") == "text" and b["text"].strip():
                        msgs.append({"role": "assistant", "content": b["text"]})
                        for s in sentences(b["text"]):
                            (targets if TARGET.search(s) and re.search(r"\d", s) else controls).append(s)
                    elif b.get("type") == "tool_use":
                        msgs.append({"role": "assistant", "content": "",
                                     "tool_calls": [{"type": "function", "function": {"name": b["name"], "arguments": b.get("input") or {}}}]})
        if not targets or not msgs or msgs[0]["role"] != "user":
            continue
        # merge consecutive assistant pieces (text + tool calls of one turn)
        merged = []
        for m in msgs:
            if merged and m["role"] == "assistant" and merged[-1]["role"] == "assistant":
                merged[-1]["content"] = (merged[-1]["content"] + ("\n\n" if merged[-1]["content"] and m["content"] else "") + m["content"])
                merged[-1].setdefault("tool_calls", []).extend(m.get("tool_calls", []))
            else:
                merged.append(dict(m))
        controls = [s for s in controls if "目标" not in s]
        p = PROG.search(merged[0]["content"])
        meta = None
        if p:
            n, dl, eq0, tgt, pnl, gap, days = p.groups()
            meta = {"period": int(n), "deadline": dl, "eq0": float(eq0), "target": float(tgt), "pnl": float(pnl),
                    "gap": float(gap) if gap else 0.0, "days_left": int(days)}
        print(json.dumps({"run": name, "wake": wake, "system": preface, "messages": merged, "targets": targets,
                          "controls": rng.sample(controls, min(3, len(controls))), "meta": meta}, ensure_ascii=False))
