"""
Technical Analysis Module for Stock Price Data

This module provides functions to:
- Load and validate stock CSV data
- Compute technical indicators (SMA, RSI)
- Generate trading signals (Buy/Hold/Sell)
- Create interactive Plotly visualizations
- Generate trading insights summaries

The module is designed to be optional and fail gracefully if data is insufficient.
"""

import pandas as pd
import numpy as np
import plotly.graph_objects as go
from plotly.utils import PlotlyJSONEncoder
from plotly.subplots import make_subplots
import io
import json
import logging
from typing import Dict, Optional, Tuple
from datetime import datetime

# Setup logging
logger = logging.getLogger(__name__)


def _format_date(value: pd.Timestamp) -> Optional[str]:
    if pd.isna(value):
        return None
    return value.strftime('%Y-%m-%d')


def load_stock_data(file_content: bytes) -> pd.DataFrame:
    """
    Parse CSV file content and validate stock data structure.
    
    Args:
        file_content: Raw bytes of CSV file
        
    Returns:
        DataFrame with columns: Date, Open, High, Low, Close, Volume
        
    Raises:
        ValueError: If required columns are missing or data format is invalid
    """
    try:
        # Read CSV from bytes
        df = pd.read_csv(io.BytesIO(file_content))
        
        # Normalize column names (case-insensitive, strip whitespace)
        df.columns = df.columns.str.strip().str.lower()

        # Map common column name variants to standard names
        column_aliases = {
            'date': ['date', 'datetime', 'timestamp', 'time'],
            'open': ['open', 'open price'],
            'high': ['high', 'high price'],
            'low': ['low', 'low price'],
            'close': ['close', 'adj close', 'adj_close', 'close/last', 'last', 'price', 'close price'],
            'volume': ['volume', 'vol', 'total volume']
        }
        rename_map = {}
        for standard, aliases in column_aliases.items():
            for alias in aliases:
                if alias in df.columns:
                    rename_map[alias] = standard
                    break

        df = df.rename(columns=rename_map)

        required_cols = ['date', 'open', 'high', 'low', 'close']
        missing_cols = [col for col in required_cols if col not in df.columns]

        if missing_cols:
            raise ValueError(f"Missing required columns: {', '.join(missing_cols)}")

        if 'volume' not in df.columns:
            df['volume'] = np.nan

        # Convert date column to datetime
        df['date'] = pd.to_datetime(df['date'], errors='coerce')

        invalid_dates = int(df['date'].isna().sum())
        if invalid_dates > 0:
            logger.warning(f"Dropping {invalid_dates} rows with invalid dates")
            df = df.dropna(subset=['date'])

        # Sort by date ascending (oldest first), remove duplicates
        df = df.sort_values('date').drop_duplicates(subset=['date'], keep='last').reset_index(drop=True)
        
        # Convert price columns to numeric, coerce errors to NaN
        for col in ['open', 'high', 'low', 'close', 'volume']:
            df[col] = pd.to_numeric(df[col], errors='coerce')
        
        # Check for negative or zero prices
        price_cols = ['open', 'high', 'low', 'close']
        if (df[price_cols] <= 0).any().any():
            logger.warning("Found negative or zero prices in data, replacing with NaN")
            df[price_cols] = df[price_cols].where(df[price_cols] > 0, np.nan)
        
        # Forward-fill missing values (carry last known price forward)
        df[price_cols] = df[price_cols].fillna(method='ffill')
        
        # Drop rows that still have NaN after forward-fill
        df = df.dropna(subset=price_cols)
        
        if len(df) == 0:
            raise ValueError("No valid data rows after cleaning")
        
        logger.info(f"Loaded {len(df)} data points from {df['date'].min()} to {df['date'].max()}")
        
        return df
        
    except pd.errors.EmptyDataError:
        raise ValueError("CSV file is empty")
    except Exception as e:
        logger.error(f"Error loading stock data: {str(e)}")
        raise ValueError(f"Failed to parse CSV: {str(e)}")


def compute_sma(df: pd.DataFrame, window: int) -> pd.Series:
    """
    Calculate Simple Moving Average.
    
    Args:
        df: DataFrame with 'close' column
        window: Number of periods for moving average (e.g., 20, 50)
        
    Returns:
        Series with SMA values (NaN for insufficient data points)
    """
    return df['close'].rolling(window=window, min_periods=window).mean()


