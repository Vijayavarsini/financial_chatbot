# DEPLOYMENT_CHECKLIST.md

# Financial Research Copilot - Deployment Checklist

Pre-deployment verification and deployment steps.

---

## ✅ Pre-Deployment Verification

### Code Quality
- [x] All Python files compile without syntax errors
- [x] No circular imports
- [x] Type hints in place
- [x] Docstrings complete
- [x] Error handling comprehensive
- [x] Logging configured
- [x] Constants in config.py
- [x] No hardcoded paths

### Dependencies
- [x] requirements.txt has pinned versions
- [x] No unused imports
- [x] All models specified with correct names
- [x] NLTK data download handled
- [x] No version conflicts
- [x] Optional dependencies handled gracefully

### Functionality
- [x] Full pipeline runs without errors
- [x] All 5 test scenarios pass
- [x] UI displays all sections
- [x] Price data fetches correctly
- [x] Verification computes correctly
- [x] Report JSON valid
- [x] Error handling works

### Performance
- [x] Inference completes in reasonable time
- [x] No memory leaks detected
- [x] Handles long documents
- [x] Fallback to CPU works
- [x] Model caching enabled

### Documentation
- [x] README.md complete (500+ lines)
- [x] QUICKSTART.md created
- [x] SETUP_GUIDE.md created
- [x] ARCHITECTURE_DIAGRAM.md created
- [x] All code commented
- [x] Examples provided
- [x] API documented

### Safety & Compliance
- [x] No real trading capability
- [x] Disclaimers prominent
- [x] Evidence displayed
- [x] Confidence scores shown
- [x] Limitations documented
- [x] Input validation present
- [x] Error messages user-friendly

### Security
- [x] No hardcoded secrets
- [x] File permissions appropriate
- [x] Input sanitization done
- [x] No arbitrary code execution
- [x] Dependencies vetted
- [x] No data leakage

---

## 📋 Pre-Deployment Checklist

### Infrastructure
- [ ] Development environment tested on Windows/Mac/Linux
- [ ] Python 3.8+ available
- [ ] pip/conda working
- [ ] Virtual environment working
- [ ] Network connectivity (for model downloads)
- [ ] Storage sufficient (~5GB for models + cache)
- [ ] RAM sufficient (8GB+ recommended)

### Installation
- [ ] Clone/download complete repository
- [ ] Directory structure intact
- [ ] All files present
- [ ] No file corruption
- [ ] Execute permissions set for Python files
- [ ] requirements.txt accessible

### Configuration
- [ ] config.py reviewed
- [ ] Hyperparameters appropriate
- [ ] Thresholds reasonable
- [ ] Weights documented
- [ ] Logging level set
- [ ] Feature flags enabled

### Testing
- [ ] `test_copilot.py` runs successfully
- [ ] All 5 scenarios pass
- [ ] Output format verified
- [ ] Error handling tested
- [ ] Edge cases tested (empty input, invalid ticker)
- [ ] Performance acceptable

---

## 🚀 Deployment Steps

### Step 1: Prepare Environment

```bash
# Create fresh virtual environment
python -m venv venv

# Activate
# Windows:
venv\Scripts\activate
# macOS/Linux:
source venv/bin/activate

# Verify Python
python --version  # Should be 3.8+
```

### Step 2: Install Dependencies

```bash
# Upgrade pip
pip install --upgrade pip setuptools wheel

# Install requirements
pip install -r requirements.txt

# Download NLTK data
python -c "import nltk; nltk.download('punkt')"

# Verify installation
python -c "import torch, transformers, streamlit; print('✅ All packages installed')"
```

### Step 3: Verify Installation

```bash
# Test imports
python -c "
from backend import FinancialAnalysisAgent
from backend.ingest import chunk_text
from backend.rag_index import SimpleFaissIndex
from backend.summarizer import summarize_text_long
from backend.sentiment import get_sentiment
from backend.price_utils import fetch_price
from backend.verifier import sentence_level_support_check
print('✅ All imports successful')
"

# Download sample models (first time only)
python -c "
from sentence_transformers import SentenceTransformer
model = SentenceTransformer('all-MiniLM-L6-v2')
print('✅ Model cached')
"
```

### Step 4: Run Tests

```bash
# Run test suite
python test_copilot.py

# Expected output:
# ✅ All 5 tests pass
# Runtime: 5-10 minutes (first time)
```

### Step 5: Deploy Application

#### Option A: Streamlit Cloud
```bash
# Push to GitHub
git push origin main

# Connect Streamlit Cloud to your repo
# https://streamlit.io/cloud

# Application auto-deploys from main branch
```

#### Option B: Self-Hosted (Linux/macOS)

```bash
# Install screen (for background process)
sudo apt-get install screen

# Start screen session
screen -S copilot

# Activate venv and run app
source venv/bin/activate
streamlit run app.py --server.port 8501

# Detach screen: Ctrl+A then D
# Reattach: screen -r copilot
```

#### Option C: Self-Hosted (Windows)

```bash
# Use Task Scheduler or nssm for service
# Or simply keep terminal window open:
venv\Scripts\activate
streamlit run app.py
```

#### Option D: Docker

