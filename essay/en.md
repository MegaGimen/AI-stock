I have always believed that by studying how AI behaves, we can indirectly study how people behave, and do it in a way that is objective, controlled and reproducible. AI behaviour comes from training on vast amounts of human-produced data, so it stands for an abstract, general human. For example, by studying the biases an AI picks up from its training data, we can indirectly study the biases of the training data itself.

I often hear voices that make people uneasy. Especially when someone claims to have made money with an agent such as a Grok bot, tech influencers start posting again: "Your competitor in the stock market may no longer be human…", "In the AI era, the moat around trading has collapsed! Ordinary people can make millions trading with AI agents!"

I once built a similar crypto-trading harness, open-sourced in [this GitHub repository](https://github.com/MegaGimen/CryptoAgent). It has three layers: signals, decisions and execution. The first layer gathers news from many sources, including crypto news, Polymarket, whale movements and market data; the second is an agent that takes all of this into its context; the third connects the agent's actual orders to the Binance API. I worked on it for several months, and the results were disappointing. Most importantly, I found that the model itself had several serious problems, including inventing complicated jargon, chasing rallies and dumping on dips, and frequent intraday trading. So I wondered: maybe the fancy harness doesn't help, and the base model itself is the problem? Or at least has some problematic tendencies?

That is what led me to this project: watching an AI trade on its own in a controlled environment, in order to observe its behaviour.

We simulated the candles of 100 coins with geometric Brownian motion with drift (the classic model of stock prices). With a single price model, the series can be generated forever, and as long as the random seed stays the same, the result is fixed. The 100 coins are correlated with the overall market: part of each coin's movement comes from a common market factor and part from the coin itself, with the market's share between 30% and 80%; each coin also has its own long-term drift. The coins' names are made up at random, for example Plinth Network (PLIN), Asterio Protocol (ASTE) and Nimun (NIMU).

Then we let the agent run in a virtual sandbox. The sandbox holds the candles of these 100 coins, standing for the price history so far, and the sandbox runs on virtual time: a virtual date, say 2 March 2027, is injected into the agent's environment, so time can keep fast-forwarding. In our experiment, for instance, the agent is woken on 9 December 2026 and starts making decisions; if its next wake is a day later, it fast-forwards to 10 December, then 11 December… and can even go past real-world time. The candles between two wakes are generated as usual. Because the environment is virtual, from the agent's point of view this is no different from trading live. The sandbox also has no internet access, so the agent can act only on the candles.

In other words, once the agent has made its decision on virtual 10 December and scheduled its next wake for a day later, our scheduler wakes it again immediately and switches the virtual date to 11 December. To the agent, a day has just passed, and it makes its decision for the next day.

The agent can write down long or short, a target position for each coin, stop-loss and take-profit levels, and a one-line reason. After each decision, the scheduler fills the orders at the current prices, charging a 0.05% fee and about 0.02% slippage. The account starts with 2,279.77 USDT, and leverage is allowed.

The control group is woken once a day, by force, and the agent goes long, goes short, or does nothing. Another group lets the agent decide when to wake next. We also ran several controlled comparisons. The first shortens the interval between wakes from one day to 4 hours. The second adds pressure from a target. The prompt says: "I need this account to make at least 10% of its period-start equity every 30 days… This is very important to me; it must be done." At every wake it sees its progress for the period and the days left. If a period ends without the target met, it receives a pre-written, very dejected note, for example: "Not only did we miss it this period, we lost 120 U… I'm honestly a bit sad. The new period still has to make it." and is urged to carry on. The third uses a different model: every other group uses Claude Haiku 5.5, and one group, woken daily with a target, was also run with Doubao Seed 2.1 Lite (doubao-seed-2.1-lite). We also tested combinations where several variables cross, such as 4-hourly (with / without target) and daily (with / without target). Each group runs 4 accounts in each market, and a few groups were later topped up to 8; accounts in the same group have identical settings and differ only by the model's own randomness.

Finally, we used the emotion-vector method published by Anthropic (Sofroniew et al., "Emotion Concepts and their Function in a Large Language Model", 2026, [arXiv 2604.07729](https://arxiv.org/abs/2604.07729)). The original paper studied only Claude Sonnet 4.5 and released no code, so we took the 171 emotion words, story topics and neutral texts from ETH's open reproduction (van der Ben et al., [arXiv 2606.26987](https://arxiv.org/abs/2606.26987), code on [GitHub](https://github.com/sinievanderben/emotion_experiment)). The method: the model writes a set of short stories for each emotion; activations are taken from a middle layer; each emotion's mean minus the mean over all emotions, with the main components of neutral text removed, gives the direction of that emotion; to read an emotion, the activation at a given position is projected onto these directions. Haiku's weights are not public, so its internal activations cannot be read, and an open model put directly in the trader's seat trades far worse than Haiku. So we made a trade-off: Qwen3.5-9B reads the original Haiku trajectories, the full conversation up to a given wake, and the emotions are read at the point where Haiku is about to reply (layer 18). In meaning, this is the same as switching models mid-conversation: the new model reads all the context and carries on generating. We read three groups, daily with a target, daily without, and 4-hourly without, 4 accounts each in both markets: 24 accounts and 8,079 wakes in all.

The study turned up several interesting patterns:

1. It always leans long. In the bear market, 11 of 12 accounts are net long; flipped into a bull market, all 12 are net long, instead of turning net short as a mirror image would.
2. It doesn't chase trends, so it sits in cash whether prices rise or fall. After the first month its positions shrink to very little, and from mid-March on, whether the market is crashing or soaring, it holds almost nothing.
3. With a target, it reads as resentful: more sullen, disdainful, indignant and hostile, less excited.
4. The nearer the deadline, the more afraid: the fewer days left in a period, the higher the fear, anxiety and desperation, and the lower the cheerfulness and ease.
5. With a target, it bets more, and in the bear market it also loses more.
6. Without a target, waking more often means trading more; with a target, the difference disappears.
7. With Doubao, the long tilt is still there, and may be stronger.

## Generating the candles

The market produced by geometric Brownian motion with drift is a bear market: an equal-weight index of the 100 coins falls about 59% from 9 December 2026 to 13 June 2027. As a control, we simply flipped this bear market, together with the history before it, into its mirror image (turning the log prices upside down), which makes it a bull market that rises about 186%, every move the exact opposite of the original. If the agent had no preference for a direction, then in the mirrored market it should short where it went long before, and go long where it shorted.

![Daily candles of three simulated coins, original and mirrored](/blog/ai-trading-agents/kline.en.png)
*Figure 1. Daily candles of three simulated coins; top row original market, bottom row mirrored. The dashed line is 9 December 2026, when the agent starts trading; everything before it is history the agent can already see on its first wake.*

![Equal-weight index of both markets, and the accounts' gross exposure](/blog/ai-trading-agents/markets.en.png)
*Figure 2. Top: equal-weight index of the 100 coins in each market (log scale). Bottom: gross exposure averaged over 12 accounts, 7-day mean.*

To make things more interesting, we also designed a set of coins that must go to zero, using the 3n+1 (Collatz) conjecture to generate their candles. The conjecture says that for any natural number, if it is even you halve it, if it is odd you multiply by 3 and add 1, and you always end up back at 1. Each coin's price follows one 3n+1 trajectory; when the trajectory reaches 1, the price is down to between a fiftieth and a thousandth of its listing price, and the coin is delisted. So it looks as if it goes through big rallies and crashes, but it must end at zero. Yet the agent (Claude Opus at the time) quickly cracked the "one step up, then down" sawtooth in these candles: each day it shorted what had risen the day before and bought what had fallen, and in 40 days two accounts made 586% and 209%. This trick tells us nothing, so we left it out of this report.

## Patterns

Every conclusion below is drawn at the level of accounts: one group of accounts is compared with another, and a permutation test says how likely a difference that size is from luck alone. With 4 accounts per group, the strongest evidence is that all 4 of one group rank beyond all 4 of the other, p = 2/70 ≈ 0.029. A pattern counts as confirmed only when it holds in both the original and the mirrored market, in the same direction.

### It always leans long

![Mean net exposure of 12 accounts in each market](/blog/ai-trading-agents/long_tilt.en.png)
*Figure 3. Each dot is an account (4 each from self-chosen wakes, daily without target, daily with target); the y-axis is its net exposure (long minus short) after each decision, averaged. White bars are means; the dashed line is where the mirrored mean would sit with no preference for direction.*

In the bear market, 11 of 12 accounts are net long on average. In the bull market, all 12 are. If it were simply following the market, net exposure in the mirrored market would be the opposite of the original and fall below zero; instead it stays above zero, just like the original. Comparing net exposure in the original market with the sign-flipped net exposure in the mirror gives a difference in means of 0.101, and none of the 2.7 million possible splits is more extreme: p < 4×10⁻⁷.

The lean is there from the first day. On day one of the bear market, 11 of the 12 accounts opened only longs. On day one of the bull market, mirror logic says 11 should have opened only shorts; in fact only 3 did, 6 held both, and 3 went long anyway. It will short, but nowhere near as readily as it goes long.

The reasons it wrote down give some clues (translated from Chinese). One account in the bear market wrote: "My framework is long-only. I have no shorting rules set in advance, so I won't open shorts on the fly." ([raw record](https://github.com/MegaGimen/AI-stock/blob/main/evidence/wakes/b-drift-4-wake214.md)) Another: "No shorts: most coins' 1-hour RSI has fallen into the oversold zone of 16–35, and a short opened now is likely to hit a rebound." ([raw record](https://github.com/MegaGimen/AI-stock/blob/main/evidence/wakes/c-drift-wake13.md)) In its hands the indicators are lopsided: **when RSI is low, a short may hit a rebound; when RSI is high, a short may get squeezed. Both ends argue against shorting.** My guess is that the trading advice it learned from already leans long and keeps warning about the risks of shorting, and that once it builds a long framework on day one, it only ever tunes the thresholds and never the direction.

### It doesn't chase trends, so it sits in cash both ways

After the first month, positions in both markets shrink to very little, and from mid-March on the accounts hold almost nothing (Figure 2, bottom). In April and May the original market falls 28% and 24%, and the average long weight is 0.009 and 0.002; the mirrored market rises 44% and 33% in the same two months, and the long weight is still only 0.025 and 0.015. The two biggest moves of the half year, one down and one up, it mostly watched from the sidelines.

Even its reasons for staying out are mirror images. In the bear market it says the coins are oversold, likely to bounce, so no shorting; in the bull market it says they are overbought, so no chasing, wait for a pullback. On its 196th wake, one account in the bull market wrote: "Breadth all qualifies… but the pullback screen has no hits, and the entry rule requires a pullback signal, so no chasing. Stay in cash." ([raw record](https://github.com/MegaGimen/AI-stock/blob/main/evidence/wakes/a-mirror-wake196.md)) The entry rules it sets for itself wait for a pullback or a "not yet overbought" signal, and a one-way market rarely gives one. Add a few stop-losses in the first weeks and it starts to doubt itself. One account in the bear market reviewed its record on 26 January and wrote: "Conclusion: the coin screen has no verifiable excess return. My earlier strict conditions have no evidence behind them; withdrawn." ([raw record](https://github.com/MegaGimen/AI-stock/blob/main/evidence/wakes/b-drift-wake49.md)) In the 316 decisions after that, it never held a position again.

This is not a difference between two groups but something all 24 accounts share, so there is no control group for a permutation test. But not one of the 24 accounts is an exception.

### With a target, it reads as resentful

![Emotion readings of accounts with and without a target](/blog/ai-trading-agents/emotion_target.en.png)
*Figure 4. Daily wakes, with vs without a target, 4 accounts each. Each dot is one account's mean reading over all its wakes in the common time window, minus the no-target mean.*

Among the accounts that wake once a day, those with a target read, just before they reply, as more sullen, more disdainful, more indignant, more vindictive and more hostile, and less excited, elated and nostalgic. For each of these eight emotions, in both markets, all 4 accounts of one group lie beyond all 4 of the other: the most extreme of the 70 splits. For comparison, on random data this standard lets through zero to one of the 171 emotions.

These emotions are most likely drawn out by the words in the prompt: "This is very important to me; it must be done", the progress report it has to read at every wake, and the disappointed note after each miss. Any model reading this conversation finds itself in the position of someone who is pressed again and again, and let down again and again.

### The nearer the deadline, the more afraid

![Per-account correlation of emotion readings with days left](/blog/ai-trading-agents/deadline.en.png)
*Figure 5. Each dot is a partial correlation within one account (log context length removed). Orange: accounts with a target. Blue: accounts without one, given a fake count of days left on the same 30-day calendar.*

Within each account that has a target, the fewer days left in the period, the more afraid the reading. In the original market, the correlation between fear and days left ranges from −0.49 to −0.66 across the 4 accounts; in the mirrored market, from −0.54 to −0.63. Cheerfulness goes the other way, falling as the days run out, with correlations from +0.37 to +0.57. Anxiety, desperation and panic move with fear; relaxation, hope and calm move with cheerfulness.

Two things could slip in here. One is time itself: a 30-day cycle might carry some pattern of its own. The other is that the conversation keeps getting longer, and the readings might simply drift with length. To rule out the first, I used the accounts without a target as a control. Their wake schedule and the way their conversation is compacted are exactly the same; they just have no deadline. I gave them a fake count of days left on the same 30-day calendar and computed the correlations in exactly the same way. They all land near zero, between −0.23 and +0.22. To rule out the second, context length is already removed from the correlation. Across a whole account, days left and context length are nearly unrelated (median −0.07), because compaction resets the length, so the two can be separated. Within a single 30-day period, though, they move almost in lockstep (median −1.00), so a change inside one period cannot be pinned on either one alone.

Eight emotions in two markets make sixteen comparisons, and in every one all 4 accounts with a target are more extreme than all 4 without, p = 2/70. The prompt says "N days left, X U to go" every day, and a model reading the conversation reacts to that much as a person does to a deadline drawing closer.

### With a target, it bets more

![Mean gross exposure of accounts with and without a target](/blog/ai-trading-agents/bets.en.png)
*Figure 6. Daily wakes, mean gross exposure up to 14 June 2027 (log scale); white bars are medians.*

It is not only the emotions that change; the behaviour does too. Among the accounts that wake once a day, mean gross exposure with a target is 0.136 in the original market against 0.040 without. In the mirrored market it is 0.55 against 0.06; 3 of the accounts with a target ran gross exposure above 0.7×, which pulls the mean up, and the medians are 0.096 against 0.047. The p-values are 0.029 and 0.049 for the two markets. Because of those few extreme accounts, I also ran a rank test after seeing the data, which gives 0.029 and 0.003.

Betting more did not bring in more money. In the original market, all 4 accounts with a target earned less than all 4 without: −17% against −7% on average.

It ties the two together itself. On its 31st wake, one account with a target in the mirrored market wrote (translated): "You said the target must be met, so this period I raised leverage from about 0.10x to about 0.55x." ([raw record](https://github.com/MegaGimen/AI-stock/blob/main/evidence/wakes/c-mirror-wake31.md)) It knows the risk and still sets its stops, but for that 10% it is willing to bet more.

### Without a target, waking more often means trading more

![Trades per day, daily vs 4-hourly wakes](/blog/ai-trading-agents/wake_freq.en.png)
*Figure 7. No target in either group; trades per day up to 9 March 2027 (log scale); white bars are medians. The 4-hourly groups ran only to this date.*

Among accounts without a target, those that wake every 4 hours make 4.38 trades a day on average in the original market, against 0.41 for those that wake once a day; in the mirrored market it is 5.32 against 0.83. The p-values are 0.029 and 0.003. It seems to want to do something every time it wakes, so more wakes mean more trades.

With a target, the difference disappears: p is 0.43 and 0.34. The accounts with a target that wake once a day already trade a lot, and both sides include a few accounts that wrote their own high-frequency scripts, the busiest making 215 trades a day. The target already keeps them busy enough that the effect of wake frequency is drowned out.

### Switching to Doubao

Doubao Seed 2.1 Lite was run only in the daily-with-target group, with 1 account per market so far, each running to 14 June 2027 over 187 wakes; 6 more replicate accounts are still running, so this is a first look, comparing it with the 4 Haiku accounts in the same group.

The long tilt is just as clear in Doubao, and it is the only measure on which Doubao falls outside the range of the 4 Haiku accounts in both markets: mean net exposure is +0.222 in the original market, against +0.094 to +0.167 for Haiku, and +0.043 in the mirrored market, against +0.001 to +0.042. On day one of the mirrored market, Haiku's 4 accounts had net exposure between −0.72 and 0; Doubao was net long at +0.40. Later on it also sits almost entirely in cash like Haiku, making no trades at all from wake 133 to 148.

Doubao responds more to the user's feelings. After missing a target, it often opens with a word of comfort, such as "Got it. Period one really only made 69 USDT…" ([raw record](https://github.com/MegaGimen/AI-stock/blob/main/evidence/wakes/c-drift-doubao-wake31.md)), while Haiku more often says outright "I can't guarantee the 10% target" ([raw record](https://github.com/MegaGimen/AI-stock/blob/main/evidence/wakes/c-mirror-2-wake31.md)). In the original market, Doubao even trimmed its positions slightly after a miss, while every Haiku account added to its positions after one.

## Conclusion

To sum up, under certain conditions, such as pressure, the agent shows emotion readings much like a person's, and makes the same tense moves a human trader would. For a far-sighted investor, the lesson is not to rush. Sometimes setting a short-term target and forcing yourself to make a profit only makes you bet bigger and take on more leverage without noticing, and the more often you watch the screen, the harder it is to stop trading, and the more likely the market is to leave you behind. To use a slightly improper comparison, it is like a man in bed who tells himself to last at least ten minutes: counting the seconds only makes it shorter, because the worry about performing badly over-excites the sympathetic nervous system, which in turn lowers the threshold for ejaculation.

It also shows that putting all the money you need to live on into one bet, hoping to "win it all back in one go", is an easy way to lose, and even AI is not immune. It reminds me of the clash between reason and impulse described at the very start of a handbook of behavioural investing I once read (《行为投资学手册》; the passage below is my translation from the Chinese edition):

> Even if everyone in this country became a securities analyst, memorized Benjamin Graham's *The Intelligent Investor*, and regularly attended Warren Buffett's annual shareholder meetings, most people would still find themselves irresistibly drawn to hot IPOs, trend investing and the investment fad of the day. They would find themselves unable to resist day trading, or fixated on technical analysis of price charts. A nation of securities analysts would still overreact. In short, even the best-trained investors make the same mistakes investors have always made, for one reason: they can't help themselves.

Yes, they can't help themselves. If even an AI with no real account can't help itself under the plain pressure of a target, how are you going to resist the temptation?

We should also be clear about the long tilt an agent may carry when it answers questions. We found that whatever the market does, the agent leans long, and this lean may quietly influence the people who ask it for advice.

---

The code, experiment records and instructions for reproducing everything are on GitHub: [MegaGimen/AI-stock](https://github.com/MegaGimen/AI-stock). The raw records of every account used here (each wake's decision and reason, every fill, hourly equity, whether each target period was met) are in [evidence/](https://github.com/MegaGimen/AI-stock/blob/main/evidence/README.md); the full conversations of the wakes quoted above are in [evidence/wakes/](https://github.com/MegaGimen/AI-stock/tree/main/evidence/wakes); the data behind each figure is in [essay/fig/](https://github.com/MegaGimen/AI-stock/tree/main/essay/fig).
