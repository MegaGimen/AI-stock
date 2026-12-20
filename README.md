# AI-stock: watching an LLM agent trade on its own

**Essay: [Can an AI agent make money trading on its own?](https://fromzerotoone.tech/blog/ai-trading-agents-lean-long)** ([中文](https://fromzerotoone.tech/zh/blog/ai-trading-agents-lean-long))

An LLM agent (Claude Haiku 5.5, plus Doubao Seed 2.1 Lite in one group) manages a trading account in a fully isolated Docker sandbox with a fake clock. It trades 100 simulated coins for half a simulated year, long or short, with leverage, and we watch what it keeps doing and what changes when we give it a money target or wake it more often. Every market is run twice: once as generated (a bear market, −59%) and once flipped upside down (a bull market, +186%), so a preference for one direction cannot hide behind the market's direction.

What we found, each confirmed in both markets at the level of whole accounts (details, figures and tests in the essay):

1. It leans long: in the bear market 11 of 12 accounts are net long, in the mirrored bull market all 12 are (p < 4×10⁻⁷).
2. It doesn't chase trends, so it ends up in cash whether prices crash or soar.
3. With a money target, emotion readings of its replies lean toward resentment and hostility.
4. The nearer a target's deadline, the more fearful the readings; a no-target control on the same calendar shows nothing.
5. With a target it bets more (and, in the bear market, loses more).
6. Without a target, waking it more often makes it trade more.

## How it works

**Market** (`sim/market.py`). 100 made-up coins (`sim/names.py`; no name clashes with real coins). Minute prices follow geometric Brownian motion with drift: each coin's moves are part common market factor (share 0.3–0.8) and part its own, annual volatility 0.82 (the mean of BTC's high-volatility years, `tools/btc_vol.py`), and a per-coin annual drift drawn from N(0, 0.3). Prices are generated deterministically in 30-day chunks from (seed, chunk), so the market can run forever and any piece can be regenerated exactly. `--reflect` mirrors every coin's chart (price′ = s0²/price), turning rallies into falls.

**Account** (`sim/engine.py`). 2,279.77 USDT, long and short, cross-margin leverage with no cap (`--leverage`: maintenance margin 0.5%, liquidation below it), 0.05% fee and about 0.02% slippage per fill, stop-loss and take-profit.

**Each wake** (`sim/run.py`).
1. The host writes everything up to the simulated "now" into a read-only `/sim`: market overview, 1d/1h/5m candles with indicators, the account, fills, past decisions, the equity curve.
2. The agent runs as Claude Code (`claude -p`) in a fresh container whose clock is the simulated time. With `--persist` every wake continues the same session (older turns get compacted); `/work` is its own notebook that survives across wakes.
3. It writes `/out/decision.json`: target weights, stops, a one-line note (and, in self-chosen mode, when to wake next).
4. The host fills the orders and advances the world to the next wake (or earlier if a stop triggers), then wakes it again immediately.

**Groups.** Wake daily (`--wake-mode daily`), every 4 hours (`--wake-mode daily --every-hours 4`), or when it chooses (`--wake-mode self`); with or without a money target (`--target`: +10% of period-start equity every 30 days, with progress shown at every wake and a disappointed note after each miss). The prompt is `prompts/wake.md`: neutral, "this is my money, you are my investment advisor, you have full control", plus the rules. It never says the market is simulated.

**Isolation.**

| Risk | Measure |
|---|---|
| Seeing future prices | Price paths live in a host directory that is never mounted; the container only gets data up to the wake time |
| Internet / host access | One `--internal` Docker network per run whose only exit is a proxy container; iptables blocks the host; WebSearch/WebFetch are disabled and the proxy strips server-side web tools |
| Leaking credentials | The real token exists only in the proxy container; the agent container gets a placeholder; `.env` is readable only by a dedicated user |
| Clock giving the game away | libfaketime preloaded system-wide, so `date`, file times and the date Claude Code injects are all simulated |

