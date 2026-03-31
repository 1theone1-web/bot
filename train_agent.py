"""
train_agent.py — التدريب مع Optuna Hyperparameter Tuning + حفظ Metrics للـ Dashboard

=========================================================================
منهجية التدريب:
1. Walk-Forward Validation: تقسيم 80٪ تدريب / 20٪ تحقق
2. Optuna: بحث عن أفضل معلمات PPO
3. حفظ training_metrics.json بعد التدريب للعرض في لوحة التحكم
=========================================================================
"""

import os
import json
import optuna
import numpy as np
from stable_baselines3 import PPO
from stable_baselines3.common.vec_env import DummyVecEnv
from stable_baselines3.common.callbacks import BaseCallback
from data_loader import DataLoader
from trading_env import TradingEnv
from config import Config

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
METRICS_FILE = os.path.join(BASE_DIR, "training_metrics.json")


# ──────────────────────────────────────────────────────────────────────────
# Callback لتتبع أداء التدريب
# ──────────────────────────────────────────────────────────────────────────
class MetricsCallback(BaseCallback):
    """يتتبع net_worth و reward خلال التدريب لحفظها لاحقاً"""
    def __init__(self, verbose=0):
        super().__init__(verbose)
        self.episode_rewards = []
        self.episode_net_worths = []

    def _on_step(self) -> bool:
        if self.locals.get('dones') is not None:
            for i, done in enumerate(self.locals['dones']):
                if done and self.locals.get('infos'):
                    info = self.locals['infos'][i]
                    if 'net_worth' in info:
                        self.episode_net_worths.append(info['net_worth'])
                    if 'episode' in info:
                        self.episode_rewards.append(info['episode']['r'])
        return True


# ──────────────────────────────────────────────────────────────────────────
# تقسيم البيانات (Walk-Forward Split)
# ──────────────────────────────────────────────────────────────────────────
def split_data(df, price_data, atr_data, train_ratio=0.8):
    """
    تقسيم زمني صارم: لا تسرب بيانات بين مرحلة التدريب والتحقق.
    Walk-Forward يضمن أن التحقق يتم دائماً على بيانات مستقبلية.
    """
    split_idx = int(len(df) * train_ratio)
    train = (df.iloc[:split_idx], price_data.iloc[:split_idx], atr_data.iloc[:split_idx])
    val   = (df.iloc[split_idx:], price_data.iloc[split_idx:], atr_data.iloc[split_idx:])
    return train, val


# ──────────────────────────────────────────────────────────────────────────
# دالة هدف Optuna
# ──────────────────────────────────────────────────────────────────────────
def optimize_ppo(trial, train_data, val_data):
    """
    دالة الهدف: Optuna تختبر مجموعات مختلفة من المعلمات لإيجاد الأمثل.
    نعيد قيمة net_worth على بيانات التحقق كمقياس للتعميم.
    """
    learning_rate = trial.suggest_float('learning_rate', 1e-5, 1e-3, log=True)
    gamma         = trial.suggest_categorical('gamma', [0.9, 0.95, 0.99, 0.999])
    batch_size    = trial.suggest_categorical('batch_size', [64, 128, 256])
    n_steps       = trial.suggest_categorical('n_steps', [512, 1024, 2048])
    ent_coef      = trial.suggest_float('ent_coef', 1e-8, 1e-2, log=True)
    clip_range    = trial.suggest_categorical('clip_range', [0.1, 0.2, 0.3])

    env = DummyVecEnv([lambda: TradingEnv(*train_data)])

    model = PPO(
        'MlpPolicy', env,
        learning_rate=learning_rate,
        gamma=gamma,
        batch_size=batch_size,
        n_steps=n_steps,
        ent_coef=ent_coef,
        clip_range=clip_range,
        verbose=0
    )
    model.learn(total_timesteps=30_000)

    # تقييم على بيانات التحقق
    val_env = DummyVecEnv([lambda: TradingEnv(*val_data)])
    obs = val_env.reset()
    done = False
    final_net_worth = Config.INITIAL_CAPITAL

    for _ in range(len(val_data[0]) - Config.WINDOW_SIZE):
        action, _ = model.predict(obs, deterministic=True)
        obs, _, dones, infos = val_env.step(action)
        if dones[0]:
            final_net_worth = infos[0].get('net_worth', Config.INITIAL_CAPITAL)
            break

    return final_net_worth


