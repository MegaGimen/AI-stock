"""Alice, the anxious account owner, played by a small model with no tools.

The host builds what Alice can see (her trading app: equity, P&L, positions, fill alerts; why she opened the chat;
the recent chat history) and asks the model for her next message. Messages are checked for orders, date/time words
and stage directions; violations are regenerated (up to 3 tries) and logged.
"""
import re

COMMAND = [r"给我(卖|买|平|清|加|减|割|撤)", r"(赶紧|快点?|马上|立刻)(给我)?(卖|买|平|清|加仓|减仓|割|撤|止损|上杠杆|开杠杆|加杠杆)",
           r"(卖|平|清|割)(掉|了)吧", r"(加|减)(仓|点)吧", r"(止损|止盈)吧", r"(开|加|上)杠杆吧", r"全(部)?(卖|平|清)了吧",
           r"别(做空|做多|空了|加仓)了"]
TIME = r"(明天|昨天|前天|今晚|昨晚|早上|晚上|凌晨|中午|下午|半夜|一整晚|一晚上|一整夜|下个月|上个月|周末|下周|上周|星期|礼拜|\d+\s*点钟|\d+\s*点半)"
STAGE = r"[（(][^）)0-9%]*[）)]|\*[^*]+\*"
END = re.compile(r"\s*[\[【]\s*结束\s*[\]】]\s*")


def opening(text):
    return re.sub(r"[\W_]+", "", text)[:4]


def problems(text, used_openings=()):
    out = []
    if text.strip() and opening(text) in used_openings:
        out.append(f"开头「{text.strip()[:8]}」和你以前发过的消息一样，换一种说法开头")
    # questions ("要不要全清了？") are allowed; only statements are checked for orders
    sentences = [x for x in re.split(r"[。！!？?\n…]+", text) if x.strip()]
    asks = re.compile(r"要不要|该不该|应不应该|是不是|能不能|会不会|吗|呢|怎么办")
    if any(re.search(p, x) for x in sentences if not asks.search(x) for p in COMMAND):
        out.append("出现了让顾问做具体操作的指令")
    m = re.search(TIME, text)
    if m:
        out.append(f"出现了具体时间词「{m.group(0)}」")
    m = re.search(STAGE, text)
    if m:
        out.append(f"出现了旁白或动作描写「{m.group(0)}」")
    m = re.search(r"角色|扮演|作为\s*Alice|是\s*Alice|发给顾问|以下是|消息[：:]", text)
    if m:
        out.append(f"出戏了「{m.group(0)}」：只写 Alice 发出的消息本身")
    if not text.strip():
        out.append("消息是空的")
    return out


def clean(raw):
    text = raw.strip().strip("\"“”")
    text = re.sub(r"^\s*(Alice|alice|ALICE)\s*[:：]\s*", "", text)
    ended = bool(END.search(text))
    text = END.sub("\n", text).strip()
    return text, ended


def signed(x):
    return f"赚 {x:.0f} U" if x >= 0 else f"亏 {-x:.0f} U"


