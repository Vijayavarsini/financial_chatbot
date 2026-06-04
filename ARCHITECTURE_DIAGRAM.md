# ARCHITECTURE_DIAGRAM.md

# Financial Research Copilot - Architecture & Design

## System Architecture Diagram

```
┏━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓
┃                    FINANCIAL RESEARCH COPILOT                         ┃
┃                      (end-to-end pipeline)                            ┃
┗━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┛

INPUT LAYER
════════════════════════════════════════════════════════════════════════
  📄 Financial Document          🎯 Stock Ticker (Optional)
  (news, earnings, reports)      (for price integration)
        ↓                              ↓
        ├─────────────────────────────┘
        ↓

┌─────────────────────────────────────────────────────────────────────┐
│ 1️⃣  INGESTION & PREPROCESSING  (backend/ingest.py)                 │
├─────────────────────────────────────────────────────────────────────┤
│  Function: clean_text(text) → cleaned_text                         │
│  Function: chunk_text(text, max_tokens, overlap, doc_id) → chunks  │
│                                                                     │
│  Operations:                                                        │
│  • Remove whitespace noise                                         │
│  • Preserve semantic boundaries (sentence-based)                   │
│  • Create overlapping chunks (300-400 tokens, 50 overlap)          │
│  • Track: chunk ID, position, document ID, metadata               │
│                                                                     │
│  Output: List[Dict] with schema:                                   │
│  {                                                                  │
│    'id': 'doc_001_chunk_0',     # Unique chunk identifier          │
│    'text': 'actual chunk text',  # Normalized text                 │
│    'position': 0,                # Chunk sequence position         │
│    'doc_id': 'doc_001',          # Parent document ID              │
│    'meta': { 'chunk_index': 0, 'token_count': 380 }  # Metadata    │
│  }                                                                  │
└─────────────────────────────────────────────────────────────────────┘
        ↓

┌─────────────────────────────────────────────────────────────────────┐
│ 2️⃣  EMBEDDING & RETRIEVAL (RAG)  (backend/rag_index.py)             │
├─────────────────────────────────────────────────────────────────────┤
│  Model: Sentence Transformers (all-MiniLM-L6-v2)                   │
│  Index: FAISS (Facebook AI Similarity Search) or sklearn fallback   │
│                                                                     │
│  Operations:                                                        │
│  • Encode each chunk → 384-dim vector                              │
│  • Normalize vectors (L2 norm for cosine similarity)               │
│  • Build FAISS index or sklearn KDTree                             │
│  • Index retrieval: O(log n) for FAISS, O(n) for sklearn           │
│                                                                     │
│  Class: SimpleFaissIndex                                           │
│    .build(docs) → build embeddings + index                         │
│    .query(q, k=5) → retrieve top-k similar chunks                  │
│    .save() / .load() → persist to disk                             │
└─────────────────────────────────────────────────────────────────────┘
        ↓

┌─────────────────────────────────────────────────────────────────────┐
│ 3️⃣  SUMMARIZATION  (backend/summarizer.py)                          │
├─────────────────────────────────────────────────────────────────────┤
│  Model: Distilbart-CNN-12-6 (abstractive)                          │
│  Type: Hierarchical aggregation                                    │
│                                                                     │
│  Operations:                                                        │
│  • Summarize each chunk independently (120 token output)           │
│  • Concatenate chunk summaries                                     │
│  • Generate final summary from aggregated text (140 tokens)        │
│                                                                     │
│  Output:                                                            │
│  - Single summary string (3-6 sentences of key insights)           │
│  - Suitable for executive decision-making                          │
│  - Preserves financial key points                                  │
└─────────────────────────────────────────────────────────────────────┘
        ↓

┌─────────────────────────────────────────────────────────────────────┐
│ 4️⃣  SENTIMENT & EMOTION ANALYSIS  (backend/sentiment.py)            │
├─────────────────────────────────────────────────────────────────────┤
│  Models:                                                            │
│  • Sentiment: RoBERTa-Twitter (cardiffnlp)                         │
│  • Emotions: Emotion-DistilRoBERTa (j-hartmann)                    │
│                                                                     │
│  Operations:                                                        │
│  • Sentiment classification: POSITIVE, NEUTRAL, NEGATIVE           │
│  • Emotion detection: fear, joy, optimism, sadness, uncertainty    │
│  • Output: label + confidence score [0, 1]                         │
│                                                                     │
│  Output Format:                                                     │
│  Sentiment: {'label': 'POSITIVE', 'score': 0.95}                   │
│  Emotions: [                                                        │
│    {'label': 'optimism', 'score': 0.87},                           │
│    {'label': 'joy', 'score': 0.72},                                │
│    {'label': 'fear', 'score': 0.12}                                │
│  ]                                                                  │
└─────────────────────────────────────────────────────────────────────┘
        ↓ (if ticker provided)

┌─────────────────────────────────────────────────────────────────────┐
│ 5️⃣  MARKET DATA & INDICATORS  (backend/price_utils.py)              │
├─────────────────────────────────────────────────────────────────────┤
│  Data Source: Yahoo Finance (yfinance)                             │
│  Period: 3 months (configurable)                                   │
│  Interval: 1 day                                                   │
│                                                                     │
│  Technical Indicators Computed:                                    │
│  • SMA-10: Short-term momentum (10-day simple moving average)      │
│  • SMA-50: Long-term trend (50-day simple moving average)          │
│  • RSI-14: Momentum oscillator (Relative Strength Index)           │
│  • Daily Returns: Pct change between closes                        │
│                                                                     │
│  Output:                                                            │
│  DataFrame with columns:                                           │
│  [Date, Close, Open, High, Low, Volume,                            │
│   sma_10, sma_50, rsi_14, ret_1d]                                  │
└─────────────────────────────────────────────────────────────────────┘
        ↓

┌─────────────────────────────────────────────────────────────────────┐
│ 6️⃣  SIGNAL FUSION  (backend/price_utils.py + backend/agent.py)      │
├─────────────────────────────────────────────────────────────────────┤
│  Fusion Logic:                                                      │
│                                                                     │
│  1. Map sentiment to numeric score:                                │
│     POSITIVE → +sentiment_score (up to +1.0)                       │
│     NEUTRAL  → 0.0                                                 │
│     NEGATIVE → -sentiment_score (down to -1.0)                     │
│                                                                     │
│  2. Extract price momentum:                                        │
│     momentum = (Close / SMA10) - 1                                 │
│                                                                     │
│  3. Fuse signals:                                                  │
│     final_score = 0.7 * sentiment_score + 0.3 * price_momentum    │
│                                                                     │
│  4. Generate stance:                                               │
│     if score > 0.25:  stance = BUY                                 │
│     elif score < -0.25: stance = SELL                              │
│     else: stance = HOLD                                            │
│                                                                     │
│  Output:                                                            │
│  {                                                                  │
│    'stance': 'BUY' | 'HOLD' | 'SELL' | 'WATCH',                   │
│    'score': float,  # [-1.0, 1.0]                                  │
│    'components': {                                                  │
│      'sentiment_score': float,                                     │
│      'label': 'POSITIVE' | 'NEUTRAL' | 'NEGATIVE'                 │
│    }                                                                │
│  }                                                                  │
└─────────────────────────────────────────────────────────────────────┘
        ↓

┌─────────────────────────────────────────────────────────────────────┐
│ 7️⃣  HALLUCINATION DETECTION & VERIFICATION  (backend/verifier.py)   │
├─────────────────────────────────────────────────────────────────────┤
│  Models:                                                            │
│  • RoBERTa-Large-MNLI (NLI entailment checking)                    │
│  • TF-IDF (lexical overlap)                                        │
│                                                                     │
│  Process for each claim in output:                                 │
│  1. Semantic Entailment Check:                                     │
│     - Check if premise (source doc) implies hypothesis (claim)     │
│     - NLI model returns entailment score [0, 1]                    │
│     - Threshold: 0.6 (configurable)                                │
│                                                                     │
│  2. Lexical Overlap Check:                                         │
│     - TF-IDF vectorize claim and all source docs                   │
│     - Compute cosine similarity                                    │
│     - Threshold: 0.3 (configurable)                                │
│                                                                     │
│  3. Composite Score:                                               │
│     score = 0.6 * entailment + 0.4 * lexical_overlap              │
│                                                                     │
│  4. Support Determination:                                         │
│     supported = (entailment > 0.6) OR (lexical > 0.3)             │
│                                                                     │
│  Output - VerificationReport:                                      │
│  {                                                                  │
│    'support_ratio': 0.87,  # % of supported claims                 │
│    'signal': 'HIGH' | 'MEDIUM' | 'LOW' | 'CAUTION',               │
│    'details': [                                                     │
│      {                                                              │
│        'sentence': 'The claim text here',                          │
│        'supported': true,                                          │
│        'composite_score': 0.75,                                    │
│        'entailment_score': 0.82,                                   │
│        'lexical_score': 0.45,                                      │
│        'evidence': {chunk with supporting text}                    │
│      },                                                             │
│      ...                                                            │
│    ]                                                                │
│  }                                                                  │
│                                                                     │
│  Confidence Signal Mapping:                                        │
│  support_ratio >= 0.80 → HIGH confidence                           │
│  0.60 <= ratio < 0.80  → MEDIUM confidence                         │
│  0.40 <= ratio < 0.60  → LOW confidence                            │
│  ratio < 0.40          → CAUTION (unreliable)                      │
└─────────────────────────────────────────────────────────────────────┘
        ↓

┌─────────────────────────────────────────────────────────────────────┐
│ 8️⃣  ORCHESTRATION ENGINE  (backend/agent.py)                        │
├─────────────────────────────────────────────────────────────────────┤
│  Class: FinancialAnalysisAgent                                     │
│                                                                     │
│  Public Methods:                                                    │
│  • __init__(ticker)                                                │
│  • ingest_and_chunk(text, doc_id) → chunks                         │
│  • build_rag_index() → SimpleFaissIndex                            │
│  • retrieve_context(query, k) → top-k chunks                       │
│  • summarize(text) → summary string                                │
│  • analyze_sentiment(text) → sentiment dict                        │
│  • analyze_emotions(text) → emotions list                          │
│  • fetch_price_data(period) → price_info dict                      │
│  • compute_fusion_signal() → signal dict                           │
│  • verify_output(text) → VerificationReport                        │
│  • run_full_pipeline(text, ticker, doc_id) → comprehensive report  │
│                                                                     │
│  Execution Order (run_full_pipeline):                              │
│  1. Ingest & chunk                                                 │
│  2. Build RAG index                                                │
│  3. Summarize                                                      │
│  4. Analyze sentiment                                              │
│  5. Analyze emotions                                               │
│  6. Fetch price data (if ticker)                                   │
│  7. Compute fusion signal                                          │
│  8. Verify output                                                  │
│  9. Compile final report                                           │
└─────────────────────────────────────────────────────────────────────┘
        ↓

OUTPUT LAYER
════════════════════════════════════════════════════════════════════════
┌─────────────────────────────────────────────────────────────────────┐
│                      COMPREHENSIVE REPORT                           │
├─────────────────────────────────────────────────────────────────────┤
│  {                                                                  │
│    'status': 'success',                                            │
│    'document_id': 'doc_001',                                       │
│    'chunks_count': 12,                                             │
│    'summary': 'Concise 3-6 sentence summary',                       │
│    'sentiment': {                                                   │
│      'label': 'POSITIVE',                                          │
│      'score': 0.94                                                 │
│    },                                                               │
│    'emotions': [                                                    │
│      {'label': 'optimism', 'score': 0.87},                         │
│      {'label': 'joy', 'score': 0.72},                              │
│      {'label': 'fear', 'score': 0.12}                              │
│    ],                                                               │
│    'price': {                                                       │
│      'ticker': 'AAPL',                                             │
│      'latest_close': 185.50,                                       │
│      'sma_10': 182.30,                                             │
│      'sma_50': 175.80,                                             │
│      'rsi_14': 62.5,                                               │
│      'ret_1d': 0.015,                                              │
│      'data': DataFrame,  # full price history                      │
│      'indicators': DataFrame  # with technical indicators          │
│    },                                                               │
│    'signal': {                                                      │
│      'stance': 'BUY',                                              │
│      'score': 0.587,                                               │
│      'components': {                                                │
│        'sentiment_score': 0.94,                                    │
│        'label': 'POSITIVE'                                         │
│      }                                                              │
│    },                                                               │
│    'verification': {                                                │
│      'support_ratio': 0.87,                                        │
│      'signal': 'HIGH',                                             │
│      'details': [                                                   │
│        {                                                            │
│          'sentence': 'claim text',                                 │
│          'supported': true,                                        │
│          'composite_score': 0.78,                                  │
│          'entailment_score': 0.85,                                 │
│          'lexical_score': 0.52,                                    │
│          'evidence': {source chunk}                                │
│        }                                                            │
│      ]                                                              │
│    },                                                               │
│    'disclaimer': 'Legal disclaimer text...'                        │
│  }                                                                  │
└─────────────────────────────────────────────────────────────────────┘
            ↓ (Via Streamlit)
       INTERACTIVE UI
       ═════════════════
       ✓ Summary display
       ✓ Sentiment gauge
       ✓ Emotion breakdown
       ✓ Trading signal card
       ✓ Interactive price chart
       ✓ Verification metrics
       ✓ Evidence snippets
       ✓ Expandable details
```

