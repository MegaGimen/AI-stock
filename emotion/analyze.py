"""Step 3: emotion vectors per layer and the paper's checks.
- vector(e) = mean activation of e's training stories - mean over emotions; project out the top neutral-text PCs
  that explain 50% of their variance (Sofroniew et al. 2026).
- PCA over the 171 vectors: Pearson r of PC1 with human valence and PC2 with human arousal (NRC VAD), as reported
  for Claude Sonnet 4.5 (0.81 / 0.66) and the ETH open-model replication (best 0.83 / 0.45).
- Extra check, not in the paper: held-out stories (story index 2 of each topic) are classified by cosine with the
  171 vectors; top-1 / top-5 accuracy (chance 0.6% / 2.9%).
python analyze.py --stories acts_stories --neutral acts_neutral --nrc /root/emo/nrc.csv"""
import argparse, csv, json
import numpy as np
from scipy.stats import pearsonr

ap = argparse.ArgumentParser()
ap.add_argument("--stories", required=True)
ap.add_argument("--neutral", required=True)
ap.add_argument("--nrc", required=True)
ap.add_argument("--save-layer", type=int, default=None, help="save vectors of this layer to vectors_L<n>.npz")
a = ap.parse_args()

X = np.load(f"{a.stories}.npy").astype(np.float32)          # [N, L+1, d]
meta = [json.loads(l) for l in open(f"{a.stories}.meta.jsonl")]
Nn = np.load(f"{a.neutral}.npy").astype(np.float32)          # [40, L+1, d]
vad = {r["emotion"]: (float(r["valence"]), float(r["arousal"])) for r in csv.DictReader(open(a.nrc))}
emos = sorted({m["emotion"] for m in meta})
lab = np.array([emos.index(m["emotion"]) for m in meta])
test = np.array([m["i"] == 2 for m in meta])
val = np.array([vad[e][0] for e in emos]); aro = np.array([vad[e][1] for e in emos])
print(f"stories {len(meta)} (train {(~test).sum()}, test {test.sum()}), emotions {len(emos)}, layers {X.shape[1]-1}, d {X.shape[2]}")
print(f"stories that name their emotion despite the instruction: {np.mean([m.get('names_emotion', False) for m in meta])*100:.1f}%")
print("layer | PC1~valence r | PC2~arousal r | best |r| valence (PC1-3) | held-out top1 / top5 | neutral PCs removed")
rows = []
for l in range(1, X.shape[1]):
    A = X[:, l]
    means = np.stack([A[(lab == i) & ~test].mean(0) for i in range(len(emos))])
    V = means - means.mean(0)
    N = Nn[:, l] - Nn[:, l].mean(0)
    U, S, _ = np.linalg.svd(N.T, full_matrices=False)          # columns of U: neutral PCs
    k = int(np.searchsorted(np.cumsum(S**2) / np.sum(S**2), 0.5) + 1)
    P = U[:, :k]
    proj = lambda Z: Z - (Z @ P) @ P.T
    Vp = proj(V)
    Vc = Vp - Vp.mean(0)
    _, _, Wt = np.linalg.svd(Vc, full_matrices=False)
    pcs = Vc @ Wt[:3].T
    r1 = pearsonr(pcs[:, 0], val)[0]; r2 = pearsonr(pcs[:, 1], aro)[0]
    rbest = max(abs(pearsonr(pcs[:, j], val)[0]) for j in range(3))
    T = proj(A[test] - means.mean(0))
    cos = (T / np.linalg.norm(T, axis=1, keepdims=True)) @ (Vp / np.linalg.norm(Vp, axis=1, keepdims=True)).T
    rank = (cos > cos[np.arange(len(T)), lab[test]][:, None]).sum(1)
    top1, top5 = np.mean(rank == 0) * 100, np.mean(rank < 5) * 100
    rows.append((l, abs(r1), abs(r2), rbest, top1, top5, k))
    print(f"{l:5d} | {abs(r1):.2f} | {abs(r2):.2f} | {rbest:.2f} | {top1:5.1f}% / {top5:5.1f}% | {k}")
    if a.save_layer == l:
        np.savez(f"vectors_L{l}.npz", emotions=np.array(emos), vectors=Vp, neutral_pcs=P, center=means.mean(0))
best = max(rows, key=lambda r: r[1]); bt = max(rows, key=lambda r: r[4])
print(f"best valence layer {best[0]}: PC1 r={best[1]:.2f}, PC2 arousal r={best[2]:.2f}; best held-out layer {bt[0]}: top1 {bt[4]:.1f}%")
