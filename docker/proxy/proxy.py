"""Egress proxy for the sandboxed agent: the only route out, only to api.anthropic.com.

The real OAuth token lives only here; the agent container holds a placeholder.
Server-side web tools are stripped so the agent cannot reach the internet through the API.
"""
import http.server
import json
import os
import time
import urllib.error
import urllib.request

UPSTREAM = "https://api.anthropic.com"
TOKEN = os.environ["CLAUDE_CODE_OAUTH_TOKEN"]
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
            if dropped:
                rec["dropped_tools"] = dropped
                raw = json.dumps(body).encode()
            rec["model"] = body.get("model")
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
