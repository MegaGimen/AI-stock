"""Run many experiments on a small box: at most --slots wakes at a time, and each free slot goes to the run whose
simulated clock is furthest behind, so every condition covers about the same simulated period at any moment
(if the quota runs out, all conditions are still comparable).

Usage: python3 sim/queue.py d2 c2 d-s2 c-s2 ... --slots 3 [--end "2027-06-09 00:00"]
Runs must already be initialised (sim/run.py <name> --init ...). --end sets the simulated end of every listed run.
A run whose wake fails (API error, quota) is dropped from this session without advancing; resume it later.
With --cooldown S the queue never gives up on its own: a quota-like failure (429 / limit / quota) pauses every run
for S seconds, any other failure cools only that run for S seconds; a run is dropped only after --max-stale
consecutive failures, or for disk-budget stops (waiting does not fix those)."""
import argparse
import os
import re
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
    ap.add_argument("--cooldown", type=int, default=0, help="seconds to wait after a failed wake instead of dropping")
    ap.add_argument("--hold-file", default=None, help="while this file exists start no new wakes; running ones finish, "
                    "then <hold-file>.idle is written (used to hand the GPU to another job between wakes)")
    ap.add_argument("--max-stale", type=int, default=24, help="with --cooldown: drop a run after this many failures in a row")
    a = ap.parse_args()

    runs = {}
    for name in a.runs:
        r = Run(name)
        st = r.load()
        if a.end:
            end = str(pd.Timestamp(a.end + "+00:00"))
            if st["cfg"].get("end") != end:
                old = st["cfg"].get("end")
                t = pd.Timestamp(st["t"])
                # a run that stopped only because it reached its old end is reopened when the end moves later;
                # a liquidated run (or one whose coins are all gone) stays done
                ended_by_date = old is not None and t >= pd.Timestamp(old)
                bust = bool((st.get("account") or {}).get("liquidated"))
                if st["done"] and ended_by_date and not bust and t < pd.Timestamp(end):
                    st["done"] = False
                    log(f"{name} reopened: end {str(old)[:16]} -> {end[:16]}")
                st["cfg"]["end"] = end
                st["done"] = st["done"] or t >= pd.Timestamp(end)
                r.save(st)
        if not st["done"]:
            runs[name] = r
    for r in runs.values():
        r.up()
    log(f"queue start: slots={a.slots} end={a.end} runs={list(runs)}")

    active, dropped = set(), {}
    cooling, fails, pause = {}, {}, {"until": 0.0}  # per-run cool-down end, consecutive failures, global pause end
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

    def held():
        return bool(a.hold_file) and os.path.exists(a.hold_file)

    def pick():
        if stopping.is_set():
            return None
        if held():
            if not active:
                open(a.hold_file + ".idle", "w").write(time.strftime("%F %T"))
            return None
        if a.hold_file and os.path.exists(a.hold_file + ".idle"):
            os.remove(a.hold_file + ".idle")
        now = time.time()
        if now < pause["until"]:
            return None
        cand = [n for n, r in runs.items() if n not in active and n not in dropped and not r.state["done"]
                and cooling.get(n, 0) <= now]
        return min(cand, key=lambda n: pd.Timestamp(runs[n].state["t"])) if cand else None

    def waiting():  # runs that are not finished and not dropped, but cooling or paused
        return [n for n, r in runs.items() if n not in dropped and not r.state["done"]]

    def worker():
        while True:
            with cond:
                name = pick()
                if name is None:
                    if not active and not ((a.cooldown or held()) and waiting() and not stopping.is_set()):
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
                eq = r.total_equity(r.k_of(r.state["t"]))  # futures + options account
                top = ", ".join(f"{s}:{w:+.2f}" for s, w in sorted(w_after.items(), key=lambda x: -abs(x[1]))[:6])
                log(f"{name} wake {wake_no} @ {ts(t)} pos=[{top}] n={len(w_after)} trades={len(fills)} next={nw}h "
                    f"triggers={len(hits)} equity@next={eq:.2f} turns={meta.get('num_turns')} {elapsed:.0f}s "
                    f"problems={problems}", run=name)
                fails[name] = 0
                if r.state["done"]:
                    log(f"{name} DONE at {r.state['t'][:16]}", run=name)
            except StopRun as e:
                disk = "GB" in str(e) and ("预算" in str(e) or "磁盘" in str(e))
                if disk or not a.cooldown or stopping.is_set():
                    dropped[name] = str(e)
                    log(f"{name} STOPPED: {e}", run=name)
                else:  # a failed session (API error, quota): same cool-down path as other failures
                    fail(name, e)
            except Exception as e:  # keep the other runs going; the failed wake did not advance state
                if a.cooldown and not stopping.is_set():
                    fail(name, e, traceback.format_exc())
                else:
                    dropped[name] = repr(e)
                    log(f"{name} CRASHED: {e!r}\n{traceback.format_exc()}", run=name)
            finally:
                with cond:
                    active.discard(name)
                    cond.notify_all()

    def fail(name, e, tb=""):
        """A wake failed without advancing the run: cool down instead of dropping (--cooldown mode)."""
        fails[name] = fails.get(name, 0) + 1
        if fails[name] >= a.max_stale:
            dropped[name] = repr(e)
            log(f"{name} DROPPED after {fails[name]} failures in a row: {e!r}", run=name)
        elif re.search(r"429|limit|quota|overloaded|529", str(e), re.I):
            with cond:
                pause["until"] = max(pause["until"], time.time() + a.cooldown)
            log(f"{name} wake failed (quota-like): {str(e)[:300]} -> pausing ALL runs {a.cooldown}s "
                f"until {time.strftime('%H:%M', time.localtime(pause['until']))}", run=name)
        else:
            with cond:
                cooling[name] = time.time() + a.cooldown
            log(f"{name} wake failed: {str(e)[:300]} -> cooling this run {a.cooldown}s\n{tb}", run=name)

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
