# backend/price_utils.py
import yfinance as yf
import pandas as pd
import ta
from functools import lru_cache

@lru_cache(maxsize=128)
def _fetch_price_cached(ticker: str, period: str, interval: str) -> pd.DataFrame:
    return yf.download(ticker, period=period, interval=interval, progress=False)

def fetch_price(ticker: str, period='6mo', interval='1d'):
    df = _fetch_price_cached(ticker, period, interval)
    if df is None or df.empty:
        raise ValueError("No price data returned from yfinance")
    df = df.copy().rename(columns=str.capitalize).reset_index()
    if 'Close' not in df.columns:
        raise ValueError("Price data missing Close column")
    return df

def add_indicators(df: pd.DataFrame):
    df = df.copy()
    if df.empty or 'Close' not in df.columns:
        raise ValueError("Cannot compute indicators without Close prices")
    df['sma_10'] = ta.trend.sma_indicator(df['Close'], window=10)
    df['sma_50'] = ta.trend.sma_indicator(df['Close'], window=50)
    df['rsi_14'] = ta.momentum.rsi(df['Close'], window=14)
    df['ret_1d'] = df['Close'].pct_change()
    return df

def simple_fusion_signal(text_sentiment_score: float, latest_row):
    # text_sentiment_score in [-1,1] ; latest_row is dataframe row with sma/rsi etc
    price_momentum = (latest_row['Close'] / latest_row['sma_10']) - 1 if pd.notna(latest_row['sma_10']) else 0
    # compose a score (weights can be tuned)
    score = 0.7 * text_sentiment_score + 0.3 * (price_momentum * 2)  # scaled
    if score > 0.25:
        return 'BUY', score
    elif score < -0.25:
        return 'SELL', score
    else:
        return 'HOLD', score
