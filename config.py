import os
from dotenv import load_dotenv

# تحميل المتغيرات البيئية من ملف .env
load_dotenv()

class Config:
    """
    ملف الإعدادات الموحد لتهيئة متغيرات النظام.
    يضمن عدم كتابة بيانات حساسة (API Keys) في الأكواد مباشرة.
    """
    
    # إعدادات الـ API لمنصة Binance (اقرأ من .env)
    BINANCE_API_KEY = os.getenv("BINANCE_API_KEY", "")
    BINANCE_API_SECRET = os.getenv("BINANCE_API_SECRET", "")
    
    # رسائل التيلجرام
    TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
    TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "")

    
    # المعلمات الفائقة للتداول
    SYMBOL = "BTCUSDT"
    TIMEFRAME = "1h"
    
    # إعدادات المحفظة الوهمية/للتدريب
    INITIAL_CAPITAL = 10000.0  # الرصيد الابتدائي بـ USDT
    LEVERAGE = 1  # تداول Spot لا يحتوي على رافعة مالية حقيقية 1x
    COMMISSION_RATE = 0.001  # عمولة بينانس القياسية للـ Spot وهي (0.1%)
    
    # إعدادات بيئة التدريب (RL Environment)
    WINDOW_SIZE = 24  # عدد الشموع السابقة التي سيراها الوكيل (تمثل 24 ساعة للإطار 1h)
    
    # إعدادات إدارة المخاطر (Dynamic Risk Management)
    ATR_MULTIPLIER_SL = 1.5  # مضاعف مؤشر الـ ATR لحساب وقف الخسارة 
    ATR_MULTIPLIER_TP = 3.0  # مضاعف مؤشر الـ ATR لحساب جني الأرباح (يهدف لنسبة مخاطرة لعائد 1:2)
