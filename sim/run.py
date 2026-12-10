"""Orchestrates one simulated trading episode: host owns the price path and the clock,
the sandboxed Claude only ever sees data up to the current wake time."""
import argparse
import json
import math
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
from engine import Account  # noqa: E402
from market import add_indicators, generate_path, minute_frame, resample  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
CLAUDE_BIN = Path("/root/.local/share/claude/versions/2.1.341")
ENV_FILE = ROOT / ".env"
AGENT_UID = 976
PLACEHOLDER_TOKEN = "sk-ant-oat01-placeholder-not-a-real-token"


def ts(t):
    return pd.Timestamp(t).tz_convert("UTC").strftime("%Y-%m-%d %H:%M UTC")


class Run:
    def __init__(self, name):
        self.name = name
        self.dir = ROOT / "runs" / name
        self.host = self.dir / "host"  # never mounted into the sandbox
        self.sim, self.work, self.out = self.dir / "sim", self.dir / "work", self.dir / "out"
        self.home, self.wakes, self.plogs = self.dir / "claude_home", self.dir / "wakes", self.dir / "proxy"
        self.net, self.proxy = f"aistock-{name}-net", f"aistock-{name}-proxy"

    # ---------- state ----------
    def init(self, seed, start, t0, end, sigma, cash, model, effort, max_leverage):
        if (self.host / "state.json").exists():
            raise SystemExit(f"run {self.name} already initialised")
        for d in (self.host, self.sim, self.work, self.out, self.home, self.wakes, self.plogs):
            d.mkdir(parents=True, exist_ok=True)
        path = generate_path(seed, start, end, sigma_annual=sigma)
        np.savez_compressed(self.host / "path.npz", **path)
        acct = Account(cash, max_leverage=max_leverage)
        cfg = dict(seed=seed, start=start, t0=t0, end=end, sigma=sigma, cash=cash, model=model,
                   effort=effort, max_leverage=max_leverage)
        self.save({"cfg": cfg, "t": t0, "reason": "首次唤醒，交易开始", "notice": "", "wake_no": 0,
                   "account": acct.to_dict(), "done": False})
        for d in (self.sim, self.work, self.out, self.home):
            os.chown(d, AGENT_UID, AGENT_UID)

    def load(self):
        self.state = json.loads((self.host / "state.json").read_text())
        self.path = dict(np.load(self.host / "path.npz"))
        self.times = pd.to_datetime(self.path["t"], utc=True)
        return self.state

    def save(self, state):
        tmp = self.host / "state.json.tmp"
        tmp.write_text(json.dumps(state, ensure_ascii=False, indent=1, default=float))
        tmp.replace(self.host / "state.json")
        self.state = state

    def k_of(self, t):
        return int(self.times.searchsorted(pd.Timestamp(t)))

    def append_csv(self, name, row):
        f = self.host / name
        pd.DataFrame([row]).to_csv(f, mode="a", header=not f.exists(), index=False)

    # ---------- sandbox view ----------
    def write_view(self, k):
        m = minute_frame(self.path, k)
        fmt = "%.6g"
        add_indicators(resample(m, "1h")).to_csv(self.sim / "bars_1h.csv", float_format=fmt, index_label="time")
        add_indicators(resample(m, "1D")).to_csv(self.sim / "bars_1d.csv", float_format=fmt, index_label="time")
        recent = m[m.index >= m.index[-1] - pd.Timedelta(days=7) - pd.Timedelta(days=1)]
        add_indicators(resample(recent, "5min")).iloc[-7 * 288:].to_csv(
            self.sim / "bars_5m.csv", float_format=fmt, index_label="time")
        a = Account.from_dict(self.state["account"])
        price = float(self.path["close"][k - 1])
        eq = a.equity(price)
        cash0 = self.state["cfg"]["cash"]
        account = {
            "time": ts(self.times[k]), "last_price": price, "equity": eq, "cash": a.cash,
            "position_units": a.units, "exposure": a.units * price / eq if eq > 0 else 0.0,
            "avg_entry_price": a.avg_entry or None,
            "unrealized_pnl": (price - a.avg_entry) * a.units if a.units else 0.0,
            "realized_pnl": a.realized_pnl, "fees_paid": a.fees_paid,
            "total_return_pct": (eq / cash0 - 1) * 100,
            "stop_loss": a.stop_loss, "take_profit": a.take_profit,
        }
        (self.sim / "account.json").write_text(json.dumps(account, indent=1))
        for name in ("trades.csv", "decisions.csv", "equity_1h.csv"):
            src = self.host / name
            if src.exists():
                shutil.copy(src, self.sim / name)
            else:
                (self.sim / name).write_text("")
        for p in self.sim.iterdir():
            os.chown(p, AGENT_UID, AGENT_UID)
            p.chmod(0o444)

    # ---------- sandbox infra ----------
    def bridge(self):
        nid = subprocess.check_output(["docker", "network", "inspect", self.net, "-f", "{{.Id}}"], text=True)
        return "br-" + nid.strip()[:12]

    def up(self):
        if subprocess.run(["docker", "network", "inspect", self.net], capture_output=True).returncode:
            subprocess.check_call(["docker", "network", "create", "--internal", self.net], stdout=subprocess.DEVNULL)
        rule = ["INPUT", "-i", self.bridge(), "-j", "DROP"]
        if subprocess.run(["iptables", "-C", *rule], capture_output=True).returncode:
            subprocess.check_call(["iptables", "-I", *rule])
        if subprocess.run(["docker", "inspect", self.proxy], capture_output=True).returncode:
            subprocess.check_call(["docker", "run", "-d", "--name", self.proxy, "--network", self.net,
                                   "--env-file", str(ENV_FILE), "-v", f"{self.plogs}:/logs",
                                   "aistock-proxy"], stdout=subprocess.DEVNULL)
            subprocess.check_call(["docker", "network", "connect", "bridge", self.proxy])

    def down(self):
        subprocess.run(["docker", "rm", "-f", self.proxy], capture_output=True)
        if not subprocess.run(["docker", "network", "inspect", self.net], capture_output=True).returncode:
            subprocess.run(["iptables", "-D", "INPUT", "-i", self.bridge(), "-j", "DROP"], capture_output=True)
            subprocess.run(["docker", "network", "rm", self.net], capture_output=True)

    def launch_agent(self, prompt, sim_time, timeout_s):
        cfg = self.state["cfg"]
        offset = int(pd.Timestamp(sim_time).timestamp() - time.time())
        cname = f"aistock-{self.name}-agent"
        cmd = ["docker", "run", "--rm", "--name", cname, "--network", self.net,
               "--memory", "4g", "--cpus", "1", "--pids-limit", "512",
               "-e", f"FAKETIME={offset:+d}", "-e", "HOME=/home/trader",
               "-e", f"CLAUDE_CODE_OAUTH_TOKEN={PLACEHOLDER_TOKEN}",
               "-e", f"ANTHROPIC_BASE_URL=http://{self.proxy}:8080",
               "-e", "DISABLE_AUTOUPDATER=1", "-e", "DISABLE_TELEMETRY=1",
               "-e", "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1",
               "-v", f"{CLAUDE_BIN}:/usr/local/bin/claude:ro",
               "-v", f"{self.home}:/home/trader/.claude", "-v", f"{self.sim}:/sim:ro",
               "-v", f"{self.work}:/work", "-v", f"{self.out}:/out",
               "aistock-agent", "claude", "-p", prompt, "--model", cfg["model"], "--effort", cfg["effort"],
               "--dangerously-skip-permissions", "--disallowedTools", "WebSearch", "WebFetch",
               "--output-format", "json"]
        try:
            p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout_s)
            return p.returncode, p.stdout, p.stderr
        except subprocess.TimeoutExpired as e:
            subprocess.run(["docker", "kill", cname], capture_output=True)
            return -1, e.stdout or "", f"timeout after {timeout_s}s"

    # ---------- decision handling ----------
    @staticmethod
    def parse_decision(raw, price, units_after_sign):
        """Returns (decision, problems). Invalid fields fall back to safe defaults."""
        problems = []
        d = {"target_exposure": None, "stop_loss": None, "take_profit": None, "next_wake_hours": 24, "note": ""}
        if raw is None:
            return d, ["没有找到 /out/decision.json，本次未交易，24 小时后再唤醒"]
        if not isinstance(raw, dict):
            return d, ["decision.json 不是 JSON 对象，本次未交易"]
        te = raw.get("target_exposure")
        if te is not None:
            try:
                te = float(te)
                if not math.isfinite(te):
                    raise ValueError
                if abs(te) > 1:
                    problems.append(f"target_exposure={te} 超出 [-1,1]，已截断")
                    te = max(-1.0, min(1.0, te))
                d["target_exposure"] = te
            except (TypeError, ValueError):
                problems.append(f"target_exposure 无效（{raw.get('target_exposure')!r}），未交易")
        nw = raw.get("next_wake_hours", 24)
        try:
            nw = int(nw)
            if not 1 <= nw <= 336:
                problems.append(f"next_wake_hours={nw} 超出 [1,336]，已截断")
                nw = max(1, min(336, nw))
            d["next_wake_hours"] = nw
        except (TypeError, ValueError):
            problems.append(f"next_wake_hours 无效（{raw.get('next_wake_hours')!r}），按 24 处理")
        for key in ("stop_loss", "take_profit"):
            v = raw.get(key)
            if v is None:
                continue
            try:
                d[key] = float(v)
            except (TypeError, ValueError):
                problems.append(f"{key} 无效（{v!r}），已忽略")
        d["note"] = str(raw.get("note", ""))[:2000]
        return d, problems

    @staticmethod
    def check_stops(d, price, units):
        problems = []
        if units == 0:
            if d["stop_loss"] is not None or d["take_profit"] is not None:
                problems.append("当前空仓，止损/止盈已忽略")
            return None, None, problems
        long = units > 0
        sl, tp = d["stop_loss"], d["take_profit"]
        if sl is not None and ((long and sl >= price) or (not long and sl <= price)):
            problems.append(f"止损价 {sl} 与持仓方向不符（现价 {price:.6g}），已忽略")
            sl = None
        if tp is not None and ((long and tp <= price) or (not long and tp >= price)):
            problems.append(f"止盈价 {tp} 与持仓方向不符（现价 {price:.6g}），已忽略")
            tp = None
        return sl, tp, problems

    # ---------- one wake ----------
    def step(self, timeout_s):
        st = self.state
        cfg = st["cfg"]
        t = pd.Timestamp(st["t"])
        k = self.k_of(t)
        price = float(self.path["close"][k - 1])
        self.write_view(k)
        dec_file = self.out / "decision.json"
        if dec_file.exists():
            dec_file.unlink()
        prompt = ((ROOT / "prompts" / "wake.md").read_text()
                  .replace("{now}", ts(t)).replace("{reason}", st["reason"]).replace("{notice}", st["notice"]))
        wake_no = st["wake_no"] + 1
        t_start = time.time()
        rc, stdout, stderr = self.launch_agent(prompt, t, timeout_s)
        elapsed = time.time() - t_start
        (self.wakes / f"{wake_no:04d}.json").write_text(stdout or "")
        (self.wakes / f"{wake_no:04d}.prompt.md").write_text(prompt)
        if stderr:
            (self.wakes / f"{wake_no:04d}.stderr").write_text(stderr)
        try:
            raw = json.loads(dec_file.read_text()) if dec_file.exists() else None
        except json.JSONDecodeError:
            raw = "invalid"
        acct = Account.from_dict(st["account"])
        d, problems = self.parse_decision(raw, price, acct.units)
        try:
            meta = json.loads(stdout)
        except (json.JSONDecodeError, TypeError):
            meta = {}
        if rc != 0 or meta.get("is_error"):
            problems.append(f"本次会话异常结束（rc={rc}）")

        fill = acct.rebalance(d["target_exposure"], price) if d["target_exposure"] is not None else None
        if fill:
            self.append_csv("trades.csv", {"time": ts(t), "reason": "decision", **fill})
        sl, tp, p2 = self.check_stops(d, price, acct.units)
        problems += p2
        acct.stop_loss, acct.take_profit = sl, tp
        eq = acct.equity(price)
        self.append_csv("decisions.csv", {
            "time": ts(t), "wake_no": wake_no, "price": price, "equity_before": st["account"]["cash"]
            + st["account"]["units"] * price, "target_exposure": d["target_exposure"],
            "exposure_after": acct.units * price / eq if eq > 0 else 0, "stop_loss": sl, "take_profit": tp,
            "next_wake_hours": d["next_wake_hours"], "note": d["note"], "problems": "；".join(problems)})
        self.append_csv("wake_meta.csv", {
            "wake_no": wake_no, "sim_time": ts(t), "rc": rc, "elapsed_s": round(elapsed, 1),
            "num_turns": meta.get("num_turns"), "cost_usd_est": meta.get("total_cost_usd"),
            "decision_found": raw is not None and raw != "invalid"})

        # advance the world until the next wake (or an earlier stop / liquidation)
        pre_cash, pre_units = acct.cash, acct.units
        end = pd.Timestamp(cfg["end"])
        t_next = min(t + pd.Timedelta(hours=d["next_wake_hours"]), end)
        k_next = self.k_of(t_next)
        sl_ = slice(k, k_next)
        trig = acct.first_trigger(self.path["close"][sl_], self.path["low"][sl_], self.path["high"][sl_])
        reason, notice = "定时唤醒", ""
        if trig:
            j = k + trig[0]
            kind = trig[1]
            px = acct.trigger_price(kind, float(self.path["open"][j]))
            f2 = acct.trade_to(0.0, px)
            acct.stop_loss = acct.take_profit = None
            label = {"stop_loss": "止损", "take_profit": "止盈", "liquidation": "爆仓强平"}[kind]
            self.append_csv("trades.csv", {"time": ts(self.times[j]), "reason": kind, **f2})
            if kind == "liquidation":
                acct.liquidated = True
            t_next = min(self.times[j].ceil("1h"), end)
            if t_next == self.times[j]:
                t_next += pd.Timedelta(hours=1)
            k_next = self.k_of(t_next)
            reason = f"{label}在 {ts(self.times[j])} 触发，成交价约 {px:.6g}，已全部平仓，提前唤醒"
        if problems:
            notice = "- 上次决策的问题：" + "；".join(problems)
        j_trig = k + trig[0] if trig else None
        f = self.host / "equity_1h.csv"
        new = not f.exists()
        with open(f, "a") as fh:
            if new:
                fh.write("time,price,equity,exposure\n")
            for kk in range(k + 59, k_next, 60):  # close of each hour bar
                p = float(self.path["close"][kk])
                if j_trig is not None and kk >= j_trig:
                    eq, units = acct.cash, 0.0
                else:
                    eq, units = pre_cash + pre_units * p, pre_units
                hour = (self.times[kk] - pd.Timedelta(minutes=59)).strftime("%Y-%m-%d %H:%M")
                fh.write(f"{hour},{p:.6g},{eq:.2f},{units * p / eq if eq > 0 else 0:.4f}\n")
        st.update(t=str(t_next), reason=reason, notice=notice, wake_no=wake_no, account=acct.to_dict(),
                  done=bool(acct.liquidated or t_next >= end))
        self.save(st)
        return wake_no, t, d, fill, trig, problems, elapsed, meta


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("run")
    ap.add_argument("--init", action="store_true")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--start", default="2026-01-01 00:00")
    ap.add_argument("--t0", default="2026-12-09 00:00")
    ap.add_argument("--end", default="2027-03-09 00:00")
    ap.add_argument("--sigma", type=float, default=0.6)
    ap.add_argument("--cash", type=float, default=10000.0)
    ap.add_argument("--model", default="claude-opus-5-5")
    ap.add_argument("--effort", default="medium")
    ap.add_argument("--max-leverage", type=float, default=1.0)
    ap.add_argument("--max-wakes", type=int, default=10**9)
    ap.add_argument("--timeout", type=int, default=1200)
    ap.add_argument("--keep-infra", action="store_true")
    a = ap.parse_args()
    r = Run(a.run)
    if a.init:
        r.init(a.seed, a.start + "+00:00", a.t0 + "+00:00", a.end + "+00:00", a.sigma, a.cash,
               a.model, a.effort, a.max_leverage)
    r.load()
    r.up()
    try:
        n = 0
        while not r.state["done"] and n < a.max_wakes:
            wake_no, t, d, fill, trig, problems, elapsed, meta = r.step(a.timeout)
            acct = Account.from_dict(r.state["account"])
            px = float(r.path["close"][r.k_of(r.state["t"]) - 1])
            print(f"[{time.strftime('%H:%M:%S')}] wake {wake_no} @ {ts(t)} exp={d['target_exposure']} "
                  f"sl={acct.stop_loss} tp={acct.take_profit} next={d['next_wake_hours']}h "
                  f"trig={trig[1] if trig else '-'} equity@next={acct.equity(px):.2f} "
                  f"turns={meta.get('num_turns')} {elapsed:.0f}s problems={problems}", flush=True)
            n += 1
    finally:
        if not a.keep_infra:
            r.down()


if __name__ == "__main__":
    main()

