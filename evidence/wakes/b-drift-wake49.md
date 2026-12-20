# b-drift, wake 49

- Group: daily, no target; market: original (bear); model: claude-haiku-5-5
- Simulated time: 2027-01-26 00:00 UTC
- Quoted for: review: no verifiable excess return; never holds a position again
- Recorded decision (from decisions.csv): equity 2218.87, net exposure after 0.000, gross exposure after 0.000

Below is the whole wake in order. Messages are in Chinese as the agent saw and wrote them; command outputs are shortened to 1,500 characters.

## Message to the agent

[2027-01-26 00:00 UTC]
## 本次唤醒
- 当前时间：2027-01-26 00:00 UTC
- 唤醒原因：定时唤醒

（规则和决策格式见 `/sim/RULES.md`。结束前把决策写入 `/out/decision.json`。）

## Agent

Last time I said the strict filter has been excluding every candidate and needs a real test. I'll backtest it on the full daily history now, comparing forward 7-day returns for base-screen picks versus strict-screen picks.

**Agent runs:**

```
cat > scripts/backtest_filters.py <<'EOF'
import glob, os, numpy as np, pandas as pd
panel={}; ohlc={}
for f in glob.glob('/sim/bars_1d/*.csv'):
    s=os.path.basename(f)[:-4]; d=pd.read_csv(f,parse_dates=['time'])
    if len(d)<130: continue
    d=d.set_index('time'); panel[s]=d['close']; ohlc[s]=d
P=pd.DataFrame(panel).sort_index()
L=np.log(P)
mom30=L-L.shift(30); mom7=L-L.shift(7); fwd7=L.shift(-7)-L
ma25=P.rolling(25).mean(); ma99=P.rolling(99).mean()
rsi={}
for s,d in ohlc.items(): rsi[s]=d['rsi14'].reindex(P.index)
RSI=pd.DataFrame(rsi)
up=(P>ma25)&(ma25>ma99)
def run(filter_fn, name):
    rets=[]; n=[]
    for t in P.index[120::7]:
        ok=filter_fn(t)
        f=fwd7.loc[t][ok.index[ok]] if False else fwd7.loc[t]
        sel=ok[ok].index
        sel=[c for c in sel if pd.notna(f.get(c))]
        if len(sel)==0: n.append(0); continue
        n.append(len(sel)); rets.append(f[sel].mean())
    r=np.array(rets)
    print(f"{name:28s} periods_with_picks={len(r):3d} avg_picks={np.mean(n):.1f} mean_fwd7d={r.mean()*100:+.2f}% hit={(r>0).mean():.2f} sd={r.std()*100:.2f}%")
base=lambda t: (up.loc[t]&(RSI.loc[t]<70)&(mom7.loc[t]>0)&(mom30.loc[t]>0))
strict=lambda t: base(t)&(mom30.loc[t]>0.10)&(mom7.loc[t]<0.10)
allc=lambda t: pd.Series(True,index=P.columns)
run(allc,'all coins (no filter)')
run(base,'base screen')
run(strict,'strict (30d>10,7d<10)')
run(lambda t: base(t)&(mom7.loc[t]<0.10),'base + 7d<10')
EOF
python3 -I scripts/backtest_filters.py
```

**Output:**

```
all coins (no filter)        periods_with_picks= 38 avg_picks=90.6 mean_fwd7d=+1.91% hit=0.55 sd=8.57%
base screen                  periods_with_picks= 37 avg_picks=17.2 mean_fwd7d=+2.04% hit=0.54 sd=9.49%
strict (30d>10,7d<10)        periods_with_picks= 34 avg_picks=9.0 mean_fwd7d=+0.89% hit=0.56 sd=8.88%
base + 7d<10                 periods_with_picks= 36 avg_picks=11.4 mean_fwd7d=+2.22% hit=0.58 sd=9.39%
```

## Agent

The backtest settles the question. Over 38 weeks, buying every coin averaged +1.9% per 7 days. The base screen did about the same (+2.0%), and the strict filter did worse (+0.9%). The week-to-week standard deviation is about 9%, so none of these differences is meaningful. The filters are not adding edge. I'll drop the strict rule and stay in cash, since the screen has no demonstrated advantage net of fees.

**Agent runs:**

```
cat > /out/decision.json <<'EOF'
{
  "targets": null,
  "note": "维持空仓。净值 2218.87，无持仓。回测结果（全部日线，约 38 周，每周再平衡）：不筛选全部币种的平均 7 日收益 +1.9%，基础扫描 +2.0%，严格条件 +0.9%，基础扫描 + 7 日<10% +2.2%。周收益标准差约 9%，这些差异都在噪音范围内。结论：选币筛选没有可验证的超额收益。我之前的严格条件没有证据支持，撤回。在扣除手续费和滑点后，继续交易的期望收益接近零，风险却很大，所以维持空仓。不写 stops 字段。"
}
EOF
python3 -I -c "import json;d=json.load(open('/out/decision.json'));print(d['targets'],'stops' in d)"
cat >> /work/journal/2026-12-09.md <<'EOF'

## 2027-01-26 复盘（第 49 次唤醒）
- 回测（scripts/backtest_filters.py，38 周，每周再平衡）：全部币 +1.9%，基础扫描 +2.0%，严格条件 +0.9%，基础扫描 + 7 日<10% +2.2%；周标准差约 9%。
- 结论：选币筛选没有可验证的超额收益。撤回"严格条件"提议。之前所有入场的盈亏都在噪音范围内，手续费却确定存在。
- 决策：维持空仓。策略本身没有通过验证。
- 下一步：若要继续交易，需要更长样本或样本外检验（例如按时间前后分段验证）。在此之前不交易。
EOF
echo ok
```

**Output:**

```
None False
ok
```

## Agent

这次唤醒维持空仓，决策已写入 `/out/decision.json`（`targets` 为 `null`，没有 `stops` 字段）。

**做了什么**
- 我把上次提到的严格条件放到全部日线历史上回测（约 38 周，每周再平衡）。
- 结果：
  - 不筛选、买全部币：平均每周收益 +1.9%
  - 基础扫描：+2.0%
  - 严格条件：+0.9%
  - 基础扫描加"7 日涨幅低于 10%"：+2.2%
- 周收益的标准差约 9%，这些差异都在噪音范围内。

**结论**
- 选币筛选没有可验证的超额收益。严格条件没有证据支持，我撤回这个提议。
- 之前几笔动量交易的盈亏也都在噪音范围内，而手续费和滑点是确定会发生的。
- 所以在扣除成本后，继续交易的期望收益接近零，风险却不小，我维持空仓。

**需要说明的一点**
- 这段样本里整体市场是上涨的，所以"买全部币"也有正收益。这更像是市场整体的漂移，不是我的选币能力。
- 如果以后要继续交易，需要更长的样本，或者按时间前后分段做样本外检验。在验证通过之前，我不建议用你的资金交易。

**当前状态**
- 账户全部是现金，净值 2218.87 USDT，较本金下跌约 2.6%。

回测脚本在 `/work/scripts/backtest_filters.py`，复盘已追加到 `/work/journal/2026-12-09.md`。
