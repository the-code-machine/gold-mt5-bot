from dataclasses import dataclass

@dataclass(frozen=True)
class Rank3Config:
    # Symbol & Execution
    symbol: str = "XAUUSD"
    magic: int = 20261205
    poll_seconds: int = 5
    deviation: int = 20

    # Trend & Volatility Filters (1H resampled from M5)
    ema_period: int = 200
    adx_period: int = 14
    adx_max: float = 30.0

    # Grid & Martingale Recovery (Rank #3: FIXED_5$ | 1.4x | Max 5 Levels)
    base_lot: float = 0.08
    lot_multiplier: float = 1.4
    max_levels: int = 5
    grid_step_dollars: float = 5.0

    # Profit Target & Circuit Breaker
    basket_tp_dollars: float = 24.0
    max_equity_dd_pct: float = 0.12  # 12% hard equity stop
    cooldown_hours: int = 4          # Pause 4h after hard stop