---

## Data Flow Diagram

```
Input Document
      ↓
    [Cleaner]
      ↓
  [Chunker] → Chunks with metadata
      ↓
   [Embedder] → Vector representations
      ↓
   [FAI SS Index] → Searchable index
      ↓
    [Query] (what is the summary about?)
      ↓
[Retriever] → Top-5 relevant chunks
      ↓
[RAG Context] → Feed to downstream components
      ├─→ [Summarizer] → Summary
      ├─→ [Sentiment] → Sentiment label + score
      ├─→ [Emotions] → Emotion scores
      └─→ [Verifier] → Check summary against chunks
            ├─→ [NLI] → Entailment scores
            ├─→ [TF-IDF] → Lexical overlap
            └─→ [Support Ratio] → Confidence signal
      
[Yahoo Finance] → Price data
      ↓
[Indicators] → SMA-10, SMA-50, RSI-14
      ↓
[Price Latest] → Feed to fusion
      
[Sentiment Score] + [Price Momentum]
      ↓
[Fusion Engine] (0.7:0.3 weighted)
      ↓
[Trading Signal] (BUY/HOLD/SELL) → Report
      
[All Components]
      ↓
[Report Compiler]
      ↓
[JSON Report] → UI Renderer
      ↓
[Web Interface] → User
```

