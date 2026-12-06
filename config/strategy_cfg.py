from dataclasses import dataclass, field


@dataclass
class StrategyConfig:
    name: str = "Rank1_MaxYield"
    trend_mode: str = "EMA200_BIDIR"       # BUY + SELL around 1H EMA-200
    adx_max: float | None = None           # ADX OFF (Rank #1)
    entry_mode: str = "IMMEDIATE"
    grid_step_dollars: float = 5.0
    base_lot: float = 0.10
    multiplier: float = 1.8
    basket_tp_dollars: float = 24.0
    max_levels: int = 5
    hard_stop_pct: float = 12.0
    fixed_stop_base_dollars: float = 100_000.0  # Fixed $100k base (no compounding)
    cooldown_bars_m5: int = 288            # 24h on M5 (288 * 5m)
    poll_seconds: float = 5.0
    enable_news_blackout: bool = True
    news_pre_hours: float = 2.5
    news_post_hours: float = 4.0           # 2.5h + 4.0h = 6.5h window
    news_events: list[str] = field(default_factory=lambda: ["NFP", "CPI", "FOMC", "GDP", "PCE"])