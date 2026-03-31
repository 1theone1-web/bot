"""
trading_env.py — بيئة التداول المخصصة (Custom Gymnasium Environment)

=========================================================================
الأسس الرياضية لدالة المكافأة المركبة:
=========================================================================

1. العائد اللوغاريتمي (Log Return):
   r_t = ln(V_t / V_{t-1})
   يُستخدم بدلاً من التغير المئوي لأنه يضمن خواص إحصائية أفضل
   (قابلية الجمع عبر الزمن، توزيع أقرب للطبيعي).

2. نسبة سورتينو (Sortino Ratio):
   Sortino = E[R - R_f] / σ_downside
   حيث σ_downside = std(min(R_i - R_f, 0))
   الميزة على شارب: تعاقب فقط التقلب السلبي (الخسارة) وليس الإيجابي.
   يشجع الوكيل على تحقيق أرباح مع تحمل تقلبات صعودية.

3. عقوبة السحب الأقصى (Max Drawdown Penalty):
   DD = (Peak_Value - Current_Value) / Peak_Value
   عقوبة تصاعدية تمنع الوكيل من الاستمرار في الخسارة.

4. عقوبة العمولات:
   penalty = -commission / initial_capital
   تُقلل من التداول العشوائي عديم الفائدة.
=========================================================================
"""

import gymnasium as gym
from gymnasium import spaces
import numpy as np
from config import Config