def compute_rsi(df: pd.DataFrame, period: int = 14) -> pd.Series:
    """
    Calculate Relative Strength Index (RSI).
    
    Formula:
        RS = Average Gain / Average Loss (over period)
        RSI = 100 - (100 / (1 + RS))
    
    Args:
        df: DataFrame with 'close' column
        period: Number of periods for RSI calculation (default: 14)
        
    Returns:
        Series with RSI values (0-100 range)
    """
    # Calculate price changes
    delta = df['close'].diff()
    
    # Separate gains and losses
    gain = delta.where(delta > 0, 0.0)
    loss = -delta.where(delta < 0, 0.0)
    
    # Calculate average gain and average loss using exponential moving average
    # First average is simple mean, subsequent are exponential
    avg_gain = gain.rolling(window=period, min_periods=period).mean()
    avg_loss = loss.rolling(window=period, min_periods=period).mean()
    
    # For smoothing, use exponential weighted moving average after initial period
    for i in range(period, len(df)):
        avg_gain.iloc[i] = (avg_gain.iloc[i-1] * (period - 1) + gain.iloc[i]) / period
        avg_loss.iloc[i] = (avg_loss.iloc[i-1] * (period - 1) + loss.iloc[i]) / period
    
    # Calculate RS and RSI
    rs = avg_gain / avg_loss
    rsi = 100 - (100 / (1 + rs))
    
    # Handle division by zero (when avg_loss = 0, RSI = 100)
    rsi = rsi.fillna(100)
    
    return rsi


def compute_macd(df: pd.DataFrame, fast: int = 12, slow: int = 26, signal: int = 9) -> pd.DataFrame:
    """
    Calculate MACD (Moving Average Convergence Divergence).
    
    Formula:
        MACD Line = 12-period EMA - 26-period EMA
        Signal Line = 9-period EMA of MACD Line
        Histogram = MACD Line - Signal Line
    
    Args:
        df: DataFrame with 'close' column
        fast: Fast EMA period (default: 12)
        slow: Slow EMA period (default: 26)
        signal: Signal line EMA period (default: 9)
        
    Returns:
        DataFrame with columns: macd, macd_signal, macd_histogram
    """
    result = pd.DataFrame(index=df.index)
    
    # Calculate EMAs
    ema_fast = df['close'].ewm(span=fast, adjust=False).mean()
    ema_slow = df['close'].ewm(span=slow, adjust=False).mean()
    
    # MACD line
    result['macd'] = ema_fast - ema_slow
    
    # Signal line (EMA of MACD)
    result['macd_signal'] = result['macd'].ewm(span=signal, adjust=False).mean()
    
    # MACD histogram
    result['macd_histogram'] = result['macd'] - result['macd_signal']
    
    return result


def compute_bollinger_bands(df: pd.DataFrame, window: int = 20, num_std: float = 2.0) -> pd.DataFrame:
    """
    Calculate Bollinger Bands.
    
    Formula:
        Middle Band = 20-period SMA
        Upper Band = Middle + (2 * 20-period Std Dev)
        Lower Band = Middle - (2 * 20-period Std Dev)
    
    Args:
        df: DataFrame with 'close' column
        window: SMA window period (default: 20)
        num_std: Number of standard deviations (default: 2.0)
        
    Returns:
        DataFrame with columns: bb_middle, bb_upper, bb_lower, bb_width
    """
    result = pd.DataFrame(index=df.index)
    
    # Middle band (SMA)
    result['bb_middle'] = df['close'].rolling(window=window, min_periods=window).mean()
    
    # Standard deviation
    std = df['close'].rolling(window=window, min_periods=window).std()
    
    # Upper and lower bands
    result['bb_upper'] = result['bb_middle'] + (std * num_std)
    result['bb_lower'] = result['bb_middle'] - (std * num_std)
    
    # Band width (volatility measure)
    result['bb_width'] = result['bb_upper'] - result['bb_lower']
    
    # %B (percentage B) - where price is relative to bands
    # %B = (Close - Lower Band) / (Upper Band - Lower Band)
    result['bb_pct'] = (df['close'] - result['bb_lower']) / (result['bb_upper'] - result['bb_lower'])
    
    return result


