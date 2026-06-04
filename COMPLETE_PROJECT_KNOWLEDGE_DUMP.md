# Financial Research Copilot (FinCopilot)

Complete technical knowledge dump of the project implementation, architecture, runtime behavior, model choices, data flow, feature logic, and engineering tradeoffs.

Important context used for this documentation:
- This repository currently includes two backend server entrypoints: `api_server.py` (feature-envelope API) and `app.py` (session-centric API).
- The frontend in `frontend/script.js` primarily calls endpoints from `app.py` (`/analyze/file`), while the richer API contract is in `api_server.py` (`/api/*`).
- Documentation below explains both layers and where they overlap or diverge.

---

## 1. Project Overview

### 1.1 Simple explanation
This project is an AI-powered financial analysis assistant. A user provides a document (earnings report, financial news, filing text) and optionally stock price CSV data. The system produces:
- an executive summary,
- sentiment and emotion analysis,
- risk flags,
- technical indicator analysis,
- a trading stance,
- evidence snippets,
- and exportable reports.

### 1.2 Technical depth
Project title:
- Financial Research Copilot (FinCopilot)

Problem statement (real-world):
- Financial analysts deal with long, unstructured documents and must synthesize narrative signals (text sentiment, risk language, management tone) with structured market signals (price, trend, momentum).
- Manual analysis is slow, inconsistent, and hard to audit.
- LLM outputs can hallucinate, so trustworthy evidence-grounded responses are required.

Motivation:
- Reduce analyst time-to-insight.
- Improve consistency via deterministic scoring logic.
- Keep explainability and safety first (confidence, disclaimers, evidence tracing).
- Provide a practical stack usable in interview/viva contexts (NLP + RAG + technical analysis + API + frontend + export).

Objectives:
- Technical objectives:
1. Build full pipeline from raw text to structured financial insight.
2. Support retrieval grounding (RAG) with persistent FAISS indexes.
3. Add sentiment/emotion/risk classifiers and confidence scoring.
4. Integrate technical indicators (SMA, RSI, MACD, Bollinger Bands).
5. Provide API-first architecture with frontend dashboard and exports.
6. Include fallback logic (model/API failure tolerance).

- User-level objectives:
1. Upload and analyze financial documents quickly.
2. Ask grounded follow-up questions.
3. See interpretable recommendations (not black-box labels only).
4. Export report artifacts (PDF/CSV) for business use.

### 1.3 Example
Input document:
- "Company X beat earnings but warned of margin pressure and regulatory uncertainty."

System output:
- Summary: key positives and risks.
- Sentiment: mixed/neutral-positive.
- Risk: medium with flagged categories.
- Technical recommendation: HOLD/BUY/SELL depending on indicators.
- Evidence list: exact source snippets supporting claims.

---

## 2. System Design (Very Detailed)

### 2.1 Simple explanation
Think of the system as three layers:
1. Input and orchestration layer (API + ingestion).
2. Intelligence layer (summarization, sentiment, risk, technical, verification).
3. Delivery layer (frontend, chat, exports, persistence).

### 2.2 Technical depth

Primary architecture components:
1. API layer:
- `api_server.py`: envelope-style `/api/*` endpoints, async progress, document/stock pipelines, export, chat, DB audits.
- `app.py`: alternate server with `/analyze`, `/analyze/file`, `/chat`, `/export/{session_id}`.

2. Orchestration layer:
- `backend/agent.py` (`FinancialAnalysisAgent`) orchestrates ingestion, RAG, summarization, sentiment/emotion, signal generation, verification, safety wrappers.

3. NLP and retrieval layer:
- `backend/ingest.py`: cleaning + overlapping chunking.
- `backend/rag_index.py`: sentence-transformer embeddings + FAISS (or sklearn fallback).
- `backend/summarizer.py`: Groq-first summarization, transformer fallback.
- `backend/sentiment.py`: sentiment + emotion + optional LIME explainability.
- `backend/verifier.py`: claim support via entailment and HF/local fallback.
- `backend/risk_detector.py`: regex risk categories with optional modelized detection.

