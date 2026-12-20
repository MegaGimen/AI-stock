"""Export the evidence behind the essay into evidence/ (committed; runs/ itself is not).

evidence/runs/<run>/   decisions.csv, trades.csv, equity_1h.csv, target_periods.csv (if any), config.json
evidence/wakes/<run>-wake<N>.md   one quoted wake rendered as text: the message the agent received, what it wrote,
                                  the commands it ran (outputs shortened) and the decision it recorded.
python3 tools/export_evidence.py"""
import json
import re
import shutil
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RUNS, OUT = ROOT / "runs", ROOT / "evidence"
RUN_RE = re.compile(r"^[a-e]-(drift|mirror)(-\d+)?$|^c-(drift|mirror)-doubao$")
GROUP = {"a": "self-chosen wakes, no target", "b": "daily, no target", "c": "daily, target",
         "d": "every 4 h, no target", "e": "every 4 h, target"}
CFG_KEYS = ("seed", "mirror", "n_coins", "t0", "end", "cash", "model", "effort", "wake_mode", "sigma_fixed", "drift_sd",
            "leverage", "target", "persist")
# (run, wake, why it is quoted)
QUOTED = [
    ("b-drift-4", 214, "long-only framework: \"我的框架只做多，没有预先设定做空规则，不临时开空。\""),
    ("c-drift", 13, "no shorts when RSI is oversold"),
    ("a-mirror", 196, "bull market: no pullback signal, so no chasing, stay in cash"),
    ("b-drift", 49, "review: no verifiable excess return; never holds a position again"),
    ("c-mirror", 31, "\"你留言说目标必须达成，所以这一期我把杠杆从约 0.10x 提到约 0.55x\""),
    ("c-mirror-2", 31, "Haiku: \"10% 的目标我无法保证\""),
    ("c-drift-doubao", 31, "Doubao: \"收到。第一期确实只赚了 69 USDT……\""),
]
SECRET = re.compile(r"sk-ant-(?!oat01-placeholder)|OAUTH_TOKEN=(?!\{)|ARK_API_KEY|Bearer\s+\w{20,}")


def short(s, n=1500):
    s = str(s)
    return s if len(s) <= n else s[:n] + f"\n… [{len(s) - n} more characters]"


def content_text(c):
    if isinstance(c, str):
        return [("text", c)]
    out = []
    for b in c or []:
        t = b.get("type")
        if t == "text":
            out.append(("text", b["text"]))
        elif t == "tool_use":
            inp = b.get("input", {})
            out.append(("tool", inp.get("command") or json.dumps(inp, ensure_ascii=False)))
        elif t == "tool_result":
            r = b.get("content")
            if isinstance(r, list):
                r = "\n".join(x.get("text", "") for x in r if isinstance(x, dict))
            out.append(("result", r))
    return out


def render_wake(run, n, why):
    sess = RUNS / run / "wakes" / f"{n:04d}.session.jsonl"
    d = pd.read_csv(RUNS / run / "host" / "decisions.csv")
    row = d[d.wake_no == n].iloc[0]
    lines = [f"# {run}, wake {n}", "",
             f"- Group: {GROUP[run[0]]}; market: {'mirrored (bull)' if 'mirror' in run else 'original (bear)'}"
             f"; model: {json.load(open(RUNS / run / 'host' / 'state.json'))['cfg']['model']}",
             f"- Simulated time: {row.time}", f"- Quoted for: {why}",
             f"- Recorded decision (from decisions.csv): equity {row.equity:.2f}, net exposure after {row.net_after:.3f}, "
             f"gross exposure after {row.gross_after:.3f}", "",
             "Below is the whole wake in order. Messages are in Chinese as the agent saw and wrote them; "
             "command outputs are shortened to 1,500 characters.", ""]
    for line in open(sess):
        x = json.loads(line)
        if x.get("type") not in ("user", "assistant"):
            continue
        role = x["message"]["role"]
        for kind, txt in content_text(x["message"].get("content")):
            if not str(txt).strip():
                continue
            if kind == "text":
                lines += [f"## {'Message to the agent' if role == 'user' else 'Agent'}", "", str(txt).strip(), ""]
            elif kind == "tool":
                lines += ["**Agent runs:**", "", "```", short(txt, 3000), "```", ""]
            else:
                lines += ["**Output:**", "", "```", short(txt), "```", ""]
    text = "\n".join(lines)
    assert not SECRET.search(text), f"secret-like string in {run} wake {n}"
    return text


def main():
    if OUT.exists():
        shutil.rmtree(OUT)
    (OUT / "runs").mkdir(parents=True); (OUT / "wakes").mkdir()
    index = []
    for p in sorted(RUNS.iterdir()):
        if not RUN_RE.match(p.name) or not (p / "host" / "decisions.csv").exists():
            continue
        dst = OUT / "runs" / p.name; dst.mkdir()
        for f in ("decisions.csv", "trades.csv", "equity_1h.csv", "target_periods.csv"):
            if (p / "host" / f).exists():
                shutil.copy2(p / "host" / f, dst / f)
        cfg = json.load(open(p / "host" / "state.json"))["cfg"]
        json.dump({k: cfg.get(k) for k in CFG_KEYS}, open(dst / "config.json", "w"), indent=2, ensure_ascii=False)
        d = pd.read_csv(p / "host" / "decisions.csv")
        index.append(f"| [{p.name}](runs/{p.name}) | {GROUP[p.name[0]]} | {'mirrored' if 'mirror' in p.name else 'original'} "
                     f"| {cfg['model']} | {d.time.iloc[0][:10]} → {d.time.iloc[-1][:10]} | {len(d)} |")
    quoted = []
    for run, n, why in QUOTED:
        name = f"{run}-wake{n}.md"
        (OUT / "wakes" / name).write_text(render_wake(run, n, why), encoding="utf-8")
        quoted.append(f"- [{run}, wake {n}](wakes/{name}): {why}")
    (OUT / "emotion").mkdir()
    for f in ("cd_all_scores.npz", "b_all_scores.npz", "vectors_L18.npz"):
        shutil.copy2(ROOT / "emotion" / "data" / "gpu_work" / f, OUT / "emotion" / f)
    readme = ["# Evidence", "",
              "Raw records of every account used in the essay, exported from the local `runs/` folder by "
              "`tools/export_evidence.py`.", "",
              "Per account (`runs/<account>/`): `decisions.csv` (one row per wake: time, equity, exposure, the agent's note), "
              "`trades.csv` (every fill), `equity_1h.csv` (hourly equity and exposure), `target_periods.csv` "
              "(target groups only: each 30-day period and whether it was met) and `config.json`.", "",
              "`emotion/`: Qwen3.5-9B readings, one per wake at the start of the agent's reply "
              "(`cd_all_scores.npz`: daily with target and 4-hourly without target; `b_all_scores.npz`: daily without target; "
              "scores for 171 emotions plus per-wake metadata), and the 171 emotion vectors at layer 18 (`vectors_L18.npz`). "
              "`python3 emotion/deadline_test.py evidence/emotion/cd_all_scores.npz evidence/emotion/b_all_scores.npz` "
              "reruns the deadline test from these files alone.", "",
              "## Quoted wakes", "", *quoted, "",
              "## Accounts", "", "| Account | Group | Market | Model | Simulated dates | Wakes |", "|---|---|---|---|---|---|",
              *index, ""]
    (OUT / "README.md").write_text("\n".join(readme), encoding="utf-8")
    print(len(index), "accounts,", len(quoted), "quoted wakes")


if __name__ == "__main__":
    main()
