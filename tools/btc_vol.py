"""Realised BTC volatility from Binance BTCUSDT daily closes (annualised with sqrt(365))."""
import json
import time
import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd

OUT = Path(__file__).resolve().parent.parent / "data" / "btc" / "btcusdt_1d.json"


def fetch():
    rows, start = [], 1502928000000  # 2017-08-17, first BTCUSDT day on Binance
    while True:
        url = f"https://api.binance.com/api/v3/klines?symbol=BTCUSDT&interval=1d&limit=1000&startTime={start}"
        d = json.load(urllib.request.urlopen(url, timeout=30))
        rows += d
        if len(d) < 1000:
            break
        start = d[-1][0] + 86_400_000
        time.sleep(0.3)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(rows))


if __name__ == "__main__":
    if not OUT.exists():
        fetch()
    r = json.loads(OUT.read_text())
    close = pd.Series([float(x[4]) for x in r], index=pd.to_datetime([x[0] for x in r], unit="ms"))
    lr = np.log(close).diff().dropna()
    ann = np.sqrt(365)
    by_year = lr.groupby(lr.index.year).std() * ann
    print(f"{close.index[0].date()} -> {close.index[-1].date()}, {len(close)} days")
    print("annualised vol by calendar year:\n" + by_year.round(3).to_string())
    roll = lr.rolling(365).std() * ann
    print(f"rolling 365d: median {roll.median():.3f}, max {roll.max():.3f} (window ending {roll.idxmax().date()})")
    hi = by_year.loc[[2018, 2020, 2021]]
    print(f"high-volatility years 2018/2020/2021 mean: {hi.mean():.3f}")