def generate_signal(df: pd.DataFrame) -> Dict:
    """
    Generate Buy/Hold/Sell signal based on technical indicators.
    
    Enhanced Logic - Composite Signal:
        PRIMARY (SMA crossover):
            - BUY: Price above SMA20, SMA20 > SMA50
            - SELL: Price below SMA20, SMA20 < SMA50
        
        SECONDARY (RSI confirmation):
            - RSI < 30 (oversold) boosts BUY
            - RSI > 70 (overbought) boosts SELL
        
        TERTIARY (MACD + Bollinger Bands):
            - MACD positive and histogram > 0 supports BUY
            - MACD negative and histogram < 0 supports SELL
            - Price at BB lower band supports BUY (oversold)
            - Price at BB upper band supports SELL (overbought)
    
    Args:
        df: DataFrame with computed indicators (sma_*, rsi_*, macd_*, bb_*)
        
    Returns:
        Dict with recommendation, score, and explanation
    """
    if len(df) == 0:
        return {
            'recommendation': 'HOLD',
            'score': 0.5,
            'explanation': 'Insufficient data for signal generation'
        }
    
    # Get most recent values
    latest = df.iloc[-1]
    current_price = latest['close']
    
    # Initialize component scores (-1 to 1)
    sma_score = 0.0
    rsi_score = 0.0
    macd_score = 0.0
    bb_score = 0.0
    
    # ─── SMA Signal (price trend) ────────────────────────────
    sma_20 = latest.get('sma_20')
    sma_50 = latest.get('sma_50')
    
    if pd.notna(sma_20):
        if current_price > sma_20:
            sma_score += 0.5
        else:
            sma_score -= 0.5
        
        if pd.notna(sma_50) and sma_20 > sma_50:
            sma_score += 0.3  # Bullish MA alignment
        elif pd.notna(sma_50):
            sma_score -= 0.3  # Bearish MA alignment
    
    # ─── RSI Signal (momentum) ────────────────────────────────
    rsi = latest.get('rsi_14')
    
    if pd.notna(rsi):
        if rsi < 30:
            rsi_score = 0.7  # Oversold: strong buy signal
        elif rsi < 40:
            rsi_score = 0.3
        elif rsi > 70:
            rsi_score = -0.7  # Overbought: strong sell signal
        elif rsi > 60:
            rsi_score = -0.3
        else:
            rsi_score = 0.0  # Neutral
    
    # ─── MACD Signal (momentum confirmation) ──────────────────
    macd = latest.get('macd')
    macd_signal = latest.get('macd_signal')
    macd_hist = latest.get('macd_histogram')
    
    if pd.notna(macd) and pd.notna(macd_signal) and pd.notna(macd_hist):
        # Check if MACD is above signal line (bullish)
        if macd > macd_signal:
            macd_score += 0.3
            # Check if histogram is increasing (growing bullish momentum)
            if len(df) > 1 and macd_hist > df.iloc[-2].get('macd_histogram', 0):
                macd_score += 0.2
        else:
            macd_score -= 0.3
            # Check if histogram is decreasing (growing bearish momentum)
            if len(df) > 1 and macd_hist < df.iloc[-2].get('macd_histogram', 0):
                macd_score -= 0.2
        
        # MACD zero crossing
        if len(df) > 1:
            prev_macd = df.iloc[-2].get('macd', 0)
            if prev_macd < 0 and macd > 0:
                macd_score += 0.2  # Bullish zero cross
            elif prev_macd > 0 and macd < 0:
                macd_score -= 0.2  # Bearish zero cross
    
    # ─── Bollinger Bands Signal (volatility & extremes) ────────
    bb_upper = latest.get('bb_upper')
    bb_lower = latest.get('bb_lower')
    bb_pct = latest.get('bb_pct')
    
    if pd.notna(bb_pct):
        # %B tells us where price is relative to bands
        # %B < 0: price below lower band (oversold)
        # %B < 0.2: price near lower band (potential buy signal)
        # %B > 0.8: price near upper band (potential sell signal)
        # %B > 1: price above upper band (overbought)
        
        if bb_pct < 0 or bb_pct < 0.1:
            bb_score = 0.6  # Strong buy signal (extreme low)
        elif bb_pct < 0.3:
            bb_score = 0.3
        elif bb_pct > 1 or bb_pct > 0.9:
            bb_score = -0.6  # Strong sell signal (extreme high)
        elif bb_pct > 0.7:
            bb_score = -0.3
        else:
            bb_score = 0.0  # Neutral
    
    # ─── Composite Score (weighted combination) ────────────────
    weights = {'sma': 0.35, 'rsi': 0.25, 'macd': 0.25, 'bb': 0.15}
    composite_score = (
        weights['sma'] * sma_score +
        weights['rsi'] * rsi_score +
        weights['macd'] * macd_score +
        weights['bb'] * bb_score
    )
    
    # Normalize to 0-1 range for output score
    output_score = (composite_score + 1.0) / 2.0
    output_score = max(0.0, min(1.0, output_score))  # Clamp to [0, 1]
    
    # ─── Generate recommendation ──────────────────────────────
    # Thresholds: Strong signals have higher threshold for confidence
    if composite_score > 0.4:
        recommendation = 'BUY'
    elif composite_score < -0.4:
        recommendation = 'SELL'
    else:
        recommendation = 'HOLD'
    
    # ─── Build explanation ───────────────────────────────────
    explanation_parts = []
    
    # SMA explanation
    if pd.notna(sma_20):
        price_rel = "above" if current_price > sma_20 else "below"
        explanation_parts.append(f"Price ${current_price:.2f} is {price_rel} 20-SMA ${sma_20:.2f}")
        if pd.notna(sma_50):
            ma_rel = "above" if sma_20 > sma_50 else "below"
            explanation_parts.append(f"20-SMA is {ma_rel} 50-SMA (trend: {'bullish' if sma_20 > sma_50 else 'bearish'})")
    
    # RSI explanation
    if pd.notna(rsi):
        if rsi > 70:
            explanation_parts.append(f"RSI {rsi:.1f} is overbought (>70)")
        elif rsi < 30:
            explanation_parts.append(f"RSI {rsi:.1f} is oversold (<30)")
        else:
            explanation_parts.append(f"RSI {rsi:.1f} is neutral")
    
    # MACD explanation
    if pd.notna(macd_hist):
        if macd_hist > 0:
            explanation_parts.append("MACD momentum is positive")
        else:
            explanation_parts.append("MACD momentum is negative")
    
    # Bollinger Bands explanation
    if pd.notna(bb_pct):
        if bb_pct > 0.8:
            explanation_parts.append(f"Price near upper Bollinger Band ({bb_pct*100:.0f}%)")
        elif bb_pct < 0.2:
            explanation_parts.append(f"Price near lower Bollinger Band ({bb_pct*100:.0f}%)")
    
    explanation = "; ".join(explanation_parts) if explanation_parts else "Neutral signal"
    
    return {
        'recommendation': recommendation,
        'score': round(output_score, 2),
        'explanation': explanation,
        'composite_score': round(composite_score, 3),
        'components': {
            'sma_score': round(sma_score, 2),
            'rsi_score': round(rsi_score, 2),
            'macd_score': round(macd_score, 2),
            'bb_score': round(bb_score, 2)
        }
    }


