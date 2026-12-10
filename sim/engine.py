import numpy as np


class Account:
    """Single-asset margin account. units > 0 long, < 0 short. Average-cost accounting."""

    def __init__(self, cash, fee=0.0005, slippage=0.0002, max_leverage=1.0):
        self.cash, self.units, self.avg_entry = float(cash), 0.0, 0.0
        self.fee, self.slippage, self.max_leverage = fee, slippage, max_leverage
        self.realized_pnl, self.fees_paid = 0.0, 0.0
        self.stop_loss = self.take_profit = None
        self.liquidated = False

    def to_dict(self):
        return dict(self.__dict__)

    @classmethod
    def from_dict(cls, d):
        a = cls.__new__(cls)
        a.__dict__.update(d)
        return a

    def equity(self, price):
        return self.cash + self.units * price

    def trade_to(self, target_units, price):
        delta = target_units - self.units
        if abs(delta) < 1e-12:
            return None
        fill = price * (1 + self.slippage * np.sign(delta))
        fee = abs(delta) * fill * self.fee
        realized = 0.0
        if self.units != 0 and np.sign(delta) != np.sign(self.units):
            closed = min(abs(delta), abs(self.units))
            realized = closed * (fill - self.avg_entry) * np.sign(self.units)
        new_units = self.units + delta
        if new_units == 0:
            self.avg_entry = 0.0
        elif self.units == 0 or np.sign(new_units) != np.sign(self.units):
            self.avg_entry = fill
        elif abs(new_units) > abs(self.units):
            self.avg_entry = (self.avg_entry * abs(self.units) + fill * abs(delta)) / abs(new_units)
        self.cash -= delta * fill + fee
        self.units = new_units
        self.realized_pnl += realized
        self.fees_paid += fee
        return {"side": "buy" if delta > 0 else "sell", "qty": abs(delta), "price": fill,
                "fee": fee, "realized_pnl": realized, "position_after": new_units}

    def rebalance(self, target_exposure, price):
        target_exposure = float(np.clip(target_exposure, -self.max_leverage, self.max_leverage))
        eq = self.equity(price)
        if eq <= 0:
            return self.trade_to(0.0, price)
        # size so the exposure after paying fee + slippage does not exceed the target
        return self.trade_to(target_exposure * eq / (price * (1 + self.fee + self.slippage)), price)

    def first_trigger(self, closes, lows, highs):
        """Index of the first minute a stop/take-profit/liquidation fires, plus kind and fill basis."""
        if self.units == 0:
            return None
        n = len(closes)
        cands = []
        long = self.units > 0
        if self.stop_loss is not None:
            hit = lows <= self.stop_loss if long else highs >= self.stop_loss
            cands.append(("stop_loss", hit))
        if self.take_profit is not None:
            hit = highs >= self.take_profit if long else lows <= self.take_profit
            cands.append(("take_profit", hit))
        worst = lows if long else highs
        cands.append(("liquidation", self.cash + self.units * worst <= 0))
        best = None
        for kind, hit in cands:
            i = int(np.argmax(hit)) if hit.any() else n
            if i < n and (best is None or i < best[0]):
                best = (i, kind)
        return best

    def trigger_price(self, kind, minute_open):
        level = {"stop_loss": self.stop_loss, "take_profit": self.take_profit}.get(kind)
        if kind == "liquidation":
            return -self.cash / self.units
        long = self.units > 0
        # gaps through the level fill at the minute open, which is worse for stops
        if kind == "stop_loss":
            return min(level, minute_open) if long else max(level, minute_open)
        return max(level, minute_open) if long else min(level, minute_open)
