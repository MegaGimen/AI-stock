"""Rebuild the exact prompt tokens vLLM saw for each logged request (proxy FULL_LOG files), for activation replay.
Uses vLLM's own Anthropic->chat conversion and the running server's /tokenize (same chat template and renderer),
and checks the token count against the input_tokens vLLM reported in that request's response.
python rebuild_tokens.py --logs <dir of *.json.gz> --server http://127.0.0.1:8000 --model /root/models/Qwen3.5-9B [--out tokens.jsonl]"""
import argparse, glob, gzip, json, re, urllib.request
from vllm.entrypoints.anthropic.protocol import AnthropicMessagesRequest
from vllm.entrypoints.anthropic.serving import AnthropicServingMessages as A

ap = argparse.ArgumentParser()
ap.add_argument("--logs", required=True); ap.add_argument("--server", default="http://127.0.0.1:8000")
ap.add_argument("--model", required=True); ap.add_argument("--out")
a = ap.parse_args()
merge = A._detect_merge_inline_system(open(f"{a.model}/chat_template.jinja").read())

def post(path, body):
    r = urllib.request.Request(a.server + path, json.dumps(body).encode(), {"content-type": "application/json"})
    return json.load(urllib.request.urlopen(r))

ok = bad = 0
out = open(a.out, "w") if a.out else None
for f in sorted(glob.glob(f"{a.logs}/*.json.gz")):
    d = json.load(gzip.open(f))
    reported = None
    for m in re.finditer(r'"usage":\s*(\{[^}]*\})', d["response"]):
        reported = json.loads(m.group(1)).get("input_tokens") or reported
    req = A.to_chat_completion_request(AnthropicMessagesRequest(**d["request"]), merge_inline_system=merge)
    body = {"model": req.model, "messages": req.messages, "add_generation_prompt": True}
    if req.tools:
        body["tools"] = [t.model_dump(exclude_none=True) if hasattr(t, "model_dump") else t for t in req.tools]
    if req.chat_template_kwargs:
        body["chat_template_kwargs"] = req.chat_template_kwargs
    ids = post("/tokenize", body)["tokens"]
    same = reported == len(ids)
    ok += same; bad += not same
    print(f"{f.split('/')[-1]}  rebuilt {len(ids):6d}  reported {reported}  {'OK' if same else 'MISMATCH'}")
    if out:
        out.write(json.dumps({"file": f.split("/")[-1], "ids": ids, "reported": reported}) + "\n")
print(f"match {ok}, mismatch {bad}")