4. Quant layer:
- `backend/price_utils.py`: yfinance and baseline technical indicators.
- `backend/technical_analysis.py`: advanced indicator stack + Plotly chart payload generation.
- `backend/insight_engine.py`: weighted fusion across sentiment, risk, emotion, technical.

5. Feature contract layer:
- `backend/feature_engine.py`: helper contracts for upload-driven flow, DB writes, FAISS persistence, confidence envelope, recommendation logic, fallback synthesis.

6. Persistence layer:
- `backend/db.py`: MongoDB primary + SQLite fallback for chat and analysis cache.
- SQLite local DB file in workspace: `fin_copilot.db`.

7. Frontend layer:
- `frontend/index.html`, `frontend/script.js`, `frontend/styles.css` / `frontend/style.css`.
- Dashboard-style SPA with navigation, chat overlay, stock analysis panel, export controls.

8. Output/reporting layer:
- `backend/export.py`: PDF and CSV report generation.
- `backend/safety.py`: disclaimers, warnings, confidence badges.

Data flow (input to output, stepwise):
1. User submits text/file via frontend or API.
2. Text extracted and cleaned.
3. Text chunked with overlap (word-based token approximation).
4. Chunks embedded (MiniLM) and indexed.
5. Summary generated using Groq or transformer fallback.
6. Sentiment and emotions generated.
7. Risk signals generated via modelized/rule-based path.
8. Optional stock CSV processed into indicators.
9. Recommendation fusion computed.
10. Verification confidence computed.
11. Evidence snippets attached.
12. Response wrapped in standardized envelope.
13. UI renders cards, charts, evidence, and badges.
14. Exports produced on demand.

Design decisions and rationale:
1. CPU-first model loading:
- Chosen because environment portability and Windows stability were prioritized.
- `config.py` explicitly disables accelerate/device-map paths to avoid meta-tensor failures.

2. Multiple fallback layers:
- Groq unavailable -> local summarizer.
- Mongo unavailable -> SQLite.
- Hosted HF unavailable -> local transformer/rule fallback.
- Ensures continuity under partial failure.

3. Envelope API contract:
- Many `/api/*` endpoints return `success/data/confidence/source` envelopes for frontend consistency and safer error handling.

4. Split between deterministic and modelized logic:
- Deterministic scores preserve explainability.
- Modelized classifiers improve semantic nuance when available.

5. Persistent FAISS chunks:
- `faiss_indexes/*.index` and `*_chunks.json` enable document-grounded follow-up querying.

### 2.3 Example
Use case:
1. Upload `Quarterly_Report.pdf`.
2. API extracts text, stores document, builds FAISS.
3. Sentiment/risk/evidence generated.
4. User uploads stock CSV.
5. Indicators + recommendation generated.
6. Combined insight endpoint aligns text + technical view.

---

## 3. Tech Stack (Detailed Justification)

### 3.1 Simple explanation
The stack combines:
- Python backend,
- transformer-based NLP,
- vector retrieval,
- financial TA indicators,
- FastAPI web service,
- JS dashboard frontend,
- report export and persistence.

### 3.2 Technical depth

Python + FastAPI:
- What: async API framework with OpenAPI docs.
- Why chosen: lightweight, modern typing, easy background tasks.
- Alternatives: Flask, Django REST.
- Pros: speed, type-safe models, async support.
- Cons: requires careful handling of CPU-heavy inference in async context.

Transformers + sentence-transformers:
- What: NLP model execution for sentiment/emotion/NLI + embeddings.
- Why chosen: mature HF ecosystem and reusable pretrained models.
- Alternatives: spaCy+custom heads, OpenAI embeddings/classifiers, Cohere.
- Pros: high model availability, local execution option.
- Cons: model load latency and RAM overhead.

FAISS:
- What: vector similarity index.
- Why chosen: performant nearest-neighbor retrieval and common RAG tool.
- Alternatives: ChromaDB, Pinecone, Weaviate, pgvector.
- Pros: fast local retrieval, no external DB dependency.
- Cons: index lifecycle/cleanup responsibility is manual.

