import pandas as pd
import ta
import numpy as np
from binance.client import Client
from config import Config
from sklearn.preprocessing import RobustScaler

class DataLoader:
    """
    كلاس مسؤول عن جلب البيانات التاريخية من بينانس، تحسينها باستخدام Feature Engineering
    وتجهيزها (Normalization) لتدريب وكيل التعلم المعزز.
    """
    def __init__(self, api_key=None, api_secret=None):
        self.api_key = api_key or Config.BINANCE_API_KEY
        self.api_secret = api_secret or Config.BINANCE_API_SECRET
        self.client = Client(self.api_key, self.api_secret)
        # نستخدم RobustScaler لأنه أقل تأثرا بالقيم الشاذة (Outliers) الحادة الشائعة في الكريبتو
        self.scaler = RobustScaler() 

    def fetch_historical_data(self, symbol=Config.SYMBOL, interval=Config.TIMEFRAME, lookback="1 year ago UTC"):
        """جلب البيانات التاريخية (OHLCV) من بينانس"""
        print(f"Fetching data for {symbol} at {interval} interval...")
        klines = self.client.get_historical_klines(symbol, interval, lookback)
        df = pd.DataFrame(klines, columns=['timestamp', 'open', 'high', 'low', 'close', 'volume', 
                                         'close_time', 'quote_av', 'trades', 'tb_base_av', 'tb_quote_av', 'ignore'])
        
        # تحويل الأنواع لتصبح أرقام قابلة للعمليات الحسابية
        df['timestamp'] = pd.to_datetime(df['timestamp'], unit='ms')
        numeric_cols = ['open', 'high', 'low', 'close', 'volume']
        df[numeric_cols] = df[numeric_cols].apply(pd.to_numeric)
        
        df.set_index('timestamp', inplace=True)
        return df[numeric_cols]

    def feature_engineering(self, df):
        """
        إضافة هندسة ميزات (Feature Engineering) متقدمة باستخدام pandas-ta.
        لا يعتمد التعلم المعزز على السعر الخام فقط، بل على استيعاب حالة السوق من خلال هذه الميزات.
        """
        # 1. مؤشرات الزخم (Momentum Strategy)
        df['RSI_14'] = ta.momentum.RSIIndicator(df['close'], window=14).rsi()
        macd_indicator = ta.trend.MACD(df['close'], window_fast=12, window_slow=26, window_sign=9)
        df['MACD_12_26_9'] = macd_indicator.macd()
        
        # 2. مؤشرات التقلب الديناميكية (Volatility Strategy)
        bb_indicator = ta.volatility.BollingerBands(df['close'], window=20, window_dev=2)
        df['BBL_20_2.0'] = bb_indicator.bollinger_lband()
        df['BBM_20_2.0'] = bb_indicator.bollinger_mavg()
        df['BBU_20_2.0'] = bb_indicator.bollinger_hband()
        
        df['ATRr_14'] = ta.volatility.AverageTrueRange(df['high'], df['low'], df['close'], window=14).average_true_range()
        
        # 3. مؤشرات الحجم والسيولة الدورية (Volume/Flow)
        df['OBV'] = ta.volume.OnBalanceVolumeIndicator(df['close'], df['volume']).on_balance_volume()
        
        # 4. ميزات مشتقة من السعر (إحصائية)
        # نستخدم العوائد اللوغاريتمية لأنها تضمن استقرار التوزيع الاحتمالي بدلاً من التغير المئوي البسيط.
        df['log_return'] = np.log(df['close'] / df['close'].shift(1))
        # الانحراف المعياري للسعر لتقييم حدة التغير
        df['price_std_20'] = df['close'].rolling(window=20).std()
        
        # التخلص من القيم الفارغة الناتجة عن فترات الإحماء للمؤشرات
        df.dropna(inplace=True)
        return df

    def normalize_data(self, df):
        """
        تلطيف (Normalization) للبيانات لضمان استقرار تدريب الشبكات العصبية.
        القيم الكبيرة مثل الحجم مقارنة بالصغيرة مثل RSI ستدمر عملية ضبط الأوزان إن لم يتم تسويتها.
        """
        # نود الاحتفاظ بالسعر الأصلي لحساب عمليات التداول الوهمية بسلاسة
        feature_cols = [col for col in df.columns if col not in ['open', 'high', 'low', 'close', 'volume']]
        
        original_close = df['close'].copy()
        original_atr = df['ATRr_14'].copy() if 'ATRr_14' in df.columns else None

        # تطبيق التسوية على ميزات المؤشرات فقط
        df[feature_cols] = self.scaler.fit_transform(df[feature_cols])
        
        return df, original_close, original_atr