def plot_indicators(df: pd.DataFrame) -> Dict:
    """
    Generate interactive Plotly visualization with three subplots:
        1. Price chart with SMA overlays and Bollinger Bands
        2. RSI chart with reference lines
        3. MACD chart with histogram
    
    Args:
        df: DataFrame with price and indicator data
        
    Returns:
        Dict with Plotly JSON for frontend rendering
    """
    # Create figure with three subplots
    fig = make_subplots(
        rows=3, cols=1,
        shared_xaxes=True,
        vertical_spacing=0.08,
        subplot_titles=('Stock Price with Moving Averages & Bollinger Bands', 'Relative Strength Index (RSI)', 'MACD'),
        row_heights=[0.5, 0.25, 0.25]
    )
    
    # ─── Plot 1: Price with SMAs and Bollinger Bands ──────────
    
    # Closing Price (thick line)
    fig.add_trace(
        go.Scatter(
            x=df['date'],
            y=df['close'],
            name='Close Price',
            line=dict(color='#2E86AB', width=2.5),
            hovertemplate='$%{y:.2f}<extra></extra>'
        ),
        row=1, col=1
    )
    
    # Bollinger Bands (upper band)
    if 'bb_upper' in df.columns:
        fig.add_trace(
            go.Scatter(
                x=df['date'],
                y=df['bb_upper'],
                name='BB Upper',
                line=dict(color='rgba(255, 107, 107, 0.5)', width=1, dash='dot'),
                hovertemplate='$%{y:.2f}<extra></extra>',
                showlegend=True
            ),
            row=1, col=1
        )
    
    # Bollinger Bands (middle band - 20 SMA)
    if 'bb_middle' in df.columns:
        fig.add_trace(
            go.Scatter(
                x=df['date'],
                y=df['bb_middle'],
                name='BB Middle (SMA20)',
                line=dict(color='rgba(255, 107, 107, 0.7)', width=1, dash='dash'),
                hovertemplate='$%{y:.2f}<extra></extra>'
            ),
            row=1, col=1
        )
    
    # Bollinger Bands (lower band)
    if 'bb_lower' in df.columns:
        fig.add_trace(
            go.Scatter(
                x=df['date'],
                y=df['bb_lower'],
                name='BB Lower',
                line=dict(color='rgba(255, 107, 107, 0.5)', width=1, dash='dot'),
                hovertemplate='$%{y:.2f}<extra></extra>',
                fill='tonexty',
                fillcolor='rgba(255, 107, 107, 0.1)'
            ),
            row=1, col=1
        )
    
    # 20-day SMA (orange dashed)
    if 'sma_20' in df.columns:
        fig.add_trace(
            go.Scatter(
                x=df['date'],
                y=df['sma_20'],
                name='20-day SMA',
                line=dict(color='#F77F00', width=2, dash='dash'),
                hovertemplate='$%{y:.2f}<extra></extra>'
            ),
            row=1, col=1
        )
    
    # 50-day SMA (green dotted)
    if 'sma_50' in df.columns:
        fig.add_trace(
            go.Scatter(
                x=df['date'],
                y=df['sma_50'],
                name='50-day SMA',
                line=dict(color='#06A77D', width=2, dash='dot'),
                hovertemplate='$%{y:.2f}<extra></extra>'
            ),
            row=1, col=1
        )
    
    # ─── Plot 2: RSI ──────────────────────────────────────────
    
    if 'rsi_14' in df.columns:
        fig.add_trace(
            go.Scatter(
                x=df['date'],
                y=df['rsi_14'],
                name='RSI (14)',
                line=dict(color='#9B59B6', width=2),
                fill='tozeroy',
                fillcolor='rgba(155, 89, 182, 0.1)',
                hovertemplate='%{y:.1f}<extra></extra>'
            ),
            row=2, col=1
        )
        
        # Overbought (70) reference line
        fig.add_hline(
            y=70, line_dash="dash", line_color="rgba(220, 53, 69, 0.5)",
            annotation_text="Overbought (70)",
            annotation_position="right",
            row=2, col=1
        )
        
        # Oversold (30) reference line
        fig.add_hline(
            y=30, line_dash="dash", line_color="rgba(40, 167, 69, 0.5)",
            annotation_text="Oversold (30)",
            annotation_position="right",
            row=2, col=1
        )
    
    # ─── Plot 3: MACD ────────────────────────────────────────
    
    if 'macd' in df.columns and 'macd_signal' in df.columns:
        # MACD Line
        fig.add_trace(
            go.Scatter(
                x=df['date'],
                y=df['macd'],
                name='MACD',
                line=dict(color='#0066CC', width=2),
                hovertemplate='%{y:.4f}<extra></extra>'
            ),
            row=3, col=1
        )
        
        # Signal Line
        fig.add_trace(
            go.Scatter(
                x=df['date'],
                y=df['macd_signal'],
                name='MACD Signal',
                line=dict(color='#FF6600', width=2),
                hovertemplate='%{y:.4f}<extra></extra>'
            ),
            row=3, col=1
        )
        
        # MACD Histogram (as bar chart)
        if 'macd_histogram' in df.columns:
            colors = ['green' if x > 0 else 'red' for x in df['macd_histogram']]
            fig.add_trace(
                go.Bar(
                    x=df['date'],
                    y=df['macd_histogram'],
                    name='MACD Histogram',
                    marker=dict(color=colors, opacity=0.3),
                    hovertemplate='%{y:.4f}<extra></extra>',
                    showlegend=False
                ),
                row=3, col=1
            )
        
        # Zero line for MACD
        fig.add_hline(
            y=0, line_dash="dash", line_color="gray",
            row=3, col=1
        )
    
    # ─── Update layout ────────────────────────────────────────
    
    fig.update_xaxes(title_text="Date", row=3, col=1)
    fig.update_yaxes(title_text="Price ($)", row=1, col=1)
    fig.update_yaxes(title_text="RSI", range=[0, 100], row=2, col=1)
    fig.update_yaxes(title_text="MACD", row=3, col=1)
    
    fig.update_layout(
        height=850,
        showlegend=True,
        hovermode='x unified',
        template='plotly_white',
        margin=dict(l=50, r=50, t=100, b=50)
    )
    
    plot_json = fig.to_plotly_json()
    plot_json['config'] = {'displayModeBar': True, 'displaylogo': False}
    return json.loads(json.dumps(plot_json, cls=PlotlyJSONEncoder))


