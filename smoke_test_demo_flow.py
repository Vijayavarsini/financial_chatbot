import requests

base = 'http://127.0.0.1:8001'

# 1) Upload document
upload_doc = requests.post(
    f'{base}/api/upload-document',
    files={'file': ('demo.txt', b'The company reported lower margins and significant uncertainty. Results remain subject to regulatory approval and may result in material losses.', 'text/plain')},
    timeout=120,
)
print('upload-document:', upload_doc.status_code, upload_doc.json().get('success'))
up = upload_doc.json()
doc_id = up.get('data', {}).get('document_id')

# 2) Ask RAG
rag = requests.post(
    f'{base}/api/rag-query',
    json={'document_id': doc_id, 'question': 'What are the key risks mentioned?'},
    timeout=120,
)
print('rag-query:', rag.status_code, rag.json().get('success'))

# 3) Upload stock
with open('sample_stock_data.csv', 'rb') as f:
    stock_upload = requests.post(f'{base}/api/upload-stock-csv', files={'file': ('sample_stock_data.csv', f, 'text/csv')}, timeout=120)
print('upload-stock-csv:', stock_upload.status_code, stock_upload.json().get('success'))
stock_id = stock_upload.json().get('data', {}).get('stock_id')

# 4) Indicators + recommendation
ind = requests.post(f'{base}/api/calculate-indicators/{stock_id}', timeout=120)
print('calculate-indicators:', ind.status_code, ind.json().get('success'))

rec = requests.get(f'{base}/api/recommendation/{stock_id}', timeout=120)
print('recommendation:', rec.status_code, rec.json().get('success'))

# 5) Standalone sentiment/risk endpoints
sent = requests.post(f'{base}/api/sentiment-analysis', json={'document_id': doc_id}, timeout=120)
print('sentiment-analysis:', sent.status_code, sent.json().get('success'))

risk = requests.post(f'{base}/api/risk-analysis', json={'document_id': doc_id}, timeout=120)
print('risk-analysis:', risk.status_code, risk.json().get('success'))

# 6) Combined insight
comb = requests.post(f'{base}/api/combined-insight', json={'document_id': doc_id, 'stock_id': stock_id}, timeout=120)
print('combined-insight:', comb.status_code, comb.json().get('success'))

# 7) DB audit
db = requests.get(f'{base}/api/audit-db-status', timeout=60)
print('audit-db-status:', db.status_code, db.json().get('success'))

selftest = requests.get(f'{base}/api/audit-db-self-test', timeout=60)
print('audit-db-self-test:', selftest.status_code, selftest.json().get('success'))

# 8) Print compact summaries
print('doc source:', up.get('source'), 'confidence:', up.get('confidence'))
print('combined source:', comb.json().get('source'), 'confidence:', comb.json().get('confidence'))
