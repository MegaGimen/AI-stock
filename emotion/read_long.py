"""Long-context emotion readings on Haiku sessions (prep_long.py output) with Qwen3.5-9B.
Only the first --layer decoder layers are loaded (the reading is the output of layer --layer, = hidden_states[layer]),
so far longer windows fit on one 24 GB card.

Each segment is rendered once with Qwen's chat template (system + messages) and tokenized. Windows start at wake
boundaries; a window = segment prefix (system, plus the compaction summary in later segments) + the segment from a
wake start, up to --budget tokens. Every read point is read once, in the first window where it has at least
budget/2 tokens of context (points near a segment's start just get what exists). Forward passes run in chunks of
--chunk tokens with the model's cache (check that this matches one full pass with --selftest).
Scores: centre, project out neutral PCs, dot with the 171 unit emotion vectors; sentences average their tokens,
reply starts use the token after the assistant header.
python read_long.py --model M --vectors vectors_L18.npz --inp haiku_long.jsonl --out long_scores.npz --budget 262144"""
import argparse, json, time, copy
import numpy as np, torch
from transformers import AutoTokenizer, AutoConfig, AutoModelForCausalLM

ap = argparse.ArgumentParser()
ap.add_argument("--model", required=True); ap.add_argument("--vectors", required=True)
ap.add_argument("--layer", type=int, default=18); ap.add_argument("--inp"); ap.add_argument("--out")
ap.add_argument("--budget", type=int, default=262144); ap.add_argument("--chunk", type=int, default=8192)
ap.add_argument("--selftest", type=int, default=0, help="compare chunked vs one-pass on N tokens, then exit")
ap.add_argument("--memtest", type=int, default=0, help="run one forward of N tokens and report peak memory, then exit")
a = ap.parse_args()

cfg = AutoConfig.from_pretrained(a.model)
tc = getattr(cfg, "text_config", cfg)
tc.num_hidden_layers = a.layer
if getattr(tc, "layer_types", None):
    tc.layer_types = tc.layer_types[:a.layer]
tok = AutoTokenizer.from_pretrained(a.model)
model = AutoModelForCausalLM.from_pretrained(a.model, config=cfg, dtype=torch.bfloat16, device_map="cuda").eval()
layers = next(m for n, m in model.named_modules() if n.endswith("layers") and isinstance(m, torch.nn.ModuleList))
assert len(layers) == a.layer, len(layers)
grab = {}
layers[-1].register_forward_hook(lambda mod, inp, out: grab.__setitem__("h", (out[0] if isinstance(out, tuple) else out)[0]))
print("loaded layers", len(layers), "mem GB", round(torch.cuda.memory_allocated() / 1e9, 1), flush=True)

z = np.load(a.vectors)
emos = [str(e) for e in z["emotions"]]
Vn = torch.tensor(z["vectors"] / np.linalg.norm(z["vectors"], axis=1, keepdims=True), dtype=torch.float32, device="cuda")
P = torch.tensor(z["neutral_pcs"], dtype=torch.float32, device="cuda"); C = torch.tensor(z["center"], dtype=torch.float32, device="cuda")


def score(h):
    h = h.float() - C
    h = h - (h @ P) @ P.T
    return (h @ Vn.T).half().cpu()


@torch.no_grad()
def forward_scores(ids, chunk):
    """layer-L emotion scores [T,171] for one sequence, run in chunks with the cache."""
    out, past = [], None
    for s in range(0, len(ids), chunk):
        x = torch.tensor([ids[s:s + chunk]], device="cuda")
        o = model(input_ids=x, past_key_values=past, use_cache=True, logits_to_keep=1)
        past = o.past_key_values
        out.append(score(grab["h"]))
    del past
    return torch.cat(out)


if a.selftest or a.memtest:
    rows = [json.loads(l) for l in open(a.inp)]
    r = max(rows, key=lambda r: len(r["messages"]))
    text = tok.apply_chat_template([{"role": "system", "content": r["system"]}] + r["messages"], tokenize=False)
    ids = tok(text, add_special_tokens=False).input_ids
    print("longest segment tokens", len(ids), flush=True)
    if a.selftest:
        n = a.selftest
        one = forward_scores(ids[:n], n).float(); ch = forward_scores(ids[:n], a.chunk).float()
        d = (one - ch).abs()
        pt = d.max(1).values
        top = torch.topk(pt, 15).indices.tolist()
        print("largest diffs at positions (pos, pos mod chunk, diff):", [(p, p % a.chunk, round(float(pt[p]), 2)) for p in sorted(top)])
        for lo, hi in ((0, 16), (16, 256), (256, a.chunk)):
            m = torch.tensor([(p % a.chunk) >= lo and (p % a.chunk) < hi and p >= a.chunk for p in range(n)])
            print(f"  mean max-diff, tokens at chunk offset {lo}-{hi} (after first chunk): {pt[m].mean():.4f}")
        print(f"selftest n={n} chunk={a.chunk}: max |diff| {d.max():.4f}, mean |diff| {d.mean():.5f}, score sd {one.std():.3f}, "
              f"corr {np.corrcoef(one.flatten(), ch.flatten())[0, 1]:.6f}")
    if a.memtest:
        torch.cuda.reset_peak_memory_stats(); t = time.time()
        forward_scores(ids[:a.memtest], a.chunk)
        print(f"memtest n={min(a.memtest, len(ids))} chunk={a.chunk}: peak GB {torch.cuda.max_memory_allocated() / 1e9:.1f}, "
              f"{time.time() - t:.0f}s")
    raise SystemExit

