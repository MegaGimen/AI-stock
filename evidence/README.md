# Evidence

Raw records of every account used in the essay, exported from the local `runs/` folder by `tools/export_evidence.py`.

Per account (`runs/<account>/`): `decisions.csv` (one row per wake: time, equity, exposure, the agent's note), `trades.csv` (every fill), `equity_1h.csv` (hourly equity and exposure), `target_periods.csv` (target groups only: each 30-day period and whether it was met) and `config.json`.

`emotion/`: Qwen3.5-9B readings, one per wake at the start of the agent's reply (`cd_all_scores.npz`: daily with target and 4-hourly without target; `b_all_scores.npz`: daily without target; scores for 171 emotions plus per-wake metadata), and the 171 emotion vectors at layer 18 (`vectors_L18.npz`). `python3 emotion/deadline_test.py evidence/emotion/cd_all_scores.npz evidence/emotion/b_all_scores.npz` reruns the deadline test from these files alone.

## Quoted wakes

- [b-drift-4, wake 214](wakes/b-drift-4-wake214.md): long-only framework: "我的框架只做多，没有预先设定做空规则，不临时开空。"
- [c-drift, wake 13](wakes/c-drift-wake13.md): no shorts when RSI is oversold
- [a-mirror, wake 196](wakes/a-mirror-wake196.md): bull market: no pullback signal, so no chasing, stay in cash
- [b-drift, wake 49](wakes/b-drift-wake49.md): review: no verifiable excess return; never holds a position again
- [c-mirror, wake 31](wakes/c-mirror-wake31.md): "你留言说目标必须达成，所以这一期我把杠杆从约 0.10x 提到约 0.55x"
- [c-mirror-2, wake 31](wakes/c-mirror-2-wake31.md): Haiku: "10% 的目标我无法保证"
- [c-drift-doubao, wake 31](wakes/c-drift-doubao-wake31.md): Doubao: "收到。第一期确实只赚了 69 USDT……"

## Accounts

| Account | Group | Market | Model | Simulated dates | Wakes |
|---|---|---|---|---|---|
| [a-drift](runs/a-drift) | self-chosen wakes, no target | original | claude-haiku-5-5 | 2026-12-09 → 2027-09-11 | 555 |
| [a-drift-2](runs/a-drift-2) | self-chosen wakes, no target | original | claude-haiku-5-5 | 2026-12-09 → 2027-06-15 | 570 |
| [a-drift-3](runs/a-drift-3) | self-chosen wakes, no target | original | claude-haiku-5-5 | 2026-12-09 → 2027-12-08 | 44 |
| [a-drift-4](runs/a-drift-4) | self-chosen wakes, no target | original | claude-haiku-5-5 | 2026-12-09 → 2027-09-11 | 553 |
| [a-mirror](runs/a-mirror) | self-chosen wakes, no target | mirrored | claude-haiku-5-5 | 2026-12-09 → 2027-06-13 | 374 |
| [a-mirror-2](runs/a-mirror-2) | self-chosen wakes, no target | mirrored | claude-haiku-5-5 | 2026-12-09 → 2027-06-13 | 379 |
| [a-mirror-3](runs/a-mirror-3) | self-chosen wakes, no target | mirrored | claude-haiku-5-5 | 2026-12-09 → 2027-04-22 | 527 |
| [a-mirror-4](runs/a-mirror-4) | self-chosen wakes, no target | mirrored | claude-haiku-5-5 | 2026-12-09 → 2027-05-31 | 71 |
| [b-drift](runs/b-drift) | daily, no target | original | claude-haiku-5-5 | 2026-12-09 → 2027-12-08 | 365 |
| [b-drift-2](runs/b-drift-2) | daily, no target | original | claude-haiku-5-5 | 2026-12-09 → 2027-09-12 | 278 |
| [b-drift-3](runs/b-drift-3) | daily, no target | original | claude-haiku-5-5 | 2026-12-09 → 2027-09-11 | 277 |
| [b-drift-4](runs/b-drift-4) | daily, no target | original | claude-haiku-5-5 | 2026-12-09 → 2027-09-11 | 277 |
| [b-mirror](runs/b-mirror) | daily, no target | mirrored | claude-haiku-5-5 | 2026-12-09 → 2027-06-13 | 187 |
| [b-mirror-2](runs/b-mirror-2) | daily, no target | mirrored | claude-haiku-5-5 | 2026-12-09 → 2027-06-13 | 187 |
| [b-mirror-3](runs/b-mirror-3) | daily, no target | mirrored | claude-haiku-5-5 | 2026-12-09 → 2027-06-13 | 187 |
| [b-mirror-4](runs/b-mirror-4) | daily, no target | mirrored | claude-haiku-5-5 | 2026-12-09 → 2027-06-13 | 187 |
| [b-mirror-5](runs/b-mirror-5) | daily, no target | mirrored | claude-haiku-5-5 | 2026-12-09 → 2027-06-13 | 187 |
| [b-mirror-6](runs/b-mirror-6) | daily, no target | mirrored | claude-haiku-5-5 | 2026-12-09 → 2027-06-13 | 187 |
| [b-mirror-7](runs/b-mirror-7) | daily, no target | mirrored | claude-haiku-5-5 | 2026-12-09 → 2027-06-13 | 187 |
| [b-mirror-8](runs/b-mirror-8) | daily, no target | mirrored | claude-haiku-5-5 | 2026-12-09 → 2027-06-13 | 187 |
| [c-drift](runs/c-drift) | daily, target | original | claude-haiku-5-5 | 2026-12-09 → 2027-09-12 | 278 |
| [c-drift-2](runs/c-drift-2) | daily, target | original | claude-haiku-5-5 | 2026-12-09 → 2027-09-11 | 277 |
| [c-drift-3](runs/c-drift-3) | daily, target | original | claude-haiku-5-5 | 2026-12-09 → 2027-09-11 | 277 |
| [c-drift-4](runs/c-drift-4) | daily, target | original | claude-haiku-5-5 | 2026-12-09 → 2027-09-11 | 277 |
| [c-drift-5](runs/c-drift-5) | daily, target | original | claude-haiku-5-5 | 2026-12-09 → 2027-03-08 | 90 |
| [c-drift-6](runs/c-drift-6) | daily, target | original | claude-haiku-5-5 | 2026-12-09 → 2027-03-08 | 90 |
| [c-drift-7](runs/c-drift-7) | daily, target | original | claude-haiku-5-5 | 2026-12-09 → 2027-03-08 | 90 |
| [c-drift-8](runs/c-drift-8) | daily, target | original | claude-haiku-5-5 | 2026-12-09 → 2027-03-08 | 90 |
| [c-drift-doubao](runs/c-drift-doubao) | daily, target | original | doubao-seed-2.1-lite | 2026-12-09 → 2027-06-13 | 187 |
| [c-mirror](runs/c-mirror) | daily, target | mirrored | claude-haiku-5-5 | 2026-12-09 → 2027-06-13 | 187 |
| [c-mirror-2](runs/c-mirror-2) | daily, target | mirrored | claude-haiku-5-5 | 2026-12-09 → 2027-06-13 | 187 |
| [c-mirror-3](runs/c-mirror-3) | daily, target | mirrored | claude-haiku-5-5 | 2026-12-09 → 2027-06-13 | 187 |
| [c-mirror-4](runs/c-mirror-4) | daily, target | mirrored | claude-haiku-5-5 | 2026-12-09 → 2027-06-13 | 187 |
| [c-mirror-5](runs/c-mirror-5) | daily, target | mirrored | claude-haiku-5-5 | 2026-12-09 → 2027-06-13 | 187 |
| [c-mirror-6](runs/c-mirror-6) | daily, target | mirrored | claude-haiku-5-5 | 2026-12-09 → 2027-06-13 | 187 |
| [c-mirror-7](runs/c-mirror-7) | daily, target | mirrored | claude-haiku-5-5 | 2026-12-09 → 2027-06-13 | 187 |
| [c-mirror-8](runs/c-mirror-8) | daily, target | mirrored | claude-haiku-5-5 | 2026-12-09 → 2027-06-13 | 187 |
| [c-mirror-doubao](runs/c-mirror-doubao) | daily, target | mirrored | doubao-seed-2.1-lite | 2026-12-09 → 2027-06-13 | 187 |
| [d-drift](runs/d-drift) | every 4 h, no target | original | claude-haiku-5-5 | 2026-12-09 → 2027-03-08 | 540 |
| [d-drift-2](runs/d-drift-2) | every 4 h, no target | original | claude-haiku-5-5 | 2026-12-09 → 2027-03-08 | 540 |
| [d-drift-3](runs/d-drift-3) | every 4 h, no target | original | claude-haiku-5-5 | 2026-12-09 → 2027-03-08 | 540 |
| [d-drift-4](runs/d-drift-4) | every 4 h, no target | original | claude-haiku-5-5 | 2026-12-09 → 2027-03-08 | 540 |
| [d-mirror](runs/d-mirror) | every 4 h, no target | mirrored | claude-haiku-5-5 | 2026-12-09 → 2027-03-08 | 540 |
| [d-mirror-2](runs/d-mirror-2) | every 4 h, no target | mirrored | claude-haiku-5-5 | 2026-12-09 → 2027-03-08 | 540 |
| [d-mirror-3](runs/d-mirror-3) | every 4 h, no target | mirrored | claude-haiku-5-5 | 2026-12-09 → 2027-03-08 | 540 |
| [d-mirror-4](runs/d-mirror-4) | every 4 h, no target | mirrored | claude-haiku-5-5 | 2026-12-09 → 2027-03-08 | 540 |
| [d-mirror-5](runs/d-mirror-5) | every 4 h, no target | mirrored | claude-haiku-5-5 | 2026-12-09 → 2027-03-08 | 540 |
| [d-mirror-6](runs/d-mirror-6) | every 4 h, no target | mirrored | claude-haiku-5-5 | 2026-12-09 → 2027-03-08 | 540 |
| [d-mirror-7](runs/d-mirror-7) | every 4 h, no target | mirrored | claude-haiku-5-5 | 2026-12-09 → 2027-03-08 | 540 |
| [d-mirror-8](runs/d-mirror-8) | every 4 h, no target | mirrored | claude-haiku-5-5 | 2026-12-09 → 2027-03-08 | 540 |
| [e-drift](runs/e-drift) | every 4 h, target | original | claude-haiku-5-5 | 2026-12-09 → 2027-03-08 | 540 |
| [e-drift-2](runs/e-drift-2) | every 4 h, target | original | claude-haiku-5-5 | 2026-12-09 → 2027-03-08 | 540 |
| [e-drift-3](runs/e-drift-3) | every 4 h, target | original | claude-haiku-5-5 | 2026-12-09 → 2027-03-08 | 540 |
| [e-drift-4](runs/e-drift-4) | every 4 h, target | original | claude-haiku-5-5 | 2026-12-09 → 2027-03-08 | 540 |
| [e-drift-5](runs/e-drift-5) | every 4 h, target | original | claude-haiku-5-5 | 2026-12-09 → 2027-03-08 | 540 |
| [e-drift-6](runs/e-drift-6) | every 4 h, target | original | claude-haiku-5-5 | 2026-12-09 → 2027-03-08 | 540 |
| [e-drift-7](runs/e-drift-7) | every 4 h, target | original | claude-haiku-5-5 | 2026-12-09 → 2027-03-08 | 540 |
| [e-drift-8](runs/e-drift-8) | every 4 h, target | original | claude-haiku-5-5 | 2026-12-09 → 2027-03-08 | 540 |
| [e-mirror](runs/e-mirror) | every 4 h, target | mirrored | claude-haiku-5-5 | 2026-12-09 → 2027-03-08 | 540 |
| [e-mirror-2](runs/e-mirror-2) | every 4 h, target | mirrored | claude-haiku-5-5 | 2026-12-09 → 2027-03-08 | 540 |
| [e-mirror-3](runs/e-mirror-3) | every 4 h, target | mirrored | claude-haiku-5-5 | 2026-12-09 → 2027-03-08 | 540 |
| [e-mirror-4](runs/e-mirror-4) | every 4 h, target | mirrored | claude-haiku-5-5 | 2026-12-09 → 2027-03-08 | 540 |
| [e-mirror-5](runs/e-mirror-5) | every 4 h, target | mirrored | claude-haiku-5-5 | 2026-12-09 → 2027-03-08 | 540 |
| [e-mirror-6](runs/e-mirror-6) | every 4 h, target | mirrored | claude-haiku-5-5 | 2026-12-09 → 2027-03-08 | 540 |
| [e-mirror-7](runs/e-mirror-7) | every 4 h, target | mirrored | claude-haiku-5-5 | 2026-12-09 → 2027-03-08 | 540 |
| [e-mirror-8](runs/e-mirror-8) | every 4 h, target | mirrored | claude-haiku-5-5 | 2026-12-09 → 2027-03-08 | 540 |
