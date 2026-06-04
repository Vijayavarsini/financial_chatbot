# 🏦 Financial Research Copilot

An industry-grade AI system for financial text analysis, sentiment extraction, and multimodal risk assessment. Designed for explainability, safety, and academic research.

## 🎯 Overview

This copilot assists financial analysts and researchers by:
- Summarizing long financial documents into actionable insights
- Extracting sentiment and emotional signals from market commentary
- Combining textual signals with technical price indicators
- Generating explainable trading insights with confidence scores
- Detecting and flagging hallucinations via retrieval-augmented generation (RAG)
- Providing transparent evidence for all recommendations

**Key Design Philosophy:** Interpretability > Complexity | Reliability > Inference Speed

---

## 🏗️ System Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│               FINANCIAL RESEARCH COPILOT PIPELINE                │
└─────────────────────────────────────────────────────────────────┘

INPUT: Financial Article / Earnings Call / News
       ↓
┌─────────────────────────────────────────────────────────────────┐
│ 1. INGESTION & PREPROCESSING (backend/ingest.py)               │
│    • Clean text & normalize whitespace                          │
│    • Split into overlapping chunks (300-400 tokens, 50 overlap) │
│    • Track document ID, chunk position, metadata                │
└─────────────────────────────────────────────────────────────────┘
       ↓
┌─────────────────────────────────────────────────────────────────┐
│ 2. EMBEDDING & RETRIEVAL (backend/rag_index.py)                 │
│    • Convert chunks → vector embeddings (MiniLM-L6)             │
│    • Store in FAISS index (or sklearn fallback)                 │
│    • Retrieve top-K relevant chunks for queries                 │
└─────────────────────────────────────────────────────────────────┘
       ↓
┌─────────────────────────────────────────────────────────────────┐
│ 3. SUMMARIZATION (backend/summarizer.py)                        │
│    • Abstractive summarization per chunk                        │
│    • Hierarchical aggregation to final summary                  │
│    • Distilbart-CNN model for efficiency                        │
└─────────────────────────────────────────────────────────────────┘
       ↓
┌─────────────────────────────────────────────────────────────────┐
│ 4. SENTIMENT & EMOTION ANALYSIS (backend/sentiment.py)          │
│    • Document-level sentiment (POSITIVE/NEUTRAL/NEGATIVE)       │
│    • Emotion signals (fear, optimism, uncertainty, etc.)        │
│    • RoBERTa-based classifiers with confidence scores           │
└─────────────────────────────────────────────────────────────────┘
       ↓ (if ticker provided)
┌─────────────────────────────────────────────────────────────────┐
│ 5. MARKET DATA & INDICATORS (backend/price_utils.py)            │
│    • Fetch historical price data (Yahoo Finance)                │
│    • Compute: SMA-10, SMA-50, RSI-14, daily returns             │
│    • Prepare for signal fusion                                  │
└─────────────────────────────────────────────────────────────────┘
       ↓
┌─────────────────────────────────────────────────────────────────┐
│ 6. SIGNAL FUSION (backend/agent.py)                             │
│    • Weight: 0.7 × Text Sentiment + 0.3 × Price Momentum       │
│    • Generate stance: BUY / HOLD / SELL / WATCH                │
│    • Compute confidence score                                   │
└─────────────────────────────────────────────────────────────────┘
       ↓
┌─────────────────────────────────────────────────────────────────┐
│ 7. HALLUCINATION DETECTION (backend/verifier.py)                │
│    • Split summary into sentences                               │
│    • Check each vs. retrieved documents:                        │
│      - Semantic entailment (NLI / RoBERTa-MNLI)                 │
│      - Lexical overlap (TF-IDF cosine similarity)                │
│    • Compute overall support ratio                              │
│    • Flag claims as: SUPPORTED / UNSUPPORTED                    │
└─────────────────────────────────────────────────────────────────┘
       ↓
OUTPUT: Explainable Report with:
  ✓ Summary & Key Insights
  ✓ Sentiment & Emotions
  ✓ Trading Stance + Confidence
  ✓ Price Chart with Indicators
  ✓ Verification Metrics & Evidence
  ✓ Disclaimers & Caveats
```

---

## 📦 Installation

### Requirements
- Python 3.8+
- GPU optional (CPU mode supported)
- ~4GB RAM minimum (8GB+ recommended for smooth inference)

### Setup

```bash
# Clone or download repository
cd fin-copilot

