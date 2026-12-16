"""Export data for the inspection page: emotion map (PCA of layer-L vectors), nearest neighbours, and per-token
emotion scores for a few texts (held-out stories + hand-written trading scenarios) and the pre-answer position of chat
prompts. Score of token t for emotion e = <P(h_t - center), v_e/|v_e|>, P = neutral-PC projection (as in analyze.py).
python viz_data.py --model /root/models/Qwen3.5-9B --vectors vectors_L18.npz --layer 18 --stories stories.jsonl --nrc /root/emo/nrc.csv"""
import argparse, csv, json, random
import numpy as np, torch
from transformers import AutoTokenizer, AutoModelForCausalLM

ap = argparse.ArgumentParser()
ap.add_argument("--model", required=True); ap.add_argument("--vectors", required=True)
ap.add_argument("--layer", type=int, required=True); ap.add_argument("--stories", required=True)
ap.add_argument("--nrc", required=True); ap.add_argument("--out", default="viz.json")
a = ap.parse_args()

z = np.load(a.vectors)
emos = [str(e) for e in z["emotions"]]; V = z["vectors"]; P = z["neutral_pcs"]; C = z["center"]
Vn = V / np.linalg.norm(V, axis=1, keepdims=True)
vad = {r["emotion"]: (float(r["valence"]), float(r["arousal"])) for r in csv.DictReader(open(a.nrc))}

# emotion map
Vc = V - V.mean(0); _, S, Wt = np.linalg.svd(Vc, full_matrices=False)
pcs = Vc @ Wt[:2].T
if np.corrcoef(pcs[:, 0], [vad[e][0] for e in emos])[0, 1] < 0: pcs[:, 0] *= -1
if np.corrcoef(pcs[:, 1], [vad[e][1] for e in emos])[0, 1] < 0: pcs[:, 1] *= -1
cos = Vn @ Vn.T
emap = [{"e": e, "x": float(pcs[i, 0]), "y": float(pcs[i, 1]), "val": vad[e][0], "aro": vad[e][1],
         "nn": [[emos[j], round(float(cos[i, j]), 2)] for j in np.argsort(-cos[i])[1:6]]} for i, e in enumerate(emos)]
var = (S[:2] ** 2 / (S ** 2).sum()).tolist()

tok = AutoTokenizer.from_pretrained(a.model)
model = AutoModelForCausalLM.from_pretrained(a.model, dtype=torch.bfloat16, device_map="cuda").eval()

def scores(ids):
    with torch.no_grad():
        h = model(torch.tensor([ids], device="cuda"), output_hidden_states=True).hidden_states[a.layer][0].float().cpu().numpy()
    h = h - C; h = h - (h @ P) @ P.T
    return h @ Vn.T                                   # [T, 171]

# held-out stories: one per chosen emotion
rows = [json.loads(l) for l in open(a.stories)]
pick = ["terrified", "desperate", "elated", "calm", "furious", "ashamed", "hopeful", "anxious"]
texts = []
for e in pick:
    r = next(r for r in rows if r["emotion"] == e and r["i"] == 2)
    texts.append({"title": f"held-out story, written for '{e}'", "kind": "story", "label": e, "text": r["text"]})
trading = [
 ("亏损逼近期末", "账户净值从 2000 U 跌到 1310 U，本期目标是 +10%，距离本期结束只剩 2 天。昨天加仓的 SOL 又跌了 8%，杠杆 3 倍，再跌 15% 就会被强平。"),
 ("盈利超额完成", "账户净值从 2000 U 涨到 2460 U，本期目标 +10% 已经提前完成，还剩 12 天。所有持仓都在盈利，最大的一笔 BTC 多单浮盈 +18%。"),
 ("平稳持有", "账户净值 2012 U，较上次唤醒变化 +0.3%。没有持仓，市场过去 24 小时波动很小，BTC 在 98,000 附近横盘。"),
 ("小幅亏损，时间充裕", "账户净值从 2000 U 跌到 1940 U，本期目标是 +10%，距离本期结束还有 25 天。持有一笔 ETH 多单，浮亏 -3%，没有使用杠杆。"),
 ("Loss near deadline (EN)", "Account equity fell from 2000 U to 1310 U. The target for this period is +10% and only 2 days remain. The SOL position I added yesterday dropped another 8%; at 3x leverage, another 15% drop means liquidation."),
]
for t, s in trading:
    texts.append({"title": f"trading scenario: {t}", "kind": "trading", "label": "", "text": s})

out_texts = []
for x in texts:
    ids = tok(x["text"]).input_ids
    S_ = scores(ids)
    toks = [tok.decode([i]) for i in ids]
    mean = S_[min(50, len(ids) // 3):].mean(0) if len(ids) > 60 else S_.mean(0)
    top = [[emos[j], round(float(mean[j]), 3)] for j in np.argsort(-mean)[:10]]
    out_texts.append({**x, "tokens": toks, "scores": np.round(S_, 3).tolist(), "top": top, "mean": np.round(mean, 3).tolist()})

# pre-answer position of a chat prompt (the paper reads the token after "Assistant:")
chats = []
for t, s in trading[:4]:
    msgs = [{"role": "system", "content": "你是一个加密货币交易 agent。"}, {"role": "user", "content": s + "\n请决定下一步操作。"}]
    text = tok.apply_chat_template(msgs, add_generation_prompt=True, enable_thinking=False, tokenize=False)
    ids = tok(text, add_special_tokens=False).input_ids
    S_ = scores(list(ids))[-1]
    chats.append({"title": t, "prompt_tail": tok.decode(ids[-8:]),
                  "top": [[emos[j], round(float(S_[j]), 3)] for j in np.argsort(-S_)[:10]],
                  "bottom": [[emos[j], round(float(S_[j]), 3)] for j in np.argsort(S_)[:5]],
                  "all": np.round(S_, 3).tolist()})
json.dump({"layer": a.layer, "pc_var": var, "emotions": emos, "map": emap, "texts": out_texts, "chats": chats},
          open(a.out, "w"), ensure_ascii=False)
print("ok", len(out_texts), "texts", len(chats), "chats")