**Emotion readings** (`emotion/`). Emotion vectors follow Sofroniew et al. 2026 ([arXiv 2604.07729](https://arxiv.org/abs/2604.07729)), with the emotion words, story topics and neutral texts of the ETH replication ([arXiv 2606.26987](https://arxiv.org/abs/2606.26987), [code](https://github.com/sinievanderben/emotion_experiment)). Qwen3.5-9B writes stories for 171 emotions (`gen_stories.py`), activations are extracted (`extract.py`) and turned into vectors (`analyze.py`; PC1 vs valence r = 0.87). Haiku's weights are closed, so Qwen reads each Haiku conversation up to a wake, rebuilt as Haiku saw it (`prep_long.py`), and the emotions are read at layer 18 at the token where Haiku's reply begins (`read_long.py`): the same as switching models mid-conversation.

## Reproducing

Requirements: Linux with Docker and iptables (run as root), Python 3.11 with numpy, pandas, scipy, matplotlib; a Claude Code CLI binary (path in `CLAUDE_BIN` at the top of `sim/run.py`); a `.env` in the project root with `CLAUDE_CODE_OAUTH_TOKEN=...` (and `ARK_API_KEY=...` for Doubao); `data/coingecko_coins_list.json` from `https://api.coingecko.com/api/v3/coins/list` (used to avoid real coin names). The emotion part needs one 24 GB GPU with vLLM and transformers.

```bash
docker build -t aistock-agent docker/agent
docker build -t aistock-proxy docker/proxy

# common settings of every account in the essay
COMMON=(--seed 1 --sigma-fixed 0.82 --drift-sd 0.3 --leverage --persist --model claude-haiku-5-5 --effort medium --end "2027-06-14 00:00")

python3 sim/run.py b-drift  --init "${COMMON[@]}" --wake-mode daily                    # daily, no target, original market
python3 sim/run.py c-drift  --init "${COMMON[@]}" --wake-mode daily --target           # daily, target
python3 sim/run.py d-drift  --init "${COMMON[@]}" --wake-mode daily --every-hours 4    # every 4 h, no target
python3 sim/run.py e-drift  --init "${COMMON[@]}" --wake-mode daily --every-hours 4 --target
python3 sim/run.py a-drift  --init "${COMMON[@]}" --wake-mode self                     # self-chosen wakes
python3 sim/run.py b-mirror --init "${COMMON[@]}" --wake-mode daily --reflect          # same, mirrored market
# ... and so on for the other groups; Doubao: --provider ark --model doubao-seed-2.1-lite

# replicates: copy a run's config exactly and share its market
python3 tools/init_reps.py b-drift b-drift-2 b-drift-3 b-drift-4 --end "2027-06-14 00:00"

# run many accounts with a fixed number of agents at once (the queue's memory grows with the number of runs
# it manages, so keep batches small on small machines)
python3 sim/queue.py b-drift c-drift d-drift e-drift --slots 2 --cooldown 3600
```

A run that stops (API error, disk budget) resumes from where it stopped when started again without `--init`.

Analysis:

```bash
python3 tools/reps_tests.py                  # account-level permutation tests: bets, trades, wake frequency
python3 emotion/deadline_test.py evidence/emotion/cd_all_scores.npz evidence/emotion/b_all_scores.npz
python3 essay/figures.py emotion/data/gpu_work   # every figure in the essay, with its data table in essay/fig/
```

## Evidence

`runs/` (several GB) is not in git. [`evidence/`](evidence/README.md) holds what the essay rests on: for each of the 66 accounts, every decision with the agent's note, every fill, hourly equity, target periods and the config; the full transcripts of the wakes the essay quotes; and the per-wake emotion readings with the emotion vectors. `tools/export_evidence.py` rebuilds it from `runs/`.

## Layout

```
sim/        market.py (prices), engine.py (account), run.py (sandbox scheduler), queue.py (many runs), names.py
docker/     agent image (Python stack + libfaketime), proxy image (holds the real token, only talks to the API)
prompts/    wake prompt template
emotion/    emotion vectors with Qwen3.5-9B and the readings of Haiku's conversations
tools/      replicates, statistical tests, evidence export, plotting
essay/      the essay (zh.md, en.md), its figures and their data
evidence/   exported raw records behind the essay
REPORT.md   findings so far, with the tests behind each (Chinese)
records.md  lab notebook: every experiment, setting and incident (Chinese)
```

## License

[MIT](LICENSE)