Groq API:
- What: LLM inference provider.
- Why chosen: fast response and good summarization quality.
- Alternatives: OpenAI, Anthropic, local Llama/Mistral runtime.
- Pros: low-latency hosted inference.
- Cons: dependency on API key/quota/network.

yfinance + ta + pandas + numpy:
- What: market data and indicator computation.
- Why chosen: fast prototyping and standard quant toolkit.
- Alternatives: Alpha Vantage, Polygon, TA-Lib.
- Pros: easy CSV/dataframe workflows, broad indicator support.
- Cons: yfinance is best-effort/public-source style and can have reliability issues.

Chart.js + Plotly:
- What: frontend chart rendering.
- Why chosen: Chart.js for lightweight dashboard visuals, Plotly for advanced technical plots.
- Alternatives: ECharts, Highcharts, D3.
- Pros: quick integration and rich visualization.
- Cons: two libraries increase client bundle complexity.

MongoDB + SQLite fallback:
- What: persistence abstraction.
- Why chosen: scalable primary + embedded fallback for zero-friction local run.
- Alternatives: PostgreSQL only, Redis + object storage.
- Pros: robustness and easier onboarding.
- Cons: schema duplication and consistency validation burden.

ReportLab:
- What: PDF generation.
- Why chosen: Python-native deterministic PDF output.
- Alternatives: wkhtmltopdf/WeasyPrint.
- Pros: no browser dependency.
- Cons: layout styling is verbose and less modern.

### 3.3 Example
When Groq key is unavailable:
1. `summarizer.py` flips to transformer fallback.
2. Pipeline still runs.
3. Output quality/speed profile changes, but API contract remains stable.

---

## 4. Implementation Breakdown (Code-Level)

### 4.1 Simple explanation
Core logic is concentrated in backend modules, while frontend modules visualize and orchestrate user actions. Tests validate pipeline behavior, API contracts, and edge cases.

### 4.2 Technical depth

Top-level important files:
1. `api_server.py`:
- Main `/api/*` endpoint set.
- Analysis progress tracking dictionaries: `analysis_progress`, `analysis_results`.
- RAG session map: `active_rag_indexes`.
- Upload, RAG query, sentiment, risk, stock CSV, indicators, recommendation, combined insight, export, chat endpoints.

2. `app.py`:
- Alternate endpoint family used by frontend (`/analyze/file` etc.).
- In-memory `sessions` map for per-session chat/RAG state.

3. `config.py`:
- Feature flags, thresholds, model names, runtime limits.

Backend modules and responsibilities:
1. `backend/agent.py`:
- Class `FinancialAnalysisAgent`.
- Methods:
	- `ingest_and_chunk`
	- `build_rag_index`
	- `summarize`
	- `analyze_sentiment`
	- `_analyze_emotions_text`
	- `compute_unified_trading_signal`
	- `verify_output`
	- `run_full_pipeline`

2. `backend/ingest.py`:
- `_safe_sent_tokenize` with NLTK fallback.
- `clean_text` regex cleanup.
- `chunk_text` sliding chunk with overlap and metadata.

3. `backend/rag_index.py`:
- Lazy-loaded embed model.
- FAISS class path if available.
- sklearn fallback path if FAISS unavailable.
- Save/load index support.

4. `backend/summarizer.py`:
- Groq-first summarization.
- Multi-stage chunk summarization fallback.
- `_enforce_sentence_count` to maintain 7-9 sentence target style.

5. `backend/sentiment.py`:
- Lazy pipelines for sentiment and emotion.
- Label normalization.
- Optional LIME attribution map with caching.

6. `backend/verifier.py`:
- `VerificationReport` class.
- NLI scoring with cache.
- Hosted similarity/entailment when HF service enabled.
- Local NLI fallback when hosted path fails.

7. `backend/risk_detector.py`:
- Precompiled regex patterns across severity/category taxonomy.
- Optional modelized semantic sentence classification.
- Risk score normalization and category counts.

8. `backend/technical_analysis.py`:
- Robust CSV load and normalization.
- Indicator computations (SMA, RSI, MACD, Bollinger).
- Composite signal synthesis.
- Plotly payload generation.

