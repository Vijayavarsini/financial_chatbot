# SETUP_GUIDE.md

# Financial Research Copilot - Complete Setup Guide

This guide walks you through installing and running the Financial Research Copilot system from scratch.

## Table of Contents
1. [System Requirements](#system-requirements)
2. [Installation](#installation)
3. [Verification](#verification)
4. [Running the Application](#running-the-application)
5. [Testing](#testing)
6. [Troubleshooting](#troubleshooting)

---

## System Requirements

### Hardware
- **CPU:** Multi-core processor (4+ cores recommended)
- **RAM:** 8GB minimum, 16GB recommended
- **Storage:** 2GB free space (for models and cache)
- **GPU:** Optional (improves inference speed by 3-5x)

### Software
- **Python:** 3.8 - 3.11
- **Package Manager:** pip or conda
- **OS:** Windows, macOS, or Linux

### Network
- Internet connection required for initial model downloads
- ~2GB bandwidth for first-time setup

---

## Installation

### Step 1: Prepare Environment

```bash
# Clone or navigate to project directory
cd fin-copilot

# Create virtual environment (HIGHLY RECOMMENDED)
python -m venv venv

# Activate virtual environment
# On Linux/macOS:
source venv/bin/activate

# On Windows (Command Prompt):
venv\Scripts\activate

# On Windows (PowerShell):
.\venv\Scripts\Activate.ps1
```

### Step 2: Install Dependencies

```bash
# Upgrade pip first
pip install --upgrade pip setuptools wheel

# Install all requirements
pip install -r requirements.txt
```

**First-time setup note:** This will download ~3-4GB of pretrained models (BERT variants, summarization models, etc.). This happens in the background during first use.

### Step 3: Download NLTK Data

```bash
python -c "import nltk; nltk.download('punkt')"
```

### Step 4: Verify Installation

```bash
# Quick test - should complete in ~30 seconds
python -c "
from backend.ingest import chunk_text
from backend.rag_index import SimpleFaissIndex
from backend.sentiment import get_sentiment
print('✅ All imports successful!')
"
```

---

## Verification

### Test 1: Import All Modules

```bash
python -c "
from backend import FinancialAnalysisAgent
from backend.ingest import chunk_text, clean_text
from backend.rag_index import SimpleFaissIndex
from backend.summarizer import summarize_text_long
from backend.sentiment import get_sentiment, get_emotions
from backend.price_utils import fetch_price, add_indicators
from backend.verifier import sentence_level_support_check
print('✅ All modules imported successfully!')
"
```

### Test 2: Download Sample Model

```bash
python -c "
from sentence_transformers import SentenceTransformer
model = SentenceTransformer('all-MiniLM-L6-v2')
print('✅ Embedding model loaded!')
"
```

This will cache the model for faster subsequent use.

### Test 3: Basic Functionality Test

```bash
python -c "
from backend.ingest import chunk_text

text = 'Apple reported strong earnings. Revenue exceeded expectations. Stock rallied.'
chunks = chunk_text(text, max_tokens=50)
print(f'✅ Created {len(chunks)} chunks')
for i, chunk in enumerate(chunks):
    print(f'  Chunk {i+1}: {chunk[\"text\"][:50]}...')
"
```

---

## Running the Application

### Method 1: Streamlit Web Interface (Recommended)

```bash
# Start the Streamlit server
streamlit run app.py
```

**Expected output:**
```
  You can now view your Streamlit app in your browser.

  Local URL: http://localhost:8501
  Network URL: http://192.168.x.x:8501
```

Then open http://localhost:8501 in your browser.

### Method 2: Command-Line Script

```bash
# Run the test suite with sample articles
python test_copilot.py
```

This will analyze 5 sample financial articles and report results.

### Method 3: Python Interactive

```bash
python
>>> from backend.agent import analyze_financial_text
>>> 
>>> article = "Apple beat earnings this quarter with strong iPhone sales."
>>> report = analyze_financial_text(article, ticker="AAPL")
>>> 
>>> print(report['summary'])
>>> print(report['signal']['stance'])
>>> print(f"Verification: {report['verification']['support_ratio']:.1%}")
```

---

## Testing

### Run Full Test Suite

```bash
python test_copilot.py
```

**Expected output:**
- 5 test cases analyzing different financial scenarios
- Each test processes a sample article with optional ticker
- Results show summary, sentiment, signal, and verification metrics
- Total runtime: 5-10 minutes on first execution (models cached on second run)

### Individual Component Testing

```python
# Test ingestion
from backend.ingest import chunk_text
chunks = chunk_text("Your text here", max_tokens=400)

# Test RAG
from backend.rag_index import SimpleFaissIndex
index = SimpleFaissIndex()
index.build(chunks)
results = index.query("search term", k=3)

# Test sentiment
from backend.sentiment import get_sentiment
sentiment = get_sentiment("Great earnings report!")

# Test price data
from backend.price_utils import fetch_price, add_indicators
df = fetch_price("AAPL", period="3mo")
df = add_indicators(df)
```

---

## Troubleshooting

### Problem: Model Download Timeout

**Symptom:** Hangs on first `import transformers`

**Solution:**
```bash
# Manually download models
huggingface-cli download cardiffnlp/twitter-roberta-base-sentiment
huggingface-cli download j-hartmann/emotion-english-distilroberta-base
huggingface-cli download sshleifer/distilbart-cnn-12-6
huggingface-cli download roberta-large-mnli
```

### Problem: "No module named 'backend'"

**Symptom:** ModuleNotFoundError

**Solution:**
```bash
# Make sure you're in project root
cd fin-copilot

# Ensure venv is activated
source venv/bin/activate  # Linux/macOS
# or
.\venv\Scripts\activate   # Windows

# Reinstall package
pip install -e .
```

### Problem: CUDA/GPU Not Available

**Symptom:** Warning about GPU, slow inference

**Solution:**
```python
# Force CPU mode in any module:
# At the top of script, set CUDA_VISIBLE_DEVICES
import os
os.environ['CUDA_VISIBLE_DEVICES'] = '-1'

# Or at command line:
# CUDA_VISIBLE_DEVICES=-1 python app.py
```

### Problem: Yahoo Finance Connection Error

**Symptom:** Error fetching price data for ticker

**Solution:**
```bash
# Update yfinance
pip install --upgrade yfinance

# Or test manually
python -c "
import yfinance as yf
data = yf.download('AAPL', period='1d', progress=False)
print(data)
"
```

### Problem: Out of Memory (OOM)

**Symptom:** Process killed or very slow

**Solution:**
```bash
# Reduce batch sizes in verifier.py
# Use CPU-only mode
# Process smaller documents
# Close other applications

# Or explicitly limit memory:
python -c "
import torch
torch.cuda.empty_cache()
"
```

### Problem: Streamlit "Your computer ran out of memory"

**Symptom:** App crashes with memory error

**Solution:**
1. Close other applications
2. Reduce chunk size in ingest.py
3. Use `streamlit run app.py --logger.level=error` for less logging
4. Try with a smaller document first

---

## Performance Tuning

### Speed vs Accuracy Tradeoffs

```python
# Faster but less accurate
agent.retrieve_context(query, k=3)  # Fewer retrieved docs
agent.verify_output(text, verify=False)  # Skip verification

# Slower but more thorough
agent.retrieve_context(query, k=10)  # More context
agent.verify_output(text, verify=True)  # Include verification
```

### Typical Execution Times

| Operation | Duration | Notes |
|-----------|----------|-------|
| Chunk text | <100ms | Very fast |
| Build RAG index | 1-2s | Depends on doc size |
| Summarize | 3-5s | First-time model load slower |
| Sentiment | <500ms | Fast |
| Fetch price data | 1-3s | Network dependent |
| Price indicators | <100ms | Fast |
| Verify output | 10-30s | Most expensive step |
| **Total pipeline** | **15-45s** | First run with model cache |

### GPU Acceleration

```bash
# For NVIDIA GPU (if available)
pip install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu118

# For Mac with Apple Silicon
pip install torch-nightly torchvision torchaudio

# Verify GPU
python -c "import torch; print(torch.cuda.is_available())"
```

---

## Next Steps

1. **Explore the UI:** Open http://localhost:8501 and try different articles
2. **Read the README:** See [README.md](README.md) for architecture details
3. **Run tests:** Execute `python test_copilot.py`
4. **Experiment:** Modify sample_articles.py and test your own text
5. **Integrate:** Use `analyze_financial_text()` in your own scripts

---

## Support Resources

- **Model Documentation:** https://huggingface.co
- **Streamlit Docs:** https://docs.streamlit.io
- **FAISS Guide:** https://github.com/facebookresearch/faiss
- **Transformers Library:** https://huggingface.co/docs/transformers

---

**Estimated Total Setup Time:** 15-30 minutes (including model downloads)

Good luck! 🚀