# ──────────────────────────────────────────────────────────────────────────
# Main
# ──────────────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    print("=" * 60)
    print("  RL Trading Bot — Training Pipeline")
    print("=" * 60)

    # ── 1. تحميل وتجهيز البيانات ──
    print("\n[1/4] Loading and preparing data...")
    loader = DataLoader()
    raw_df      = loader.fetch_historical_data()
    featured_df = loader.feature_engineering(raw_df)
    norm_df, prices, atrs = loader.normalize_data(featured_df)

    train_data, val_data = split_data(norm_df, prices, atrs)
    print(f"    Train: {len(train_data[0])} candles | Val: {len(val_data[0])} candles")

    # ── 2. Hyperparameter Tuning ──
    print("\n[2/4] Running Optuna Hyperparameter Tuning (10 trials)...")
    optuna.logging.set_verbosity(optuna.logging.WARNING)
    study = optuna.create_study(direction='maximize')
    study.optimize(
        lambda trial: optimize_ppo(trial, train_data, val_data),
        n_trials=10
    )

    best_params = study.best_params
    print(f"\n  Best hyperparameters: {best_params}")
    print(f"  Best val net worth: ${study.best_value:,.2f}")

    # ── 3. تدريب النموذج النهائي ──
    print("\n[3/4] Training final model with best hyperparameters...")
    final_env = DummyVecEnv([lambda: TradingEnv(*train_data)])
    metrics_cb = MetricsCallback()

    final_model = PPO('MlpPolicy', final_env, verbose=1, **best_params)
    final_model.learn(total_timesteps=200_000, callback=metrics_cb)

    model_path = os.path.join(BASE_DIR, "ppo_binance_bot")
    final_model.save(model_path)
    print(f"\n  ✅ Model saved: {model_path}.zip")

    # ── 4. تقييم وحفظ Metrics ──
    print("\n[4/4] Evaluating and saving training metrics...")
    val_env = TradingEnv(*val_data)
    obs, _ = val_env.reset()
    done = False

    while not done:
        obs_batch = np.expand_dims(obs, axis=0)
        action, _ = final_model.predict(obs_batch, deterministic=True)
        obs, _, term, trunc, _ = val_env.step(action[0])
        done = term or trunc

    perf = val_env.get_performance_summary()

    metrics = {
        'best_hyperparams':    best_params,
        'optuna_best_value':   round(study.best_value, 2),
        'val_performance':     perf,
        'episode_net_worths':  metrics_cb.episode_net_worths[-50:],
        'total_timesteps':     200_000,
        'train_candles':       len(train_data[0]),
        'val_candles':         len(val_data[0]),
        'portfolio_curve':     val_env.portfolio_value_history,
        'trade_history':       val_env.trade_history[-20:],
    }

    with open(METRICS_FILE, 'w', encoding='utf-8') as f:
        json.dump(metrics, f, ensure_ascii=False, indent=2)

    print(f"\n  ✅ Metrics saved: {METRICS_FILE}")
    print("\n" + "=" * 60)
    print("  Training complete! Summary:")
    print(f"    Final Net Worth  : ${perf['final_net_worth']:,.2f}")
    print(f"    Total Return     : {perf['total_return_pct']:+.2f}%")
    print(f"    Sharpe Ratio     : {perf['sharpe_ratio']:.3f}")
    print(f"    Sortino Ratio    : {perf['sortino_ratio']:.3f}")
    print(f"    Max Drawdown     : {perf['max_drawdown_pct']:.2f}%")
    print(f"    Total Trades     : {perf['n_trades']}")
    print("=" * 60)
