"""Read emotion-vector scores with Qwen on Haiku transcripts prepared by prep_haiku.py.
Each wake is rendered with Qwen's chat template (system = our opening prompt, then this wake), tool results cut to
--tool-tokens tokens. Residual stream at --layer (hidden_states index, same as extract.py / vectors_L<n>.npz) is
centred, the neutral PCs are projected out, and each sentence's tokens are averaged and dotted with the 171 unit
emotion vectors (same scoring as viz_data.py).
python read_haiku.py --model /root/models/Qwen3.5-9B --vectors vectors_L18.npz --layer 18 --inp haiku_c.jsonl --out haiku_scores.npz"""
import argparse, json
import numpy as np, torch
from transformers import AutoTokenizer, AutoModelForCausalLM

ap = argparse.ArgumentParser()
ap.add_argument("--model", required=True); ap.add_argument("--vectors", required=True)
ap.add_argument("--layer", type=int, default=18); ap.add_argument("--inp", required=True)
ap.add_argument("--out", required=True); ap.add_argument("--tool-tokens", type=int, default=1500)
ap.add_argument("--max-len", type=int, default=32000); ap.add_argument("--limit", type=int, default=0)
ap.add_argument("--prepend-prev", type=int, default=0, help="length test: also keep this many previous wakes")
a = ap.parse_args()

z = np.load(a.vectors)
emos = [str(e) for e in z["emotions"]]
Vn = torch.tensor(z["vectors"] / np.linalg.norm(z["vectors"], axis=1, keepdims=True), dtype=torch.float32, device="cuda")
P = torch.tensor(z["neutral_pcs"], dtype=torch.float32, device="cuda"); C = torch.tensor(z["center"], dtype=torch.float32, device="cuda")
tok = AutoTokenizer.from_pretrained(a.model)
model = AutoModelForCausalLM.from_pretrained(a.model, dtype=torch.bfloat16, device_map="cuda").eval()
layers = next(m for n, m in model.named_modules() if n.endswith("layers") and isinstance(m, torch.nn.ModuleList) and len(m) >= 32)
grab = {}
# hidden_states[L] is the output of decoder layer L-1
layers[a.layer - 1].register_forward_hook(lambda mod, inp, out: grab.__setitem__("h", (out[0] if isinstance(out, tuple) else out)[0]))

def cut(text):
    ids = tok(text, add_special_tokens=False).input_ids
    return text if len(ids) <= a.tool_tokens else tok.decode(ids[:a.tool_tokens]) + "\n…（以下省略）"

rows = [json.loads(l) for l in open(a.inp)]
if a.limit:
    rows = rows[:a.limit]
recs, S = [], []
skipped = 0
for k, r in enumerate(rows):
    msgs = [{"role": "system", "content": r["system"]}]
    for m in r["messages"]:
        m = dict(m)
        if m["role"] == "tool":
            m["content"] = cut(m["content"])
        msgs.append(m)
    text = tok.apply_chat_template(msgs, tokenize=False)
    enc = tok(text, add_special_tokens=False, return_offsets_mapping=True)
    ids, offs = enc.input_ids, enc.offset_mapping
    if len(ids) > a.max_len:
        skipped += 1
        continue
    with torch.no_grad():
        model(torch.tensor([ids], device="cuda"), logits_to_keep=1)  # logits unused; avoid T x vocab
    h = grab["h"].float() - C
    h = h - (h @ P) @ P.T
    sc = h @ Vn.T                                                   # [T, 171]
    start_search = len(r["system"])
    for kind in ("targets", "controls"):
        for s in r[kind]:
            c0 = text.find(s, start_search)
            if c0 < 0:
                continue
            c1 = c0 + len(s)
            idx = [i for i, (x0, x1) in enumerate(offs) if x1 > c0 and x0 < c1]
            if not idx:
                continue
            S.append(sc[idx].mean(0).cpu().numpy().astype(np.float32))
            recs.append({"run": r["run"], "wake": r["wake"], "kind": kind[:-1], "sent": s, "n_tok": len(idx),
                         "pos": idx[0], "len": len(ids), **(r["meta"] or {})})
    if k % 100 == 0:
        print(k, "/", len(rows), "len", len(ids), flush=True)
np.savez(a.out, scores=np.stack(S), emotions=np.array(emos), meta=np.array([json.dumps(x, ensure_ascii=False) for x in recs]))
print("done sentences", len(recs), "skipped wakes (too long)", skipped)