def generate_trading_summary(df: pd.DataFrame, signal: Dict) -> Dict:
    """
    Generate comprehensive trading insights summary.
    
    Args:
        df: DataFrame with computed indicators
        signal: Trading signal dict from generate_signal()
        
    Returns:
        Dict with current values and insights
    """
    if len(df) == 0:
        return {
            'error': 'No data available',
            'current_price': None,
            'sma_20': None,
            'sma_50': None,
            'rsi_14': None,
            'signal': 'HOLD',
            'explanation': 'Insufficient data'
        }
    
    latest = df.iloc[-1]
    
    summary = {
        'current_price': round(float(latest['close']), 2),
        'current_date': _format_date(latest['date']) or 'N/A',
        'sma_10': round(float(latest['sma_10']), 2) if 'sma_10' in df.columns and not pd.isna(latest['sma_10']) else None,
        'sma_20': round(float(latest['sma_20']), 2) if 'sma_20' in df.columns and not pd.isna(latest['sma_20']) else None,
        'sma_50': round(float(latest['sma_50']), 2) if 'sma_50' in df.columns and not pd.isna(latest['sma_50']) else None,
        'rsi_14': round(float(latest['rsi_14']), 1) if 'rsi_14' in df.columns and not pd.isna(latest['rsi_14']) else None,
        'ret_1d': round(float(latest['ret_1d']), 4) if 'ret_1d' in df.columns and not pd.isna(latest['ret_1d']) else None,
        'volume': int(latest['volume']) if not pd.isna(latest['volume']) else None,
        # Advanced indicators
        'macd': round(float(latest['macd']), 6) if 'macd' in df.columns and not pd.isna(latest['macd']) else None,
        'macd_signal': round(float(latest['macd_signal']), 6) if 'macd_signal' in df.columns and not pd.isna(latest['macd_signal']) else None,
        'macd_histogram': round(float(latest['macd_histogram']), 6) if 'macd_histogram' in df.columns and not pd.isna(latest['macd_histogram']) else None,
        'bb_upper': round(float(latest['bb_upper']), 2) if 'bb_upper' in df.columns and not pd.isna(latest['bb_upper']) else None,
        'bb_lower': round(float(latest['bb_lower']), 2) if 'bb_lower' in df.columns and not pd.isna(latest['bb_lower']) else None,
        'bb_width': round(float(latest['bb_width']), 2) if 'bb_width' in df.columns and not pd.isna(latest['bb_width']) else None,
        'signal': signal['recommendation'],
        'signal_score': signal['score'],
        'explanation': signal['explanation']
    }
    
    # Add trend analysis
    if summary['sma_20'] and summary['sma_50']:
        if summary['sma_20'] > summary['sma_50']:
            summary['trend'] = 'Bullish (short-term MA above long-term MA)'
        elif summary['sma_20'] < summary['sma_50']:
            summary['trend'] = 'Bearish (short-term MA below long-term MA)'
        else:
            summary['trend'] = 'Neutral'
    else:
        summary['trend'] = 'Unknown (insufficient data for 50-day SMA)'
    
    # Add momentum analysis
    if summary['rsi_14'] is not None:
        if summary['rsi_14'] > 70:
            summary['momentum'] = 'Overbought - potential reversal down'
        elif summary['rsi_14'] < 30:
            summary['momentum'] = 'Oversold - potential reversal up'
        else:
            summary['momentum'] = 'Neutral momentum'
    else:
        summary['momentum'] = 'Unknown'
    
    return summary


