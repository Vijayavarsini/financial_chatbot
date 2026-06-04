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
print(f'Full response: {json.dumps(r.json(), indent=2)}')
