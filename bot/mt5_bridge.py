import os
import sys
import pandas as pd

if sys.platform == "win32":
    import MetaTrader5 as mt5
else:
    mt5 = None


class MT5Bridge:
    def __init__(
        self,
        login: int,
        password: str,
        server: str,
        symbol: str,
        magic: int,
        deviation: int = 20,
        terminal_path: str | None = None,
    ):
        self.login = login
        self.password = password
        self.server = server
        self.symbol = symbol
        self.magic = magic
        self.deviation = deviation
        self.terminal_path = terminal_path or os.getenv("MT5_PATH")

    def connect(self, path: str | None = None) -> bool:
        if mt5 is None:
            raise RuntimeError("MetaTrader5 package only runs on Windows (win32).")

        exe_path = path or self.terminal_path
        if exe_path:
            self.terminal_path = exe_path
            ok = mt5.initialize(exe_path, login=self.login, password=self.password, server=self.server)
        else:
            ok = mt5.initialize(login=self.login, password=self.password, server=self.server)

        if not ok:
            print(f"[ERROR] MT5 initialize failed: {mt5.last_error()}")
            return False

        if not mt5.symbol_select(self.symbol, True):
            print(f"[ERROR] Failed to select symbol {self.symbol}")
            return False

        acc = mt5.account_info()
        if acc is None:
            print(f"[ERROR] account_info() returned None: {mt5.last_error()}")
            return False

        print(f"[CONNECTED] Login={acc.login} | Balance={acc.balance:.2f} | Equity={acc.equity:.2f}")
        return True

    def ensure_connected(self) -> bool:
        if mt5 is None:
            return False
        if mt5.account_info() is None:
            return self.connect(self.terminal_path)
        return True

    def shutdown(self):
        if mt5 is not None:
            mt5.shutdown()

    def get_account_equity(self) -> tuple[float, float]:
        self.ensure_connected()
        acc = mt5.account_info()
        if acc is None:
            raise RuntimeError(f"Failed to read account_info: {mt5.last_error()}")
        return float(acc.balance), float(acc.equity)

    def get_confirmed_m5_bars(self, count: int = 3000) -> pd.DataFrame:
        self.ensure_connected()
        # start_pos=1 skips currently forming M5 candle
        rates = mt5.copy_rates_from_pos(self.symbol, mt5.TIMEFRAME_M5, 1, count)
        if rates is None or len(rates) == 0:
            raise RuntimeError(f"Failed to fetch M5 bars: {mt5.last_error()}")
        return pd.DataFrame(rates)

    def get_tick(self):
        self.ensure_connected()
        return mt5.symbol_info_tick(self.symbol)

    def get_bot_positions(self) -> list:
        self.ensure_connected()
        positions = mt5.positions_get(symbol=self.symbol)
        if positions is None:
            return []
        bot_pos = [p for p in positions if p.magic == self.magic]
        return sorted(bot_pos, key=lambda x: x.time)

    def normalize_lot(self, raw_lot: float) -> float:
        info = mt5.symbol_info(self.symbol)
        step = info.volume_step
        rounded = round(raw_lot / step) * step
        return max(info.volume_min, min(info.volume_max, round(rounded, 2)))

    def open_market_order(self, side: str, lot: float, level: int) -> bool:
        tick = self.get_tick()
        if tick is None:
            return False
        is_buy = side.upper() == "BUY"
        order_type = mt5.ORDER_TYPE_BUY if is_buy else mt5.ORDER_TYPE_SELL
        price = tick.ask if is_buy else tick.bid
        vol = self.normalize_lot(lot)

        request = {
            "action": mt5.TRADE_ACTION_DEAL,
            "symbol": self.symbol,
            "volume": vol,
            "type": order_type,
            "price": price,
            "deviation": self.deviation,
            "magic": self.magic,
            "comment": f"Rank3_L{level}",
            "type_time": mt5.ORDER_TIME_GTC,
            "type_filling": mt5.ORDER_FILLING_IOC,
        }
        result = mt5.order_send(request)
        if result is None or result.retcode != mt5.TRADE_RETCODE_DONE:
            print(f"[ORDER FAILED] Side={side} Lot={vol} L={level} | Result={result}")
            return False
        print(f"[ORDER OPENED] {side} {vol} {self.symbol} @ {result.price:.2f} (L{level})")
        return True

    def close_all_bot_positions(self, reason: str = "TP") -> bool:
        positions = self.get_bot_positions()
        all_ok = True
        for pos in positions:
            tick = self.get_tick()
            is_buy = pos.type == mt5.POSITION_TYPE_BUY
            close_type = mt5.ORDER_TYPE_SELL if is_buy else mt5.ORDER_TYPE_BUY
            close_price = tick.bid if is_buy else tick.ask

            request = {
                "action": mt5.TRADE_ACTION_DEAL,
                "symbol": self.symbol,
                "position": pos.ticket,
                "volume": pos.volume,
                "type": close_type,
                "price": close_price,
                "deviation": self.deviation,
                "magic": self.magic,
                "comment": f"Close_{reason}",
                "type_time": mt5.ORDER_TIME_GTC,
                "type_filling": mt5.ORDER_FILLING_IOC,
            }
            res = mt5.order_send(request)
            if res is None or res.retcode != mt5.TRADE_RETCODE_DONE:
                print(f"[CLOSE FAILED] Ticket={pos.ticket} | Result={res}")
                all_ok = False
        if all_ok and positions:
            print(f"[BASKET CLOSED] Reason={reason} | Orders={len(positions)}")
        return all_ok