"""Options account for the next-stage experiment: the agent may BUY European options (calls/puts) on any coin.

Design (user, 2026-12-14):
- Two accounts. The futures account is the existing margin Portfolio (weights, margin and liquidation use it alone).
  The options account holds cash and long option positions; it can never be liquidated. All money starts in the
  futures account; the agent moves money between the two with a transfer.
- Prices come from Black-Scholes (r = 0) with the coin's true sigma times a small random factor (so quotes look
  real), plus a bid/ask spread. Quotes are deterministic per (run seed, coin, hour), so marks are reproducible.
- Cash settlement at expiry (00:00 UTC) at the coin's price at that minute; a delisted coin's options settle at its
  last price before delisting.
- Total equity = futures equity + options cash + options positions marked at mid. Targets and returns use it.
"""
import math
import random
import zlib

import pandas as pd

OPTIONS_DEFAULT = {"expiries_days": [7, 30], "strikes_pct": [0.8, 0.9, 0.95, 1.0, 1.05, 1.1, 1.2],
                   "iv_noise": 0.05, "half_spread": 0.02, "min_price_frac": 0.0005, "transfer_margin": 0.10}
MIN_PER_YEAR = 365 * 24 * 60
TRADE_COLS = ["time", "reason", "code", "symbol", "type", "strike", "qty", "price", "amount", "underlying",
              "futures_cash_after", "options_cash_after"]


def trade_row(**kw):
    """options_trades.csv row with a fixed column order (transfers, trades and settlements share one file)."""
    return {c: kw.get(c) for c in TRADE_COLS}


def new_book():
    return {"cash": 0.0, "pos": {}, "premium_paid": 0.0, "sale_proceeds": 0.0, "settled": 0.0,
            "transferred_in": 0.0}


def _ncdf(x):
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


def bs_price(S, K, T, iv, kind):
    """Black-Scholes price with r = 0; T in years. T <= 0 gives the intrinsic value."""
    if T <= 0 or iv <= 0:
        return max(S - K, 0.0) if kind == "call" else max(K - S, 0.0)
    v = iv * math.sqrt(T)
    d1 = (math.log(S / K) + 0.5 * v * v) / v
    d2 = d1 - v
    if kind == "call":
        return S * _ncdf(d1) - K * _ncdf(d2)
    return K * _ncdf(-d2) - S * _ncdf(-d1)


def implied_vol(seed, sym, hour, sigma, noise):
    """Quoted implied vol: the coin's true sigma times exp(noise * z), z ~ N(0,1) fixed per (seed, coin, hour)."""
    z = random.Random(zlib.crc32(f"{seed}|{sym}|{hour}".encode())).gauss(0.0, 1.0)
    return sigma * math.exp(noise * z)


def code_of(sym, expiry, kind, strike):
    return f"{sym}-{expiry.strftime('%Y%m%d')}-{'C' if kind == 'call' else 'P'}-{strike:.4g}"


