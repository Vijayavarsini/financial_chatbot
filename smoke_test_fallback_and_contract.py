import requests

base = 'http://127.0.0.1:8001'

upload = requests.post(
    f'{base}/api/upload-document',
    files={'file': ('fallback_test.txt', b'Significant uncertainty may result in material losses and requires regulatory approval.', 'text/plain')},
    timeout=120,
)
print('upload status_code:', upload.status_code)
print('upload body:', upload.text[:600])

health = requests.get(f'{base}/api/health', timeout=30)
print('health body:', health.text[:300])

db_status = requests.get(f'{base}/api/audit-db-status', timeout=30)
print('db status body:', db_status.text[:400])

db_self = requests.get(f'{base}/api/audit-db-self-test', timeout=30)
print('db self-test body:', db_self.text[:400])

sent = requests.post(f'{base}/api/sentiment-analysis', json={'text': 'Revenue declined and uncertainty increased.'}, timeout=60)
print('sentiment body:', sent.text[:400])

risk = requests.post(f'{base}/api/risk-analysis', json={'text': 'Subject to regulatory approval and may result in material losses.'}, timeout=60)
print('risk body:', risk.text[:400])
