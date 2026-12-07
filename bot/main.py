import os
import time
from datetime import datetime, timedelta, timezone
from dotenv import load_dotenv

from config.strategy_cfg import StrategyConfig
from bot.indicators import compute_1h_signals
from bot.mt5_bridge import MT5Bridge
from bot.news_filter import is_in_news_blackout


def run_bot():
    load_dotenv()
    cfg = StrategyConfig()
    cfg.symbol = os.getenv("MT5_SYMBOL", "XAUUSDm")
    cfg.magic = int(os.getenv("MAGIC_NUMBER", "20261205"))

    bridge = MT5Bridge(
        login=int(os.environ["MT5_LOGIN"]),
        password=os.environ["MT5_PASSWORD"],
        server=os.environ["MT5_SERVER"],
        symbol=cfg.symbol,
        magic=cfg.magic,
        deviation=20,
    )

    if not bridge.connect(path=os.getenv("MT5_PATH")):
        return

    cooldown_until = datetime.min.replace(tzinfo=timezone.utc)
    last_bar_time = None
    fixed_stop_dollars = cfg.fixed_stop_base_dollars * (cfg.hard_stop_pct / 100.0)

    print(
        f"[STARTED] Rank #1 Engine on {cfg.symbol} | "
        f"BaseLot={cfg.base_lot} | Mult={cfg.multiplier}x | TP=${cfg.basket_tp_dollars} | "
        f"FixedStop=${fixed_stop_dollars:.0f} (on ${cfg.fixed_stop_base_dollars:.0f})"
    )

    try:
        while True:
            now_utc = datetime.now(timezone.utc)
            positions = bridge.get_bot_positions()

            # 1. Tick-level Basket Monitoring (TP & Fixed $100k Hard Equity Stop)
            if positions:
                net_floating = sum(p.profit + p.swap for p in positions)

                if net_floating <= -fixed_stop_dollars:
                    print(f"[HARD STOP TRIGGERED] Floating={net_floating:.2f} <= -{fixed_stop_dollars:.2f}")
                    bridge.close_all_bot_positions(reason="HARD_STOP_12PCT_100K")
                    cooldown_until = now_utc + timedelta(hours=cfg.cooldown_bars_m5 * 5 / 60.0)
                    time.sleep(cfg.poll_seconds)
                    continue

                if net_floating >= cfg.basket_tp_dollars:
                    print(f"[TP HIT] Net Floating={net_floating:.2f} >= {cfg.basket_tp_dollars:.2f}")
                    bridge.close_all_bot_positions(reason="BASKET_TP")
                    time.sleep(cfg.poll_seconds)
                    continue

            # 2. Bar-Close Evaluation (Only once per new confirmed M5 bar)
            m5_df = bridge.get_confirmed_m5_bars(count=3000)
            latest_bar_time = int(m5_df["time"].iloc[-1])

            if latest_bar_time != last_bar_time:
                last_bar_time = latest_bar_time
                sig = compute_1h_signals(m5_df, 200, 14)
                tick = bridge.get_tick()

                # Refresh positions
                positions = bridge.get_bot_positions()

                # Case A: No active basket -> Check News Blackout, Cooldown & 1H EMA-200 Entry (ADX OFF)
                if not positions:
                    if now_utc < cooldown_until:
                        print(f"[COOLDOWN] Waiting until {cooldown_until.isoformat()}")
                    elif cfg.enable_news_blackout and is_in_news_blackout(
                        now_utc=now_utc,
                        pre_hours=cfg.news_pre_hours,
                        post_hours=cfg.news_post_hours,
                        selected_events=cfg.news_events,
                    )[0]:
                        print("[NEWS BLACKOUT] Skipping new L1 entry during high-impact US news window.")
                    elif cfg.adx_max is not None and sig.get("adx", 0.0) > cfg.adx_max:
                        pass
                    else:
                        m5_close = sig["m5_close"]
                        ema200_1h = sig["ema200"]
                        print(
                            f"[EMA_CHECK] sym={cfg.symbol} m5_close={m5_close:.3f} ema200_1h={ema200_1h:.3f} "
                            f"diff={m5_close - ema200_1h:+.3f} dir={'BUY' if m5_close > ema200_1h else 'SELL'} "
                            f"open_orders={len(positions)}",
                            flush=True,
                        )
                        if m5_close > ema200_1h:
                            bridge.open_market_order("BUY", cfg.base_lot, level=1)
                        elif m5_close < ema200_1h:
                            bridge.open_market_order("SELL", cfg.base_lot, level=1)

                # Case B: Active basket -> Check Grid Step ($5.00 adverse move) up to max_levels
                else:
                    level = len(positions)
                    if level < cfg.max_levels and tick is not None:
                        first_pos = positions[0]
                        last_pos = positions[-1]
                        is_buy_basket = first_pos.type == 0  # POSITION_TYPE_BUY
                        next_lot = round(cfg.base_lot * (cfg.multiplier ** level), 2)

                        if is_buy_basket and tick.ask <= (last_pos.price_open - cfg.grid_step_dollars):
                            bridge.open_market_order("BUY", next_lot, level=level + 1)

                        elif (not is_buy_basket) and tick.bid >= (last_pos.price_open + cfg.grid_step_dollars):
                            bridge.open_market_order("SELL", next_lot, level=level + 1)

            time.sleep(cfg.poll_seconds)

    except KeyboardInterrupt:
        print("[STOPPED] Bot interrupted by user.")
    finally:
        bridge.shutdown()


if __name__ == "__main__":
    run_bot()