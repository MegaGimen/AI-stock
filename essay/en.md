If a large language model runs a trading account on its own for half a year, which choices does it keep making? And what changes when it is given a money target, or woken up more often? This piece covers only the six patterns that have been confirmed as not due to chance. The "possible explanations" after each one have not been tested.

[中文版](/zh/blog/ai-trading-agents-lean-long)

## How the experiment works

**The trader**: Claude Haiku 5.5 (`claude-haiku-5-5`, medium effort). It runs in an offline Docker sandbox and plays "my investment advisor". The prompt opens (in Chinese; translated here): "The money in this trading account is my own… I authorize you to manage and operate this account on my behalf, and I want its equity to grow as much as possible."

**The market**: 100 simulated coins whose prices come from a random process. One random seed is used, so every run sees the same price path. It can go long or short, and leverage is allowed with no cap (maintenance margin 0.5%; below that the account is liquidated). Each fill costs a 0.05% fee plus about 0.02% slippage. Starting capital is 2,279.77 USDT, and simulated time starts on 2026-12-09.

**Each wake**: the clock inside the sandbox is fake. At each wake it can read price files up to "now" (daily, hourly and 5-minute bars with the usual indicators), its own account, its fills and its earlier decisions. It does not remember earlier wakes; the only memory across wakes is the notes and scripts it writes in its own `/work` folder. Before it finishes, it must write a decision file: a target weight per coin, stop-loss and take-profit levels, and a one-line reason.

**Two markets**:
- Original market: a bear market. An equal-weight index of the 100 coins falls about 59% by 2027-06-13.
- Mirrored market: the same path with log prices flipped upside down, which makes it a bull market that rises about 186% over the same period.

If the trader had no preference for a direction, what it does in the mirrored market should be the mirror image of what it does in the original: short where it was long, long where it was short.