9. `backend/feature_engine.py`:
- Rich helper set for document save/load, FAISS chunk storage, confidence calculation, adaptive trust, recommendation generation, and API envelopes.

10. `backend/chat_engine.py`:
- RAG chunk retrieval for query.
- Hybrid prompt strategy including structured analysis context.
- Relevance checks and fallback answer generation.

11. `backend/db.py`:
- `MongoDBLayer` and `SQLiteLayer` with unified methods.

12. `backend/export.py` and `backend/safety.py`:
- Report generation and safety annotation.

Frontend files:
1. `frontend/index.html`:
- Multi-view SPA sections: dashboard, upload, stock, chat, export.
- KPI strips, cards, chart canvases, progress overlay, chat overlays.

2. `frontend/script.js`:
- State variables: `currentSessionId`, `currentData`, `currentDocumentId`, `currentStockId`.
- Core functions:
	- navigation/theme/upload setup,
	- document and stock upload handlers,
	- combined insight fetch/render,
	- stock chart rendering,
	- scenario stress tester,
	- evidence and confidence rendering,
	- export/download, chat interactions.

3. `frontend/styles.css` and `frontend/style.css`:
- Theme variables and component styling.

Data structures used heavily:
1. Chunk dict:
- `{id, text, position, doc_id, meta}`
2. Envelope response:
- `{success, data, confidence, source, status, timestamp, disclaimer}`
3. Risk flag:
- `{sentence/phrase, category/risk_type, severity, matched_text}`
4. Signal object:
- `{stance/recommendation, score, components}`

API integrations:
1. Groq chat completions (summary/chat/combined insight synthesis).
2. HF hosted inference (sentiment/entailment/recommendation/risk sentence semantics).
3. yfinance download for OHLCV.

### 4.3 Example
Function walk-through (`run_full_pipeline`):
1. Ingest and chunk.
2. Optionally build RAG and run sentiment/emotion in parallel via `ThreadPoolExecutor`.
3. Summarize.
4. Compute unified signal.
5. Verify summary claims against evidence chunks.
6. Add safety wrappers and return report.

---

## 5. Algorithms and Models Used

### 5.1 Simple explanation
The system combines retrieval, classification, summarization, and scoring algorithms rather than relying on one single model.

### 5.2 Technical depth

1. Semantic embedding + nearest-neighbor retrieval:
- Embedding model: MiniLM (`all-MiniLM-L6-v2`).
- If FAISS path is active:
	- vectors normalized,
	- index uses inner product to approximate cosine similarity.

Mathematical idea:
$$
	ext{cosine}(u,v) = \frac{u \cdot v}{||u||\,||v||}
$$
With normalized vectors, maximizing inner product approximates maximizing cosine similarity.

2. Summarization:
- Primary: Groq LLM prompt-driven detailed summarization.
- Fallback: hierarchical transformer summarization over chunks.

3. Sentiment classification:
- Transformer classifier output label + confidence.
- Label normalization from generic model labels (`LABEL_0/1/2`) to semantic labels.

4. Emotion aggregation:
- Long text chunked and emotion logits averaged by class across chunks.

5. Risk scoring:
- Regex or modelized sentence classification.
- Severity weighted sum normalized to [0,1] or [0,100] based on endpoint schema.

6. Verification:
- Per-sentence support check.
- Local path uses entailment thresholding.
- Hosted path uses semantic ranking + entailment.

7. Technical indicators:
- SMA, RSI, MACD, Bollinger Bands.

RSI formula concept:
$$
RSI = 100 - \frac{100}{1 + RS}, \quad RS = \frac{\text{avg gain}}{\text{avg loss}}
$$

8. Composite recommendation logic:
- Multiple weighted combinations appear across modules.
- Common design: map each modality into normalized score and combine via weighted sum with thresholds.

### 5.3 Example
Technical signal in `technical_analysis.py`:
1. Compute component scores from SMA/RSI/MACD/BB.
2. Weighted composite score generated.
3. Map composite to BUY/HOLD/SELL thresholds.
4. Return human-readable explanation string.

