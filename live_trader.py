"""
live_trader.py — محرك التداول الحي مع حفظ الحالة لـ Dashboard

=========================================================================
إدارة المخاطر الديناميكية (Dynamic Risk Management بـ ATR):

لماذا ATR؟
  ATR (Average True Range) يقيس متوسط التذبذب الحقيقي للسعر خلال فترة.
  في أسواق متقلبة مثل الكريبتو، وقف الخسارة الثابت يُفعَّل بسرعة كبيرة
  أو بطيئة جداً. ATR يجعل SL و TP يتكيفان مع التقلب الحالي:

  SL = entry_price - (ATR × 1.5)
  TP = entry_price + (ATR × 3.0)

  نسبة مخاطرة لعائد = 1:2 (لكل 1.5 ATR مخاطرة → 3 ATR هدف)
=========================================================================
"""

import os
import sys
import json
import time
import logging
import numpy as np
import schedule
from datetime import datetime

# ── إعداد السجل ──────────────────────────────────────────────────────────
_BASE_DIR = os.path.dirname(os.path.abspath(__file__))
_LOG_FILE = os.path.join(_BASE_DIR, "bot_log.txt")
_STATE_FILE = os.path.join(_BASE_DIR, "bot_state.json")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(message)s",
    datefmt="[%a %b %d %H:%M:%S %Y]",
    handlers=[
        logging.FileHandler(_LOG_FILE, encoding="utf-8"),
        logging.StreamHandler(sys.stdout),
    ]
)
log = logging.getLogger("bot")

from binance.client import Client
from stable_baselines3 import PPO
from data_loader import DataLoader
from config import Config

# استيراد الـ Telegram notifier إن وُجد
try:
    from telegram_notifier import send_telegram_message
except ImportError:
    def send_telegram_message(msg): pass