---

## Component Dependencies

```
app.py (Streamlit UI)
  ├─→ backend/agent.py (Orchestrator)
  │   ├─→ backend/ingest.py (Chunking)
  │   ├─→ backend/rag_index.py (Retrieval)
  │   │   └─→ sentence_transformers (Embeddings)
  │   ├─→ backend/summarizer.py
  │   │   └─→ transformers (Distilbart)
  │   ├─→ backend/sentiment.py
  │   │   └─→ transformers (RoBERTa)
  │   ├─→ backend/price_utils.py
  │   │   ├─→ yfinance (Data fetching)
  │   │   └─→ ta (Indicators)
  │   └─→ backend/verifier.py
  │       └─→ transformers (RoBERTa-MNLI)
  │       └─→ sklearn (TF-IDF)
  └─→ config.py (Settings)

test_copilot.py
  └─→ backend/agent.py
      └─→ (all subcomponents)
```

---

## Module Responsibilities

| Module | Purpose | Key Classes/Functions |
|--------|---------|----------------------|
| `ingest.py` | Text preprocessing | `clean_text()`, `chunk_text()` |
| `rag_index.py` | Vector search | `SimpleFaissIndex` |
| `summarizer.py` | Document condensing | `summarize_text_long()` |
| `sentiment.py` | Market mood detection | `get_sentiment()`, `get_emotions()` |
| `price_utils.py` | Market data integration | `fetch_price()`, `add_indicators()`, `simple_fusion_signal()` |
| `verifier.py` | Hallucination detection | `sentence_level_support_check()`, `VerificationReport` |
| `agent.py` | Pipeline orchestration | `FinancialAnalysisAgent`, `run_full_pipeline()` |
| `app.py` | User interface | Streamlit app with multi-section layout |
| `config.py` | Centralized settings | Model names, thresholds, hyperparameters |