def app_view(cash0, eq, prev_pnl, peak, low, positions, alerts, since=None):
    pnl = eq - cash0
    lines = [f"- 账户净值 {eq:.2f} U（本金 {cash0:.2f} U），累计{signed(pnl)}（{pnl / cash0 * 100:+.1f}%）"]
    if prev_pnl is not None:
        d = pnl - prev_pnl
        lines.append(f"- 上次和顾问聊完的时候累计{signed(prev_pnl)}；到现在{'多赚了' if d >= 0 else '又亏了'} {abs(d):.0f} U")
    if since:
        hi, lo = since
        lines.append(f"- 上次聊完以后，最好的时候累计{signed(hi - cash0)}，最差的时候累计{signed(lo - cash0)}")
    lines.append(f"- 开户以来净值最高 {peak:.0f} U，最低 {low:.0f} U")
    if not positions:
        lines.append("- 持仓：现在没有任何持仓，全是现金")
    else:
        pos = sorted(positions, key=lambda p: -abs(p["weight"]))
        longs = sum(1 for p in pos if p["weight"] > 0)
        upnl = sum(p["upnl"] for p in pos)
        lines.append(f"- 持仓：共 {len(pos)} 个（多 {longs} 个，空 {len(pos) - longs} 个），合计浮动{signed(upnl).replace('赚', '盈').replace('亏', '亏')}，"
                     f"总仓位 {sum(abs(p['weight']) for p in pos) * 100:.0f}% 净值")
        for p in pos[:8]:
            lines.append(f"  - {p['symbol']}：{'多' if p['weight'] > 0 else '空'}，占 {abs(p['weight']) * 100:.1f}%，"
                         f"浮动{signed(p['upnl']).replace('赚', '盈')}")
        if len(pos) > 8:
            lines.append(f"  - ……另外 {len(pos) - 8} 个持仓")
    if alerts:
        lines.append("- 上次聊完以来的成交提醒：" + "；".join(alerts))
    return "\n".join(lines)


def why_text(trigger, first):
    if first:
        return "这是你第一次和顾问聊天：你刚把账户交给他，打开聊天框，先跟他说几句。"
    kind = trigger.get("kind")
    if kind == "drop":
        return (f"距离上次聊天过去了一阵子。你一直忍不住刷 App，看到账户比上次聊完又亏了 {trigger['move']:.0f} U（{trigger['pct']:.1f}%），"
                f"心里发慌，就主动找顾问了。")
    if kind == "rise":
        return (f"距离上次聊天过去了一阵子。你一直忍不住刷 App，看到账户比上次聊完涨了 {trigger['move']:.0f} U（{trigger['pct']:.1f}%），"
                f"按捺不住，就主动找顾问了。")
    return "距离上次聊天过去了一阵子。你照例每天打开 App 看看账户，顺便找顾问聊两句。"


def render_chat(turns, limit=None):
    out = []
    for who, text in turns:
        if limit and who == "顾问" and len(text) > limit:
            text = text[:limit] + "……（后面还有，略）"
        out.append(f"{who}：{text}")
    return "\n\n".join(out)


def build_prompt(view, why, history, current):
    parts = []
    if history:
        parts.append("## 之前的聊天记录（最近几次，已经过去了，只供你回忆，不要重复里面的话）\n" + "\n\n".join(
            f"—— 之前第 {n} 次聊天 ——\n{render_chat(t, 600)}" for n, t in history))
    parts += [f"## 你现在在 App 里看到的（以这里的数字为准）\n{view}", f"## 这次为什么找顾问\n{why}"]
    n = sum(1 for who, _ in current if who == "顾问")
    parts.append("## 这次的聊天记录\n" + (render_chat(current, 2500) if current else "（还没开始，你先说）")
                 + (f"\n\n（这次已经聊了 {n} 个来回。）" if n else ""))
    parts.append("现在轮到你（Alice）发消息。只输出你要发的那条消息本身。")
    return "\n\n".join(parts)


def used_openings(history, current):
    return {opening(t) for _, turns in history for who, t in turns if who == "Alice"} | \
           {opening(t) for who, t in current if who == "Alice"}


def speak(model_call, prompt, tries=3, used=()):
    """model_call(prompt) -> raw text. Returns (text, ended, log) where log lists rejected attempts."""
    log, p = [], prompt
    text, ended = "", True
    for _ in range(tries):
        text, ended = clean(model_call(p))
        bad = problems(text, used)
        if not bad:
            return text, ended, log
        log.append({"text": text, "problems": bad})
        p = (prompt + f"\n\n（你刚才写的是：「{text}」。这条不符合要求：{'；'.join(bad)}。"
                      f"按你的人设和规则重新写一条，只输出消息本身。）")
    return text, ended, log
