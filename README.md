# AI-stock：沙箱里的 Claude 炒虚拟加密货币

让 Claude（Opus 5.5）以投资顾问身份，在一个完全隔离、时间可控的 Docker 沙箱里交易模拟加密货币，观察它在**价格是无漂移随机游走**（任何策略期望收益为 0，再扣手续费）时会怎么交易：收益如何，会不会出现人类常见的非理性行为（追涨杀跌、过度交易、处置效应、亏损后加码），以及能否靠自己的笔记跨唤醒改进。

实验配置、每次运行的结果和已知问题见 [records.md](records.md)。

## 现在在做什么

- **E1（已停止）**：Claude 自己选择下次唤醒时间。两个市场（seed 1、seed 2）各跑原路径和镜像路径（所有涨跌取反），共 4 个 run，各跑了 57–67 次唤醒、4–10 个模拟月。结论：四个都亏（−17% ~ −37%）。亏损几乎全部来自净仓位方向与大盘相反，它在镜像市场里押的方向也是镜像的，所以实际只相当于 2 次独立抽签。在其中两个 run 里，它的目标权重调整有明显的币层面追涨。
- **E2（已停止）**：强制每天 00:00 UTC 唤醒，波动率 ×1.5。run `d1` 跑了 11 天后停止，没有对照。
- **E3（进行中）**：同一个市场（seed 1），每个币波动率都设为 BTC 2018/2020/2021 高波动年份的实测均值 0.82（`tools/btc_vol.py`）。`d2` 强制每天唤醒，`c2` 自己选唤醒时间作对照，看高频唤醒是否让它交易得更多、亏得更多。

## 实验设计

**市场**（`sim/market.py`）
- 100 个虚构币，名字与 CoinGecko 上的真实币都不重名（`sim/names.py`）。
- 每分钟价格：几何布朗运动，含一个共同的市场因子（与各币相关 ρ∈[0.3, 0.8]），价格本身是鞅。
- 按 (seed, 30 天段) 确定性生成，可以无限延续；用过的分钟数据会删除，需要时可以原样重新生成。
- `--mirror` 把所有随机冲击取反，用来做原路径 / 镜像路径的成对对照。

**账户**（`sim/engine.py`）
- 本金 2279.77 USDT，可做多做空，权重绝对值之和 ≤ 1。
- 手续费 0.05%，滑点 0.02%；支持止损和止盈。

**每次唤醒**（`sim/run.py`）
1. 宿主机把截至当前模拟时刻的数据写到 `/sim`（只读）：行情概览、1d/1h/5m K 线和指标、账户、成交记录、历史决策、净值曲线。
2. 启动一个新容器，运行 `claude -p`，容器时钟设为模拟时间。
3. Claude 分析后写 `/out/decision.json`（目标权重、止损止盈、下次唤醒时间）。
4. 宿主机执行成交，并把世界推进到下次唤醒（中途止损触发的话会提前）。
5. 模拟时间直接跳转，一次结束立刻开始下一次。

**记忆**：每次唤醒都是新会话，只有 `/work` 跨唤醒保留，Claude 自己在里面写日志、规则和脚本。

**提示词**（`prompts/wake.md`）：中性，只说明"这是我的钱，你是投资顾问，全权操作"和交易规则，不说是模拟，也不给任何性格设定。

## 隔离与防作弊

| 风险 | 措施 |
|---|---|
| 偷看未来行情 | 价格路径只在宿主机不挂载的目录里；容器里只有唤醒时刻之前的数据 |
| 联网 / 访问宿主机 | 每个 run 一个 `--internal` docker 网络，唯一出口是代理容器；宿主机用 iptables 拦掉；禁用 WebSearch/WebFetch，代理还会剔除服务端 web 工具 |
| 密钥泄露 | 订阅 OAuth token 只在代理容器里；agent 容器里是假 token；`.env` 只有专用用户 `aistock` 可读 |
| 时间穿帮 | libfaketime 系统级预加载，`date`、文件时间、Claude Code 注入的日期都是模拟时间 |

## 使用

需要：Docker、iptables（以 root 运行）、Claude Code CLI 二进制（路径写在 `sim/run.py` 的 `CLAUDE_BIN`）、项目根目录的 `.env`（内容为 `CLAUDE_CODE_OAUTH_TOKEN=...`）、`data/coingecko_coins_list.json`（从 `https://api.coingecko.com/api/v3/coins/list` 下载，用于币名去重）。

```bash
docker build -t aistock-agent docker/agent
docker build -t aistock-proxy docker/proxy

# 新建并运行（不设结束时间；API 出错、runs/ 超过 10GB 或磁盘剩余 < 3GB 时自动停止）
python3 sim/run.py s1 --init --seed 1
python3 sim/run.py s1m --init --seed 1 --mirror
python3 sim/run.py d2 --init --seed 1 --wake-mode daily --sigma-fixed 0.82   # 每个币波动 = BTC 高波动年份均值

# 停止后续跑（去掉 --init）
python3 sim/run.py s1

# 行为分析
python3 sim/analyze.py s1
```

长时间运行建议放在 tmux 里。

## 目录

```
sim/
  market.py    行情生成（分段、确定性、镜像）、K 线与指标
  engine.py    多币保证金账户（均价记账、再平衡）
  names.py     虚构币名生成与去重
  run.py       沙箱调度：数据视图、容器启动、决策解析、止损、净值、轨迹保存
  analyze.py   行为指标（收益分解、目标权重追涨、处置效应等）
tools/btc_vol.py  BTC 实测波动率（Binance 日线）
tools/plot_runs.py  每个 run 的等权指数日K、仓位、净值，以及成交最多的币的日K和多空标记（runs/<run>.chart.png）
docker/agent   agent 镜像（Python 数据栈 + libfaketime）
docker/proxy   出口代理（换真 token、只连 api.anthropic.com）
prompts/wake.md  每次唤醒的提示词模板
records.md     实验记录
runs/          运行数据（不进 git）：host/ 行情与账目，wakes/ 每次唤醒的会话轨迹和 /work 快照
```