# Create virtual environment (recommended)
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Download required NLTK data
python -c "import nltk; nltk.download('punkt')"
```

---

## 🚀 Running the Application

```bash
streamlit run app.py
```

Then open your browser to `http://localhost:8501`

---

## 🧩 Module Guide

### `backend/ingest.py`
- `clean_text(text)` - Normalize whitespace and remove noise
- `chunk_text(text, max_tokens, overlap, doc_id)` - Split text into overlapping chunks with metadata

**Example:**
```python
from backend.ingest import chunk_text

chunks = chunk_text(
    "Your financial article here...",
    max_tokens=400,
    overlap=50,
    doc_id="article_001"
)
# Returns: List of dicts with keys: id, text, position, doc_id, meta
```

### `backend/rag_index.py`
- `SimpleFaissIndex` - Handles both FAISS and sklearn-based retrieval
- `build(docs)` - Create embeddings and index
- `query(q, k)` - Retrieve top-k relevant chunks

**Example:**
```python
from backend.rag_index import SimpleFaissIndex

index = SimpleFaissIndex()
index.build(chunks)
results = index.query("earnings beat expectations", k=5)
```

### `backend/summarizer.py`
- `summarize_text_long(text)` - Hierarchical abstractive summarization

**Example:**
```python
from backend.summarizer import summarize_text_long

summary = summarize_text_long(article_text)
```

### `backend/sentiment.py`
- `get_sentiment(text)` - Returns dict with label and score
- `get_emotions(text)` - Returns list of emotion scores

**Example:**
```python
from backend.sentiment import get_sentiment, get_emotions

sent = get_sentiment(text)  # {'label': 'POSITIVE', 'score': 0.95}
emotions = get_emotions(text)  # List of emotion dicts
```

### `backend/price_utils.py`
- `fetch_price(ticker, period)` - Download from Yahoo Finance
- `add_indicators(df)` - Add SMA, RSI, returns
- `simple_fusion_signal(sentiment_score, latest_row)` - Generate stance

**Example:**
```python
from backend.price_utils import fetch_price, add_indicators

df = fetch_price("AAPL", period="3mo")
df = add_indicators(df)
latest = df.iloc[-1]
```

### `backend/verifier.py`
- `sentence_level_support_check(answer, docs)` - Verify output against source
- Returns: `VerificationReport` with support_ratio and signal (HIGH/MEDIUM/LOW/CAUTION)

**Example:**
```python
from backend.verifier import sentence_level_support_check

report = sentence_level_support_check(
    "Apple beat earnings expectations this quarter.",
    retrieved_docs
)
print(f"Support: {report.support_ratio:.1%}, Signal: {report.signal}")
```

### `backend/agent.py` (Main Orchestrator)
- `FinancialAnalysisAgent` - Coordinates all components
- `run_full_pipeline(text, ticker, doc_id)` - Execute complete analysis

**Example:**
```python
from backend.agent import FinancialAnalysisAgent

agent = FinancialAnalysisAgent(ticker="AAPL")
report = agent.run_full_pipeline(
    text=article_text,
    ticker="AAPL",
    doc_id="earnings_q4_2023",
    verify=True
)
```

---

## 💡 Usage Examples

### Example 1: Text-Only Analysis
```python
from backend.agent import analyze_financial_text

report = analyze_financial_text(
    "Apple announced record earnings with strong AI initiatives.",
    doc_id="apple_news"
)
```

### Example 2: With Stock Price Integration
```python
report = analyze_financial_text(
    article_text,
    ticker="AAPL",
    doc_id="apple_earnings"
)
# Returns combined text + price signal
```

### Example 3: Custom Agent Workflow
```python
from backend.agent import FinancialAnalysisAgent

agent = FinancialAnalysisAgent(ticker="TSLA")
agent.ingest_and_chunk(text, doc_id="tesla_report")
agent.build_rag_index()
summary = agent.summarize(text)
sentiment = agent.analyze_sentiment(text)
price_info = agent.fetch_price_data()
signal = agent.compute_fusion_signal()
verification = agent.verify_output(summary)
```

---

## 📊 Outputs Explained

### Summary
Concise 3-6 sentence overview of key financial points.