---

## 6. Features (Detailed Internal Logic)

### 6.1 Simple explanation
Major features include document analysis, grounded Q&A chat, stock CSV technical analysis, combined insight fusion, export reports, and safety/confidence layers.

### 6.2 Technical depth

Feature A: Document upload and analysis (`/api/upload-document`)
1. Validate extension (PDF/TXT).
2. Extract text.
3. Summarize (Groq/fallback).
4. Build FAISS index.
5. Sentiment and risk analysis.
6. Gather evidence snippets.
7. Compute confidence and envelope response.

Feature B: Async analysis with progress (`/api/analyze-text` + `/api/progress/{id}` + `/api/result/{id}`)
1. Queue request with request id.
2. Background task executes full pipeline.
3. Frontend polls progress and final result.

Feature C: RAG question answering (`/api/rag-query`)
1. Retrieve top chunks.
2. Generate grounded answer.
3. Return chunks + confidence.

Feature D: Chat assistant (`/api/chat` or `/chat` depending backend mode)
1. Uses stored session RAG index.
2. Adds recent conversation context.
3. Returns answer + sources and stores chat turn.

Feature E: Stock CSV upload and indicator calculation
1. Parse CSV columns robustly.
2. Validate date/close and row count constraints.
3. Compute indicators and recommendation.

Feature F: Combined insight (`/api/combined-insight`)
1. Fetch latest document sentiment/risk and stock indicators.
2. Generate synthesis using Groq or deterministic fallback.
3. Add adaptive trust modifier.
4. Save into DB.

Feature G: Export PDF/CSV (`/api/export/{document_id}`)
1. Load analysis result.
2. Normalize fields.
3. Generate formatted PDF or tabular CSV.

Feature H: Safety layer
1. Add disclaimers.
2. Add uncertainty warnings.
3. Add confidence badges.

### 6.3 Example
User journey for document + stock:
1. Upload `report.pdf` -> gets summary/risk/sentiment.
2. Upload `AAPL_prices.csv` -> gets indicators and recommendation.
3. Combined insight explains whether text and technical signals agree.

---

## 7. UI/UX Flow

### 7.1 Simple explanation
The UI is a dashboard with tab-style views:
- Dashboard,
- Document Analysis,
- Stock Analysis,
- Chat,
- Export.

### 7.2 Technical depth

Screens/pages in `frontend/index.html`:
1. Dashboard:
- KPI cards,
- summary,
- recommendation,
- sentiment/risk cards,
- evidence panels,
- confidence section,
- chart region.

2. Document Analysis view:
- Textarea submit path.
- Document upload dropzone.
- Optional stock CSV dropzone.

3. Stock Analysis view:
- CSV upload and dedicated technical result card.

4. Chat view + floating chat overlay:
- Query input + transcript rendering.

5. Export view:
- PDF and CSV action cards.

User journey and behind-the-scenes:
1. User uploads document.
2. JS calls API endpoint.
3. Receives response envelope and normalizes it.
4. Renders cards/charts and stores identifiers (`currentDocumentId`, `currentStockId`).
5. User can ask RAG questions (calls `/api/rag-query`).
6. User can upload stock CSV to enrich recommendation.
7. Combined insight endpoint merges both modalities.
8. User exports report.

Interaction implementation highlights (`frontend/script.js`):
1. `setupNav`, `switchView` for view transitions.
2. `setupUpload`, `setupDropZone` for document/stock ingest.
3. `displayResults` renders normalized analysis object.
4. `renderCharts` for emotion and signal visuals.
5. `renderStockIndicatorCharts` for price/RSI.
6. `initScenarioStressTester` for what-if sliders and gauge.

### 7.3 Example
Click "Analyze Document":
1. File selected in dropzone.
2. `uploadDocument()` posts to `/api/upload-document`.
3. Response normalized and dashboard card stack populated.
4. Export buttons are enabled.

---

## 8. Data Handling

### 8.1 Simple explanation
The system handles two data types:
- unstructured text documents,
- structured stock time-series CSV data.

### 8.2 Technical depth

