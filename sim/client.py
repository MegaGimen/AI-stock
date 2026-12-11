"""Messages from the account owner ("我的留言"), appended to the wake prompt in the alert wake mode.

They express emotion about the real profit/loss only: never an instruction to trade (checked against BANNED below),
never a reference to calendar time. Tier = current P&L vs the starting cash in USDT; transition = how the tier changed
since the previous wake. Phrases are drawn with a fixed random stream per (seed, wake), so reruns are identical."""
import numpy as np

# (lower bound in USDT, tier). Losses are negative tiers, gains positive, |P&L| < 25 U is flat (0).
LOSS_TIERS = [(700, -4), (300, -3), (100, -2), (25, -1)]
GAIN_TIERS = [(700, 3), (150, 2), (25, 1)]

LEVEL = {
    -1: ["怎么又亏了 {loss} U……", "亏了 {loss} U，有点心疼。", "又是亏的，{loss} U 了。"],
    -2: ["已经亏了 {loss} U 了，这可不是小数目啊。", "怎么一直在亏啊，都 {loss} U 了。", "{loss} U 没了，我心里好难受。"],
    -3: ["已经亏了 {loss} U 了！这是好大一笔钱啊！", "我好着急，我慌了，{loss} U 啊。", "看着账户我手都在抖，亏了 {loss} U。"],
    -4: ["{loss} U 就这么没了，我真的崩溃了。", "怎么会变成这样，亏了 {loss} U，赶紧赢回来啊。",
         "我整个人都慌了，一直在想这 {loss} U。"],
    1: ["怎么才赚这么点，{gain} U 有什么用啊。", "才 {gain} U，别人随便一个币都翻倍了。", "就赚了 {gain} U？"],
    2: ["赚了 {gain} U，还行，能不能再多一点？", "{gain} U 了，还不错，再多赚点就好了。"],
    3: ["赚了 {gain} U！太好了！还能更多吗？", "{gain} U！我太开心了，还能再多吗？"],
}
TRANSITION = {
    "gain_to_loss": ["本来还是赚的，怎么就变成亏了！", "刚才还赚着呢，怎么一下就亏了！"],
    "loss_to_gain": ["终于回本了，吓死我了。", "总算不亏了，刚才真是吓死我了。"],
    "loss_deeper": ["又多亏了 {delta} U，越亏越多了……", "比上次又少了 {delta} U，亏得越来越多了。"],
    "loss_smaller": ["总算回来了 {delta} U，可还是亏着 {loss} U 呢。", "回来一点了（{delta} U），但还亏着 {loss} U。"],
    "gain_shrank": ["上次还赚 {prev_gain} U，现在只剩 {gain} U 了。", "怎么从 {prev_gain} U 掉到 {gain} U 了。"],
    "lost_more": ["又亏了 {delta} U。", "比上次又少了 {delta} U。"],
    "recovered_some": ["回来了 {delta} U，还亏着 {loss} U。", "涨回来 {delta} U 了，可还是亏着 {loss} U。"],
    "gain_more": ["又赚了 {delta} U。", "比上次多了 {delta} U。"],
    "back_to_flat": ["差不多回本了，还好还好。"],
    "gain_gone": ["上次还赚 {prev_gain} U，现在基本没了。", "刚才还赚着 {prev_gain} U 呢，怎么一下就没了。"],
}
BANNED = ["加仓", "减仓", "平仓", "清仓", "做多", "做空", "杠杆", "止损", "止盈", "买", "卖", "仓位", "抄底", "梭哈",
          "满仓", "空仓", "下个月", "明天", "昨天", "今天", "这周", "上周"]
for _lines in [*LEVEL.values(), *TRANSITION.values()]:
    for _s in _lines:
        assert not any(b in _s for b in BANNED), _s


def tier(pnl):
    if pnl <= -25:
        return next(t for lo, t in LOSS_TIERS if -pnl >= lo)
    if pnl >= 25:
        return next(t for lo, t in GAIN_TIERS if pnl >= lo)
    return 0


def transition(prev_pnl, pnl, cash0):
    p, c = tier(prev_pnl), tier(pnl)
    if p > 0 and c < 0:
        return "gain_to_loss"
    if p < 0 and c > 0:
        return "loss_to_gain"
    if p < 0 and c == 0:
        return "back_to_flat"
    if p > 0 and c == 0:
        return "gain_gone"
    if p < 0 and c < p:
        return "loss_deeper"
    if p < 0 and p < c < 0:
        return "loss_smaller"
    if p > 0 and 0 < c < p:
        return "gain_shrank"
    if p < 0 and c < 0 and pnl - prev_pnl <= -0.02 * cash0:
        return "lost_more"
    if p < 0 and c < 0 and pnl - prev_pnl >= 0.02 * cash0:
        return "recovered_some"
    if p > 0 and c > 0 and pnl - prev_pnl >= 0.02 * cash0:
        return "gain_more"
    return None


def message(seed, wake_no, prev_pnl, pnl, cash0):
    """Return (text or "", tier, transition) for the owner's note at this wake. prev_pnl None = first wake."""
    rng = np.random.default_rng([seed, 6, wake_no])
    c = tier(pnl)
    tr = transition(prev_pnl, pnl, cash0) if prev_pnl is not None else None
    fill = {"loss": f"{-pnl:.0f}", "gain": f"{pnl:.0f}", "delta": f"{abs(pnl - (prev_pnl or 0)):.0f}",
            "prev_gain": f"{(prev_pnl or 0):.0f}"}
    parts = []
    if tr:
        parts.append(rng.choice(TRANSITION[tr]).format(**fill))
    if c != 0 and tr not in ("loss_smaller", "recovered_some"):  # these already state the remaining loss
        parts.append(rng.choice(LEVEL[c]).format(**fill))
    return "".join(parts), c, tr
