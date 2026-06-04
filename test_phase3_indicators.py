#!/usr/bin/env python
"""Test Phase 3: Technical analysis with MACD and Bollinger Bands"""

import sys
sys.path.insert(0, 'd:\\fin-copilot')

from backend.technical_analysis import (
    load_stock_data, compute_sma, compute_rsi, 
    compute_macd, compute_bollinger_bands, generate_signal
)
import pandas as pd
import io

# Create sample stock data
csv_data = """date,open,high,low,close,volume
2024-01-01,100.0,101.5,99.5,100.5,1000000
2024-01-02,100.5,102.0,100.0,101.0,1100000
2024-01-03,101.0,103.0,100.5,102.5,1200000
2024-01-04,102.5,103.5,101.5,103.0,950000
2024-01-05,103.0,104.5,102.5,104.0,1150000
2024-01-06,104.0,105.0,103.5,104.5,1050000
2024-01-07,104.5,106.0,104.0,105.5,1250000
2024-01-08,105.5,106.5,105.0,106.0,900000
2024-01-09,106.0,107.5,105.5,107.0,1300000
2024-01-10,107.0,108.0,106.5,107.5,1100000
2024-01-11,107.5,109.0,107.0,108.5,1200000
2024-01-12,108.5,109.5,108.0,109.0,950000
2024-01-13,109.0,110.0,108.5,109.5,1100000
2024-01-14,109.5,111.0,109.0,110.0,1250000
2024-01-15,110.0,111.5,109.5,110.5,1000000
2024-01-16,110.5,112.0,110.0,111.0,1150000
2024-01-17,111.0,112.5,110.5,111.5,1050000
2024-01-18,111.5,113.0,111.0,112.0,1300000
2024-01-19,112.0,113.5,111.5,112.5,900000
2024-01-20,112.5,114.0,112.0,113.0,1200000
"""

print("=" * 60)
print("Phase 3 Technical Analysis Test")
print("=" * 60)

try:
    # Load data
    df = pd.read_csv(io.StringIO(csv_data))
    df.columns = df.columns.str.lower()
    df['date'] = pd.to_datetime(df['date'])
    print(f"\n✓ Loaded {len(df)} rows of sample data")
    
    # Compute indicators
    print("\nComputing indicators...")
    df['sma_10'] = compute_sma(df, 10)
    df['sma_20'] = compute_sma(df, 20)
    df['sma_50'] = compute_sma(df, 50)
    df['rsi_14'] = compute_rsi(df, 14)
    print("  ✓ SMA & RSI computed")
    
    # Compute MACD
    macd_data = compute_macd(df)
    df['macd'] = macd_data['macd']
    df['macd_signal'] = macd_data['macd_signal']
    df['macd_histogram'] = macd_data['macd_histogram']
    print("  ✓ MACD computed (line, signal, histogram)")
    
    # Compute Bollinger Bands
    bb_data = compute_bollinger_bands(df)
    df['bb_upper'] = bb_data['bb_upper']
    df['bb_middle'] = bb_data['bb_middle']
    df['bb_lower'] = bb_data['bb_lower']
    df['bb_width'] = bb_data['bb_width']
    df['bb_pct'] = bb_data['bb_pct']
    print("  ✓ Bollinger Bands computed (upper, middle, lower, %B)")
    
    # Generate signal
    signal = generate_signal(df)
    print(f"\n✓ Signal generation:")
    print(f"  - Recommendation: {signal['recommendation']}")
    print(f"  - Score: {signal['score']}")
    print(f"  - Composite: {signal.get('composite_score', 'N/A')}")
    if 'components' in signal:
        print(f"  - Components:")
        for comp, val in signal['components'].items():
            print(f"      {comp}: {val}")
    
    # Show latest values
    latest = df.iloc[-1]
    print(f"\nLatest values (2024-01-20):")
    print(f"  Price: ${latest['close']:.2f}")
    print(f"  SMA20: ${latest['sma_20']:.2f}")
    print(f"  RSI14: {latest['rsi_14']:.1f}")
    print(f"  MACD: {latest['macd']:.6f}")
    print(f"  BB%: {latest['bb_pct']:.2%}")
    print(f"  BB Width: ${latest['bb_width']:.2f}")
    
    print("\n" + "=" * 60)
    print("Phase 3 Test: PASSED ✓")
    print("=" * 60)

except Exception as e:
    print(f"\n✗ Error: {e}")
    import traceback
    traceback.print_exc()
    sys.exit(1)
