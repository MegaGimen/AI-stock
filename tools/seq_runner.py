"""Run several runs strictly one after another (one at a time), cooling down after errors.

Usage: python3 tools/seq_runner.py c-drift-doubao c-mirror-doubao [--cooldown 3600] [--disk-budget-gb 25]
Log: runs/seq_runner.log (run.py output is appended there too).

For each run: start sim/run.py; when it stops before the run is done (API error such as quota exceeded,
or anything else), wait --cooldown seconds and start it again. A failed wake is rolled back by run.py, so
retrying continues cleanly. Disk-budget stops are not retried (waiting does not fix them). After
--max-stale consecutive attempts without a single new wake the runner gives up on that run.
"""
import argparse
import json
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOG = ROOT / "runs" / "seq_runner.log"


def log(msg):
    with open(LOG, "a") as f:
        f.write(f"[{time.strftime('%m-%d %H:%M:%S')}] {msg}\n")


def state(name):
    return json.loads((ROOT / "runs" / name / "host" / "state.json").read_text())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("runs", nargs="+")
    ap.add_argument("--cooldown", type=int, default=3600)
    ap.add_argument("--disk-budget-gb", type=float, default=25.0)
    ap.add_argument("--max-stale", type=int, default=24)
    a = ap.parse_args()
    log(f"start: {a.runs} cooldown={a.cooldown}s")
    for name in a.runs:
        stale = 0
        while True:
            st = state(name)
            if st["done"]:
                log(f"{name}: done at {st['t']} after {st['wake_no']} wakes")
                break
            w0 = st["wake_no"]
            log(f"{name}: starting at wake {w0 + 1} ({st['t']})")
            out = []
            with open(LOG, "a") as f:  # stream run.py output into the log as it happens
                p = subprocess.Popen([sys.executable, "-u", str(ROOT / "sim" / "run.py"), name,
                                      "--disk-budget-gb", str(a.disk_budget_gb)],
                                     stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
                for line in p.stdout:
                    out.append(line)
                    f.write(line)
                    f.flush()
                p.wait()
            st = state(name)
            if st["done"]:
                continue
            stops = re.findall(r"STOPPED: (.*)", "".join(out))
            reason = (stops[-1] if stops else f"run.py exited rc={p.returncode} without a STOPPED line")[:400]
            if "GB" in reason and ("预算" in reason or "磁盘" in reason):
                log(f"{name}: stopped for disk ({reason}); not retrying. Exiting.")
                return
            stale = 0 if st["wake_no"] > w0 else stale + 1
            if stale >= a.max_stale:
                log(f"{name}: {stale} attempts without progress; giving up. Last: {reason}")
                return
            log(f"{name}: stopped at wake {st['wake_no']} ({st['t']}): {reason} -> cooling {a.cooldown}s")
            time.sleep(a.cooldown)
    log("all runs finished")


if __name__ == "__main__":
    main()