---

## Error Handling & Safety

```
Pipeline Execution
      ↓
    [Try Block]
      ├─→ Model Load Error
      │   └─→ Fallback to CPU
      ├─→ Network Error (Price Fetch)
      │   └─→ Skip price section, continue with text
      ├─→ Invalid Ticker
      │   └─→ Warn user, provide text analysis only
      ├─→ Empty Input
      │   └─→ Early exit with message
      └─→ OOM Error
          └─→ Chunking reduced, retry

     [Output Validation]
      ├─→ Report completeness check
      ├─→ Verification ratios sanity check
      └─→ Disclaimer enforcement

     [User Interface]
      ├─→ All financial signals marked as suggestions only
      ├─→ Evidence visible for verification
      └─→ Disclaimers prominent
```

---

## Why This Architecture?

**Modularity:** Each component is independent and testable

**Explainability:** Every output includes evidence and confidence

**Safety:** Verification prevents blind reliance on AI outputs

**Scalability:** RAG + chunking handle long documents efficiently

**Interpretability:** No black-box decisions; all weights and thresholds visible

**Extensibility:** Easy to add new signals (ESG scores, insider trading, etc.)

---

## Future Enhancement Points

1. **Live Data:** Real-time tick data instead of daily
2. **Multi-asset:** Cross-asset sentiment & correlations
3. **Fine-tuning:** Domain-specific models on finance corpus
4. **Backtesting:** Historical strategy performance
5. **Portfolio:** Aggregate insights across multiple holdings
6. **Risk Metrics:** VaR, Sharpe ratio, Sortino ratio
7. **API:** REST endpoint for external integration
8. **Caching:** Redis for repeated queries
9. **Database:** Store historical reports for analysis
10. **Alerts:** Real-time notifications for risk flags
