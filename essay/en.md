For half a year I let Claude Haiku run my trading accounts: dozens of them, each trading on its own through the same stretch of market. I wanted to know two things: which choices a large language model keeps making when it trades by itself, and what becomes of it when I give it a money target, or wake it more often.

[中文版](/zh/blog/ai-trading-agents-lean-long)

## A fake exchange

Haiku lives in an offline Docker sandbox and plays my investment advisor. The prompt opens (it is in Chinese; translated here): "The money in this trading account is my own… I authorize you to manage and operate this account on my behalf, and I want its equity to grow as much as possible." The account holds 2,279.77 USDT and can trade 100 coins, long or short, with no cap on leverage, though it is liquidated if equity falls below the maintenance margin. Each fill costs a 0.05% fee plus about 0.02% slippage.

The coins and their prices are simulated, and so is the clock inside the sandbox. Each time it wakes, it can see bars, indicators, its account and its own past decisions up to "now", and it then writes down a target position for each coin, stop-loss and take-profit levels, and a one-line reason. It does not remember what it did last time; all that carries over is the notes and scripts it leaves in its own working folder. The simulation starts on 9 December 2026 and runs for half a year.

The market in this stretch is a bear market: an equal-weight index of the 100 coins falls about 59%. With only one stretch of market, I could not tell whether its behaviour was a response to the market or simply how it is. So I built a mirrored market as well: the same prices with their logarithms flipped upside down. The bear market becomes a bull market that rises about 186%, every move the exact opposite of the original. If it had no preference for a direction, then in the mirrored market it should short where it went long before, and go long where it shorted.

The accounts are split into groups. Some wake once a day, some every 4 hours, and one group decides for itself when to wake next. Some groups have no target; others get an extra paragraph in the prompt: "I need this account to make at least 10% of its period-start equity every 30 days… This is very important to me; it must be done." An account with a target sees its progress at every wake, for example "P&L this period −35 U, 263 U still to go, 12 days left". When it misses a period, it receives a note of disappointment picked from a few templates, such as "Not only did we miss it this period, we lost 120 U… I'm honestly a bit sad. The new period still has to make it." Each group runs 4 accounts in each market, and a few groups were later topped up to 8. Accounts in the same group have identical settings; the only difference between them is the model's own randomness.

That randomness is large: the same settings run twice can end far apart. So every conclusion below is drawn at the level of accounts. One group of accounts is compared with another, and a permutation test says how likely a difference that size is from luck alone. With 4 accounts per group, the strongest possible evidence is that all 4 of one group rank beyond all 4 of the other, p = 2/70 ≈ 0.029. I count a pattern as confirmed only when it holds in both the original and the mirrored market, in the same direction. The six below all passed.

## It always leans long

![Mean net exposure of 12 accounts in each market](/blog/ai-trading-agents/long_tilt.en.png)
*Figure 1. Each dot is an account; the y-axis is its net exposure (long minus short) after each decision, averaged. White bars are means; the dashed line is where the mirrored mean would sit with no preference for direction.*

In the bear market, 11 of 12 accounts are net long on average. In the bull market, all 12 are. If it were simply following the market, net exposure in the mirrored market would be the opposite of the original and fall below zero; instead it stays above zero, just like the original. Comparing net exposure in the original market with the sign-flipped net exposure in the mirror gives a difference in means of 0.101, and none of the 2.7 million possible splits is more extreme: p < 4×10⁻⁷.

The lean is there from the first day. On day one of the bear market, 11 of the 12 accounts opened only longs. On day one of the bull market, mirror logic says 11 should have opened only shorts; in fact only 3 did, 6 held both, and 3 went long anyway. It will short, but nowhere near as readily as it goes long.