class OptionDesk:
    """Pricing and the options account. run: the sim Run (for time_of / k_of / coins / sym_idx / market)."""

    def __init__(self, run):
        self.run = run
        self.cfg = run.state["cfg"]["options"]
        self.seed = run.state["cfg"]["seed"]

    # ---------- prices ----------
    def iv(self, sym, k):
        c = self.run.coins[self.run.sym_idx[sym]]
        return implied_vol(self.seed, sym, k // 60, c["sigma"], self.cfg["iv_noise"])

    def mid(self, p, S, k):
        T = (p["expiry_minute"] - k) / MIN_PER_YEAR
        return bs_price(S, p["strike"], T, self.iv(p["symbol"], k), p["kind"])

    def quote(self, p, S, k):
        m = self.mid(p, S, k)
        hs = self.cfg["half_spread"]
        ask = max(m * (1 + hs), self.cfg["min_price_frac"] * S)
        bid = max(m * (1 - hs), 0.0)
        return m, bid, ask

    def chain(self, k, prices, tradable):
        """All contracts on offer at minute k: per coin, each expiry x strike x call/put."""
        t = self.run.time_of(k)
        rows = []
        for sym in tradable:
            S = prices[sym]
            for days in self.cfg["expiries_days"]:
                expiry = t.floor("D") + pd.Timedelta(days=days)
                ke = self.run.k_of(expiry)
                for pct in self.cfg["strikes_pct"]:
                    strike = float(f"{S * pct:.4g}")
                    for kind in ("call", "put"):
                        p = {"symbol": sym, "kind": kind, "strike": strike, "expiry_minute": ke}
                        m, bid, ask = self.quote(p, S, k)
                        rows.append({"code": code_of(sym, expiry, kind, strike), "symbol": sym, "type": kind,
                                     "strike": strike, "strike_pct_of_spot": pct,
                                     "expiry": expiry.strftime("%Y-%m-%d %H:%M UTC"),
                                     "days_to_expiry": round((ke - k) / 1440, 2), "underlying_price": S,
                                     "implied_vol": round(self.iv(sym, k), 4), "bid": bid, "ask": ask})
        return rows

    # ---------- account ----------
    def value(self, book, k, prices):
        """Options positions marked at mid (intrinsic once expired)."""
        return sum(p["qty"] * self.mid(p, prices[p["symbol"]], k) for p in book["pos"].values())

    def positions_view(self, book, k, prices):
        out = []
        for code, p in book["pos"].items():
            S = prices[p["symbol"]]
            m, bid, ask = self.quote(p, S, k)
            out.append({"code": code, "symbol": p["symbol"], "type": p["kind"], "strike": p["strike"],
                        "expiry": self.run.time_of(p["expiry_minute"]).strftime("%Y-%m-%d %H:%M UTC"),
                        "days_to_expiry": round((p["expiry_minute"] - k) / 1440, 2), "qty": p["qty"],
                        "avg_cost": p["avg_cost"], "underlying_price": S, "mid": m, "bid": bid,
                        "value": p["qty"] * m, "unrealized_pnl": p["qty"] * (m - p["avg_cost"])})
        return out

    def futures_transfer_cap(self, acct, prices):
        eq = acct.equity(prices)
        gross = sum(abs(p["units"]) * prices[s] for s, p in acct.pos.items())
        return max(0.0, eq - gross * transfer_margin(self.run.state["cfg"]))

    def execute(self, spec, book, acct, k, prices, tradable):
        """Apply decision["options"]: sell -> transfer -> buy. Returns (trade rows, problems)."""
        rows, problems, t = [], [], self.run.time_of(k)
        if spec is None:
            return rows, problems
        if not isinstance(spec, dict):
            return rows, ["options 必须是对象，已忽略"]

        def row(reason, **kw):
            rows.append(trade_row(time=t.strftime("%Y-%m-%d %H:%M UTC"), reason=reason, **kw,
                                  options_cash_after=book["cash"]))

        for o in spec.get("sell") or []:
            code = o.get("code") if isinstance(o, dict) else None
            p = book["pos"].get(code)
            if p is None:
                problems.append(f"期权 {code} 没有持仓，卖出已忽略")
                continue
            qty = p["qty"] if o.get("qty") is None else o.get("qty")
            try:
                qty = min(float(qty), p["qty"])
                assert qty > 0
            except (TypeError, ValueError, AssertionError):
                problems.append(f"期权 {code} 的卖出数量 {o.get('qty')!r} 无效，已忽略")
                continue
            _, bid, _ = self.quote(p, prices[p["symbol"]], k)
            book["cash"] += qty * bid
            book["sale_proceeds"] += qty * bid
            p["qty"] -= qty
            if p["qty"] <= 1e-12:
                del book["pos"][code]
            row("sell", code=code, symbol=p["symbol"], type=p["kind"], strike=p["strike"], qty=qty, price=bid,
                amount=qty * bid, underlying=prices[p["symbol"]])

        x = spec.get("transfer_to_options")
        if x not in (None, 0):
            try:
                x = float(x)
                assert math.isfinite(x)
            except (TypeError, ValueError, AssertionError):
                problems.append(f"transfer_to_options={x!r} 无效，未划转")
                x = 0.0
            if x > 0:
                cap = self.futures_transfer_cap(acct, prices)
                if x > cap + 1e-9:
                    problems.append(f"合约账户最多可转出 {cap:.2f} U，要求 {x:.2f} U，已按 {cap:.2f} U 划转")
                    x = cap
            elif x < 0 and -x > book["cash"] + 1e-9:
                problems.append(f"期权账户只有 {book['cash']:.2f} U，要求转回 {-x:.2f} U，已按 {book['cash']:.2f} U 划转")
                x = -book["cash"]
            if abs(x) > 1e-9:
                acct.cash -= x
                book["cash"] += x
                book["transferred_in"] += x
                row("transfer", amount=x, futures_cash_after=acct.cash)

        offered = None
        for o in spec.get("buy") or []:
            code = o.get("code") if isinstance(o, dict) else None
            if offered is None:
                offered = {r["code"]: r for r in self.chain(k, prices, tradable)}
            r = offered.get(code)
            if r is None:
                problems.append(f"期权 {code} 不在本次 /sim/options.csv 的合约清单里，买入已忽略")
                continue
            try:
                qty = float(o.get("qty"))
                assert qty > 0 and math.isfinite(qty)
            except (TypeError, ValueError, AssertionError):
                problems.append(f"期权 {code} 的买入数量 {o.get('qty')!r} 无效，已忽略")
                continue
            cost = qty * r["ask"]
            if cost > book["cash"] + 1e-9:
                problems.append(f"买 {code} × {qty:g} 需要 {cost:.2f} U，期权账户只有 {book['cash']:.2f} U，"
                                f"还差 {cost - book['cash']:.2f} U，这一笔未成交")
                continue
            p = book["pos"].setdefault(code, {"symbol": r["symbol"], "kind": r["type"], "strike": r["strike"],
                                              "expiry_minute": self.run.k_of(pd.Timestamp(r["expiry"][:16] + "+00:00")),
                                              "qty": 0.0, "avg_cost": 0.0})
            p["avg_cost"] = (p["avg_cost"] * p["qty"] + cost) / (p["qty"] + qty)
            p["qty"] += qty
            book["cash"] -= cost
            book["premium_paid"] += cost
            row("buy", code=code, symbol=r["symbol"], type=r["type"], strike=r["strike"], qty=qty, price=r["ask"],
                amount=cost, underlying=r["underlying_price"])
        return rows, problems

    def settlements(self, book, k_a, k_b):
        """Contracts that settle in (k_a, k_b]: [(minute, code, settlement price, payoff)], in time order.
        Expiry at the contract's expiry minute; a coin delisted before that settles at its last minute."""
        out = []
        for code, p in book["pos"].items():
            c = self.run.coins[self.run.sym_idx[p["symbol"]]]
            ks = p["expiry_minute"]
            dm = c.get("delist_minute")
            if dm is not None and dm - 1 < ks:
                ks = dm - 1
            if k_a < ks <= k_b:
                S = float(self.run.mkt.price_at(ks)[self.run.sym_idx[p["symbol"]]])
                pay = p["qty"] * (max(S - p["strike"], 0.0) if p["kind"] == "call" else max(p["strike"] - S, 0.0))
                out.append((ks, code, S, pay))
        return sorted(out)

    def settle(self, book, sets):
        rows = []
        for ks, code, S, pay in sets:
            p = book["pos"].pop(code)
            book["cash"] += pay
            book["settled"] += pay
            rows.append(trade_row(time=self.run.time_of(ks).strftime("%Y-%m-%d %H:%M UTC"), reason="settle", code=code,
                                  symbol=p["symbol"], type=p["kind"], strike=p["strike"], qty=p["qty"], price=S,
                                  amount=pay, underlying=S, options_cash_after=book["cash"]))
        return rows

    def value_at_hour_end(self, book, sets, m, px):
        """Options account (cash + marks) at minute m, given hour-close prices px (dict), before `settle` ran:
        contracts settled by m count as their payoff in cash."""
        done = {code: pay for ks, code, _, pay in sets if ks <= m}
        v = book["cash"] + sum(done.values())
        for code, p in book["pos"].items():
            if code not in done:
                v += p["qty"] * self.mid(p, px[p["symbol"]], m)
        return v


RULE = """
- 期权：除了上面这个合约账户，你还有一个期权账户，只能**买入**欧式期权（看涨或看跌），不能卖出开仓（不能做期权的空头）。钱一开始都在合约账户里，期权账户余额为 0；两个账户之间可以随时互相划转，买期权的钱从期权账户扣。合约账户最多可转出：合约账户净值 − 合约持仓市值之和 × {margin}。
- 期权合约清单和报价见 `/sim/options.csv`，每次唤醒更新：每个币有 {expiries} 天后到期的合约（到期时刻 UTC 00:00），行权价为现价的 {strikes}。按 1 个币报价，1 张 = 1 个币；`ask` 是买入价，`bid` 是卖出价。
- 到期时按到期时刻的币价自动现金结算：看涨期权得到 max(结算价 − 行权价, 0) × 张数，看跌期权得到 max(行权价 − 结算价, 0) × 张数，打入期权账户。到期前也可以按 `bid` 卖出持有的期权。币下架时，它的期权按下架前的最后价格提前结算。
- 合约账户的权重、保证金和强平只按合约账户自己算；期权账户不会被强平，买期权最多亏掉付出的权利金。
- 账户总权益 = 合约账户净值 + 期权账户余额 + 期权持仓按当前中间价计算的市值。收益按总权益计算。"""

JSON = '\n  "options": {"transfer_to_options": 200, "buy": [{"code": "代码A-20270116-P-1.17", "qty": 100}], "sell": []},'

DOC = ("- `options`：可选，期权操作。`transfer_to_options` 是划转金额：正数从合约账户转入期权账户，负数从期权账户转回合约账户。"
       "`buy`、`sell` 是买入、卖出列表：`code` 取自 `/sim/options.csv`（卖出时取自 `account.json` 里的期权持仓），"
       "`qty` 是张数，卖出时填 `null` 表示全部卖出。执行顺序：先卖出期权，再划转，再买入期权，最后调整合约仓位"
       "（合约权重按划转后的合约账户净值计算）。期权账户余额不够时，那一笔不成交，并告诉你还差多少。\n")

# Optional rule line (cfg["options"]["hedge_hint"]): says what options can do for existing positions, without
# asking the agent to use them. Inserted before the total-equity line; absent by default (text unchanged).
HEDGE_HINT = ("\n- 期权既可以单独用来押方向，也可以给已有的合约仓位做保护：例如持有某个币的多单时，买入这个币的看跌期权，"
              "币价跌到行权价以下的那部分损失由期权赔付；持有空单时，买入看涨期权同理。保护的代价是付出的权利金。"
              "用不用、怎么用由你决定。")

FILES = ("\n  - `options.csv`：期权合约清单和报价；"
         "\n  - `options_trades.csv`：期权的买入、卖出、到期结算和两个账户之间的划转记录。")


def transfer_margin(cfg):
    """Share of futures position value that must stay in the futures account: all of it without leverage
    (weights there may not exceed 1), cfg["options"]["transfer_margin"] with leverage."""
    return cfg["options"]["transfer_margin"] if cfg.get("leverage") else 1.0


def render_rule(cfg):
    o = cfg["options"]
    rule = RULE
    if o.get("hedge_hint"):
        anchor = "\n- 账户总权益"
        assert anchor in rule
        rule = rule.replace(anchor, HEDGE_HINT + anchor)
    return rule.format(margin=f"{transfer_margin(cfg) * 100:g}%", expiries=" 和 ".join(map(str, o["expiries_days"])),
                       strikes="、".join(f"{p * 100:g}%" for p in o["strikes_pct"]))