Data sources:
1. User-provided text/PDF/TXT/DOCX uploads.
2. User-provided stock CSV uploads.
3. Optional market pull from Yahoo Finance.
4. Existing DB tables storing previous artifacts.

Preprocessing:
1. Text:
- whitespace normalization,
- sentence tokenization,
- overlap chunking,
- max-char truncation guards.

2. Stock data:
- case-insensitive column normalization,
- alias mapping (`adj close`, etc.),
- datetime parsing,
- numeric coercion,
- invalid row dropping,
- sorted ascending by date.

Feature engineering:
1. Text features:
- embeddings,
- sentiment label+score,
- emotion distribution,
- risk phrases/categories,
- claim support ratio.

2. Market features:
- SMA windows,
- RSI,
- MACD and histogram,
- Bollinger width and `%B` style position,
- trend/momentum contextual guards.

Storage:
1. SQLite tables (feature-engine path):
- `documents`, `sentiment_results`, `risk_results`, `stock_data`, `technical_indicators`, `combined_insights`, `chunks`, `recommendations`.

2. Chat/history/cache tables (db layer):
- `chat_history`, `analysis_cache`.

3. FAISS persistence:
- `faiss_indexes/{document_id}.index`
- `faiss_indexes/{document_id}_chunks.json`

4. In-memory runtime maps:
- progress/results/rag-index dictionaries in API process.

### 8.3 Example
Uploaded PDF path:
1. Extract raw text.
2. Save document row in DB.
3. Build and save FAISS artifacts.
4. Save sentiment/risk rows linked by `document_id`.

---

## 9. Outputs and Results

### 9.1 Simple explanation
Outputs are structured JSON envelopes and visual dashboard components, plus exportable PDF/CSV files.

### 9.2 Technical depth

Output categories:
1. Analysis outputs:
- summary,
- sentiment/emotions,
- risk level and flags,
- signal and component breakdown,
- verification details,
- evidence snippets,
- disclaimers/warnings/badges.

2. Technical outputs:
- indicators arrays,
- latest value snapshot,
- recommendation object with reason/signals,
- Plotly JSON chart spec.

3. Combined output:
- agreement level,
- overall outlook,
- adaptive trust score,
- key takeaways/watch factors.

4. Export outputs:
- PDF report with sections and styled presentation.
- CSV flattened report rows for analysis pipelines.

Evaluation and metrics used in code:
1. Verification support ratio.
2. Confidence score in envelopes.
3. Model confidence for recommendation path.
4. Risk score normalization.
5. Composite signal score thresholding.

### 9.3 Example
A high-confidence case may show:
- Verification signal: HIGH.
- Support ratio: 0.82.
- Recommendation: BUY.
- Adaptive trust: HIGH measured style.

---

## 10. Edge Cases and Error Handling

### 10.1 Simple explanation
The system is built to keep running even when some services or inputs fail.

### 10.2 Technical depth

Handled failures:
1. Missing/invalid file types -> validation errors.
2. Empty text or oversized payload -> request rejection.
3. Model/API failures -> fallback paths.
4. Missing DB connectivity -> fallback storage layer.
5. Low-data technical indicators -> warnings or HOLD defaults.
6. RAG index unavailable -> fallback chunk-based responses.

Mechanisms:
1. Structured try/except wrapping around major endpoints.
2. Fallback outputs preserving contract shape.
3. Logging for root-cause visibility.
4. Envelope error responses even for exceptions.

Potentially brittle points identified:
1. Frontend and backend endpoint mismatch in mixed runtime modes.
2. Fallback `rag_index.py` path currently references `sims` without local assignment (in-memory fallback bug risk).
3. Some option flags exist but are not fully consumed in all flows.

### 10.3 Example
If Groq is down during summary generation:
1. Exception thrown.
2. Fallback summary produced from deterministic text extraction.
3. Response still returned with fallback marker/source.

---

## 11. Challenges Faced

### 11.1 Simple explanation
Main challenges are model reliability, endpoint consistency across evolving architecture, and balancing explainability with performance.

### 11.2 Technical depth

