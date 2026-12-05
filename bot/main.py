import os
import time
from datetime import datetime, timedelta, timezone
from dotenv import load_dotenv

from config.strategy_cfg import Rank3Config
from bot.indicators import compute_1h_signals
from bot.mt5_bridge import MT5Bridge

def run_bot():
    load_dotenv()
    cfg = Rank3Config(
        symbol=os.getenv("MT5_SYMBOL", "XAUUSD"),
        magic=int(os.getenv("MAGIC_NUMBER", "20261205")),
    )

    bridge = MT5Bridge(
        login=int(os.environ["MT5_LOGIN"]),
        password=os.environ["MT5_PASSWORD"],
        server=os.environ["MT5_SERVER"],
        symbol=cfg.symbol,
        magic=cfg.magic,
        deviation=cfg.deviation,
    )

    if not bridge.connect(path=os.getenv("MT5_PATH")):
        return
    
    if not bridge.connect():
        return
    
   

    cooldown_until = datetime.min.replace(tzinfo=timezone.utc)
    last_bar_time = None
    peak_balance, _ = bridge.get_account_equity()

    print(f"[STARTED] Rank #3 Live/Demo Engine running on {cfg.symbol}...")

    try:
        while True:
            now_utc = datetime.now(timezone.utc)
            balance, equity = bridge.get_account_equity()
            peak_balance = max(peak_balance, balance)

            positions = bridge.get_bot_positions()

            # 1. Tick-level Basket Monitoring (TP & 12% Hard Equity Stop)
            if positions:
                net_floating = sum(p.profit + p.swap for p in positions)
                dd_limit = peak_balance * cfg.max_equity_dd_pct

                if net_floating <= -dd_limit:
                    print(f"[HARD STOP TRIGGERED] Floating={net_floating:.2f} <= -{dd_limit:.2f}")
                    bridge.close_all_bot_positions(reason="HARD_STOP")
                    cooldown_until = now_utc + timedelta(hours=cfg.cooldown_hours)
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
                sig = compute_1h_signals(m5_df, cfg.ema_period, cfg.adx_period)
                tick = bridge.get_tick()

                # Refresh positions
                positions = bridge.get_bot_positions()

                # Case A: No active basket -> Check Entry (EMA200_BIDIR & ADX < 30)
                if not positions:
                    if now_utc < cooldown_until:
                        print(f"[COOLDOWN] Waiting until {cooldown_until.isoformat()}")
                    elif sig["adx"] < cfg.adx_max:
                        if sig["m5_close"] > sig["ema200"]:
                            bridge.open_market_order("BUY", cfg.base_lot, level=1)
                        elif sig["m5_close"] < sig["ema200"]:
                            bridge.open_market_order("SELL", cfg.base_lot, level=1)

                # Case B: Active basket -> Check Grid Step ($5.00 adverse move) up to Level 5
                else:
                    level = len(positions)
                    if level < cfg.max_levels:
                        first_pos = positions[0]
                        last_pos = positions[-1]
                        is_buy_basket = first_pos.type == 0  # POSITION_TYPE_BUY

                        if is_buy_basket and tick.ask <= (last_pos.price_open - cfg.grid_step_dollars):
                            next_lot = cfg.base_lot * (cfg.lot_multiplier ** level)
                            bridge.open_market_order("BUY", next_lot, level=level + 1)

                        elif (not is_buy_basket) and tick.bid >= (last_pos.price_open + cfg.grid_step_dollars):
                            next_lot = cfg.base_lot * (cfg.lot_multiplier ** level)
                            bridge.open_market_order("SELL", next_lot, level=level + 1)

            time.sleep(cfg.poll_seconds)

    except KeyboardInterrupt:
        print("[STOPPED] Bot interrupted by user.")
    finally:
        bridge.shutdown()

if __name__ == "__main__":
    run_bot()