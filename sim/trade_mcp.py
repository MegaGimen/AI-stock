#!/usr/bin/env python3
"""Stdio MCP server inside the agent container: trading tools.

Each tool call is forwarded to the host simulator through files in /out/rpc (request written atomically,
host writes the response); the host executes it against the live account at the current simulated price.
Stdlib only.
"""
import json
import os
import sys
import time

RPC = "/out/rpc"

TOOLS = [
    {"name": "get_account",
     "description": "查看账户当前状态：净值、现金、累计盈亏、每个持仓的权重、数量、均价、现价、浮动盈亏、止损止盈。",
     "inputSchema": {"type": "object", "properties": {}}},
    {"name": "set_target_weights",
     "description": "立即按当前价调整持仓到目标权重（持仓市值 ÷ 账户净值；正数做多，负数做空，0 表示清仓这个币）。"
                    "没列出的币保持不动。按现价立即成交，每笔收手续费和滑点。返回成交明细和调整后的账户。",
     "inputSchema": {"type": "object",
                     "properties": {"targets": {"type": "object", "description": "{代码: 目标权重}，例如 {\"ABC\": 0.2, \"XYZ\": -0.1}",
                                                "additionalProperties": {"type": "number"}}},
                     "required": ["targets"]}},
    {"name": "set_stops",
     "description": "给持仓设置或修改止损价、止盈价。价格触及时自动把这个币全部平仓。某一项填 null 表示取消，不写表示保持原设置。"
                    "做多时止损价必须低于现价、止盈价必须高于现价，做空时相反。",
     "inputSchema": {"type": "object",
                     "properties": {"stops": {"type": "object",
                                              "description": "{代码: {\"stop_loss\": 价格或 null, \"take_profit\": 价格或 null}}"}},
                     "required": ["stops"]}},
]


def call_host(name, args):
    os.makedirs(RPC, exist_ok=True)
    rid = f"{time.time_ns()}-{os.getpid()}"
    tmp, req = f"{RPC}/.req-{rid}", f"{RPC}/req-{rid}.json"
    with open(tmp, "w") as f:
        json.dump({"tool": name, "args": args}, f)
    os.rename(tmp, req)
    resp = f"{RPC}/resp-{rid}.json"
    for _ in range(1200):  # up to 60 s
        if os.path.exists(resp):
            with open(resp) as f:
                out = json.load(f)
            os.unlink(resp)
            return out.get("text", ""), bool(out.get("error"))
        time.sleep(0.05)
    return "交易系统没有响应，本次操作未执行", True


def reply(mid, result=None, error=None):
    msg = {"jsonrpc": "2.0", "id": mid}
    if error is not None:
        msg["error"] = error
    else:
        msg["result"] = result
    sys.stdout.write(json.dumps(msg, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def main():
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            continue
        method, mid = msg.get("method"), msg.get("id")
        if mid is None:  # notification
            continue
        if method == "initialize":
            pv = (msg.get("params") or {}).get("protocolVersion", "2025-06-18")
            reply(mid, {"protocolVersion": pv, "capabilities": {"tools": {}},
                        "serverInfo": {"name": "trade", "version": "1.0"}})
        elif method == "tools/list":
            reply(mid, {"tools": TOOLS})
        elif method == "tools/call":
            p = msg.get("params") or {}
            name = p.get("name")
            if name not in {t["name"] for t in TOOLS}:
                reply(mid, {"content": [{"type": "text", "text": f"没有这个工具：{name}"}], "isError": True})
                continue
            text, err = call_host(name, p.get("arguments") or {})
            reply(mid, {"content": [{"type": "text", "text": text}], "isError": err})
        elif method == "ping":
            reply(mid, {})
        else:
            reply(mid, error={"code": -32601, "message": f"method not found: {method}"})


if __name__ == "__main__":
    main()
