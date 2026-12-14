"""Mock-agent harness (no API calls): python3 tools/mock/mock_agent.py sim <run_name> <script.json> [n_wakes]
Each wake: writes script[i] (a decision dict, or a function name) to /out/decision.json instead of calling the API."""
import json, sys, importlib
sim_dir, name, script_path = sys.argv[1], sys.argv[2], sys.argv[3]
n = int(sys.argv[4]) if len(sys.argv) > 4 else None
sys.path.insert(0, sim_dir)
run = importlib.import_module("run")
script = json.load(open(script_path))
r = run.Run(name); r.load()
prompts = []
def fake_launch(self, prompt, sim_time, timeout_s, session=None, on_rpc=None):
    i = self.state["wake_no"]
    prompts.append(prompt)
    dec = script[i] if i < len(script) else {"targets": None, "note": "hold"}
    if dec is not None:
        if isinstance(dec, dict) and dec.get("_auto"):  # pick a contract from the live chain
            import csv
            rows = list(csv.DictReader(open(self.sim / "options.csv")))
            a = dec.pop("_auto")
            pick = [x for x in rows if x["symbol"] == a["symbol"] and x["type"] == a["type"]
                    and float(x["strike_pct_of_spot"]) == a["pct"] and float(x["days_to_expiry"]) == a["days"]][0]
            for b in dec["options"]["buy"]:
                if b["code"] == "AUTO":
                    b["code"] = pick["code"]
                if "usd" in b:
                    b["qty"] = b.pop("usd") / float(pick["underlying_price"])
        if isinstance(dec, dict) and dec.get("_sellhalf"):
            dec.pop("_sellhalf")
            acc = json.load(open(self.sim / "account.json"))
            p0 = acc["options_account"]["positions"][0]
            dec["options"]["sell"] = [{"code": p0["code"], "qty": p0["qty"] / 2}]
        (self.out / "decision.json").write_text(json.dumps(dec, ensure_ascii=False))
    meta = {"session_id": "00000000-0000-0000-0000-000000000000", "num_turns": 1, "is_error": False, "result": "ok"}
    return 0, json.dumps(meta), ""
run.Run.launch_agent = fake_launch
run.Run.keep_trajectory = lambda self, *a, **k: None
run.Run.session_sizes = lambda self: {}
k = 0
while not r.state["done"] and (n is None or k < n):
    out = r.step(60)
    k += 1
json.dump(prompts, open(f"{r.host}/_prompts.json", "w"), ensure_ascii=False, indent=0)
print("wakes", k, "t", r.state["t"], "done", r.state["done"])
