# Technical Analysis Feature - User Guide

## Overview

The Financial Summarization AI Copilot now includes **optional stock price technical analysis** using uploaded CSV data. This feature provides:

- **Technical Indicators**: 20-day SMA, 50-day SMA, 14-day RSI
- **Trading Signals**: Buy/Hold/Sell recommendations based on price trends and momentum
- **Interactive Visualizations**: Plotly charts with zoom/pan capabilities
- **Trading Insights**: Plain English explanations of market conditions

## Features

### Technical Indicators Computed

1. **Simple Moving Average (SMA)**
   - 20-day SMA: Short-term trend indicator
   - 50-day SMA: Long-term trend indicator

2. **Relative Strength Index (RSI)**
   - 14-day RSI: Momentum oscillator (0-100 range)
   - Overbought threshold: 70
   - Oversold threshold: 30

### Trading Signal Logic

**BUY Signal:**
- Price crosses above 20-day SMA AND RSI < 30 (oversold)
- Strong bullish momentum with value opportunity

**SELL Signal:**
- Price crosses below 20-day SMA AND RSI > 70 (overbought)
- Bearish trend with excessive optimism

**HOLD Signal:**
- No strong buy or sell conditions met
- Wait for clearer market signals

## CSV File Format

Your stock price CSV must contain these columns (case-insensitive):

```csv
Date,Open,High,Low,Close,Volume
2024-01-02,187.15,187.87,183.89,185.64,82488800
2024-01-03,184.22,185.88,183.43,184.25,58414400
...
```

### Requirements

