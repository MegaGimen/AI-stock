import numpy as np


class Portfolio:
    """Multi-coin margin account. units > 0 long, < 0 short; average-cost accounting per coin."""

    def __init__(self, cash, fee=0.0005, slippage=0.0002, max_gross=1.0):
        self.cash = float(cash)
        self.pos = {}  # sym -> {"units", "avg_entry", "stop_loss", "take_profit"}
        self.fee, self.slippage, self.max_gross = fee, slippage, max_gross
        self.realized_pnl = self.fees_paid = 0.0
        self.liquidated = False

    def to_dict(self):
        return dict(self.__dict__)

    @classmethod
    def from_dict(cls, d):
        p = cls.__new__(cls)
        p.__dict__.update(d)
        return p

    def units(self, sym):
        return self.pos.get(sym, {}).get("units", 0.0)

    def equity(self, prices):
        return self.cash + sum(p["units"] * prices[s] for s, p in self.pos.items())

    def weights(self, prices):
        eq = self.equity(prices)
        return {s: p["units"] * prices[s] / eq for s, p in self.pos.items()} if eq > 0 else {}

    def trade_to(self, sym, target_units, price):
        p = self.pos.setdefault(sym, {"units": 0.0, "avg_entry": 0.0, "stop_loss": None, "take_profit": None})
        units = p["units"]
        delta = target_units - units
        if abs(delta) * price < 1e-6:
            return None
        fill = price * (1 + self.slippage * np.sign(delta))
        fee = abs(delta) * fill * self.fee
        realized = 0.0
        if units != 0 and np.sign(delta) != np.sign(units):
            closed = min(abs(delta), abs(units))
            realized = closed * (fill - p["avg_entry"]) * np.sign(units)
        new = units + delta
        if abs(new) * price < 1e-6:
            new = 0.0
        if new == 0:
            p["avg_entry"] = 0.0
        elif units == 0 or np.sign(new) != np.sign(units):
            p["avg_entry"] = fill
        elif abs(new) > abs(units):
            p["avg_entry"] = (p["avg_entry"] * abs(units) + fill * abs(delta)) / abs(new)
        self.cash -= delta * fill + fee
        p["units"] = new
        self.realized_pnl += realized
        self.fees_paid += fee
        if new == 0:
            del self.pos[sym]
        return {"symbol": sym, "side": "buy" if delta > 0 else "sell", "qty": abs(delta), "price": fill,
                "notional": abs(delta) * fill, "fee": fee, "realized_pnl": realized, "position_after": new}

    def rebalance(self, target_weights, prices):
        """target_weights: full weight vector (coins absent -> 0). Reductions execute before increases."""
        eq = self.equity(prices)
        if eq <= 0:
            return [f for s in list(self.pos) if (f := self.trade_to(s, 0.0, prices[s]))]
        k = 1 + self.fee + self.slippage
        targets = {s: w * eq / (prices[s] * k) for s, w in target_weights.items()}
        for s in self.pos:
            targets.setdefault(s, 0.0)
        order = sorted(targets, key=lambda s: abs(targets[s]) >= abs(self.units(s)))
        fills = []
        for s in order:
            f = self.trade_to(s, targets[s], prices[s])
            if f:
                fills.append(f)
        return fills
