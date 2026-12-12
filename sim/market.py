"""Open-ended market: correlated GBM generated in 30-day chunks on demand (driftless by default).
Chunk c is a pure function of (seed, c, mirror, params), so any pruned minute data can be regenerated exactly.
Optional extras, each from its own random stream so the base shocks stay identical for a seed:
  mu       per-coin constant annual drift added to the log return (universe_params drift_sd)
  collatz  per-coin deterministic baseline built from chained 3n+1 trajectories (collatz_baseline)"""
from pathlib import Path

import numpy as np
import pandas as pd

MINUTES_PER_YEAR = 365 * 24 * 60
CHUNK = 30 * 1440
NS_H, NS_M = 3_600_000_000_000, 60_000_000_000
FIELDS = ("open", "high", "low", "close", "volume")


def collatz_log_trajectory(n):
    out = [np.log(n)]
    while n != 1:
        n = 3 * n + 1 if n % 2 else n // 2
        out.append(np.log(n))
    return np.array(out)


_COLLATZ = {}


def collatz_knots(seed, i, k_to, cfg):
    """Knots (minute, log offset) of coin i's baseline, extended until it covers minute k_to.
    Each cycle: a 3n+1 trajectory from random n0, detrended by log(n0)*(1-j/T) so it starts and ends at 0,
    scaled so its largest excursion is U(amp) in log units, flipped with probability 1/2, one step per U(step_hours)."""
    key = (seed, i, json_key(cfg))
    st = _COLLATZ.get(key)
    if st is None:
        st = _COLLATZ[key] = {"rng": np.random.default_rng([seed, 3, i]), "k": [0], "y": [0.0], "cycles": []}
    rng = st["rng"]
    while st["k"][-1] < k_to:
        while True:
            n0 = int(10 ** rng.uniform(*cfg["log10_n0"]))
            lx = collatz_log_trajectory(n0)
            if len(lx) > cfg["min_steps"]:
                break
        T = len(lx) - 1
        y = lx - lx[0] * (1 - np.arange(T + 1) / T)
        amp, flip = rng.uniform(*cfg["amp"]), (1 if rng.random() < 0.5 else -1)
        y *= amp / np.abs(y).max() * flip
        step = int(rng.integers(cfg["step_hours"][0], cfg["step_hours"][1] + 1)) * 60
        k0 = st["k"][-1]
        st["cycles"].append({"k0": int(k0), "n0": n0, "steps": T, "amp": float(amp), "flip": flip, "step_min": step})
        st["k"].extend(k0 + step * np.arange(1, T + 1))
        st["y"].extend(y[1:])
    return np.asarray(st["k"]), np.asarray(st["y"])


def json_key(d):
    return tuple(sorted((k, tuple(v) if isinstance(v, list) else v) for k, v in d.items()))


COLLATZ_TERMINAL = {"mode": "terminal", "log10_n0": [12.0, 18.0], "drop": [50.0, 1000.0],
                    "delist_days_after_t0": [60, 365]}


def terminal_collatz_params(seed, n_coins, k_t0, cfg):
    """One 3n+1 trajectory per coin from listing to delisting (when it reaches 1), never restarted.
    Log price offset = a * (log x_j - log n0), so it ends a*log n0 = log(drop) below the start (drop ~ U(cfg drop))."""
    rng = np.random.default_rng([seed, 5])
    out = []
    for _ in range(n_coins):
        n0 = int(10 ** rng.uniform(*cfg["log10_n0"]))
        a = float(np.log(rng.uniform(*cfg["drop"])) / np.log(n0))
        delist = int(k_t0 + rng.uniform(*cfg["delist_days_after_t0"]) * 1440)
        out.append({"collatz_n0": n0, "collatz_a": a, "delist_minute": delist})
    return out


def terminal_knots(n0, a, k_from, k_to):
    lx = collatz_log_trajectory(n0)
    key = ("terminal", n0, a, k_from, k_to)
    if key not in _COLLATZ:
        _COLLATZ[key] = (np.linspace(k_from, k_to, len(lx)), a * (lx - lx[0]), len(lx) - 1)
    return _COLLATZ[key]


COLLATZ_DEFAULT = {"log10_n0": [2.0, 7.0], "min_steps": 30, "amp": [0.5, 1.5], "step_hours": [2, 12]}


def collatz_baseline(seed, i, k_from, k_to, cfg):
    """Log-price offset of coin i at minutes k_from..k_to-1 (piecewise linear between 3n+1 steps)."""
    kk, yy = collatz_knots(seed, i, k_to, cfg)
    return np.interp(np.arange(k_from, k_to), kk, yy)


