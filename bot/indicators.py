import numpy as np
import pandas as pd

def compute_1h_signals(m5_df: pd.DataFrame, ema_period: int = 200, adx_period: int = 14) -> dict:
    df = m5_df.copy()
    df["timestamp"] = pd.to_datetime(df["time"], unit="s", utc=True)
    df = df.set_index("timestamp").sort_index()

    # Resample M5 to 1H OHLC
    h1 = df.resample("1h").agg({
        "open": "first",
        "high": "max",
        "low": "min",
        "close": "last",
    }).dropna()

    # Drop incomplete current hour candle so signals never repaint
    if len(h1) > 1:
        h1 = h1.iloc[:-1]

    # 1H EMA-200
    h1["ema200"] = h1["close"].ewm(span=ema_period, adjust=False).mean()

    # 1H Wilder ADX-14
    high = h1["high"]
    low = h1["low"]
    close = h1["close"]

    up_move = high.diff()
    down_move = -low.diff()

    plus_dm = np.where((up_move > down_move) & (up_move > 0), up_move, 0.0)
    minus_dm = np.where((down_move > up_move) & (down_move > 0), down_move, 0.0)

    tr = pd.concat([
        high - low,
        (high - close.shift(1)).abs(),
        (low - close.shift(1)).abs(),
    ], axis=1).max(axis=1)

    atr = tr.ewm(alpha=1 / adx_period, adjust=False).mean()
    plus_di = 100 * pd.Series(plus_dm, index=h1.index).ewm(alpha=1 / adx_period, adjust=False).mean() / atr
    minus_di = 100 * pd.Series(minus_dm, index=h1.index).ewm(alpha=1 / adx_period, adjust=False).mean() / atr

    dx = 100 * (plus_di - minus_di).abs() / (plus_di + minus_di).replace(0, np.nan)
    h1["adx"] = dx.ewm(alpha=1 / adx_period, adjust=False).mean()

    latest = h1.iloc[-1]
    last_m5_close = float(df["close"].iloc[-1])

    return {
        "m5_close": last_m5_close,
        "ema200": float(latest["ema200"]),
        "adx": float(latest["adx"]),
        "h1_time": str(h1.index[-1]),
    }