class TradingEnv(gym.Env):
    """
    بيئة تداول مخصصة متوافقة مع Gymnasium لتدريب وكيل RL.
    تدعم تتبع تاريخ الصفقات ومنحنى قيمة المحفظة للعرض في لوحة التحكم.
    """
    metadata = {'render_modes': ['human']}

    def __init__(self, data_features, price_data, atr_data):
        super(TradingEnv, self).__init__()

        self.df = data_features.values
        self.prices = price_data.values
        self.atr_data = atr_data.values

        self.window_size = Config.WINDOW_SIZE
        self.n_features = self.df.shape[1]

        # مساحة الإجراءات: 0=انتظار، 1=شراء، 2=بيع
        self.action_space = spaces.Discrete(3)

        # مساحة الملاحظة: نافذة زمنية من الميزات + 3 قيم لحالة المحفظة
        obs_shape = (self.window_size, self.n_features + 3)
        self.observation_space = spaces.Box(
            low=-np.inf, high=np.inf, shape=obs_shape, dtype=np.float32
        )

        # المتغيرات اللحظية للحالة
        self.current_step = 0
        self.balance = Config.INITIAL_CAPITAL
        self.crypto_held = 0.0
        self.avg_buy_price = 0.0
        self.net_worth = self.balance
        self.max_net_worth = self.balance

        # تاريخ الأداء (لعرضه في لوحة التحكم)
        self.returns_history = []
        self.portfolio_value_history = []  # منحنى قيمة المحفظة
        self.trade_history = []            # سجل الصفقات

    # ──────────────────────────────────────────────────────
    def reset(self, seed=None, options=None):
        super().reset(seed=seed)
        self.current_step = self.window_size
        self.balance = Config.INITIAL_CAPITAL
        self.crypto_held = 0.0
        self.avg_buy_price = 0.0
        self.net_worth = self.balance
        self.max_net_worth = self.balance
        self.returns_history = []
        self.portfolio_value_history = [self.balance]
        self.trade_history = []
        return self._get_observation(), {}

    # ──────────────────────────────────────────────────────
    def _get_observation(self):
        """بناء ملاحظة الوكيل: نافذة زمنية + حالة المحفظة"""
        frame = self.df[self.current_step - self.window_size: self.current_step]

        portfolio_state = np.array([[
            self.balance / Config.INITIAL_CAPITAL,
            self.crypto_held,
            (self.avg_buy_price / self.prices[self.current_step])
            if self.prices[self.current_step] > 0 else 0.0
        ]] * self.window_size)

        obs = np.concatenate((frame, portfolio_state), axis=1)
        return obs.astype(np.float32)

    # ──────────────────────────────────────────────────────
    def step(self, action):
        current_price = self.prices[self.current_step]
        prev_net_worth = self.net_worth

        commission_paid = 0.0
        step_penalty = 0.0

        # ── الشراء ──
        if action == 1 and self.balance > 0:
            commission_paid = self.balance * Config.COMMISSION_RATE
            self.crypto_held = (self.balance - commission_paid) / current_price
            self.avg_buy_price = current_price
            self.balance = 0.0
            step_penalty -= commission_paid / Config.INITIAL_CAPITAL
            self.trade_history.append({
                'step': self.current_step,
                'action': 'BUY',
                'price': float(current_price),
                'commission': float(commission_paid)
            })

        # ── البيع ──
        elif action == 2 and self.crypto_held > 0:
            gross_fiat = self.crypto_held * current_price
            commission_paid = gross_fiat * Config.COMMISSION_RATE
            pnl = gross_fiat - commission_paid - (self.avg_buy_price * self.crypto_held)
            self.balance = gross_fiat - commission_paid
            self.trade_history.append({
                'step': self.current_step,
                'action': 'SELL',
                'price': float(current_price),
                'pnl': float(pnl),
                'commission': float(commission_paid)
            })
            self.crypto_held = 0.0
            self.avg_buy_price = 0.0
            step_penalty -= commission_paid / Config.INITIAL_CAPITAL

        # ── تحديث قيمة المحفظة ──
        self.net_worth = self.balance + (self.crypto_held * current_price)
        self.max_net_worth = max(self.max_net_worth, self.net_worth)
        self.portfolio_value_history.append(float(self.net_worth))

        # عائد الخطوة للحساب الإحصائي
        step_return = (self.net_worth - prev_net_worth) / (prev_net_worth + 1e-9)
        self.returns_history.append(step_return)

        # ════════════════════════════════════════════════════
        # هندسة المكافأة المركبة (Shaped Reward Engineering)
        # ════════════════════════════════════════════════════

        # 1. العائد اللوغاريتمي — مستقر رياضياً
        base_reward = np.log(self.net_worth / prev_net_worth) if prev_net_worth > 0 else 0.0

        # 2. عقوبة السحب الأقصى
        drawdown = (self.max_net_worth - self.net_worth) / (self.max_net_worth + 1e-9)
        drawdown_penalty = drawdown * 0.5

        # 3. نسبة سورتينو (تعاقب التقلب السلبي فقط)
        #    Sortino = mean(R) / std(R[R < 0])
        sortino_reward = 0.0
        if len(self.returns_history) > 30:
            recent = np.array(self.returns_history[-30:])
            avg_return = np.mean(recent)
            downside_returns = recent[recent < 0]
            if len(downside_returns) > 1:
                downside_std = np.std(downside_returns) + 1e-9
                sortino_reward = avg_return / downside_std
            else:
                # لا تقلب سلبي = نسبة سورتينو مرتفعة جداً (مكافأة)
                sortino_reward = avg_return * 10.0

        # الدالة المركبة النهائية
        reward = (
            base_reward
            + (sortino_reward * 0.1)   # وزن سورتينو
            - drawdown_penalty          # عقوبة السحب
            + step_penalty             # عقوبة العمولات
        )

        self.current_step += 1

        # شروط انتهاء الجولة
        terminated = self.net_worth <= Config.INITIAL_CAPITAL * 0.1  # إفلاس (خسر 90٪)
        truncated = self.current_step >= len(self.prices) - 1

        info = {
            'net_worth': self.net_worth,
            'drawdown': drawdown,
            'sortino': sortino_reward,
            'crypto_held': self.crypto_held,
            'balance': self.balance,
            'n_trades': len(self.trade_history),
        }

        return self._get_observation(), reward, terminated, truncated, info

    # ──────────────────────────────────────────────────────
    def get_performance_summary(self):
        """ملخص أداء الجولة للاستخدام في التقارير"""
        total_return = (self.net_worth - Config.INITIAL_CAPITAL) / Config.INITIAL_CAPITAL
        n_trades = len(self.trade_history)

        if len(self.returns_history) > 1:
            avg_r = np.mean(self.returns_history)
            std_r = np.std(self.returns_history) + 1e-9
            sharpe = avg_r / std_r * np.sqrt(8760)  # سنوي لإطار 1h

            downside = np.array(self.returns_history)
            downside = downside[downside < 0]
            sortino = (avg_r / (np.std(downside) + 1e-9)) * np.sqrt(8760) if len(downside) > 0 else 0.0
        else:
            sharpe = sortino = 0.0

        max_dd = (max(self.portfolio_value_history, default=Config.INITIAL_CAPITAL)
                  - min(self.portfolio_value_history, default=Config.INITIAL_CAPITAL))
        max_dd_pct = max_dd / (max(self.portfolio_value_history, default=Config.INITIAL_CAPITAL) + 1e-9)

        return {
            'total_return_pct': round(total_return * 100, 2),
            'final_net_worth': round(self.net_worth, 2),
            'n_trades': n_trades,
            'sharpe_ratio': round(sharpe, 3),
            'sortino_ratio': round(sortino, 3),
            'max_drawdown_pct': round(max_dd_pct * 100, 2),
        }