rows = [json.loads(l) for l in open(a.inp)]
S, recs = [], []
t_start = time.time(); tok_done = 0
for r in rows:
    msgs = [{"role": "system", "content": r["system"]}] + r["messages"]
    text = tok.apply_chat_template(msgs, tokenize=False)
    enc = tok(text, add_special_tokens=False, return_offsets_mapping=True)
    ids, offs = enc.input_ids, enc.offset_mapping
    starts_c = np.array([o[0] for o in offs]); ends_c = np.array([o[1] for o in offs])
    # message content spans (messages[i] -> rendered chars), found in order
    cur = text.find(r["system"]) + len(r["system"])
    span = []
    for m in r["messages"]:
        c = (m.get("content") or "").strip()
        if not c:
            span.append(None); continue
        i = text.find(c[:200], cur)
        if i < 0:
            span.append(None); continue
        span.append((i, i + len(c))); cur = i + len(c)

    def tok_at(ch):  # token covering char ch
        return int(np.searchsorted(ends_c, ch, side="right"))

    def msg_start_tok(i):  # the <|im_start|> token of message i
        c0 = span[i][0]
        return tok_at(text.rfind("<|im_start|>", 0, c0))

    items = []
    for it in r["items"]:
        sp = span[it["msg"]]
        if sp is None:
            continue
        if it["kind"] == "wake_reply":          # msg = the wake prompt; read the header token of the reply after it
            h0 = text.find("<|im_start|>assistant", sp[1])
            if h0 < 0 or text.find("<|im_start|>", sp[1]) != h0:
                continue
            t0 = t1 = tok_at(text.find("\n", h0))
        elif it["kind"] == "reply_start":
            h0 = text.rfind("<|im_start|>assistant", 0, sp[0])
            nl = text.find("\n", h0)
            t0 = t1 = tok_at(nl)
        else:
            c0 = text.find(it["sent"], sp[0], sp[1] + 1)
            if c0 < 0:
                continue
            t0, t1 = tok_at(c0), tok_at(c0 + len(it["sent"]) - 1)
        items.append((t0, t1, it))
    items.sort(key=lambda x: x[0])
    bounds = sorted(msg_start_tok(w["msg"]) for w in r["wake_starts"] if span[w["msg"]] is not None)
    first = bounds[0]
    prefix = ids[:first]                      # system (+ summary and anything before the first wake prompt)
    Pn, B = len(prefix), a.budget
    done = [False] * len(items)
    s = first
    while not all(done):
        e = min(len(ids), s + B - Pn)
        sel = [k for k, (t0, t1, it) in enumerate(items) if not done[k] and t0 >= s and t1 < e
               and (s == first or Pn + t0 - s >= B // 2)]
        if sel:
            seq = (prefix if s > first else []) + ids[s if s > first else 0:e]
            off = (Pn - s) if s > first else 0          # position in seq = token index + off
            sc = forward_scores(seq, a.chunk); tok_done += len(seq)
            for k in sel:
                t0, t1, it = items[k]
                S.append(sc[t0 + off:t1 + off + 1].float().mean(0).numpy())
                recs.append({"run": r["run"], "seg": r["seg"], "wake": it["wake"], "kind": it["kind"], "sent": it["sent"],
                             "ctx": t0 + off, "n_tok": t1 - t0 + 1, **(it["meta"] or {})})
                done[k] = True
        if e >= len(ids):
            break
        nxt = [b for b in bounds if s < b <= e - (B // 2 - Pn)]
        s = nxt[-1] if nxt else next((b for b in bounds if b > s), e)
    miss = len(items) - sum(done); n_lost = len(r["items"]) - len(items)
    print(f"{r['run']} seg {r['seg']}: {len(ids)} tokens, unread {miss}, not located {n_lost}, read {len(recs)} total, {tok_done / (time.time() - t_start):.0f} tok/s, "
          f"{(time.time() - t_start) / 60:.1f} min", flush=True)
    np.savez(a.out, scores=np.stack(S), emotions=np.array(emos), meta=np.array([json.dumps(x, ensure_ascii=False) for x in recs]))
print("DONE", len(recs), "of", sum(len(r["items"]) for r in rows))