# ──────────────────────────────────────────────────────────────────────────
class LiveTrader:
    """
    محرك التنفيذ الحي للتداول.
    يجلب البيانات الحية كل ساعة، يقدمها للنموذج، وينفذ القرارات.
    يحفظ الحالة في bot_state.json لعرضها في لوحة التحكم.
    """

    def __init__(self, model_path: str):
        self.loader = DataLoader()
        self.client = self.loader.client
        self.model  = PPO.load(model_path)

        self.symbol      = Config.SYMBOL
        self.window_size = Config.WINDOW_SIZE

        # حالة الصفقة المفتوحة
        self.active_trade  = False
        self.entry_price   = 0.0
        self.sl_price      = 0.0
        self.tp_price      = 0.0
        self.trade_history = []  # سجل الصفقات للعرض

        # إحصائيات الجلسة
        self.session_returns   = []
        self.session_start     = datetime.now().isoformat()
        self.total_pnl         = 0.0
        self.n_wins            = 0
        self.n_losses          = 0

        self._save_state("IDLE", 0.0, 0.0, 0.0)
        log.info(f"LiveTrader initialised. Symbol: {self.symbol}")

    # ── جلب الحالة الحالية للسوق ─────────────────────────────────────────
    def get_latest_state(self):
        df      = self.loader.fetch_historical_data(lookback="250 hours ago UTC")
        df_feat = self.loader.feature_engineering(df)
        df_norm, prices, atrs = self.loader.normalize_data(df_feat)

        latest_features = df_norm.values[-self.window_size:]
        current_price   = float(prices.iloc[-1])
        current_atr     = float(atrs.iloc[-1])

        # جلب الرصيد من Binance API
        try:
            base_asset    = self.symbol.replace("USDT", "")
            base_balance  = float(self.client.get_asset_balance(asset=base_asset)['free'])
            quote_balance = float(self.client.get_asset_balance(asset='USDT')['free'])
        except Exception:
            base_balance, quote_balance = 0.0, Config.INITIAL_CAPITAL

        total_est = quote_balance + base_balance * current_price

        portfolio_state = np.array([[
            quote_balance / (total_est + 1e-9),
            base_balance,
            (self.entry_price / current_price) if current_price > 0 else 0.0
        ]] * self.window_size)

        obs = np.concatenate((latest_features, portfolio_state), axis=1)
        return obs.astype(np.float32), current_price, current_atr, quote_balance, base_balance

    # ── إدارة المخاطر الديناميكية ─────────────────────────────────────────
    def manage_risk(self, current_price: float) -> bool:
        """
        يفحص SL/TP في كل دورة، ويبيع إذا تُفعِّل أيٍّ منهما.
        يعود True إذا تم تنفيذ صفقة طارئة.
        """
        if not self.active_trade:
            return False

        if current_price <= self.sl_price:
            log.info(f"⛔ [STOP LOSS] Triggered at {current_price:.2f} (SL={self.sl_price:.2f})")
            self._execute_trade("SELL", current_price, triggered_by="SL")
            return True

        if current_price >= self.tp_price:
            log.info(f"✅ [TAKE PROFIT] Triggered at {current_price:.2f} (TP={self.tp_price:.2f})")
            self._execute_trade("SELL", current_price, triggered_by="TP")
            return True

        return False

    # ── تنفيذ أمر التداول ─────────────────────────────────────────────────
    def _execute_trade(self, side: str, price: float, atr: float = 0.0,
                       triggered_by: str = "AGENT"):
        try:
            timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

            if side == "BUY" and not self.active_trade:
                # ── حساب SL و TP ديناميكياً بـ ATR ──
                self.sl_price    = price - (atr * Config.ATR_MULTIPLIER_SL)
                self.tp_price    = price + (atr * Config.ATR_MULTIPLIER_TP)
                self.entry_price = price
                self.active_trade = True

                record = {
                    'time': timestamp, 'action': 'BUY',
                    'price': price, 'sl': self.sl_price,
                    'tp': self.tp_price, 'atr': atr
                }
                self.trade_history.append(record)
                msg = (
                    f"🟢 [BUY] *Signal Executed*\n"
                    f"Symbol: {self.symbol}\n"
                    f"Entry : {price:.2f}\n"
                    f"SL    : {self.sl_price:.2f}\n"
                    f"TP    : {self.tp_price:.2f}\n"
                    f"ATR   : {atr:.2f}"
                )
                log.info(f"[BUY] price={price:.2f} SL={self.sl_price:.2f} TP={self.tp_price:.2f}")
                send_telegram_message(msg)

            elif side == "SELL" and self.active_trade:
                pnl = price - self.entry_price
                self.total_pnl += pnl
                pnl_pct = (pnl / self.entry_price) * 100
                self.session_returns.append(pnl_pct / 100)

                if pnl >= 0:
                    self.n_wins += 1
                else:
                    self.n_losses += 1

                record = {
                    'time': timestamp, 'action': 'SELL',
                    'price': price, 'pnl': pnl,
                    'pnl_pct': pnl_pct, 'trigger': triggered_by
                }
                self.trade_history.append(record)

                msg = (
                    f"🔴 [SELL] *Signal Executed*\n"
                    f"Symbol : {self.symbol}\n"
                    f"Exit   : {price:.2f}\n"
                    f"P&L    : {pnl_pct:+.2f}%\n"
                    f"Trigger: {triggered_by}"
                )
                log.info(f"[SELL] price={price:.2f} PnL={pnl_pct:+.2f}% trigger={triggered_by}")
                send_telegram_message(msg)

                self.active_trade  = False
                self.entry_price   = 0.0
                self.sl_price      = 0.0
                self.tp_price      = 0.0

        except Exception as e:
            log.error(f"Trade execution error: {e}")

    # ── حفظ الحالة لـ Dashboard ───────────────────────────────────────────
    def _save_state(self, last_action: str, price: float,
                    quote_bal: float, base_bal: float):
        """
        يحفظ حالة البوت كـ JSON ليقرأها الـ Dashboard.
        يُحسب Sortino Ratio من سجل العوائد الحالي.
        """
        # نسبة سورتينو للجلسة
        sortino = 0.0
        if len(self.session_returns) > 3:
            r = np.array(self.session_returns)
            downside = r[r < 0]
            if len(downside) > 0:
                sortino = round(np.mean(r) / (np.std(downside) + 1e-9), 3)

        total_trades = len([t for t in self.trade_history if t.get('action') == 'SELL'])
        win_rate = (self.n_wins / total_trades * 100) if total_trades > 0 else 0.0

        state = {
            'timestamp':      datetime.now().isoformat(),
            'session_start':  self.session_start,
            'symbol':         self.symbol,
            'last_action':    last_action,
            'last_price':     round(price, 2),
            'active_trade':   self.active_trade,
            'entry_price':    round(self.entry_price, 2),
            'sl_price':       round(self.sl_price, 2),
            'tp_price':       round(self.tp_price, 2),
            'quote_balance':  round(quote_bal, 2),
            'base_balance':   round(base_bal, 8),
            'total_pnl':      round(self.total_pnl, 2),
            'n_trades':       total_trades,
            'n_wins':         self.n_wins,
            'n_losses':       self.n_losses,
            'win_rate':       round(win_rate, 1),
            'sortino_ratio':  sortino,
            'trade_history':  self.trade_history[-30:],
        }

        with open(_STATE_FILE, 'w', encoding='utf-8') as f:
            json.dump(state, f, ensure_ascii=False, indent=2)

    # ── دورة الاستراتيجية الرئيسية ────────────────────────────────────────
    def run_strategy(self):
        """ينفذ دورة واحدة: جلب بيانات → قرار الوكيل → تنفيذ → حفظ الحالة"""
        try:
            log.info("─" * 50)
            log.info("Running strategy tick...")

            obs, price, atr, quote_bal, base_bal = self.get_latest_state()

            # فحص SL/TP أولاً
            risk_triggered = self.manage_risk(price)

            if not risk_triggered:
                # قرار الوكيل
                obs_batch = np.expand_dims(obs, axis=0)
                action, _ = self.model.predict(obs_batch, deterministic=True)
                action = int(action[0])

                action_names = {0: "HOLD", 1: "BUY", 2: "SELL"}
                last_action = action_names[action]
                log.info(f"[AGENT] Decision: {last_action} | Price: {price:.2f} | ATR: {atr:.2f}")

                if action == 1 and not self.active_trade:
                    self._execute_trade("BUY", price, atr=atr)
                elif action == 2 and self.active_trade:
                    self._execute_trade("SELL", price, triggered_by="AGENT")
                elif action == 0:
                    log.info(f"[HOLD] No action taken.")
            else:
                last_action = "SL/TP"

            self._save_state(last_action, price, quote_bal, base_bal)

        except Exception as e:
            log.error(f"Strategy error: {e}")
            self._save_state("ERROR", 0.0, 0.0, 0.0)


# ──────────────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    model_file = os.path.join(_BASE_DIR, "ppo_binance_bot.zip")

    if not os.path.exists(model_file):
        log.error(f"Model not found: '{model_file}'. Run train_agent.py first.")
        sys.exit(1)

    log.info("=" * 50)
    log.info(f"  RL Trading Bot Started!")
    log.info(f"  Symbol : {Config.SYMBOL}")
    log.info(f"  TF     : {Config.TIMEFRAME}")
    log.info("=" * 50)

    trader = LiveTrader(model_path=model_file)

    start_msg = (
        f"🤖 *RL Bot Started!*\n"
        f"Symbol: {Config.SYMBOL}\n"
        f"Running every hour. ATR-based SL/TP active."
    )
    send_telegram_message(start_msg)

    # تشغيل فوري أول مرة
    trader.run_strategy()

    # جدولة التشغيل كل ساعة
    schedule.every().hour.at(":00").do(trader.run_strategy)

    while True:
        schedule.run_pending()
        time.sleep(1)
