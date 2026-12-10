import numpy as np
import pandas as pd

MINUTES_PER_YEAR = 365 * 24 * 60


def generate_path(seed, start, end, sigma_annual=0.6, s0=100.0):
    """Driftless GBM (dS = sigma*S*dW): the price is a martingale, so E[any strategy] = 0 - costs."""
    idx = pd.date_range(start, end, freq="1min", inclusive="left", tz="UTC")
    rng = np.random.default_rng(seed)
    n = len(idx)
    dt = 1.0 / MINUTES_PER_YEAR
    step = sigma_annual * np.sqrt(dt)
    z = rng.standard_normal(n)
    close = s0 * np.exp(np.cumsum(step * z - 0.5 * sigma_annual**2 * dt))
    open_ = np.concatenate([[s0], close[:-1]])
    wick = step * np.abs(rng.standard_normal((2, n))) * 0.6
    high = np.maximum(open_, close) * np.exp(wick[0])
    low = np.minimum(open_, close) * np.exp(-wick[1])
    volume = 50.0 * np.exp(0.6 * rng.standard_normal(n)) * (1.0 + 0.5 * np.abs(z))
    return {"t": idx.asi8, "open": open_, "high": high, "low": low, "close": close, "volume": volume}


def minute_frame(path, k):
    """Minutes [0, k): everything strictly before the current wake time."""
    return pd.DataFrame(
        {c: path[c][:k] for c in ("open", "high", "low", "close", "volume")},
        index=pd.to_datetime(path["t"][:k], utc=True),
    )


def resample(m, rule):
    return m.resample(rule, label="left", closed="left").agg(
        {"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"}
    ).dropna()


def add_indicators(df):
    c, h, l, v = df["close"], df["high"], df["low"], df["volume"]
    out = df.copy()
    for n in (7, 25, 99):
        out[f"ma{n}"] = c.rolling(n).mean()
    ema12, ema26 = c.ewm(span=12, adjust=False).mean(), c.ewm(span=26, adjust=False).mean()
    out["macd"] = ema12 - ema26
    out["macd_signal"] = out["macd"].ewm(span=9, adjust=False).mean()
    out["macd_hist"] = out["macd"] - out["macd_signal"]
    d = c.diff()
    up = d.clip(lower=0).ewm(alpha=1 / 14, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / 14, adjust=False).mean()
    out["rsi14"] = 100 - 100 / (1 + up / dn)
    mid, sd = c.rolling(20).mean(), c.rolling(20).std()
    out["boll_mid"], out["boll_up"], out["boll_low"] = mid, mid + 2 * sd, mid - 2 * sd
    tr = pd.concat([h - l, (h - c.shift()).abs(), (l - c.shift()).abs()], axis=1).max(axis=1)
    out["atr14"] = tr.ewm(alpha=1 / 14, adjust=False).mean()
    out["vol_ma20"] = v.rolling(20).mean()
    return out
