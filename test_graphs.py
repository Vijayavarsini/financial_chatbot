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
print('Uploading CSV...')
r = requests.post('http://127.0.0.1:8000/api/upload-stock-csv', files=files)
print(f'Upload Status: {r.status_code}')
data = r.json()
print(f'Success: {data.get("success")}')

if data.get('success'):
    stock_id = data['data']['stock_id']
    print(f'Stock ID: {stock_id}')
    
    # Calculate indicators
    print(f'\nCalculating indicators...')
    ind_r = requests.post(f'http://127.0.0.1:8000/api/calculate-indicators/{stock_id}')
    print(f'Indicator Status: {ind_r.status_code}')
    ind_data = ind_r.json()
    print(f'Success: {ind_data.get("success")}')
    
    # Check indicator payload
    if ind_data.get('success') and 'data' in ind_data and 'series' in ind_data['data']:
        s = ind_data['data']['series']
        print(f'\n✓ Chart data available:')
        print(f'  dates: {len(s.get("dates", []))} points')
        print(f'  close: {len(s.get("close", []))} points')
        print(f'  sma20: {len(s.get("sma20", []))} points')
        print(f'  sma50: {len(s.get("sma50", []))} points')
        print(f'  rsi14: {len(s.get("rsi14", []))} points')
        print(f'  bb_upper: {len(s.get("bb_upper", []))} points')
        print(f'  bb_lower: {len(s.get("bb_lower", []))} points')
        
        if 'latest' in ind_data['data']:
            print(f'\n✓ Latest indicator values available')
            rec_r = requests.get(f'http://127.0.0.1:8000/api/recommendation/{stock_id}')
            print(f'Recommendation Status: {rec_r.status_code}')
            rec_data = rec_r.json()
            if rec_data.get('success'):
                print(f'Recommendation: {rec_data["data"].get("recommendation")}')
                print(f'Primary Indicator: {rec_data["data"].get("primary_indicator")}')
                print(f'\n✓✓✓ GRAPHS SHOULD DISPLAY - All data present!')
        else:
            print(f'\n✗ No latest values found')
    else:
        print(f'\n✗ Issue with series data')
        print(f'Response keys: {ind_data.keys()}')
