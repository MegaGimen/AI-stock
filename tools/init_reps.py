"""Create replicate runs that copy an existing run's config exactly (only 'end' may differ) and hard-link its market.
python3 tools/init_reps.py <source-run> <new-run> [<new-run> ...] --end "YYYY-MM-DD HH:MM"   (2026-12-18)"""
import sys, json, argparse
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "sim"))
from run import Run, ROOT, LEVERAGE_DEFAULT, TARGET_DEFAULT  # noqa: E402

ap = argparse.ArgumentParser(); ap.add_argument("src"); ap.add_argument("new", nargs="+"); ap.add_argument("--end", required=True)
a = ap.parse_args()
c = json.loads((ROOT / "runs" / a.src / "host" / "state.json").read_text())["cfg"]
for name in a.new:
    r = Run(name)
    r.init(c["seed"], c["mirror"], c["n_coins"], c["start"], c["t0"], a.end + "+00:00", c["cash"], c["model"], c["effort"],
           c["wake_mode"], c["vol_scale"], c["sigma_fixed"], c["drift_sd"], c["collatz"],
           LEVERAGE_DEFAULT if c["leverage"] else None, persist=c["persist"],
           target=TARGET_DEFAULT if c["target"] else None, reflect=bool(c.get("reflect")),
           provider=c.get("provider", "anthropic"), every_hours=c.get("every_hours", 24), options=bool(c.get("options")),
           hedge_hint=bool((c.get("options") or {}).get("hedge_hint")))
    r.load(); r.copy_market_from(a.src)
    n = json.loads((r.host / "state.json").read_text())["cfg"]
    diff = {k: (c.get(k), n.get(k)) for k in set(c) | set(n) if k != "end" and c.get(k) != n.get(k)}
    if diff or (r.host / "universe.json").read_text() != (ROOT / "runs" / a.src / "host" / "universe.json").read_text():
        raise SystemExit(f"{name}: config differs from {a.src}: {diff}")
    print(f"{name}: ok, same config as {a.src}, end {n['end']}")
