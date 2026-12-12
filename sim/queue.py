"""Run many experiments on a small box: at most --slots wakes at a time, and each free slot goes to the run whose
simulated clock is furthest behind, so every condition covers about the same simulated period at any moment
(if the quota runs out, all conditions are still comparable).

Usage: python3 sim/queue.py d2 c2 d-s2 c-s2 ... --slots 3 [--end "2027-06-09 00:00"]
Runs must already be initialised (sim/run.py <name> --init ...). --end sets the simulated end of every listed run.
A run whose wake fails (API error, quota) is dropped from this session without advancing; resume it later."""
import argparse
import json
import shutil
import sys
import signal
import subprocess
import threading
import time
import traceback
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from engine import Portfolio  # noqa: E402
from run import ROOT, Run, StopRun, dir_bytes, ts  # noqa: E402

LOCK = threading.Lock()
QLOG = ROOT / "runs" / "queue.log"


def log(line, run=None):
    line = f"[{time.strftime('%H:%M:%S')}] {line}"
    with LOCK:
        print(line, flush=True)
        with QLOG.open("a") as f:
            f.write(line + "\n")
        if run:
            with (ROOT / "runs" / f"{run}.log").open("a") as f:
                f.write(line + "\n")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("runs", nargs="+")
    ap.add_argument("--slots", type=int, default=3)
    ap.add_argument("--end", default=None, help="simulated end time (UTC) applied to every listed run")
    ap.add_argument("--timeout", type=int, default=1800)
    ap.add_argument("--disk-budget-gb", type=float, default=10.0)
    a = ap.parse_args()

    runs = {}
    for name in a.runs:
        r = Run(name)
        st = r.load()
        if a.end:
            end = str(pd.Timestamp(a.end + "+00:00"))
            if st["cfg"].get("end") != end:
                st["cfg"]["end"] = end
                st["done"] = st["done"] or pd.Timestamp(st["t"]) >= pd.Timestamp(end)
                r.save(st)
        if not st["done"]:
            runs[name] = r
    for r in runs.values():
        r.up()
    log(f"queue start: slots={a.slots} end={a.end} runs={list(runs)}")

    active, dropped = set(), {}
    cond = threading.Condition()
    stopping = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: (_ for _ in ()).throw(KeyboardInterrupt()))
    signal.signal(signal.SIGHUP, lambda *_: (_ for _ in ()).throw(KeyboardInterrupt()))

    usage = {"t": 0.0, "gb": 0.0}

    def runs_gb():  # scanning runs/ is slow; once every 5 minutes is enough for a budget check
        with cond:
            if time.time() - usage["t"] > 300:
                usage["gb"], usage["t"] = dir_bytes(ROOT / "runs") / 1e9, time.time()
            return usage["gb"]

    def pick():
        if stopping.is_set():
            return None
        cand = [n for n, r in runs.items() if n not in active and n not in dropped and not r.state["done"]]
        return min(cand, key=lambda n: pd.Timestamp(runs[n].state["t"])) if cand else None

    def worker():
        while True:
            with cond:
                name = pick()
                if name is None:
                    if not active:
                        cond.notify_all()
                        return
                    cond.wait(5)
                    continue
                active.add(name)
            r = runs[name]
            try:
                used = runs_gb()
                if used > a.disk_budget_gb:
                    raise StopRun(f"runs/ 已用 {used:.2f} GB，超过预算 {a.disk_budget_gb} GB")
                if shutil.disk_usage(ROOT).free < 3e9:
                    raise StopRun("磁盘剩余不足 3 GB")
                wake_no, t, w_after, fills, hits, nw, problems, elapsed, meta = r.step(a.timeout)
                eq = Portfolio.from_dict(r.state["account"]).equity(r.prices(r.k_of(r.state["t"])))
                top = ", ".join(f"{s}:{w:+.2f}" for s, w in sorted(w_after.items(), key=lambda x: -abs(x[1]))[:6])
                log(f"{name} wake {wake_no} @ {ts(t)} pos=[{top}] n={len(w_after)} trades={len(fills)} next={nw}h "
                    f"triggers={len(hits)} equity@next={eq:.2f} turns={meta.get('num_turns')} {elapsed:.0f}s "
                    f"problems={problems}", run=name)
                if r.state["done"]:
                    log(f"{name} DONE at {r.state['t'][:16]}", run=name)
            except StopRun as e:
                dropped[name] = str(e)
                log(f"{name} STOPPED: {e}", run=name)
            except Exception as e:  # keep the other runs going; the failed wake did not advance state
                dropped[name] = repr(e)
                log(f"{name} CRASHED: {e!r}\n{traceback.format_exc()}", run=name)
            finally:
                with cond:
                    active.discard(name)
                    cond.notify_all()

    threads = [threading.Thread(target=worker, daemon=True) for _ in range(a.slots)]
    for th in threads:
        th.start()
    try:
        for th in threads:
            th.join()
    except KeyboardInterrupt:
        # Only the main thread sees the interrupt. Stop handing out wakes and kill the running agents: each worker's
        # wake then fails through the normal path, which restores its conversation and leaves the state unchanged.
        stopping.set()
        with cond:
            busy = sorted(active)
        log(f"queue interrupted; aborting in-flight wakes {busy} (conversation rolled back, state not advanced)")
        for n in busy:
            subprocess.run(["docker", "kill", f"aistock-{n}-agent"], capture_output=True)
        for th in threads:
            th.join(120)
    finally:
        for r in runs.values():
            r.down()
        status = {n: ("done" if r.state["done"] else dropped.get(n, "stopped")) + f" @ {r.state['t'][:16]}"
                  for n, r in runs.items()}
        log("queue end: " + json.dumps(status, ensure_ascii=False))


if __name__ == "__main__":
    main()
