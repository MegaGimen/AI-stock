"""Egress proxy for the sandboxed agent: the only route out, only to the model provider's API.

The real credential lives only here; the agent container holds a placeholder.
Server-side web tools are stripped so the agent cannot reach the internet through the API.

PROVIDER=anthropic (default): api.anthropic.com with CLAUDE_CODE_OAUTH_TOKEN.
PROVIDER=ark: Volcengine Ark Coding Plan (/api/coding since 2026-12-16; ARK_BASE overrides, e.g. .../api/plan for Agent Plan) (Anthropic-compatible) with ARK_API_KEY; every request's
"model" is rewritten to PROVIDER_MODEL so Claude Code's helper calls cannot use another model.
"""
import http.server
import json
import os
import time
import urllib.error
import urllib.request

PROVIDER = os.environ.get("PROVIDER", "anthropic")
if PROVIDER == "ark":
    UPSTREAM = os.environ.get("ARK_BASE", "https://ark.cn-beijing.volces.com/api/coding")
    TOKEN = os.environ["ARK_API_KEY"]
    FORCE_MODEL = os.environ["PROVIDER_MODEL"]
else:
    UPSTREAM = "https://api.anthropic.com"
    TOKEN = os.environ["CLAUDE_CODE_OAUTH_TOKEN"]
    FORCE_MODEL = None
LOG = "/logs/proxy.jsonl"
BLOCKED_TOOL_PREFIXES = ("web_search", "web_fetch", "code_execution", "computer")
DROP_HEADERS = {"host", "content-length", "accept-encoding", "authorization", "x-api-key", "connection"}


def log(rec):
    rec["ts"] = time.time()
    with open(LOG, "a") as f:
        f.write(json.dumps(rec) + "\n")


def strip_server_tools(body):
    tools = body.get("tools") or []
    kept = [t for t in tools if not str(t.get("type", "")).startswith(BLOCKED_TOOL_PREFIXES)
            and t.get("name") not in ("WebSearch", "WebFetch")]
    dropped = [t.get("name") or t.get("type") for t in tools if t not in kept]
    if tools:
        body["tools"] = kept
    return dropped


class Handler(http.server.BaseHTTPRequestHandler):
    def forward(self, method):
        raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        rec = {"method": method, "path": self.path, "bytes": len(raw)}
        if raw and self.path.startswith("/v1/messages"):
            body = json.loads(raw)
            dropped = strip_server_tools(body)
            rec["model"] = body.get("model")
            if os.environ.get("LOG_REQ_SHAPE"):  # block types per message, no content
                def blk(b):
                    if b.get("type") == "thinking":  # lengths only: thinking text, signature
                        return ["thinking", len(b.get("thinking") or ""), len(b.get("signature") or "")]
                    return b.get("type")
                rec["shape"] = [[m.get("role"), [blk(b) for b in m["content"]] if isinstance(m.get("content"), list)
                                 else "text"] for m in body.get("messages", [])]
                rec["thinking_param"] = body.get("thinking")
            if FORCE_MODEL and body.get("model") != FORCE_MODEL:
                rec["model_rewritten_to"] = body["model"] = FORCE_MODEL
            if dropped:
                rec["dropped_tools"] = dropped
            if dropped or "model_rewritten_to" in rec:
                raw = json.dumps(body).encode()
        headers = {k: v for k, v in self.headers.items() if k.lower() not in DROP_HEADERS}
        headers["authorization"] = f"Bearer {TOKEN}"
        req = urllib.request.Request(UPSTREAM + self.path, data=raw or None, headers=headers, method=method)
        try:
            resp = urllib.request.urlopen(req, timeout=600)
        except urllib.error.HTTPError as e:
            resp = e
        except Exception as e:
            rec["error"] = repr(e)
            log(rec)
            self.send_error(502)
            return
        rec["status"] = resp.status
        if os.environ.get("LOG_RESP_HEADERS"):
            rec["resp_headers"] = {k: v for k, v in resp.headers.items()
                                   if k.lower() not in ("set-cookie", "authorization", "x-api-key")}
        log(rec)
        self.send_response(resp.status)
        for k, v in resp.headers.items():
            if k.lower() not in ("transfer-encoding", "content-length", "connection", "content-encoding", "date"):
                self.send_header(k, v)
        self.send_header("Connection", "close")
        self.end_headers()
        while chunk := resp.read(8192):
            self.wfile.write(chunk)
            self.wfile.flush()

    def do_POST(self):
        self.forward("POST")

    def do_GET(self):
        self.forward("GET")

    def log_message(self, *a):
        pass


http.server.ThreadingHTTPServer(("0.0.0.0", 8080), Handler).serve_forever()