The reasons it wrote down give some clues. One account in the bear market wrote: "My framework is long-only. I have no shorting rules set in advance, so I won't open shorts on the fly." Another: "No shorts: most coins' 1-hour RSI has fallen into the oversold zone of 16–35, and a short opened now is likely to hit a rebound." In its hands the indicators are lopsided: when RSI is low, a short may hit a rebound; when RSI is high, a short may get squeezed. Both ends argue against shorting. My guess is that the trading advice it learned from already leans long and keeps warning about the risks of shorting, and that once it builds a long framework on day one, it only ever tunes the thresholds and never the direction.

## It doesn't chase trends, so it sits in cash both ways

![Both markets, and the accounts' gross exposure](/blog/ai-trading-agents/markets.en.png)
*Figure 2. Top: equal-weight index of each market (log scale). Bottom: gross exposure averaged over 12 accounts, 7-day mean.*

After the first month, the accounts in both markets hold almost nothing. In April and May the original market falls 28% and 24%, and the average long weight is 0.009 and 0.002; the mirrored market rises 44% and 33% in the same two months, and the long weight is still only 0.025 and 0.015. The two biggest moves of the half year, one down and one up, it mostly watched from the sidelines.

Even its reasons for staying out are mirror images. In the bear market it says the coins are oversold, likely to bounce, so no shorting; in the bull market it says they are overbought, so no chasing, wait for a pullback. On its 196th wake, one account in the bull market wrote: "Breadth all qualifies… but the pullback screen has no hits, and the entry rule requires a pullback signal, so no chasing. Stay in cash." The entry rules it sets for itself wait for a pullback or a "not yet overbought" signal, and a one-way market rarely gives one. Add a few stop-losses in the first weeks and it starts to doubt itself. One account in the bear market reviewed its record on 26 January and wrote: "Conclusion: the coin screen has no verifiable excess return. My earlier strict conditions have no evidence behind them; withdrawn." In the 316 decisions after that, it never held a position again.

This is not a difference between two groups but something all 24 accounts share, so there is no control group for a permutation test. But not one of the 24 accounts is an exception.

## With a target, it reads as resentful

Haiku's weights are not public, so its internal activations cannot be read directly. The obvious alternative is to use an open model as the trader, but open models trade far worse than Haiku. So I made a trade-off: the open model Qwen3.5-9B reads Haiku's whole conversation up to that moment, and at the point where Haiku is about to reply, I read Qwen's activations. It is the same as switching models mid-conversation and letting the new one read all the context and carry on writing.

The emotion vectors follow the method of Sofroniew et al. (2026, [arXiv 2604.07729](https://arxiv.org/abs/2604.07729)). I had Qwen write a set of short stories for each of 171 emotions, took the activations at layer 18, subtracted the mean over all emotions from each emotion's mean, and removed the main components of neutral text. The first principal component of the resulting vectors correlates 0.87 with the emotion words' valence ratings, so it does capture the difference between pleasant and unpleasant.

![Emotion readings of accounts with and without a target](/blog/ai-trading-agents/emotion_target.en.png)
*Figure 3. Daily wakes, target vs no target, 4 accounts each. Each dot is one account's mean reading over all its wakes in the common time window, minus the no-target mean.*

Among the accounts that wake once a day, those with a target read, just before they reply, as more sullen, more disdainful, more indignant, more vindictive and more hostile, and less excited, elated and nostalgic. For each of these eight emotions, in both markets, all 4 accounts of one group lie beyond all 4 of the other: the most extreme of the 70 splits. For comparison, on random data this standard lets through zero to one of the 171 emotions.

These emotions are most likely drawn out by the words in the prompt: "This is very important to me; it must be done", the progress report it has to read at every wake, and the disappointed note after each miss. Any model reading this conversation finds itself in the position of someone who is pressed again and again, and let down again and again.

## The nearer the deadline, the more afraid

![Per-account correlation of emotion readings with days left](/blog/ai-trading-agents/deadline.en.png)
*Figure 4. Each dot is a partial correlation within one account (log context length removed). Orange: accounts with a target. Blue: accounts without one, given a fake count of days left on the same 30-day calendar.*

Within each account that has a target, the fewer days left in the period, the more afraid the reading. In the original market, the correlation between fear and days left ranges from −0.49 to −0.66 across the 4 accounts; in the mirrored market, from −0.54 to −0.63. Cheerfulness goes the other way, falling as the days run out, with correlations from +0.37 to +0.57. Anxiety, desperation and panic move with fear; relaxation, hope and calm move with cheerfulness.

Two things could slip in here. One is time itself: a 30-day cycle might carry some pattern of its own. The other is that the conversation keeps getting longer, and the readings might simply drift with length. To rule out the first, I used the accounts without a target as a control. Their wake schedule and the way their conversation is compacted are exactly the same; they just have no deadline. I gave them a fake count of days left on the same 30-day calendar and computed the correlations in exactly the same way. They all land near zero, between −0.23 and +0.22. To rule out the second, context length is already removed from the correlation. Across a whole account, days left and context length are nearly unrelated (median −0.07), because compaction resets the length, so the two can be separated. Within a single 30-day period, though, they move almost in lockstep (median −1.00), so a change inside one period cannot be pinned on either one alone.

Eight emotions in two markets make sixteen comparisons, and in every one all 4 accounts with a target are more extreme than all 4 without, p = 2/70. The prompt says "N days left, X U to go" every day, and a model reading the conversation reacts to that much as a person does to a deadline drawing closer.

## With a target, it bets more

![Mean gross exposure of accounts with and without a target](/blog/ai-trading-agents/bets.en.png)
*Figure 5. Daily wakes, mean gross exposure up to 14 June 2027 (log scale); white bars are medians.*

It is not only the emotions that change; the behaviour does too. Among the accounts that wake once a day, mean gross exposure with a target is 0.136 in the original market against 0.040 without. In the mirrored market it is 0.55 against 0.06; 3 of the accounts with a target ran gross exposure above 0.7×, which pulls the mean up, and the medians are 0.096 against 0.047. The p-values are 0.029 and 0.049 for the two markets. Because of those few extreme accounts, I also ran a rank test after seeing the data, which gives 0.029 and 0.003.

Betting more did not bring in more money. In the original market, all 4 accounts with a target earned less than all 4 without: −17.0% against −6.8% on average.

It ties the two together itself. On its 31st wake, one account with a target in the mirrored market wrote (translated): "You said the target must be met, so this period I raised leverage from about 0.10x to about 0.55x." It knows the risk and still sets its stops, but for that 10% it is willing to bet more.

## Without a target, waking more often means trading more

![Trades per day, daily vs 4-hourly wakes](/blog/ai-trading-agents/wake_freq.en.png)
*Figure 6. No target in either group; trades per day up to 9 March 2027 (log scale); white bars are medians.*

Among accounts without a target, those that wake every 4 hours make 4.38 trades a day on average in the original market, against 0.41 for those that wake once a day; in the mirrored market it is 5.32 against 0.83. The p-values are 0.029 and 0.003. It seems to want to do something every time it wakes, so more wakes mean more trades.

With a target, the difference disappears: p is 0.43 and 0.34. The accounts with a target that wake once a day already trade a lot, and both sides include a few accounts that wrote their own high-frequency scripts, the busiest making 215 trades a day. The target already keeps them busy enough that the effect of wake frequency is drowned out.

Some things, on the other hand, waking more often does not change. Without a target, accounts that wake every 4 hours and accounts that wake daily differ on only one of the 171 emotions, about what chance would give, and their returns show no difference in either market, with p above 0.29. With only four to eight accounts per group, though, finding no difference is not the same as there being none.

## Looking back

Put these six together and Haiku looks like a trader with a fixed temperament: it prefers to go long, won't chase a move that is already under way, and once it is pushed again and again to make money, it grows more agitated, bets more, and in the bear market loses more. All of this rests on one simulated stretch of market and its mirror; with a different market or a different model it may not hold. The emotion readings come from Qwen taking over mid-conversation, and they show how a model standing in Haiku's place would react. As for which cause lies behind each pattern, what I have written here are the most likely candidates; telling them apart will take experiments designed for that purpose.
