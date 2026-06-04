import requests
import json
import pandas as pd
from datetime import datetime, timedelta

# Generate sample stock data
dates = [(datetime.now() - timedelta(days=100-i)).strftime('%Y-%m-%d') for i in range(100)]
prices = [100 + i*0.5 + (i % 5 - 2)*2 for i in range(100)]

df = pd.DataFrame({'date': dates, 'close': prices})
csv_str = df.to_csv(index=False)

# Upload CSV
with open('test_stock.csv', 'w') as f:
    f.write(csv_str)

files = {'file': open('test_stock.csv', 'rb')}
r = requests.post('http://127.0.0.1:8000/api/upload-stock-csv', files=files)
data = r.json()

if data.get('success'):
    stock_id = data['data']['stock_id']
    print(f'Stock ID: {stock_id}')
    
    # Calculate indicators
    ind_r = requests.post(f'http://127.0.0.1:8000/api/calculate-indicators/{stock_id}')
    ind_data = ind_r.json()
    
    print('Data keys:', list(ind_data['data'].keys()) if 'data' in ind_data else 'No data key')
    
    if 'data' in ind_data:
        data = ind_data['data']
        if 'indicators' in data:
            print('\nIndicators keys:', list(data['indicators'].keys()))
            indicators = data['indicators']
            print(f'  dates: {len(indicators.get("dates", []))} points')
            print(f'  close: {len(indicators.get("close", []))} points')
            print(f'  sma20: {len(indicators.get("sma20", []))} points')
            print(f'  sma50: {len(indicators.get("sma50", []))} points')
            print(f'  rsi14: {len(indicators.get("rsi14", []))} points')
            print(f'  bb_upper: {len(indicators.get("bb_upper", []))} points')
            print(f'  bb_lower: {len(indicators.get("bb_lower", []))} points')
            print(f'\n✓ All indicators present! Frontend should render graphs.')
        if 'latest' in data:
            print(f'\n✓ Latest values present')