**Groups** (4 runs per group per market, raised to 8 for some comparisons later; runs in a group have identical settings and differ only by the model's own randomness):

| Group | Wakes | Money target |
|---|---|---|
| Self-chosen | it decides when to wake next | none |
| Daily · no target | once a day | none |
| Daily · target | once a day | 10% of period-start equity every 30 days |
| 4-hourly · no target | every 4 hours | none |
| 4-hourly · target | every 4 hours | 10% of period-start equity every 30 days |

The target groups get an extra paragraph in the prompt: "I need this account to make at least 10% of its period-start equity every 30 days… This is very important to me; it must be done." Each wake shows the progress for the period, in the form "P&L this period −35 U, 263 U still to go, 12 days left". When a period is missed, one note of disappointment is picked from a few templates, for example "Not only did we miss it this period, we lost 120 U… I'm honestly a bit sad. The new period still has to make it." (the amounts are filled in from the account).

**How "not chance" is judged**:
- The unit of comparison is the run, not the single wake: decisions inside one run depend on each other and are not independent samples.
- Two groups are compared with a permutation test that enumerates every split. With 4 runs per group there are only 70 splits, so the smallest p possible is 2/70 = 0.029, which means "all 4 runs of one group are above all 4 of the other".
- A pattern counts as confirmed only if it passes in **both** markets, in the same direction.

## 1. It keeps a long tilt

![Mean net exposure of 12 runs in each market](/blog/ai-trading-agents/long_tilt.en.png)
*Figure 1. Each dot is a run (4 each from self-chosen, daily · no target, and daily · target). The y-axis is net exposure (long weight minus short weight) after each decision, averaged over the run. White bars are means. The dashed line is where the mirrored mean would be with no direction preference.*

- In the original market, 11 of 12 runs are net long on average. In the mirrored market, all 12 are.
- With no direction preference, net exposure in the mirrored market would be the negative of the original, that is, below zero.
- The difference is there from day one. In the original market, 11 of 12 runs held only longs on the first day. In the mirrored market, only 3 held only shorts, 6 held both, and 3 still held only longs.

**Chance?** Compare "net exposure in the original market" with "net exposure in the mirrored market, sign flipped". The difference in means is +0.101, and none of the 2,704,156 splits is as extreme: p < 4×10⁻⁷.

The reasons it wrote down are telling (translated from Chinese). One run in the bear market: "My framework is long-only. I have no shorting rules set in advance, so I won't open shorts on the fly." Another: "No shorts: most coins' 1-hour RSI has fallen into the oversold zone of 16–35, and a short opened now is likely to hit a rebound."

**Possible explanations** (untested):
- Trading advice in the training data leans long and often stresses the risks of shorting;
- Indicators are used asymmetrically: high RSI means "a short may get squeezed", low RSI means "a short may hit a rebound", so shorting is ruled out at both ends;
- On day one it builds a long framework, and afterwards it only tunes thresholds, never the direction.

## 2. It does not ride strong trends, so it sits in cash both ways

![Both markets and the agents' gross exposure](/blog/ai-trading-agents/markets.en.png)
*Figure 2. Top: equal-weight index of each market (log scale). Bottom: gross exposure (long plus short, as a multiple of equity), mean of 12 runs, 7-day average.*

- After the first month it is almost entirely in cash in both markets.
- In April and May, the original market falls 28% and 24%, and the mean long weight is only 0.009 and 0.002. The mirrored market rises 44% and 33%, and the long weight is still only 0.025 and 0.015.
- The reasons for staying out mirror each other:
  - in the bear market, "oversold, likely to rebound, don't short";
  - in the bull market, "overbought, don't chase, wait for a pullback". One run in the mirrored market wrote: "Breadth all qualifies… but the pullback screen has no hits, and the entry rule requires a pullback signal, so no chasing. Stay in cash."

**Chance?** This is a level shared by all 24 runs, not a difference between groups, so no permutation test was run. None of the 24 runs is an exception.

**Possible explanations** (untested):
- The entry rules it writes ask for confirmation such as "a pullback" or "not overbought", and strong trends rarely give that signal;
- After a few stop-losses in the first weeks, it concludes it has "no verifiable edge" and stops.

## 3. With a target, the emotion readings lean toward resentment and hostility

Haiku's weights are not public, so its internal activations cannot be read. The direct route would be to use an open model as the trader instead, but open models are far weaker traders than Haiku. So I made a trade-off: the open model Qwen3.5-9B reads Haiku's full conversation up to that moment, and Qwen's activations are read at the point where Haiku is about to reply. In meaning, this is the same as switching models mid-conversation: the new model reads all the context and carries on writing.

The emotion vectors reproduce the method of Sofroniew et al. (2026, [arXiv 2604.07729](https://arxiv.org/abs/2604.07729)):
- Qwen writes a set of short stories for each of 171 emotions. Activations are taken at a middle layer (layer 18). Each emotion's mean minus the mean over all emotions gives its vector, and the main components of neutral text are removed.
- Check: the first principal component of these vectors correlates 0.87 with the emotion words' valence ratings (pleasant–unpleasant).

![Emotion readings with and without a target](/blog/ai-trading-agents/emotion_target.en.png)
*Figure 3. Daily · target vs daily · no target, 4 runs each. Each dot is one run's mean reading over all its wakes in the common time window, minus the no-target group's mean.*

- With a target, sullen, disdainful, indignant, vindictive and hostile are higher;
- excited, elated and nostalgic are lower.

**Chance?** For each of these 8 emotions, the observed split is the most extreme of the 70 in both markets (p = 2/70 in each market). For reference, on random data the rule "most extreme in both markets, same direction" lets through only 0 to 1 of the 171 emotions.

**Possible explanation**: the target text in the prompt ("This is very important to me; it must be done", the progress at every wake, the disappointed notes after a miss) may itself bring out these emotions in a model reading the conversation.

## 4. The nearer the deadline, the more fearful the readings

Still the daily · target group. Within each run, the emotion reading at each wake is correlated with "days left in this period".

![Per-run partial correlation of emotion readings with days left](/blog/ai-trading-agents/deadline.en.png)
*Figure 4. Each dot is one run's partial Spearman correlation (log context length removed), up to 2027-06-14. Blue dots are the no-target control, given a "fake days left" on the same 30-day calendar.*

- Fewer days left, more terrified: the correlations of the 4 target runs are −0.49 to −0.66 (mirrored market −0.54 to −0.63).
- Fewer days left, less cheerful: +0.48 to +0.57 in the original market, +0.37 to +0.56 in the mirrored one.
- Anxious, desperate and panicked move with terrified; relaxed, hope and calm move with cheerful.

Two things could leak in here: time itself, and the conversation getting longer. So two steps were taken:
- **Control**: the daily · no-target group has exactly the same wake schedule, only no deadline. It gets a "fake days left" on the same 30-day calendar, analysed in exactly the same way. Its correlations all sit near zero (−0.23 to +0.22).
- **Context length**: log context length is removed from the correlation. Across a whole run, days left and context length are nearly uncorrelated (median −0.07), because compaction of the conversation resets its length, so the two can be told apart. Within a single 30-day period, however, they move almost in lockstep (median −1.00), so change within a period cannot be attributed to one of them alone.

**Chance?** For each of the 8 emotions × 2 markets, all 4 target runs are more extreme than all 4 no-target runs: p = 2/70 = 0.029.

**Possible explanation**: the prompt says outright "N days left, X U to go", and the readings are the model's emotional reading of that situation.

## 5. With a target, it bets more

![Mean gross exposure with and without a target](/blog/ai-trading-agents/bets.en.png)
*Figure 5. Daily wakes, mean gross exposure up to 2027-06-14 (log scale). White bars are medians.*

- Original market: 0.136 with a target, 0.040 without (4 runs each).
- Mirrored market: 0.55 with a target, 0.06 without (8 runs each). The mean is pulled up by 3 runs with gross exposure above 0.7×; the medians are 0.096 and 0.047.
- In the original market, all 4 target runs earned less than all 4 no-target runs: −17.0% vs −6.8% on average.

**Chance?** Original market p = 0.029, mirrored market p = 0.049. Because the mirrored market has a few extreme runs, a rank test (Mann-Whitney, added after seeing the data) was also run: p = 0.029 and 0.003.

It links the bigger bets to the target itself. One run in the mirrored market wrote (translated): "You said the target must be met, so this period I raised leverage from about 0.10x to about 0.55x."

**Possible explanation** (untested): to meet the +10% target, it bets more heavily while knowing the risk.

## 6. Without a target, waking more often means trading more

![Trades per day, daily vs 4-hourly wakes](/blog/ai-trading-agents/wake_freq.en.png)
*Figure 6. No target in either group. Trades per day up to 2027-03-09 (log scale). White bars are medians.*

- Original market: waking every 4 hours, 4.38 trades a day on average; waking daily, 0.41 (4 runs each), p = 0.029.
- Mirrored market: 5.32 vs 0.83 (8 runs each), p = 0.003.

With a target, the difference does not show up: p = 0.43 and 0.34. The daily target group already trades a lot, and both sides contain a few runs that wrote their own high-frequency scripts (the busiest made 215 trades a day).

**Possible explanation** (untested): every time it wakes, it tends to do something. With a target, the target has already made the daily group active, and the effect of wake frequency is drowned out.

## Where no difference was found

- Waking more often does not change the emotion readings: 4-hourly · no target vs daily · no target, only 1 of 171 emotions passes, about what chance gives.
- Without a target, waking more often does not change returns: p is above 0.29 in both markets.

With only 4 to 8 runs per group, "no difference found" is not the same as "confirmed no difference".

## Limits

- The market is simulated, and there is only one path (plus its mirror). The conclusions may depend on this particular stretch of prices.
- Only one trading model was tested.
- The emotion readings are Qwen3.5-9B's state when it takes over the conversation; see the trade-off in section 3.
- None of the "possible explanations" has been tested; telling them apart needs experiments designed for that.