- **Minimum rows**: 14 (for RSI calculation)
- **Recommended**: 50+ rows (for both SMAs)
- **Date format**: Any standard format (YYYY-MM-DD, MM/DD/YYYY, etc.)
- **Columns**: Date, Open, High, Low, Close, Volume (order doesn't matter)
- **File size**: Max 5MB

### Sample Data

A sample CSV file is provided: `sample_stock_data.csv`

## How to Use

### Option 1: Web Interface

1. **Start the server:**
   ```bash
   python -m uvicorn api_server:app --reload
   ```

2. **Open browser:**
   Navigate to `http://localhost:8000`

3. **Upload files:**
   - Switch to "Upload File" tab
   - Select your document (TXT, PDF, DOCX)
   - **Optional**: In the "Stock Technical Analysis" section, select your CSV file
   - Click "Analyze"

4. **View results:**
   - Scroll to results section
   - Technical Analysis card appears after other analysis sections
   - View interactive charts, indicators, and trading signals

### Option 2: API Endpoint

```python
import requests

url = 'http://localhost:8000/api/upload-file'

files = {
    'file': open('financial_report.pdf', 'rb'),
    'stock_file': open('stock_prices.csv', 'rb')  # Optional
}

data = {
    'ticker': 'AAPL',
    'include_sentiment': 'true',
    'include_price_analysis': 'true'
}

response = requests.post(url, files=files, data=data)
request_id = response.json()['request_id']

# Poll for results
progress_url = f'http://localhost:8000/api/progress/{request_id}'
result = requests.get(progress_url).json()
```

## Testing the Implementation

### Run Unit Tests

```bash
python test_technical_analysis.py
```

This will:
- Test CSV parsing and validation
- Compute indicators on sample data
- Generate trading signals
- Test edge cases (insufficient data, malformed CSV, etc.)

### Expected Output

```
📊 TECHNICAL ANALYSIS RESULTS
============================================================

📈 Data Information:
   Data Points: 62
   Date Range: 2024-01-02 to 2024-03-28

💹 Technical Indicators:
   Current Price: $196.95
   20-Day SMA: $195.23
   50-Day SMA: $192.45
   RSI (14): 58.3

🟢 Trading Signal:
   Recommendation: BUY
   Score: 0.75
   Explanation: BUY signal: Price above 20-SMA ($195.23) and RSI is neutral at 58.3

📋 Market Summary:
   Trend: Bullish (short-term MA above long-term MA)
   Momentum: Neutral momentum
```

## Integration Details

### Backend Module

**File**: `backend/technical_analysis.py`

**Key Functions:**
- `load_stock_data(file_content)`: Parse and validate CSV
- `compute_sma(df, window)`: Calculate moving averages
- `compute_rsi(df, period)`: Calculate RSI using standard formula
- `generate_signal(df)`: Apply trading logic
- `plot_indicators(df)`: Create interactive Plotly charts
- `analyze_stock_data(file_content)`: Main orchestration function

### API Integration

**Modified**: `api_server.py`

- Added `stock_file` parameter to `/api/upload-file` endpoint
- Integrated technical analysis into `perform_analysis()` function
- Returns results in `technical_analysis` field of response

### Frontend Components

**Modified**: `frontend/index.html`, `frontend/script.js`, `frontend/style.css`

- Stock CSV upload section with drag-and-drop
- Technical Analysis result card with:
  - Trading signal badge (color-coded: green/yellow/red)
  - Indicators grid (current price, SMAs, RSI)
  - Interactive Plotly chart (embedded HTML)
  - Market insights table

### Configuration

**Modified**: `config.py`

```python
ENABLE_TECHNICAL_ANALYSIS = True
MAX_STOCK_CSV_SIZE = 5 * 1024 * 1024  # 5 MB
SMA_SHORT_PERIOD = 20
SMA_LONG_PERIOD = 50
RSI_PERIOD = 14
MIN_STOCK_DATA_ROWS = 14
RSI_OVERSOLD_THRESHOLD = 30
RSI_OVERBOUGHT_THRESHOLD = 70
```

## Output Structure

```json
{
  "summary": "...",
  "sentiment": {...},
  "technical_analysis": {
    "success": true,
    "data_points": 62,
    "date_range": {
      "start": "2024-01-02",
      "end": "2024-03-28"
    },
    "indicators": {
      "current_price": 196.95,
      "sma_20": 195.23,
      "sma_50": 192.45,
      "rsi_14": 58.3
    },
    "signal": {
      "recommendation": "BUY",
      "score": 0.75,
      "explanation": "BUY signal: Price above 20-SMA ($195.23) and RSI is neutral at 58.3"
    },
    "summary": {
      "current_date": "2024-03-28",
      "trend": "Bullish (short-term MA above long-term MA)",
      "momentum": "Neutral momentum",
      "volume": 64834800
    },
    "chart_html": "<div id='technical-analysis-chart'>...</div>",
    "warnings": []
  }
}
```

## Error Handling

The module gracefully handles:

✅ **Insufficient data**: Returns error if < 14 rows  
✅ **Missing columns**: Validates required CSV columns  
✅ **Invalid dates**: Attempts to parse various date formats  
✅ **Missing values**: Forward-fills NaN values  
✅ **Negative prices**: Replaces with NaN and forward-fills  
✅ **Malformed CSV**: Returns descriptive error message  

## Visualization

### Chart 1: Price & Moving Averages
- Line chart showing closing prices
- Overlaid 20-day SMA (orange dashed line)
- Overlaid 50-day SMA (green dotted line)
- Interactive zoom, pan, hover tooltips

### Chart 2: RSI Momentum
- Area chart of RSI values (0-100)
- Horizontal line at 70 (overbought threshold)
- Horizontal line at 30 (oversold threshold)
- Color-coded regions

## Best Practices

1. **Data Quality**: Use clean, verified stock price data
2. **Sufficient History**: Provide at least 50 rows for reliable SMA50
3. **Date Continuity**: Ensure dates are sequential (gaps are ok)
4. **Combined Analysis**: Use technical signals alongside fundamental analysis
5. **Risk Management**: Technical analysis is probabilistic, not predictive

## Troubleshooting

### "Insufficient data for analysis"
- **Cause**: CSV has fewer than 14 rows
- **Solution**: Provide more historical data

### "Missing required columns"
- **Cause**: CSV doesn't have Date, Open, High, Low, Close, Volume
- **Solution**: Check column names (case-insensitive)

### "Stock CSV too large"
- **Cause**: File exceeds 5MB limit
- **Solution**: Reduce data points or compress CSV

### Chart not displaying
- **Cause**: Plotly HTML not rendering
- **Solution**: Check browser console for errors, refresh page

## Technical Notes

### RSI Calculation

Standard Wilder's smoothing method:

```
RS = Average Gain / Average Loss (14-period exponential)
RSI = 100 - (100 / (1 + RS))
```

### SMA Calculation

Simple arithmetic mean over rolling window:

```
SMA_n = (Price_1 + Price_2 + ... + Price_n) / n
```

### Signal Score

Composite score (0-1 scale):
- **0.9**: Strong BUY (crossover + oversold)
- **0.75**: BUY (price above SMA or oversold)
- **0.5**: HOLD (neutral conditions)
- **0.25**: SELL (price below SMA or overbought)
- **0.1**: Strong SELL (crossover + overbought)

## Dependencies

All required packages are in `requirements.txt`:

```
pandas>=2.1.3
numpy>=1.24.3
plotly>=5.18.0
```

## Disclaimer

**⚠️ IMPORTANT**: This technical analysis feature is for **educational purposes only**. It does NOT constitute financial advice, investment recommendations, or trading signals. Past performance does not guarantee future results. Markets involve substantial risk. Always consult a qualified financial advisor before making trading decisions.

## Support

For issues or questions:
1. Check this guide for common problems
2. Run `python test_technical_analysis.py` to verify setup
3. Review error messages in browser console and server logs
4. Ensure all dependencies are installed: `pip install -r requirements.txt`

---

**Version**: 1.0  
**Last Updated**: February 2026  
**Module**: `backend/technical_analysis.py`
