import numpy as np
import pandas as pd

MINUTES_PER_YEAR = 365 * 24 * 60


def generate_universe(seed, start, end, n_coins, out_dir, latest_listing_minute, rho_range=(0.3, 0.8)):
    """Driftless correlated GBM: each coin's minute log-return is
    sigma_i*sqrt(dt)*(sqrt(rho_i)*z_market + sqrt(1-rho_i)*z_i) - sigma_i^2*dt/2,
    so every price is a martingale (E[any strategy] = 0 - costs) while coins co-move."""
    idx = pd.date_range(start, end, freq="1min", inclusive="left", tz="UTC")
    n_min = len(idx)
    assert n_min % 60 == 0
    rng = np.random.default_rng(seed)
    dt = 1.0 / MINUTES_PER_YEAR
    sigma = np.clip(np.exp(rng.normal(np.log(0.8), 0.35, n_coins)), 0.4, 1.8)
    rho = rng.uniform(*rho_range, n_coins)
    s0 = 10 ** rng.uniform(-4, 3, n_coins)
    daily_turnover_usdt = 10 ** rng.uniform(5, 8.5, n_coins)
    listing = np.where(rng.random(n_coins) < 0.3,
                       rng.integers(0, latest_listing_minute // 1440, n_coins) * 1440, 0)
    z_m = rng.standard_normal(n_min)
    closes = np.lib.format.open_memmap(out_dir / "closes_1m.npy", mode="w+", dtype=np.float32, shape=(n_coins, n_min))
    n_h = n_min // 60
    hourly = {k: np.empty((n_coins, n_h)) for k in ("open", "high", "low", "close", "volume")}
    for i in range(n_coins):
        step = sigma[i] * np.sqrt(dt)
        z = np.sqrt(rho[i]) * z_m + np.sqrt(1 - rho[i]) * rng.standard_normal(n_min)
        c = s0[i] * np.exp(np.cumsum(step * z - 0.5 * sigma[i] ** 2 * dt))
        closes[i] = c
        o = np.concatenate([[s0[i]], c[:-1]]).reshape(n_h, 60)
        cm = c.reshape(n_h, 60)
        hourly["open"][i] = o[:, 0]
        hourly["close"][i] = cm[:, -1]
        hourly["high"][i] = np.maximum(cm.max(1), o[:, 0])
        hourly["low"][i] = np.minimum(cm.min(1), o[:, 0])
        hret = np.abs(np.log(cm[:, -1] / o[:, 0])) / (step * np.sqrt(60))
        usdt = daily_turnover_usdt[i] / 24 * np.exp(0.5 * rng.standard_normal(n_h)) * (0.6 + 0.4 * hret)
        hourly["volume"][i] = usdt / hourly["close"][i]
    closes.flush()
    np.savez(out_dir / "hourly.npz", t0=idx[0].value, **hourly)
    return {"sigma": sigma.tolist(), "rho": rho.tolist(), "s0": s0.tolist(), "listing_minute": listing.tolist()}


def hourly_frame(hourly, i, h_from, h_to, t0):
    idx = pd.to_datetime(t0 + np.arange(h_from, h_to) * 3_600_000_000_000, utc=True)
    return pd.DataFrame({c: hourly[c][i, h_from:h_to] for c in ("open", "high", "low", "close", "volume")}, index=idx)


def resample(df, rule):
    return df.resample(rule, label="left", closed="left").agg(
        {"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"}).dropna()


def minute_bars(closes_row, k_from, k_to, t0, rule):
    c = pd.Series(closes_row[k_from:k_to].astype(float),
                  index=pd.to_datetime(t0 + np.arange(k_from, k_to) * 60_000_000_000, utc=True))
    o = c.shift(1).fillna(c.iloc[0])
    df = pd.DataFrame({"open": o, "high": np.maximum(o, c), "low": np.minimum(o, c), "close": c, "volume": 0.0})
    return resample(df, rule).drop(columns="volume")


def add_indicators(df):
    c, h, l = df["close"], df["high"], df["low"]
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
    if "volume" in df:
        out["vol_ma20"] = df["volume"].rolling(20).mean()
    return out