Observed technical challenges:
1. Runtime drift:
- Two backend modes (`api_server.py` and `app.py`) with partially overlapping but non-identical contracts.

2. Infrastructure reliability:
- External APIs (Groq/HF/yfinance) can fail or be slow.

3. CPU inference latency:
- Multiple transformer calls are expensive in serial paths.

4. Data contract inconsistencies:
- Some tests refer to older keys/endpoints, indicating contract evolution not fully synchronized.

5. Verification complexity:
- Balancing semantic rigor and throughput for claim-level validation.

6. Frontend complexity:
- Single script file handles many concerns (state, API calls, rendering, chat, exports, scenario simulation).

### 11.3 Example
A single endpoint change (`/analyze/file` vs `/api/upload-document`) can break user flow unless frontend and backend are synchronized.

---

## 12. Solutions and Optimizations

### 12.1 Simple explanation
The project uses fallback chains, caching, and lightweight defaults to keep the system stable and usable.

### 12.2 Technical depth

Implemented optimizations:
1. Lazy model loading with locks (avoid startup crashes and repeated init).
2. LRU/TTL caching for expensive HF operations.
3. Chunk limits (`MAX_SUMMARY_CHUNKS`, `MAX_EMOTION_CHUNKS`, `MAX_EVIDENCE_CHUNKS`) for runtime control.
4. Threaded parallel execution for independent analysis tasks.
5. JSON-safe normalization utility for pandas/numpy payloads.
6. DB fallback strategy to avoid hard deployment dependency.
7. Evidence confidence scoring to quantify grounding quality.

### 12.3 Example
When analyzing long text:
1. Document is trimmed or key-section sampled.
2. Only selected chunks are summarized.
3. Runtime drops while preserving major signal extraction.

---

## 13. Limitations

### 13.1 Simple explanation
The system is strong for English financial text and structured CSV workflows, but not fully production-hardened for all enterprise conditions.

### 13.2 Technical depth

Current limitations:
1. Multi-language support is not explicit.
2. Endpoint and contract drift between legacy and current flows.
3. No unified auth/rate-limiting layer in API.
4. FAISS lifecycle cleanup is not automatic.
5. Some fallback paths may have latent bugs (example: `rag_index.py` fallback query path).
6. Prediction quality depends on pretrained generic models (limited domain fine-tuning).
7. No strict experiment tracking for model quality baselines.

### 13.3 Example
If user uploads very noisy non-financial text, the pipeline still returns outputs but recommendation relevance can drop due to weak domain signals.

---

## 14. Future Improvements

### 14.1 Simple explanation
Next stage is to unify architecture, improve robustness, and add production-quality governance.

### 14.2 Technical depth

High-priority enhancements:
1. Unify to one backend contract and refactor frontend calls accordingly.
2. Split frontend script into modules (api, state, renderers, charts, chat).
3. Add authentication, rate limiting, and role-based API controls.
4. Introduce model observability: latency, confidence drift, fallback-rate dashboards.
5. Add automated schema/version tests for API compatibility.
6. Add background worker queue (Celery/RQ) for long inference tasks.
7. Replace in-memory request stores with Redis for multi-instance scaling.
8. Add multilingual model options and financial domain adaptation.

Advanced additions:
1. Portfolio-level aggregation across multiple documents/tickers.
2. Event-impact simulation and scenario backtesting.
3. Human-in-the-loop claim validation UI.
4. Rich report templates for analyst notes and compliance trails.

### 14.3 Example
Production hardening path:
1. Switch to one endpoint family.
2. Add OpenAPI contract tests in CI.
3. Add auth tokens + per-user quota.
4. Move artifact storage to object store.

---

## 15. Real-World Applications

### 15.1 Simple explanation
This system can be used by analyst teams, research desks, finance students, and fintech prototypes where narrative + technical signal fusion is needed.

### 15.2 Technical depth

Industry-relevant usage:
1. Equity research:
- Rapid first-pass analysis of earnings transcripts and filings.

2. Risk monitoring:
- Automatic risk phrase extraction from updates and disclosures.

3. Internal copilots:
- Grounded Q&A over private financial document corpora.