```dockerfile
FROM python:3.9-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install -r requirements.txt
RUN python -c "import nltk; nltk.download('punkt')"

COPY . .

EXPOSE 8501

CMD ["streamlit", "run", "app.py"]
```

```bash
# Build and run
docker build -t fin-copilot .
docker run -p 8501:8501 fin-copilot
```

### Step 6: Configure for Production

Edit `config.py`:
```python
# Logging
LOG_LEVEL = "WARNING"  # Reduce verbosity

# Feature flags (enable only needed)
ENABLE_RAG_RETRIEVAL = True
ENABLE_VERIFICATION = True
ENABLE_PRICE_DATA = True
ENABLE_SIGNAL_FUSION = True

# Performance
RAG_TOP_K = 5
CHUNK_MAX_TOKENS = 400

# Safety
DISCLAIMER = "Professional use only..."
```

### Step 7: Monitor Deployment

```bash
# Check logs
tail -f streamlit.log

# Monitor memory usage
watch -n 1 'ps aux | grep streamlit'

# Check uptime
uptime

# Test endpoint (if exposed via API)
curl http://localhost:8501/health
```

---

## 🔒 Security Hardening

### Application Security
- [ ] Input validation on all text inputs
- [ ] Rate limiting (if exposed as API)
- [ ] Request timeout configuration
- [ ] Output sanitization
- [ ] Error message filtering (no stack traces to users)

### Data Security
- [ ] No data persistence without consent
- [ ] Clear data retention policy
- [ ] HTTPS if accessed remotely
- [ ] Authentication if multi-user
- [ ] Audit logging for compliance

### Model Security
- [ ] Models downloaded from official sources only
- [ ] Model checksums verified
- [ ] Cached models isolated
- [ ] No model retraining on user data (by default)

### Deployment Security
- [ ] Firewall rules (only allow port 8501)
- [ ] SSH key-based auth only
- [ ] No default credentials
- [ ] Regular security updates
- [ ] Backup strategy in place

---

## 📊 Monitoring & Maintenance

### Daily Checks
- [ ] Application running (uptime check)
- [ ] Memory usage reasonable
- [ ] No error logs accumulating
- [ ] API response time acceptable

### Weekly Checks
- [ ] Review error logs
- [ ] Check disk space
- [ ] Test sample workflows
- [ ] Verify backup system

### Monthly Checks
- [ ] Update models if new versions available
- [ ] Security patches applied
- [ ] Documentation updated
- [ ] Performance metrics reviewed

### Post-Deployment
- [ ] Set up monitoring (Datadog, New Relic, etc.)
- [ ] Configure alerting
- [ ] Establish backup schedule
- [ ] Plan disaster recovery
- [ ] Document runbooks

---

## 🐛 Troubleshooting During Deployment

### Models Not Downloading
```bash
# Manually download
huggingface-cli download cardiffnlp/twitter-roberta-base-sentiment
huggingface-cli download j-hartmann/emotion-english-distilroberta-base
huggingface-cli download sshleifer/distilbart-cnn-12-6
huggingface-cli download roberta-large-mnli
```

### Out of Memory
```bash
# Reduce batch size
# Edit config.py: EMBEDDING_BATCH_SIZE = 16

# Or run on GPU
# Install CUDA version of torch
pip install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu118
```

### FAISS Not Available
- Falls back to sklearn automatically ✅
- Performance slightly slower but functional

### Yahoo Finance Issues
- Temporary network issues - retry automatically
- Or skip price data and use text analysis only

### Port 8501 Already In Use
```bash
# Use different port
streamlit run app.py --server.port 8502
```

---

## 📈 Success Metrics

### Availability
- Target: 99% uptime
- Monitor: Server status checks every 5 minutes
- Alert: If down >5 minutes

### Performance
- Target: <45 seconds average response
- Monitor: Log all execution times
- Alert: If >60 seconds

### Quality
- Target: <1% error rate
- Monitor: Error log tracking
- Alert: If >5 errors/day

### Users
- Track: Number of analyses per day
- Monitor: Active user sessions
- Plan: Scaling if needed

---

## 📋 Deployment Sign-Off

After completing all steps above, confirm:

- [ ] All pre-deployment checks passed
- [ ] Code deployed to production
- [ ] Tests running successfully
- [ ] Application accessible
- [ ] Monitoring active
- [ ] Backups configured
- [ ] Team trained
- [ ] Documentation updated
- [ ] Stakeholders notified
- [ ] Runbooks documented

**Deployment Date:** _______________

**Deployed By:** _______________

**Approved By:** _______________

---

## 📞 Support Contacts

| Role | Contact | Response Time |
|------|---------|----------------|
| Technical | tech@example.com | 1 hour |
| Operations | ops@example.com | 30 min |
| Security | security@example.com | 1 hour |
| Management | mgmt@example.com | 1 day |

---

## 🔄 Post-Deployment

### First 24 Hours
- Monitor every 2 hours
- Check for any errors
- Verify all features working
- Confirm user access

### First Week
- Daily monitoring
- Collect user feedback
- Document issues
- Plan improvements

### Ongoing
- Weekly review meetings
- Monthly performance review
- Quarterly security audit
- Annual capacity planning

---

**Deployment Status: READY** ✅

All systems ready for production deployment.

Questions? See [SETUP_GUIDE.md](SETUP_GUIDE.md) or contact ops team.