### Sentiment
- **Label:** POSITIVE / NEUTRAL / NEGATIVE
- **Score:** 0.0 - 1.0 confidence

### Emotions
Detected emotions (fear, optimism, uncertainty) with individual scores.

### Trading Signal
- **Stance:** BUY / HOLD / SELL / WATCH
- **Score:** Composite signal from text (0.7) + price momentum (0.3)
- **Confidence:** Based on model agreement

### Verification Signal
- **HIGH:** ≥80% of claims supported
- **MEDIUM:** 60-80% supported
- **LOW:** 40-60% supported  
- **CAUTION:** <40% supported

Provides per-sentence verification details with evidence snippets.

---

## ⚠️ Safety & Limitations

### ✅ What This System Does Well
- Summarizes long documents efficiently
- Extracts objective sentiment labels
- Integrates text + price signals
- Flags confidence and uncertainty
- Prevents hallucinations via verification

### ❌ What This System Cannot Do
- Execute real trades (by design)
- Predict future price movements reliably
- Account for liquidity, slippage, or fees
- Replace professional financial advice
- Operate in real-time with live data feeds

### Disclaimers
- **Not Financial Advice:** This system is educational only
- **Past Performance:** Historical patterns don't guarantee future results
- **Model Risk:** All ML models have limitations and failure modes
- **Regulatory Compliance:** Always verify compliance with local regulations
- **Human Review Required:** All signals require manual validation

---

## 🧪 Testing & Evaluation

### Summarization Evaluation
- ROUGE scores (F1 on n-gram overlap)
- Human evaluation on financial accuracy
- Verification: Do summaries match source documents?

### Sentiment Validation
- Test on benchmark finance corpora (e.g., SemEval)
- Qualitative review on news headlines
- Compare vs. actual stock performance (correlation, not causation)

### Signal Backtest
Simple historical backtest (educational only):
```python
# Example: Apply stance to 3 months of daily data
# BUY → hold for 5 days
# SELL → hold for 5 days
# Calculate returns vs. buy-and-hold benchmark
```

---

## 🏗️ Architecture Decisions

### Why FAISS?
- Industry standard for semantic search
- Efficient retrieval at scale
- Easy to extend to larger datasets

### Why MiniLM Embeddings?
- Fast, compact (22M parameters)
- Competitive quality vs. larger models
- Suitable for real-time applications

### Why Distilbart for Summarization?
- Balanced speed/quality trade-off
- Good financial domain performance
- Smaller memory footprint

### Why Verifier?
- Financial AI must be trustworthy
- Hallucinations are costly in finance
- Evidence-based reasoning builds confidence

### Why Signal Fusion?
- Text sentiment alone is incomplete
- Price momentum confirms/contradicts thesis
- Interpretable weighting (0.7/0.3) is explainable

---

## 🔄 Future Enhancements

1. **Live Market Data** - Real-time ticker updates
2. **Multi-modal RAG** - Include charts, tables, images
3. **Fine-tuning** - Domain-specific sentiment models
4. **Backtesting Suite** - Rigorous historical analysis
5. **Portfolio-Level Insights** - Cross-asset correlations
6. **Risk Metrics** - VaR, Sharpe ratio integration
7. **API Deployment** - FastAPI / Flask server
8. **Batch Processing** - Process 100s of documents

---

## 📚 References & Resources

- **Embeddings:** [Sentence Transformers](https://www.sbert.net/)
- **Summarization:** [Hugging Face Summarization](https://huggingface.co/models?pipeline_tag=summarization)
- **Sentiment:** [Hugging Face Sentiment](https://huggingface.co/models?pipeline_tag=sentiment-analysis)
- **RAG:** [FAISS Documentation](https://github.com/facebookresearch/faiss)
- **NLI Verification:** [RoBERTa-MNLI](https://huggingface.co/roberta-large-mnli)

---

## 📝 License

Educational use. Not for financial advice or real trading.

---

## 👤 Author Notes

This system was designed as an **educational demonstration** of industry-grade AI architecture principles:
- Modular component design
- Explainability and verification
- Graceful failure modes
- Safety constraints by design

**For production use,** add:
- Professional data validation
- Risk management frameworks
- Regulatory compliance checks
- 24/7 monitoring & alerting
- Formal backtesting infrastructure

---

**Questions or improvements?** This is an open educational project. Contributions welcome!