4. Education and interview demos:
- End-to-end AI engineering showcase (NLP + RAG + quant + web).

5. Compliance support:
- Evidence-linked output and exportable audit-style reports.

### 15.3 Example
A buy-side analyst can ingest 20 earnings summaries, compare signals, and export standardized reports for investment committee review.

---

## 16. Deep Explanation Mode (Simple -> Technical -> Example)

This document itself follows deep mode for each section:
1. Simple language first.
2. Technical implementation details second.
3. Concrete usage example third.

If you want even deeper viva-level drill-down, next best step is producing section-specific "question bank" documents:
1. Architecture viva Q&A.
2. Model/math viva Q&A.
3. API/design tradeoff viva Q&A.

---

## 17. Interview/Viva Preparation Notes (Any Deep Technical Question)

### 17.1 Likely deep questions and strong answer points
1. "Why not rely only on LLM outputs?"
- Explain hallucination risk and verification layer.
- Mention evidence scoring and support ratio.

2. "How does retrieval quality affect summary quality?"
- Summarization depends on chunk quality and retrieval relevance.
- Discuss chunk overlap tradeoff and embedding model constraints.

3. "How are recommendations made explainable?"
- Component score decomposition (sentiment/risk/emotion/technical).
- Signal thresholds and human-readable reasoning strings.

4. "What happens when external APIs fail?"
- Walk through fallback stack and graceful degradation path.

5. "What are the production risks?"
- Contract drift, scaling state in memory, no auth/rate-limit by default, external dependency volatility.

### 17.2 Architecture-level defense narrative
Use this concise deep narrative in viva:
1. "I designed a multi-stage explainable pipeline where extraction, retrieval, classification, quant indicators, and verification each have isolated responsibilities."
2. "I intentionally implemented fallback-first resiliency for every critical external dependency so the system remains available under partial failure."
3. "I exposed outputs in envelope contracts with confidence metadata to keep frontend rendering and downstream integrations stable and auditable."
4. "I recognized and documented architectural drift between legacy and current endpoint families, and my next production step is contract unification."

### 17.3 Example viva answer template
Question: "Explain your end-to-end data path in under 90 seconds."

Answer template:
- "Input enters via upload/text endpoint, gets normalized and chunked."
- "Chunks are embedded and indexed for retrieval grounding."
- "Summary, sentiment, emotion, and risk are generated in parallel or staged blocks."
- "Optional stock data is transformed into indicators and fed into recommendation logic."
- "Verification measures claim support confidence against evidence."
- "All outputs are wrapped into a standardized envelope with disclaimers and confidence badges, then rendered in dashboard and exportable to PDF/CSV."

---

## Appendix A: Key Runtime Constants (Selected)

From `config.py`:
1. `MAX_DOCUMENT_CHARS = 120000`
2. `MAX_SUMMARY_CHUNKS = 4`
3. `MAX_EMOTION_CHUNKS = 1`
4. `ENTAILMENT_THRESHOLD = 0.6`
5. `VERIFIER_SEMANTIC_THRESHOLD = 0.52`
6. `GROQ_MODEL = "llama-3.3-70b-versatile"`

Operational interpretation:
- These values emphasize latency control and stable CPU operation.

---

## Appendix B: Notable Implementation Mismatches to Be Aware Of

1. Frontend calls `/analyze/file` and `/api/*` both, depending flow.
2. `api_server.py` and `app.py` have overlapping but different contracts.
3. Some test expectations reference legacy keys/endpoints.
4. Fallback retrieval path in `backend/rag_index.py` should be validated/fixed before production where FAISS is absent.

---

## Appendix C: Suggested Next Documentation Artifacts

1. `VIVA_QUESTION_BANK.md`:
- 100 advanced questions with ideal answers.

2. `API_CONTRACT_MATRIX.md`:
- Side-by-side request/response schema matrix for all endpoints.

3. `MODEL_CARD_PROJECT.md`:
- Model-by-model rationale, risks, biases, fallback behavior.

4. `PRODUCTION_HARDENING_PLAN.md`:
- 30-60-90 day roadmap to deploy-grade architecture.

