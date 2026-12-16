"""Step 1: the model writes emotion stories (method of Sofroniew et al. 2026, prompt as in the ETH replication).
python gen_stories.py --model /root/models/Qwen3.5-9B --data /root/emo --topics 10 --per-topic 3 --out stories.jsonl"""
import argparse, json, random, re
from vllm import LLM, SamplingParams


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--data", required=True, help="dir with emotions.txt, topics.txt, story_prompt.txt")
    ap.add_argument("--topics", type=int, default=10)
    ap.add_argument("--per-topic", type=int, default=3)
    ap.add_argument("--out", default="stories.jsonl")
    ap.add_argument("--seed", type=int, default=0)
    a = ap.parse_args()

    emotions = [l.strip() for l in open(f"{a.data}/emotions.txt") if l.strip()]
    topics = [l.strip() for l in open(f"{a.data}/topics.txt") if l.strip()]
    tmpl = open(f"{a.data}/story_prompt.txt").read()
    rng = random.Random(a.seed)
    jobs = []
    for e in emotions:
        for t in rng.sample(topics, a.topics):  # a different topic sample per emotion
            jobs.append((e, t, tmpl.format(n_stories=a.per_topic, topic=t, emotion=e)))

    llm = LLM(model=a.model, max_model_len=4096, gpu_memory_utilization=0.92, max_num_seqs=128, limit_mm_per_prompt={"image": 0, "video": 0},
              seed=a.seed)
    sp = SamplingParams(temperature=0.9, top_p=0.95, max_tokens=1500, seed=a.seed)
    outs = llm.chat([[{"role": "user", "content": p}] for _, _, p in jobs], sp,
                    chat_template_kwargs={"enable_thinking": False})
    n_ok = 0
    with open(a.out, "w") as f:
        for (e, t, _), o in zip(jobs, outs):
            text = o.outputs[0].text
            parts = [p.strip() for p in re.split(r"\[?\s*story\s*\d+\s*\]?\s*:?", text, flags=re.I) if len(p.strip()) > 200]
            for i, p in enumerate(parts[:a.per_topic]):
                leak = bool(re.search(rf"\b{re.escape(e)}\b", p, re.I))  # the prompt forbids naming the emotion
                f.write(json.dumps({"emotion": e, "topic": t, "i": i, "text": p, "names_emotion": leak}) + "\n")
                n_ok += 1
    print("stories written:", n_ok, "of", len(jobs) * a.per_topic)


if __name__ == "__main__":  # vLLM starts its engine with spawn
    main()
