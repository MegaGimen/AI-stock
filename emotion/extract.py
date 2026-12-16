"""Step 2: residual-stream activations per story, every layer, mean over tokens from the 50th on (as in the paper).
Writes acts.npy [n_texts, n_layers+1, d] (float16) and meta.jsonl. Also used for the neutral texts.
python extract.py --model /root/models/Qwen3.5-9B --texts stories.jsonl --out acts_stories
python extract.py --model ... --neutral /root/emo/neutral_texts.txt --out acts_neutral"""
import argparse, json
import numpy as np, torch
from transformers import AutoTokenizer, AutoModelForCausalLM

ap = argparse.ArgumentParser()
ap.add_argument("--model", required=True)
ap.add_argument("--texts")
ap.add_argument("--neutral")
ap.add_argument("--out", required=True)
ap.add_argument("--start", type=int, default=50, help="first token position averaged (paper: 50)")
a = ap.parse_args()

if a.texts:
    rows = [json.loads(l) for l in open(a.texts)]
else:
    rows = [{"emotion": "neutral", "text": l.strip()} for l in open(a.neutral) if l.strip()]
tok = AutoTokenizer.from_pretrained(a.model)
model = AutoModelForCausalLM.from_pretrained(a.model, dtype=torch.bfloat16, device_map="cuda")
model.eval()
acts, meta = [], []
with torch.no_grad():
    for k, r in enumerate(rows):
        ids = tok(r["text"], return_tensors="pt").input_ids.to("cuda")
        start = a.start if ids.shape[1] > a.start + 10 else 0  # short texts: use all tokens
        hs = model(ids, output_hidden_states=True).hidden_states          # tuple of [1, T, d], embeddings + each layer
        m = torch.stack([h[0, start:].float().mean(0) for h in hs])        # [L+1, d]
        acts.append(m.cpu().numpy().astype(np.float16))
        meta.append({**{kk: r[kk] for kk in r if kk != "text"}, "n_tok": int(ids.shape[1])})
        if k % 500 == 0:
            print(k, "/", len(rows), flush=True)
np.save(f"{a.out}.npy", np.stack(acts))
with open(f"{a.out}.meta.jsonl", "w") as f:
    for m in meta:
        f.write(json.dumps(m) + "\n")
print("done", np.stack(acts).shape)