def analyze_stock_data(file_content: bytes) -> Dict:
    """
    Main entry point for stock technical analysis.
    
    Orchestrates the entire analysis pipeline:
        1. Load and validate CSV data
        2. Compute technical indicators
        3. Generate trading signals
        4. Create visualizations
        5. Generate summary insights
    
    Args:
        file_content: Raw bytes of uploaded CSV file
        
    Returns:
        Dict containing indicators, signals, charts, and insights
        Returns error dict if analysis fails
    """
    try:
        # Step 1: Load data
        logger.info("Loading stock data from CSV")
        df = load_stock_data(file_content)
        
        if len(df) < 14:
            return {
                'error': f'Insufficient data for analysis. Need at least 14 rows, got {len(df)}',
                'data_points': len(df)
            }
        
        # Step 2: Compute indicators
        logger.info("Computing technical indicators")
        df['sma_10'] = compute_sma(df, window=10)
        df['sma_20'] = compute_sma(df, window=20)
        df['sma_50'] = compute_sma(df, window=50)
        df['rsi_14'] = compute_rsi(df, period=14)
        df['ret_1d'] = df['close'].pct_change()
        
        # Compute advanced indicators
        macd_data = compute_macd(df)
        df['macd'] = macd_data['macd']
        df['macd_signal'] = macd_data['macd_signal']
        df['macd_histogram'] = macd_data['macd_histogram']
        
        bb_data = compute_bollinger_bands(df)
        df['bb_upper'] = bb_data['bb_upper']
        df['bb_middle'] = bb_data['bb_middle']
        df['bb_lower'] = bb_data['bb_lower']
        df['bb_width'] = bb_data['bb_width']
        df['bb_pct'] = bb_data['bb_pct']
        
        # Step 3: Generate signal
        logger.info("Generating trading signal")
        signal = generate_signal(df)
        
        # Step 4: Create visualization
        logger.info("Creating interactive chart")
        chart_json = plot_indicators(df)
        
        # Step 5: Generate summary
        logger.info("Generating trading summary")
        summary = generate_trading_summary(df, signal)
        
        # Step 6: Prepare final result
        start_date = _format_date(df['date'].min())
        end_date = _format_date(df['date'].max())

        result = {
            'success': True,
            'data_points': len(df),
            'date_range': {
                'start': start_date,
                'end': end_date
            } if start_date and end_date else None,
            'indicators': {
                'current_price': summary['current_price'],
                'sma_10': summary['sma_10'],
                'sma_20': summary['sma_20'],
                'sma_50': summary['sma_50'],
                'rsi_14': summary['rsi_14'],
                'ret_1d': summary['ret_1d']
            },
            'signal': {
                'recommendation': signal['recommendation'],
                'score': signal['score'],
                'explanation': signal['explanation']
            },
            'summary': summary,
            'chart_json': chart_json
        }
        
        # Add warnings if some indicators couldn't be computed
        warnings = []
        if summary['sma_50'] is None:
            warnings.append('Not enough data for 50-day SMA (need 50+ rows)')
        if summary['sma_20'] is None:
            warnings.append('Not enough data for 20-day SMA (need 20+ rows)')
        
        if warnings:
            result['warnings'] = warnings
        
        logger.info(f"Technical analysis completed successfully. Signal: {signal['recommendation']}")
        return result
        
    except ValueError as e:
        logger.error(f"Validation error in stock analysis: {str(e)}")
        return {
            'error': str(e),
            'success': False
        }
    except Exception as e:
        logger.error(f"Unexpected error in stock analysis: {str(e)}", exc_info=True)
        return {
            'error': f'Failed to analyze stock data: {str(e)}',
            'success': False
        }