def universe_params(seed, n_coins, latest_listing_minute, vol_scale=1.0, sigma_fixed=None, drift_sd=0.0,
                    rho_range=(0.3, 0.8)):
    """sigma_fixed sets every coin's annualised volatility; the dispersed draw is still consumed so that
    rho, start prices, turnover and listing dates are identical to the default for the same seed."""
    rng = np.random.default_rng([seed, 0])
    sigma = vol_scale * np.clip(np.exp(rng.normal(np.log(0.8), 0.35, n_coins)), 0.4, 1.8)
    if sigma_fixed is not None:
        sigma = np.full(n_coins, float(sigma_fixed))
    return {
        "sigma": sigma.tolist(),
        "rho": rng.uniform(*rho_range, n_coins).tolist(),
        "s0": (10 ** rng.uniform(-4, 3, n_coins)).tolist(),
        "turnover": (10 ** rng.uniform(5, 8.5, n_coins)).tolist(),
        "listing_minute": np.where(rng.random(n_coins) < 0.3,
                                   rng.integers(0, latest_listing_minute // 1440, n_coins) * 1440, 0).tolist(),
        "mu": (np.random.default_rng([seed, 4]).normal(0, drift_sd, n_coins) if drift_sd else np.zeros(n_coins)).tolist(),
    }


def generate_chunk(seed, c, params, start_close, mirror=False):
    """Minute log-return of coin i: sigma_i*sqrt(dt)*(sqrt(rho_i)*z_m + sqrt(1-rho_i)*z_i) - sigma_i^2*dt/2,
    so each price is a martingale; plus mu_i*dt and the collatz baseline increment when configured.
    mirror=True negates every shock, drift and baseline (same path statistics, opposite direction)."""
    rng = np.random.default_rng([seed, 1, c])
    sign = -1.0 if mirror else 1.0
    sigma, rho, turnover = (np.asarray(params[k]) for k in ("sigma", "rho", "turnover"))
    mu = np.asarray(params.get("mu") or np.zeros(len(sigma)))
    ccfg = params.get("collatz")
    n, dt = len(sigma), 1.0 / MINUTES_PER_YEAR
    n_h = CHUNK // 60
    z_m = sign * rng.standard_normal(CHUNK)
    closes = np.empty((n, CHUNK), dtype=np.float32)
    hourly = {k: np.empty((n, n_h), dtype=np.float64) for k in FIELDS}
    last = np.empty(n)
    for i in range(n):
        step = sigma[i] * np.sqrt(dt)
        z = np.sqrt(rho[i]) * z_m + np.sqrt(1 - rho[i]) * sign * rng.standard_normal(CHUNK)
        lr = step * z - 0.5 * sigma[i] ** 2 * dt + sign * mu[i] * dt
        if ccfg and ccfg.get("mode") == "terminal":
            kk, yy, _ = terminal_knots(params["collatz_n0"][i], params["collatz_a"][i],
                                       params["listing_minute"][i], params["delist_minute"][i])
            lr = lr + sign * np.diff(np.interp(np.arange(c * CHUNK - 1, (c + 1) * CHUNK), kk, yy))
        elif ccfg:
            lr = lr + sign * np.diff(collatz_baseline(seed, i, c * CHUNK - 1, (c + 1) * CHUNK, ccfg))
        closes[i] = start_close[i] * np.exp(np.cumsum(lr))
        cl = closes[i].astype(np.float64)
        last[i] = cl[-1]
        o = np.concatenate([[start_close[i]], cl[:-1]]).reshape(n_h, 60)
        cm = cl.reshape(n_h, 60)
        hourly["open"][i], hourly["close"][i] = o[:, 0], cm[:, -1]
        hourly["high"][i] = np.maximum(cm.max(1), o[:, 0])
        hourly["low"][i] = np.minimum(cm.min(1), o[:, 0])
        hret = np.abs(np.log(cm[:, -1] / o[:, 0])) / (step * np.sqrt(60))
        usdt = turnover[i] / 24 * np.exp(0.5 * rng.standard_normal(n_h)) * (0.6 + 0.4 * hret)
        hourly["volume"][i] = usdt / hourly["close"][i]
    return closes, hourly, last


def reflect_chunk(closes, hourly, last, s0):
    """price' = s0^2 / price for every price; high/low swap; USDT turnover (volume * close) kept."""
    k = (s0 ** 2)[:, None]
    usdt = hourly["volume"] * hourly["close"]
    out = {"open": k / hourly["open"], "close": k / hourly["close"],
           "high": k / hourly["low"], "low": k / hourly["high"]}
    out["volume"] = usdt / out["close"]
    return (k / closes.astype(np.float64)).astype(np.float32), out, s0 ** 2 / last


class MarketStore:
    """host/minute/cNNNNN.npy (prunable), host/hourly/cNNNNN.npz (kept forever, small)."""

    def __init__(self, host, seed, params, t0_ns, mirror, reflect=False):
        """reflect=True: the exact chart mirror of the (seed, mirror) market. Every log price is reflected about the
        coin's market-start price s0, i.e. price' = s0**2 / price (always positive); high and low swap, USDT turnover
        is unchanged. A rally in the original becomes an equally steep fall and vice versa."""
        self.host, self.seed, self.params, self.t0_ns, self.mirror = Path(host), seed, params, t0_ns, mirror
        self.reflect = bool(reflect)
        (self.host / "minute").mkdir(exist_ok=True)
        (self.host / "hourly").mkdir(exist_ok=True)
        self.n = len(params["sigma"])
        self._h = {}
        self._hourly_cache = None

    def _hpath(self, c):
        return self.host / "hourly" / f"c{c:05d}.npz"

    def _mpath(self, c):
        return self.host / "minute" / f"c{c:05d}.npy"

    def n_chunks(self):
        c = 0
        while self._hpath(c).exists():
            c += 1
        return c

    def _generate(self, c, write_hourly):
        s0 = np.asarray(self.params["s0"], dtype=float)
        start = s0 if c == 0 else np.load(self._hpath(c - 1))["last_close"]
        if self.reflect and c > 0:
            start = s0 ** 2 / start  # files hold reflected prices; the generator continues the original path
        closes, hourly, last = generate_chunk(self.seed, c, self.params, start, self.mirror)
        if self.reflect:
            closes, hourly, last = reflect_chunk(closes, hourly, last, s0)
        np.save(self._mpath(c), closes)
        if write_hourly:
            np.savez(self._hpath(c), last_close=last, **hourly)
            self._hourly_cache = None

    def ensure(self, k_to, minutes_from=None):
        """Generate every chunk up to minute k_to; regenerate pruned minute files only for [minutes_from, k_to)."""
        c_need = (k_to - 1) // CHUNK
        for c in range(c_need + 1):
            if not self._hpath(c).exists():
                self._generate(c, write_hourly=True)
        if minutes_from is not None:
            for c in range(minutes_from // CHUNK, c_need + 1):
                if not self._mpath(c).exists():
                    self._generate(c, write_hourly=False)

    def prune_minutes(self, k_keep_from):
        for p in (self.host / "minute").glob("c*.npy"):
            c = int(p.stem[1:])
            if (c + 1) * CHUNK <= k_keep_from:
                p.unlink()

    def minutes(self, i, k_from, k_to):
        self.ensure(k_to, minutes_from=k_from)
        out = []
        for c in range(k_from // CHUNK, (k_to - 1) // CHUNK + 1):
            a = np.load(self._mpath(c), mmap_mode="r")
            lo, hi = max(k_from - c * CHUNK, 0), min(k_to - c * CHUNK, CHUNK)
            out.append(np.asarray(a[i, lo:hi], dtype=float))
        return np.concatenate(out)

    def price_at(self, k):
        """Close of minute k-1 for every coin, i.e. the last traded price at time index k."""
        self.ensure(k, minutes_from=k - 1)
        c = (k - 1) // CHUNK
        return np.asarray(np.load(self._mpath(c), mmap_mode="r")[:, (k - 1) - c * CHUNK], dtype=float)

    def hourly(self, h_to):
        self.ensure(h_to * 60)
        if self._hourly_cache is None or self._hourly_cache["close"].shape[1] < h_to:
            parts = [np.load(self._hpath(c)) for c in range(self.n_chunks())]
            self._hourly_cache = {k: np.concatenate([p[k] for p in parts], axis=1) for k in FIELDS}
        return self._hourly_cache

    def hourly_close_at(self, k):
        """Close at minute k-1 for every coin when k is on an hour boundary (works after pruning)."""
        assert k % 60 == 0
        return self.hourly(k // 60)["close"][:, k // 60 - 1]

    def time_of(self, k):
        return pd.Timestamp(self.t0_ns + k * NS_M, tz="UTC")


def frame(hourly, i, h_from, h_to, t0_ns):
    idx = pd.to_datetime(t0_ns + np.arange(h_from, h_to) * NS_H, utc=True)
    return pd.DataFrame({c: hourly[c][i, h_from:h_to] for c in FIELDS}, index=idx)


def resample(df, rule):
    return df.resample(rule, label="left", closed="left").agg(
        {"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"}).dropna()


def minute_bars(closes, k_from, t0_ns, rule):
    c = pd.Series(closes, index=pd.to_datetime(t0_ns + np.arange(k_from, k_from + len(closes)) * NS_M, utc=True))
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
