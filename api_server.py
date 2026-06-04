"""
FastAPI Backend Server for Financial Research Copilot
Exposes analysis functionality as REST API with real-time progress updates
"""

import os
import logging
from fastapi import FastAPI, File, UploadFile, HTTPException, BackgroundTasks, Form
from fastapi.responses import JSONResponse, FileResponse
from fastapi.encoders import jsonable_encoder
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Optional, Dict, List
import json
from pathlib import Path
import traceback
from io import BytesIO
import uuid
from datetime import datetime
import numpy as np
import pandas as pd
import tempfile
import time

# Import existing backend modules lazily where possible to avoid startup failures
from backend.db import get_db

# Phase 5: Export and Safety Integration
from backend.export import generate_pdf_report, generate_csv_report
from backend.safety import add_disclaimers_to_result, add_uncertainty_warning, add_confidence_badges
from config import GROQ_API_KEY, USE_GROQ, MAX_DOCUMENT_CHARS, ENABLE_TECHNICAL_ANALYSIS, MAX_STOCK_CSV_SIZE
from backend.feature_engine import (
    SAFETY_DISCLAIMER,
    analyze_risks,
    analyze_sentiment,
    answer_with_rag,
    build_document_faiss_index,
    build_envelope,
    calculate_bollinger_bands,
    calculate_confidence,
    calculate_adaptive_trust,
    calculate_rsi,
    calculate_sma,
    call_groq_chat,
    detect_risk_source_chunk_index,
    ensure_required_tables,
    extract_text_from_pdf_or_txt,
    extract_ticker_hint,
    fallback_risk,
    fallback_sentiment,
    fallback_summary,
    generate_recommendation,
    get_supporting_evidence,
    split_chunks,
    get_table_counts,
    run_db_self_test,
    load_document_text,
    load_document_summary,
    build_error_envelope,
    save_document,
    save_risk,
    save_recommendation,
    save_sentiment,
)

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# ==================== FASTAPI SETUP ====================

app = FastAPI(
    title="Financial Research Copilot API",
    description="AI-Powered Financial Analysis API",
    version="2.0.0"
)

# Enable CORS to allow frontend requests
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # In production, specify exact origins
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Store analysis progress and results
analysis_progress: Dict[str, dict] = {}
analysis_results: Dict[str, dict] = {}

# Store active RAG indexes per session for chat
active_rag_indexes: Dict[str, object] = {}  # session_id -> SimpleFaissIndex

# ==================== PYDANTIC MODELS ====================

class AnalysisRequest(BaseModel):
    """Request model for text analysis"""
    text: str
    include_sentiment: bool = True
    include_emotions: bool = False
    include_price_analysis: bool = False
    fast_mode: bool = False
    stock_file_content: Optional[bytes] = None

class AnalysisResponse(BaseModel):
    """Response model for analysis results"""
    status: str
    summary: Optional[str] = None
    sentiment: Optional[Dict] = None
    emotions: Optional[Dict] = None
    price_analysis: Optional[Dict] = None
    verification: Optional[Dict] = None
    confidence_scores: Optional[Dict] = None
    error: Optional[str] = None

class ChatRequest(BaseModel):
    """Request model for chat queries"""
    session_id: str
    request_id: str
    user_message: str
    
class ChatResponse(BaseModel):
    """Response model for chat answers"""
    answer: str
    sources: List[Dict]
    grounded: bool
    timestamp: str


class RAGQueryRequest(BaseModel):
    document_id: str
    question: str


class CombinedInsightRequest(BaseModel):
    document_id: str
    stock_id: str


class DocumentAnalysisRequest(BaseModel):
    document_id: Optional[str] = None
    text: Optional[str] = None
    include_explainability: bool = False

# ==================== UTILITY FUNCTIONS ====================

def extract_text_from_file(file_content: bytes, filename: str) -> Optional[str]:
    """
    Extract text from various file formats
    Supports: .txt, .pdf, .docx
    """
    try:
        if filename.endswith('.txt'):
            return file_content.decode('utf-8')

        if filename.endswith('.pdf'):
            try:
                import PyPDF2
                reader = PyPDF2.PdfReader(BytesIO(file_content))
                text_parts = []
                for page in reader.pages:
                    page_text = page.extract_text() or ""
                    text_parts.append(page_text)
                return "\n".join(text_parts).strip()
            except Exception as e:
                logger.error(f"PDF extraction failed: {e}")
                return None

        if filename.endswith('.docx'):
            try:
                import docx
                doc = docx.Document(BytesIO(file_content))
                text_parts = [p.text for p in doc.paragraphs if p.text]
                return "\n".join(text_parts).strip()
            except Exception as e:
                logger.error(f"DOCX extraction failed: {e}")
                return None

        return file_content.decode('utf-8', errors='ignore')
    except Exception as e:
        logger.error(f"Error extracting text from file: {e}")
        return None

def _json_safe_payload(payload: dict) -> dict:
    """Ensure payload is JSON-serializable for API responses."""
    return jsonable_encoder(
        payload,
        custom_encoder={
            np.ndarray: lambda v: v.tolist(),
            np.generic: lambda v: v.item(),
            pd.Timestamp: lambda v: v.isoformat(),
            pd.Series: lambda v: v.to_dict(),
            pd.DataFrame: lambda v: v.to_dict(orient="records")
        }
    )


def _normalize_sentiment_for_export(sentiment: dict) -> dict:
    """Normalize sentiment payload variants to export schema."""
    sentiment = sentiment or {}
    label = sentiment.get("label") or sentiment.get("overall_sentiment") or "NEUTRAL"
    raw_score = sentiment.get("score")
    if raw_score is None:
        raw_score = sentiment.get("sentiment_score", 0.0)
    try:
        score_val = float(raw_score)
    except (TypeError, ValueError):
        score_val = 0.0
    if score_val < 0:
        score_val = (score_val + 1.0) / 2.0
    score_val = max(0.0, min(1.0, score_val))
    return {
        "label": str(label).lower(),
        "score": score_val,
    }


def _normalize_risk_for_export(risk: dict) -> dict:
    """Normalize risk payload variants to export schema."""
    risk = risk or {}
    severity = risk.get("overall_severity") or risk.get("risk_level") or "LOW"
    raw_score = risk.get("risk_score", 0)
    try:
        score_val = float(raw_score)
    except (TypeError, ValueError):
        score_val = 0.0
    if score_val > 1.0:
        score_val = score_val / 100.0
    score_val = max(0.0, min(1.0, score_val))
    flags = risk.get("flags")
    if flags is None:
        flags = risk.get("risk_flags", [])
    return {
        "overall_severity": str(severity).lower(),
        "risk_score": score_val,
        "flags": flags if isinstance(flags, list) else [],
    }


def _prepare_export_analysis(document_id: str, envelope: dict) -> dict:
    """Build a stable export payload from envelope-style responses."""
    data = envelope.get("data") if isinstance(envelope, dict) else None
    if not isinstance(data, dict):
        data = envelope if isinstance(envelope, dict) else {}

    sentiment = _normalize_sentiment_for_export(data.get("sentiment", {}))
    risk = _normalize_risk_for_export(data.get("risk", {}))

    signal = data.get("signal")
    if not isinstance(signal, dict):
        signal = {"stance": "HOLD", "score": 0.0}

    rag_evidence = data.get("rag_evidence")
    if not isinstance(rag_evidence, list):
        rag_evidence = envelope.get("supporting_evidence", []) if isinstance(envelope, dict) else []

    return {
        "document_id": document_id,
        "summary": data.get("summary") or "",
        "sentiment": sentiment,
        "risk": risk,
        "signal": signal,
        "rag_evidence": rag_evidence if isinstance(rag_evidence, list) else [],
        "disclaimer": envelope.get("disclaimer") if isinstance(envelope, dict) else SAFETY_DISCLAIMER,
        "timestamp": envelope.get("timestamp") if isinstance(envelope, dict) else datetime.now().isoformat(),
    }


def _derive_document_signal(sentiment_result: dict, risk_result: dict, raw_text: str = "") -> dict:
    """Derive a stable signal payload from sentiment/risk when no technical signal exists."""
    sentiment_result = sentiment_result or {}
    risk_result = risk_result or {}

    try:
        raw_sent = float(sentiment_result.get("sentiment_score", 0.0))
    except (TypeError, ValueError):
        raw_sent = 0.0
    if raw_sent > 1.0:
        raw_sent = raw_sent / 100.0
    raw_sent = max(-1.0, min(1.0, raw_sent))

    emotions = sentiment_result.get("emotions", {})
    optimism = float(emotions.get("optimism", 0.0) or 0.0)
    confidence = float(emotions.get("confidence", 0.0) or 0.0)
    fear = float(emotions.get("fear", 0.0) or 0.0)
    uncertainty = float(emotions.get("uncertainty", 0.0) or 0.0)
    caution = float(emotions.get("caution", 0.0) or 0.0)
    emotion_score = (optimism + confidence) - (fear + uncertainty + caution)
    emotion_score = max(-1.0, min(1.0, emotion_score))

    try:
        raw_risk = float(risk_result.get("risk_score", 0.0))
    except (TypeError, ValueError):
        raw_risk = 0.0
    if raw_risk > 1.0:
        raw_risk = raw_risk / 100.0
    raw_risk = max(0.0, min(1.0, raw_risk))
    risk_component = -raw_risk

    lower_text = (raw_text or "").lower()
    bullish_terms = [
        "breakout", "uptrend", "bullish", "momentum", "higher highs", "golden cross",
        "support held", "accumulation", "strength", "recovery",
    ]
    bearish_terms = [
        "downtrend", "bearish", "breakdown", "lower lows", "death cross", "resistance",
        "sell-off", "drawdown", "weakness", "volatility spike",
    ]
    bull_hits = sum(1 for term in bullish_terms if term in lower_text)
    bear_hits = sum(1 for term in bearish_terms if term in lower_text)
    if bull_hits + bear_hits > 0:
        technical_score = (bull_hits - bear_hits) / float(bull_hits + bear_hits)
    else:
        # In document-only mode, approximate technical bias from sentiment to avoid hard-zero placeholders.
        technical_score = raw_sent * 0.4
    technical_score = max(-1.0, min(1.0, technical_score))
    technical_signal = "BULLISH" if technical_score >= 0.2 else "BEARISH" if technical_score <= -0.2 else "NEUTRAL"
    score = (0.45 * raw_sent) + (0.25 * emotion_score) + (0.15 * technical_score) + (0.15 * risk_component)
    score = max(-1.0, min(1.0, score))

    if score >= 0.2:
        stance = "BUY"
    elif score <= -0.2:
        stance = "SELL"
    else:
        stance = "HOLD"

    return {
        "stance": stance,
        "score": round(score, 4),
        "components": {
            "sentiment_label": str(sentiment_result.get("overall_sentiment", "NEUTRAL")).lower(),
            "sentiment_score": round(raw_sent, 4),
            "emotion_score": round(emotion_score, 4),
            "technical_signal": technical_signal,
            "technical_score": round(technical_score, 4),
            "risk_score": round(risk_component, 4),
        },
    }

async def perform_analysis(request_id: str, request: AnalysisRequest):
    """
    Async function to perform financial analysis
    Updates progress dictionary for real-time feedback
    """
    try:
        from backend.agent import FinancialAnalysisAgent
        from backend.ingest import clean_text
        from backend.technical_analysis import analyze_stock_data

        analysis_progress[request_id] = {"status": "initializing", "progress": 5, "stage": "Initializing analysis..."}
        
        # Initialize agent
        agent = FinancialAnalysisAgent(ticker=None)
        
        # Step 1: Ingest and analyze
        analysis_progress[request_id] = {"status": "processing", "progress": 20, "stage": "Processing document..."}
        
        # Clean and prepare text
        text = clean_text(request.text)
        if len(text) > MAX_DOCUMENT_CHARS:
            text = text[:MAX_DOCUMENT_CHARS]
        
        # Step 1.5: Optional Pre-analysis of Technical Data
        # If stock CSV provided, analyze it first and set agent indicators for unified signal
        technical_result = None
        if request.stock_file_content and ENABLE_TECHNICAL_ANALYSIS:
            analysis_progress[request_id] = {"status": "analyzing", "progress": 25, "stage": "Analyzing stock data..."}
            logger.info(f"📈 Pre-analyzing technical data for {request_id}")
            
            try:
                technical_result = analyze_stock_data(request.stock_file_content)
                if technical_result.get('success') and 'summary' in technical_result:
                    # Set the indicators dataframe on the agent for unified signal computation
                    from backend.technical_analysis import load_stock_data, compute_sma, compute_rsi
                    df = load_stock_data(request.stock_file_content)
                    df['sma_10'] = compute_sma(df, window=10)
                    df['sma_20'] = compute_sma(df, window=20)
                    df['sma_50'] = compute_sma(df, window=50)
                    df['rsi_14'] = compute_rsi(df, period=14)
                    df['ret_1d'] = df['close'].pct_change()
                    agent.indicators = df
                    logger.info(f"✅ Technical indicators loaded for signal computation")
            except Exception as tech_error:
                logger.error(f"⚠️ Technical analysis pre-processing failed: {tech_error}")
                # Continue without technical data; signal will use sentiment+emotion only
        
        # Step 2: Run full pipeline
        analysis_progress[request_id] = {"status": "analyzing", "progress": 40, "stage": "Generating summary..."}
        
        report = agent.run_full_pipeline(
            text=text,
            doc_id=request_id,
            verify=True,
            include_sentiment=request.include_sentiment,
            include_emotions=request.include_emotions,
            include_price_analysis=request.include_price_analysis,
            fast_mode=request.fast_mode
        )
        
        # Step 3: Optional Technical Analysis (add full results to report)
        if request.stock_file_content and ENABLE_TECHNICAL_ANALYSIS:
            analysis_progress[request_id] = {"status": "analyzing", "progress": 85, "stage": "Finalizing analysis..."}
            
            try:
                if not technical_result:
                    technical_result = analyze_stock_data(request.stock_file_content)
                report['technical_analysis'] = technical_result
                logger.info(f"✅ Technical analysis completed for {request_id}")
            except Exception as tech_error:
                logger.error(f"⚠️ Technical analysis failed for {request_id}: {tech_error}")
                report['technical_analysis'] = {
                    'error': f'Technical analysis failed: {str(tech_error)}',
                    'success': False
                }

        # Step 4: CSV price summary
        if request.include_price_analysis and not report.get('price'):
            tech = report.get('technical_analysis') or {}
            indicators = tech.get('indicators') if tech.get('success') else None
            if indicators:
                report['price'] = {
                    'ticker': 'Stock CSV',
                    'latest_close': indicators.get('current_price'),
                    'sma_10': indicators.get('sma_10'),
                    'sma_50': indicators.get('sma_50'),
                    'rsi_14': indicators.get('rsi_14'),
                    'ret_1d': indicators.get('ret_1d')
                }
                report['price_error'] = None
                report['price_source'] = 'csv'
        
        analysis_results[request_id] = _json_safe_payload(report)
        
        # Store RAG index for chat functionality (keyed by session_id from request context)
        # For now, we'll use request_id as session key; can be improved with actual session management
        if hasattr(agent, 'rag_index') and agent.rag_index:
            active_rag_indexes[request_id] = agent.rag_index
            logger.info(f"✓ RAG index stored for session {request_id} (chat enabled)")
        
        analysis_progress[request_id] = {
            "status": "completed",
            "progress": 100,
            "stage": "Analysis complete",
            "has_result": True
        }
        
        logger.info(f"✅ Analysis {request_id} completed successfully")
        
    except Exception as e:
        logger.error(f"❌ Analysis error for {request_id}: {e}\n{traceback.format_exc()}")
        analysis_progress[request_id] = {
            "status": "error",
            "progress": 0,
            "error": str(e)
        }

# ==================== API ENDPOINTS ====================

@app.post("/api/upload-document")
async def upload_document(
    file: UploadFile = File(...),
    include_explainability: bool = Form(False),
):
    """Feature 1+2+3+4+5+6 entrypoint for document upload and analysis."""
    started = time.perf_counter()
    try:
        file_ext = Path(file.filename).suffix.lower()
        if file_ext not in [".pdf", ".txt"]:
            raise HTTPException(status_code=400, detail="Only PDF and TXT files are supported")

        content = await file.read()
        raw_text = extract_text_from_pdf_or_txt(file.filename, content)
        raw_text = (raw_text or "").strip()
        if not raw_text:
            raise HTTPException(status_code=400, detail="Could not extract text from file")

        raw_text_short = raw_text[:12000]
        document_id = str(uuid.uuid4())

        from backend.feature_engine import summarize_document

        source = "groq"
        try:
            summary = summarize_document(raw_text_short)
        except Exception as llm_error:
            logger.error("Summary LLM failed; switching to fallback. error=%s", llm_error)
            summary = fallback_summary(raw_text_short)
            source = "fallback"

        word_count = save_document(document_id, file.filename, raw_text, summary)

        # Build FAISS index during upload so RAG is immediately ready.
        retrieval_ready = True
        try:
            build_document_faiss_index(document_id, raw_text)
        except Exception as idx_error:
            retrieval_ready = False
            source = "fallback"
            logger.error("FAISS build failed for document=%s error=%s", document_id, idx_error)

        # Feature 2: automatic sentiment analysis.
        sentiment_result = analyze_sentiment(raw_text[:8000], include_explainability=include_explainability)
        if sentiment_result.get("fallback_mode"):
            source = "fallback"
        save_sentiment(document_id, sentiment_result)

        # Feature 3: automatic risk analysis.
        risk_result = analyze_risks(raw_text[:8000])
        if risk_result.get("fallback_mode"):
            source = "fallback"
        for flag in risk_result.get("risk_flags", []):
            source_idx = detect_risk_source_chunk_index(document_id, str(flag.get("phrase", "")))
            flag["source_chunk_index"] = source_idx
        save_risk(document_id, risk_result)

        # Feature 5: evidence grounding for summary/sentiment/risk.
        if retrieval_ready:
            summary_evidence, summary_dist = get_supporting_evidence(
                document_id,
                "key financial highlights and performance metrics",
                top_k=3,
            )
            sentiment_evidence, sentiment_dist = get_supporting_evidence(
                document_id,
                "statements about market outlook, performance, and risk",
                top_k=3,
            )
            risk_evidence, risk_dist = get_supporting_evidence(
                document_id,
                "risk, uncertainty, and warning statements",
                top_k=3,
            )
        else:
            fallback_chunks = split_chunks(raw_text)
            summary_evidence = [{"text": c["text"], "chunk_index": c["chunk_index"], "relevance_rank": i + 1} for i, c in enumerate(fallback_chunks[:3])]
            sentiment_evidence = [{"text": c["text"], "chunk_index": c["chunk_index"], "relevance_rank": i + 1} for i, c in enumerate(fallback_chunks[:3])]
            risk_evidence = [{"text": c["text"], "chunk_index": c["chunk_index"], "relevance_rank": i + 1} for i, c in enumerate(fallback_chunks[:3])]
            summary_dist = [1.0 for _ in summary_evidence]
            sentiment_dist = [1.0 for _ in sentiment_evidence]
            risk_dist = [1.0 for _ in risk_evidence]

        # Feature 6: confidence scoring by evidence similarity.
        summary_confidence = calculate_confidence(summary_evidence, summary_dist)
        sentiment_confidence = calculate_confidence(sentiment_evidence, sentiment_dist)
        risk_confidence = calculate_confidence(risk_evidence, risk_dist)

        payload = {
            "summary": summary,
            "word_count": word_count,
            "document_name": file.filename,
            "document_id": document_id,
            "fallback_mode": source == "fallback",
            "supporting_evidence": summary_evidence,
            "sentiment": {
                **sentiment_result,
                "supporting_evidence": sentiment_evidence,
                "confidence": sentiment_confidence,
            },
            "risk": {
                **risk_result,
                "supporting_evidence": risk_evidence,
                "confidence": risk_confidence,
            },
            "signal": _derive_document_signal(sentiment_result, risk_result, raw_text_short),
        }

        elapsed = int((time.perf_counter() - started) * 1000)
        envelope = build_envelope(
            feature="summarization",
            document_id=document_id,
            data=payload,
            confidence=summary_confidence,
            supporting_evidence=summary_evidence,
            processing_time_ms=elapsed,
            safety_disclaimer=SAFETY_DISCLAIMER,
            source=source,
        )
        analysis_results[document_id] = _json_safe_payload(_prepare_export_analysis(document_id, envelope))
        return envelope

    except HTTPException as e:
        return build_error_envelope(str(e.detail), source="validation", disclaimer=SAFETY_DISCLAIMER)
    except Exception as e:
        logger.error(f"Error in upload_document: {e}")
        return build_error_envelope(str(e), source="runtime", disclaimer=SAFETY_DISCLAIMER)


@app.post("/api/rag-query")
async def rag_query(request: RAGQueryRequest):
    """Feature 4 RAG endpoint with grounded answer and confidence."""
    started = time.perf_counter()
    try:
        answer, chunks = answer_with_rag(request.document_id, request.question, top_k=5)
        retrieved_chunks = [
            {
                "chunk_index": c.chunk_index,
                "text": c.text,
                "relevance_rank": c.relevance_rank,
            }
            for c in chunks
        ]
        distances = [c.distance for c in chunks]
        confidence = calculate_confidence(retrieved_chunks, distances)
        elapsed = int((time.perf_counter() - started) * 1000)

        data = {
            "answer": answer,
            "retrieved_chunks": retrieved_chunks,
            "document_id": request.document_id,
            "question": request.question,
        }
        return build_envelope(
            feature="rag",
            document_id=request.document_id,
            data=data,
            confidence=confidence,
            supporting_evidence=retrieved_chunks,
            processing_time_ms=elapsed,
            safety_disclaimer=SAFETY_DISCLAIMER,
            source="rag",
        )
    except Exception as e:
        logger.error(f"Error in rag_query: {e}")
        try:
            raw_doc = load_document_text(request.document_id)
            fallback_chunks = split_chunks(raw_doc)
            retrieved_chunks = [
                {
                    "chunk_index": c["chunk_index"],
                    "text": c["text"],
                    "relevance_rank": i + 1,
                }
                for i, c in enumerate(fallback_chunks[:5])
            ]
            answer = "I could not run semantic retrieval, but here are the most relevant available excerpts from the document in fallback mode."
            return build_envelope(
                feature="rag",
                document_id=request.document_id,
                data={
                    "answer": answer,
                    "retrieved_chunks": retrieved_chunks,
                    "document_id": request.document_id,
                    "question": request.question,
                    "fallback_mode": True,
                },
                confidence=0.3,
                supporting_evidence=retrieved_chunks,
                processing_time_ms=int((time.perf_counter() - started) * 1000),
                safety_disclaimer=SAFETY_DISCLAIMER,
                source="fallback",
            )
        except Exception as nested:
            return build_error_envelope(str(nested), source="rag", disclaimer=SAFETY_DISCLAIMER)


@app.post("/api/sentiment-analysis")
async def sentiment_analysis(request: DocumentAnalysisRequest):
    started = time.perf_counter()
    try:
        text = ""
        source = "groq"
        if request.document_id:
            text = load_document_text(request.document_id)
        elif request.text:
            text = request.text
        else:
            return build_error_envelope("Provide document_id or text", source="validation", disclaimer=SAFETY_DISCLAIMER)

        result = analyze_sentiment(text[:8000], include_explainability=request.include_explainability)
        if result.get("fallback_mode"):
            source = "fallback"
        if request.document_id:
            save_sentiment(request.document_id, result)

        evidence = []
        distances = []
        if request.document_id:
            evidence, distances = get_supporting_evidence(
                request.document_id,
                "statements about market outlook, performance, and risk",
                top_k=3,
            )

        confidence = calculate_confidence(evidence, distances)
        elapsed = int((time.perf_counter() - started) * 1000)
        return build_envelope(
            feature="sentiment",
            document_id=request.document_id,
            data={**result, "supporting_evidence": evidence},
            confidence=confidence,
            supporting_evidence=evidence,
            processing_time_ms=elapsed,
            safety_disclaimer=SAFETY_DISCLAIMER,
            source=source,
        )
    except Exception as e:
        logger.error("Error in sentiment_analysis: %s", e)
        return build_error_envelope(str(e), source="runtime", disclaimer=SAFETY_DISCLAIMER)


@app.post("/api/risk-analysis")
async def risk_analysis(request: DocumentAnalysisRequest):
    started = time.perf_counter()
    try:
        text = ""
        source = "groq"
        if request.document_id:
            text = load_document_text(request.document_id)
        elif request.text:
            text = request.text
        else:
            return build_error_envelope("Provide document_id or text", source="validation", disclaimer=SAFETY_DISCLAIMER)

        result = analyze_risks(text[:8000])
        if result.get("fallback_mode"):
            source = "fallback"
        if request.document_id:
            for flag in result.get("risk_flags", []):
                source_idx = detect_risk_source_chunk_index(request.document_id, str(flag.get("phrase", "")))
                flag["source_chunk_index"] = source_idx
            save_risk(request.document_id, result)

        evidence = []
        distances = []
        if request.document_id:
            evidence, distances = get_supporting_evidence(
                request.document_id,
                "risk, uncertainty, and warning statements",
                top_k=3,
            )
        confidence = calculate_confidence(evidence, distances)
        elapsed = int((time.perf_counter() - started) * 1000)
        return build_envelope(
            feature="risk",
            document_id=request.document_id,
            data={**result, "supporting_evidence": evidence},
            confidence=confidence,
            supporting_evidence=evidence,
            processing_time_ms=elapsed,
            safety_disclaimer=SAFETY_DISCLAIMER,
            source=source,
        )
    except Exception as e:
        logger.error("Error in risk_analysis: %s", e)
        return build_error_envelope(str(e), source="runtime", disclaimer=SAFETY_DISCLAIMER)


@app.get("/api/audit-db-status")
async def audit_db_status():
    try:
        counts = get_table_counts()
        return build_envelope(
            feature="audit",
            document_id=None,
            data={"table_counts": counts, "all_required_tables_present": all(v >= 0 for v in counts.values())},
            confidence=1.0,
            supporting_evidence=[],
            processing_time_ms=1,
            safety_disclaimer=SAFETY_DISCLAIMER,
            source="db",
        )
    except Exception as e:
        return build_error_envelope(str(e), source="db", disclaimer=SAFETY_DISCLAIMER)


@app.get("/api/audit-db-self-test")
async def audit_db_self_test():
    try:
        test_result = run_db_self_test()
        return build_envelope(
            feature="audit",
            document_id=None,
            data=test_result,
            confidence=1.0 if test_result.get("ok") else 0.0,
            supporting_evidence=[],
            processing_time_ms=1,
            safety_disclaimer=SAFETY_DISCLAIMER,
            source="db",
            status="success" if test_result.get("ok") else "error",
        )
    except Exception as e:
        return build_error_envelope(str(e), source="db", disclaimer=SAFETY_DISCLAIMER)


@app.post("/api/upload-stock-csv")
async def upload_stock_csv(file: UploadFile = File(...)):
    """Feature 8 stock CSV upload endpoint."""
    started = time.perf_counter()
    try:
        if Path(file.filename).suffix.lower() != ".csv":
            raise HTTPException(status_code=400, detail="Stock file must be CSV format (.csv)")

        content = await file.read()
        if len(content) > MAX_STOCK_CSV_SIZE:
            raise HTTPException(status_code=400, detail="Stock CSV too large")

        df = pd.read_csv(BytesIO(content))
        original_columns = list(df.columns)
        lower_map = {str(col).strip().lower(): col for col in df.columns}
        if "date" not in lower_map or "close" not in lower_map:
            raise HTTPException(status_code=400, detail="CSV must include Date and Close columns (case-insensitive)")

        date_col = lower_map["date"]
        close_col = lower_map["close"]
        df = df.rename(columns={date_col: "Date", close_col: "Close"})
        df["Date"] = pd.to_datetime(df["Date"], errors="coerce")
        df["Close"] = pd.to_numeric(df["Close"], errors="coerce")
        df = df.dropna(subset=["Date", "Close"]).copy()
        df = df.sort_values("Date", ascending=True)

        if len(df) < 20:
            raise HTTPException(status_code=400, detail="Insufficient data: at least 20 trading days required for Bollinger and SMA20 analysis")

        stock_id = str(uuid.uuid4())
        ticker_hint = extract_ticker_hint(file.filename)
        row_count = int(len(df))
        date_start = df["Date"].iloc[0].strftime("%Y-%m-%d")
        date_end = df["Date"].iloc[-1].strftime("%Y-%m-%d")

        serial_df = df.copy()
        serial_df["Date"] = serial_df["Date"].dt.strftime("%Y-%m-%d")

        import sqlite3

        conn = sqlite3.connect(os.getenv("SQLITE_PATH", "./fin_copilot.db"))
        cur = conn.cursor()
        cur.execute(
            """
            INSERT INTO stock_data (
                id, filename, ticker_hint, row_count, date_range_start, date_range_end, data_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                stock_id,
                file.filename,
                ticker_hint,
                row_count,
                date_start,
                date_end,
                serial_df.to_json(orient="records"),
            ),
        )
        conn.commit()
        conn.close()

        elapsed = int((time.perf_counter() - started) * 1000)
        return build_envelope(
            feature="technical",
            document_id=None,
            data={
                "stock_id": stock_id,
                "filename": file.filename,
                "row_count": row_count,
                "date_range": f"{date_start} to {date_end}",
                "ticker_hint": ticker_hint,
                "status": "ready",
                "data_warning": "SMA50 trend line may be partial when fewer than 50 rows are provided" if row_count < 50 else None,
                "columns_detected": original_columns,
            },
            confidence={"level": "HIGH", "score": 1.0, "flag": None},
            supporting_evidence=[],
            processing_time_ms=elapsed,
            safety_disclaimer=SAFETY_DISCLAIMER,
            source="csv",
        )
    except HTTPException as e:
        return build_error_envelope(str(e.detail), source="validation", disclaimer=SAFETY_DISCLAIMER)
    except Exception as e:
        logger.error(f"Error in upload_stock_csv: {e}")
        return build_error_envelope(str(e), source="runtime", disclaimer=SAFETY_DISCLAIMER)


@app.post("/api/calculate-indicators/{stock_id}")
async def calculate_indicators(stock_id: str):
    """Feature 9 indicator computation endpoint."""
    started = time.perf_counter()
    try:
        import sqlite3

        conn = sqlite3.connect(os.getenv("SQLITE_PATH", "./fin_copilot.db"))
        conn.row_factory = sqlite3.Row
        cur = conn.cursor()
        cur.execute("SELECT data_json FROM stock_data WHERE id = ?", (stock_id,))
        row = cur.fetchone()
        if not row:
            conn.close()
            raise HTTPException(status_code=404, detail="Stock data not found")

        df = pd.DataFrame(json.loads(row["data_json"]))
        lower_map = {str(col).strip().lower(): col for col in df.columns}
        if "date" not in lower_map or "close" not in lower_map:
            conn.close()
            raise HTTPException(status_code=400, detail="Stored stock data is missing date/close columns")

        df = df.rename(columns={lower_map["date"]: "Date", lower_map["close"]: "Close"})
        df["Date"] = pd.to_datetime(df["Date"], errors="coerce")
        df["Close"] = pd.to_numeric(df["Close"], errors="coerce")
        df = df.dropna(subset=["Date", "Close"]).sort_values("Date", ascending=True)

        df["SMA20"] = calculate_sma(df["Close"], 20)
        df["SMA50"] = calculate_sma(df["Close"], 50)
        df["RSI14"] = calculate_rsi(df["Close"], 14)
        _, bb_upper, bb_lower = calculate_bollinger_bands(df["Close"], 20, 2.0)
        df["BB_UPPER"] = bb_upper
        df["BB_LOWER"] = bb_lower

        last90 = df.tail(90).copy()
        latest = df.iloc[-1]

        if (
            pd.isna(latest["SMA20"])
            or pd.isna(latest["RSI14"])
            or pd.isna(latest["BB_UPPER"])
            or pd.isna(latest["BB_LOWER"])
        ):
            conn.close()
            raise HTTPException(status_code=400, detail="Insufficient data for latest indicators (need at least 20 rows)")

        payload = {
            "stock_id": stock_id,
            "indicator_warning": "SMA50 is partial because fewer than 50 rows are available" if len(df) < 50 else None,
            "indicators": {
                "dates": [d.strftime("%Y-%m-%d") for d in last90["Date"].tolist()],
                "close": [float(v) for v in last90["Close"].tolist()],
                "sma20": [None if pd.isna(v) else float(v) for v in last90["SMA20"].tolist()],
                "sma50": [None if pd.isna(v) else float(v) for v in last90["SMA50"].tolist()],
                "rsi14": [None if pd.isna(v) else float(v) for v in last90["RSI14"].tolist()],
                "bb_upper": [None if pd.isna(v) else float(v) for v in last90["BB_UPPER"].tolist()],
                "bb_lower": [None if pd.isna(v) else float(v) for v in last90["BB_LOWER"].tolist()],
            },
            "latest": {
                "date": latest["Date"].strftime("%Y-%m-%d"),
                "close": float(latest["Close"]),
                "sma20": float(latest["SMA20"]),
                "sma50": None if pd.isna(latest["SMA50"]) else float(latest["SMA50"]),
                "rsi14": float(latest["RSI14"]),
                "bb_upper": float(latest["BB_UPPER"]),
                "bb_lower": float(latest["BB_LOWER"]),
            },
        }

        cur.execute(
            """
            INSERT INTO technical_indicators (id, stock_id, indicators_json)
            VALUES (?, ?, ?)
            """,
            (str(uuid.uuid4()), stock_id, json.dumps(payload, ensure_ascii=True)),
        )
        conn.commit()
        conn.close()

        elapsed = int((time.perf_counter() - started) * 1000)
        return build_envelope(
            feature="technical",
            document_id=None,
            data=payload,
            confidence={"level": "HIGH", "score": 1.0, "flag": None},
            supporting_evidence=[],
            processing_time_ms=elapsed,
            safety_disclaimer=SAFETY_DISCLAIMER,
            source="technical",
        )
    except HTTPException as e:
        return build_error_envelope(str(e.detail), source="validation", disclaimer=SAFETY_DISCLAIMER)
    except Exception as e:
        logger.error(f"Error in calculate_indicators: {e}")
        return build_error_envelope(str(e), source="runtime", disclaimer=SAFETY_DISCLAIMER)


@app.get("/api/recommendation/{stock_id}")
async def recommendation(stock_id: str):
    """Feature 10 recommendation endpoint."""
    started = time.perf_counter()
    try:
        import sqlite3

        conn = sqlite3.connect(os.getenv("SQLITE_PATH", "./fin_copilot.db"))
        conn.row_factory = sqlite3.Row
        cur = conn.cursor()
        cur.execute(
            """
            SELECT indicators_json
            FROM technical_indicators
            WHERE stock_id = ?
            ORDER BY computed_at DESC
            LIMIT 1
            """,
            (stock_id,),
        )
        row = cur.fetchone()
        conn.close()
        if not row:
            raise HTTPException(status_code=404, detail="Technical indicators not found")

        payload = json.loads(row["indicators_json"])
        rec = generate_recommendation(payload["latest"], context=payload, prefer_rules=True)
        save_recommendation(stock_id, rec)
        elapsed = int((time.perf_counter() - started) * 1000)
        rec_source = rec.get("model_source", "rules")
        default_conf = 0.8 if rec_source == "rules" else 0.5
        rec_conf = float(rec.get("model_confidence", default_conf))
        return build_envelope(
            feature="technical",
            document_id=None,
            data=rec,
            confidence={
                "level": "HIGH" if rec_conf >= 0.75 else "MEDIUM" if rec_conf >= 0.50 else "LOW",
                "score": round(rec_conf, 4),
                "flag": None if rec_conf >= 0.50 else "Technical recommendation confidence is low; treat with caution",
            },
            supporting_evidence=[],
            processing_time_ms=elapsed,
            safety_disclaimer=SAFETY_DISCLAIMER,
            source=rec_source,
        )
    except HTTPException as e:
        return build_error_envelope(str(e.detail), source="validation", disclaimer=SAFETY_DISCLAIMER)
    except Exception as e:
        logger.error(f"Error in recommendation: {e}")
        return build_error_envelope(str(e), source="runtime", disclaimer=SAFETY_DISCLAIMER)


@app.post("/api/combined-insight")
async def combined_insight(request: CombinedInsightRequest):
    """Feature 12 + 14 combined insight endpoint."""
    started = time.perf_counter()
    try:
        if not request.document_id or not request.stock_id:
            raise HTTPException(status_code=400, detail="document_id and stock_id are required")

        import sqlite3
        import re

        conn = sqlite3.connect(os.getenv("SQLITE_PATH", "./fin_copilot.db"))
        conn.row_factory = sqlite3.Row
        cur = conn.cursor()

        cur.execute("SELECT summary FROM documents WHERE id = ?", (request.document_id,))
        doc_row = cur.fetchone()
        if not doc_row:
            conn.close()
            raise HTTPException(status_code=404, detail="Document not found")

        cur.execute(
            """
            SELECT overall_sentiment, sentiment_score, dominant_emotion, explanation, emotions_json
            FROM sentiment_results
            WHERE document_id = ?
            ORDER BY analysis_time DESC
            LIMIT 1
            """,
            (request.document_id,),
        )
        sent_row = cur.fetchone()

        cur.execute(
            """
            SELECT risk_level, risk_score, risk_flags_json, risk_summary
            FROM risk_results
            WHERE document_id = ?
            ORDER BY analysis_time DESC
            LIMIT 1
            """,
            (request.document_id,),
        )
        risk_row = cur.fetchone()

        cur.execute(
            """
            SELECT indicators_json
            FROM technical_indicators
            WHERE stock_id = ?
            ORDER BY computed_at DESC
            LIMIT 1
            """,
            (request.stock_id,),
        )
        ind_row = cur.fetchone()
        if not ind_row:
            conn.close()
            raise HTTPException(status_code=404, detail="Technical indicators not found")

        ind_payload = json.loads(ind_row["indicators_json"])
        latest = ind_payload["latest"]
        rec = generate_recommendation(latest, context=ind_payload, prefer_rules=True)

        risk_flags = []
        if risk_row and risk_row["risk_flags_json"]:
            risk_flags = json.loads(risk_row["risk_flags_json"])
        top_3_risks = [f.get("phrase", "") for f in risk_flags[:3]]

        summary = doc_row["summary"]
        overall_sentiment = sent_row["overall_sentiment"] if sent_row else "NEUTRAL"
        sentiment_score = float(sent_row["sentiment_score"]) if sent_row else 0.0
        dominant_emotion = sent_row["dominant_emotion"] if sent_row else "uncertainty"
        risk_level = risk_row["risk_level"] if risk_row else "LOW"
        risk_score = int(risk_row["risk_score"]) if risk_row else 20

        system_prompt = (
            "You are an elite financial analyst combining qualitative document analysis with quantitative market data. You will receive:\n"
            "1. A document summary with sentiment and risk assessment\n"
            "2. Technical indicator signals and trading recommendation\n\n"
            "Your task is to generate a COMBINED INSIGHT that:\n"
            "- Explains whether the text signals and market signals AGREE or DISAGREE\n"
            "- Identifies any tension or confirmation between them\n"
            "- Gives an overall market read that incorporates both dimensions\n"
            "- Highlights what an investor should pay special attention to\n\n"
            "Return ONLY valid JSON with this exact structure:\n"
            "{\n"
            "  \"agreement_level\": \"STRONG_AGREEMENT\" | \"MODERATE_AGREEMENT\" | \"MIXED\" | \"CONFLICT\",\n"
            "  \"overall_outlook\": \"BULLISH\" | \"CAUTIOUSLY_BULLISH\" | \"NEUTRAL\" | \"CAUTIOUSLY_BEARISH\" | \"BEARISH\",\n"
            "  \"combined_insight\": \"<3-4 paragraph holistic analysis combining both signals>\",\n"
            "  \"key_takeaways\": [\"<takeaway 1>\", \"<takeaway 2>\", \"<takeaway 3>\"],\n"
            "  \"watch_factors\": [\"<factor to watch 1>\", \"<factor to watch 2>\"],\n"
            "  \"signal_alignment\": {\n"
            "    \"text_signal\": \"<POSITIVE/NEGATIVE/NEUTRAL>\",\n"
            "    \"technical_signal\": \"<BUY/HOLD/SELL type recommendation>\",\n"
            "    \"alignment_explanation\": \"<1-2 sentences on how they relate>\"\n"
            "  }\n"
            "}"
        )

        technical_position20 = "above" if latest["close"] > latest["sma20"] else "below"
        technical_position50 = "above" if latest["close"] > latest["sma50"] else "below"
        rsi_zone = "overbought" if latest["rsi14"] > 70 else "oversold" if latest["rsi14"] < 30 else "neutral"

        user_prompt = (
            f"DOCUMENT SUMMARY: {summary}\n"
            f"DOCUMENT SENTIMENT: {overall_sentiment} (score: {sentiment_score})\n"
            f"DOMINANT EMOTION: {dominant_emotion}\n"
            f"RISK LEVEL: {risk_level} (score: {risk_score}/100)\n"
            f"TOP RISKS: {top_3_risks}\n\n"
            "TECHNICAL SIGNALS:\n"
            f"- Latest Close: ${latest['close']}\n"
            f"- SMA20: ${latest['sma20']} (price is {technical_position20})\n"
            f"- SMA50: ${latest['sma50']} (price is {technical_position50})\n"
            f"- RSI14: {latest['rsi14']} ({rsi_zone})\n"
            f"- Technical Recommendation: {rec['recommendation']}"
        )

        source = "groq"
        try:
            raw = call_groq_chat(system_prompt, user_prompt, max_tokens=1400)
            match = re.search(r"\{[\s\S]*\}", raw)
            if not match:
                raise ValueError("Combined insight JSON parse failed")
            parsed = json.loads(match.group(0))
        except Exception as ci_error:
            logger.error("Combined insight LLM failed; switching to fallback. error=%s", ci_error)
            source = "fallback"
            technical_signal = rec["recommendation"]
            text_signal = overall_sentiment
            alignment = "MIXED"
            if text_signal == "POSITIVE" and "BUY" in technical_signal:
                alignment = "STRONG_AGREEMENT"
            elif text_signal == "NEGATIVE" and "SELL" in technical_signal:
                alignment = "STRONG_AGREEMENT"
            elif (text_signal == "POSITIVE" and "SELL" in technical_signal) or (text_signal == "NEGATIVE" and "BUY" in technical_signal):
                alignment = "CONFLICT"

            parsed = {
                "agreement_level": alignment,
                "overall_outlook": "CAUTIOUSLY_BULLISH" if "BUY" in technical_signal else "CAUTIOUSLY_BEARISH" if "SELL" in technical_signal else "NEUTRAL",
                "combined_insight": (
                    "[FALLBACK MODE] Combined insight is generated with deterministic synthesis because live LLM response was unavailable. "
                    "Document sentiment/risk and technical indicators are reconciled conservatively."
                ),
                "key_takeaways": [
                    f"Text signal: {text_signal}",
                    f"Technical signal: {technical_signal}",
                    f"Risk level: {risk_level} ({risk_score}/100)",
                ],
                "watch_factors": [
                    "Monitor new filings and management guidance updates.",
                    "Track momentum shifts in RSI and moving-average relationship.",
                ],
                "signal_alignment": {
                    "text_signal": text_signal,
                    "technical_signal": technical_signal,
                    "alignment_explanation": "Fallback alignment logic compares directional sentiment vs recommendation category.",
                },
                "fallback_mode": True,
            }

        confidence = {
            "level": "MEDIUM",
            "score": 0.65,
            "flag": "Combined insights incorporate both NLP and technical analysis. Exercise independent judgment.",
        }
        adaptive = calculate_adaptive_trust(confidence["score"], parsed.get("agreement_level", "N/A"))
        parsed["combined_insight"] = f"{adaptive['modifier']} {parsed.get('combined_insight', '')}".strip()
        parsed["adaptive_trust"] = {
            "trust_level": adaptive["trust_level"],
            "trust_score": adaptive["trust_score"],
            "output_mode": adaptive["output_mode"],
            "modifier": adaptive["modifier"],
        }

        try:
            doc_evidence, _ = get_supporting_evidence(request.document_id, "overall investment signal and material risks", top_k=3)
        except Exception as ev_error:
            logger.error("Combined insight evidence retrieval failed: %s", ev_error)
            raw_doc = load_document_text(request.document_id)
            fallback_chunks = split_chunks(raw_doc)
            doc_evidence = [{"text": c["text"], "chunk_index": c["chunk_index"], "relevance_rank": i + 1} for i, c in enumerate(fallback_chunks[:3])]
        technical_evidence = [
            {"metric": "close", "value": latest["close"]},
            {"metric": "sma20", "value": latest["sma20"]},
            {"metric": "sma50", "value": latest["sma50"]},
            {"metric": "rsi14", "value": latest["rsi14"]},
            {"metric": "recommendation", "value": rec["recommendation"]},
        ]

        cur.execute(
            """
            INSERT INTO combined_insights (
                id, document_id, stock_id, agreement_level, overall_outlook, combined_insight,
                key_takeaways_json, watch_factors_json, signal_alignment_json, adaptive_trust_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                str(uuid.uuid4()),
                request.document_id,
                request.stock_id,
                parsed.get("agreement_level"),
                parsed.get("overall_outlook"),
                parsed.get("combined_insight"),
                json.dumps(parsed.get("key_takeaways", []), ensure_ascii=True),
                json.dumps(parsed.get("watch_factors", []), ensure_ascii=True),
                json.dumps(parsed.get("signal_alignment", {}), ensure_ascii=True),
                json.dumps(parsed.get("adaptive_trust", {}), ensure_ascii=True),
            ),
        )
        conn.commit()
        conn.close()

        elapsed = int((time.perf_counter() - started) * 1000)
        return build_envelope(
            feature="combined",
            document_id=request.document_id,
            data={
                **parsed,
                "stock_id": request.stock_id,
            },
            confidence=confidence,
            supporting_evidence=doc_evidence + technical_evidence,
            processing_time_ms=elapsed,
            safety_disclaimer=SAFETY_DISCLAIMER,
            source=source,
        )
    except HTTPException as e:
        return build_error_envelope(str(e.detail), source="validation", disclaimer=SAFETY_DISCLAIMER)
    except Exception as e:
        logger.error(f"Error in combined_insight: {e}")
        return build_error_envelope(str(e), source="runtime", disclaimer=SAFETY_DISCLAIMER)

@app.post("/api/analyze-text")
async def analyze_text(request: AnalysisRequest, background_tasks: BackgroundTasks):
    """
    Analyze financial text and return insights
    
    Request body:
    {
        "text": "financial text here",
        "include_sentiment": true,
        "include_emotions": false,
        "include_price_analysis": false
    }
    """
    try:
        if not request.text or len(request.text.strip()) == 0:
            raise HTTPException(status_code=400, detail="Text cannot be empty")
        
        if len(request.text) > MAX_DOCUMENT_CHARS:
            raise HTTPException(
                status_code=400,
                detail=f"Text exceeds maximum length of {MAX_DOCUMENT_CHARS} characters"
            )
        
        # Create request ID
        request_id = str(uuid.uuid4())

        # Pre-register request state before scheduling background work to avoid
        # early poll races where the request id is not yet visible.
        analysis_progress[request_id] = {
            "status": "queued",
            "progress": 0,
            "stage": "Queued for analysis",
            "has_result": False
        }
        
        # Start async analysis
        background_tasks.add_task(perform_analysis, request_id, request)
        
        logger.info(f"📊 Analysis started: {request_id}")
        return build_envelope(
            feature="analysis",
            document_id=request_id,
            data={"request_id": request_id, "status": "processing", "message": "Analysis started"},
            confidence=0.0,
            supporting_evidence=[],
            processing_time_ms=1,
            safety_disclaimer=SAFETY_DISCLAIMER,
            source="queue",
        )
    
    except HTTPException as e:
        return build_error_envelope(str(e.detail), source="validation", disclaimer=SAFETY_DISCLAIMER)
    except Exception as e:
        logger.error(f"Error in analyze_text: {e}")
        return build_error_envelope(str(e), source="runtime", disclaimer=SAFETY_DISCLAIMER)

@app.post("/api/upload-file")
async def upload_file(
    file: UploadFile = File(...),
    background_tasks: BackgroundTasks = None,
    include_sentiment: bool = Form(True),
    include_emotions: bool = Form(False),
    include_price_analysis: bool = Form(False),
    fast_mode: bool = Form(False),
    stock_file: Optional[UploadFile] = File(None)
):
    """
    Upload a file (TXT, PDF, DOCX) for analysis
    Optionally upload stock CSV for technical analysis
    """
    try:
        # Validate file type
        allowed_types = ['.txt', '.pdf', '.docx']
        file_ext = Path(file.filename).suffix.lower()
        
        if file_ext not in allowed_types:
            raise HTTPException(
                status_code=400,
                detail=f"Unsupported file type. Allowed: {', '.join(allowed_types)}"
            )
        
        # Read file content
        content = await file.read()
        
        if len(content) > 10 * 1024 * 1024:  # 10MB limit
            raise HTTPException(status_code=400, detail="File too large (max 10MB)")
        
        # Extract text
        text = extract_text_from_file(content, file.filename)
        
        if not text:
            raise HTTPException(
                status_code=400,
                detail="Could not extract text from file"
            )
        
        # Handle optional stock CSV file
        stock_file_content = None
        if stock_file and ENABLE_TECHNICAL_ANALYSIS:
            stock_ext = Path(stock_file.filename).suffix.lower()
            if stock_ext != '.csv':
                raise HTTPException(
                    status_code=400,
                    detail="Stock file must be CSV format (.csv)"
                )
            
            stock_file_content = await stock_file.read()
            
            if len(stock_file_content) > MAX_STOCK_CSV_SIZE:
                raise HTTPException(
                    status_code=400,
                    detail=f"Stock CSV too large (max {MAX_STOCK_CSV_SIZE / (1024*1024):.0f}MB)"
                )
            
            logger.info(f"📊 Stock CSV uploaded: {stock_file.filename}")
        
        # Create analysis request
        analysis_request = AnalysisRequest(
            text=text,
            include_sentiment=include_sentiment,
            include_emotions=include_emotions,
            include_price_analysis=include_price_analysis,
            fast_mode=fast_mode,
            stock_file_content=stock_file_content
        )
        
        request_id = str(uuid.uuid4())

        # Pre-register request state before scheduling background work to avoid
        # early poll races where the request id is not yet visible.
        analysis_progress[request_id] = {
            "status": "queued",
            "progress": 0,
            "stage": "Queued for analysis",
            "has_result": False
        }
        
        # Start async analysis
        if background_tasks:
            background_tasks.add_task(perform_analysis, request_id, analysis_request)
        
        logger.info(f"📁 File upload started: {file.filename} ({request_id})")
        return build_envelope(
            feature="analysis",
            document_id=request_id,
            data={
                "request_id": request_id,
                "filename": file.filename,
                "stock_filename": stock_file.filename if stock_file else None,
                "status": "processing",
                "message": "File uploaded and analysis started",
            },
            confidence=0.0,
            supporting_evidence=[],
            processing_time_ms=1,
            safety_disclaimer=SAFETY_DISCLAIMER,
            source="upload",
        )
    
    except HTTPException as e:
        return build_error_envelope(str(e.detail), source="validation", disclaimer=SAFETY_DISCLAIMER)
    except Exception as e:
        logger.error(f"Error in upload_file: {e}")
        return build_error_envelope(str(e), source="runtime", disclaimer=SAFETY_DISCLAIMER)

@app.get("/api/progress/{request_id}")
async def get_progress(request_id: str):
    """
    Get analysis progress for a request
    Returns: status, progress percentage, stage, and result (when complete)
    """
    if request_id not in analysis_progress:
        return build_error_envelope("Request not found", source="progress", disclaimer=SAFETY_DISCLAIMER)
    
    progress_data = analysis_progress[request_id]
    return build_envelope(
        feature="analysis",
        document_id=request_id,
        data={
            "status": progress_data.get("status"),
            "progress": progress_data.get("progress"),
            "stage": progress_data.get("stage"),
            "error": progress_data.get("error"),
            "has_result": progress_data.get("has_result", False),
        },
        confidence=0.0,
        supporting_evidence=[],
        processing_time_ms=1,
        safety_disclaimer=SAFETY_DISCLAIMER,
        source="progress",
    )

@app.get("/api/result/{request_id}")
async def get_result(request_id: str):
    """
    Get complete analysis result
    Call this after progress reaches 100%
    """
    if request_id not in analysis_progress:
        return build_error_envelope("Request not found", source="result", disclaimer=SAFETY_DISCLAIMER)
    
    progress_data = analysis_progress[request_id]
    status = progress_data.get("status")
    
    if status == "completed":
        if request_id not in analysis_results:
            raise HTTPException(status_code=404, detail="Result not found")
        result_payload = analysis_results[request_id]
        if isinstance(result_payload, dict):
            payload = dict(result_payload)
            # Preserve completed contract for frontend polling even if the
            # analysis payload already contains its own status field.
            if "status" in payload and payload["status"] != "completed":
                payload["analysis_status"] = payload["status"]
            payload["status"] = "completed"
            payload["complete"] = True
            return build_envelope(
                feature="analysis",
                document_id=request_id,
                data=payload,
                confidence=0.5,
                supporting_evidence=[],
                processing_time_ms=1,
                safety_disclaimer=SAFETY_DISCLAIMER,
                source="result",
            )
        return {
            "status": "completed",
            "complete": True,
            "result": result_payload
        }
    elif status == "error":
        return build_error_envelope(str(progress_data.get("error")), source="result", disclaimer=SAFETY_DISCLAIMER)
    else:
        return build_envelope(
            feature="analysis",
            document_id=request_id,
            data={
                "status": status or "processing",
                "complete": False,
                "progress": progress_data.get("progress", 0),
                "stage": progress_data.get("stage", "Processing"),
                "has_result": progress_data.get("has_result", False),
            },
            confidence=0.0,
            supporting_evidence=[],
            processing_time_ms=1,
            safety_disclaimer=SAFETY_DISCLAIMER,
            source="result",
        )

@app.get("/api/samples")
async def get_samples():
    """
    Return sample financial texts for testing
    """
    samples = {
        "tech_earnings": {
            "title": "Tech Company Beats Earnings Expectations",
            "text": """Leading technology company announced Q4 2023 earnings of $8.5 billion, 
            exceeding analyst expectations by 15%. Revenue growth accelerated to 28% year-over-year.
            Operating margins expanded to 32%, driven by improved operational efficiency. Management 
            raised full-year guidance to $34-36 billion. Cloud division grew 45% YoY with strong 
            enterprise adoption. The company announced a $50 billion share buyback program."""
        },
        "market_correction": {
            "title": "Market Weakness Amid Economic Uncertainty",
            "text": """Stock market indices declined 3.2% this week following softer-than-expected 
            economic data. Consumer spending growth slowed to 0.8% in December, the weakest reading 
            in 18 months. The Fed held rates steady but signaled potential rate cuts in 2024. 
            Banking sector faced particular pressure with regional bank stocks down 8%. Treasury 
            yields fell sharply, with the 10-year dropping 35 basis points. Volatility index spiked 
            to 22, indicating elevated market uncertainty."""
        },
        "earnings_miss": {
            "title": "Financial Services Company Misses Quarterly Targets",
            "text": """Major financial services firm reported Q4 earnings of $2.1 billion, missing 
            consensus estimates by 10%. Net interest margin compressed by 25 basis points due to 
            deposit outflows totaling $12 billion. Credit quality deteriorated with loan loss 
            provisions increasing 40%. Management cut dividend by 15% to preserve capital. Stock 
            price fell 12% in after-hours trading. The company announced cost reduction program 
            targeting $5 billion in annual savings."""
        }
    }
    return build_envelope(
        feature="analysis",
        document_id=None,
        data=samples,
        confidence=1.0,
        supporting_evidence=[],
        processing_time_ms=1,
        safety_disclaimer=SAFETY_DISCLAIMER,
        source="samples",
    )

@app.post("/api/chat")
async def chat(request: ChatRequest):
    """
    Answer questions about uploaded document using RAG.
    Requires prior /api/upload-file or /api/analyze-text call.
    """
    try:
        from backend.chat_engine import answer_question

        # Retrieve active RAG index for this session
        if request.session_id not in active_rag_indexes:
            raise HTTPException(
                status_code=400,
                detail="No document analyzed for this session. Please upload and analyze a document first."
            )
        
        rag_index = active_rag_indexes[request.session_id]
        
        # Load conversation history from database
        db = get_db()
        history = db.load_chat_history(request.session_id, limit=6)
        
        # Format history for chat engine
        conversation_history = [
            {"role": "user", "content": turn.get("user_message", "")}
            for turn in history
        ]
        if history and history[-1].get("assistant_response"):
            conversation_history.append({"role": "assistant", "content": history[-1]["assistant_response"]})
        
        # Get answer from chat engine
        chat_result = answer_question(
            query=request.user_message,
            rag_index=rag_index,
            conversation_history=conversation_history,
            k_chunks=5
        )
        
        # Save to database
        db.save_chat_turn(
            session_id=request.session_id,
            user_message=request.user_message,
            assistant_response=chat_result["answer"],
            sources=chat_result["sources"]
        )
        
        logger.info(f"✓ Chat response for session {request.session_id}")
        
        return build_envelope(
            feature="rag",
            document_id=request.session_id,
            data={
                "answer": chat_result["answer"],
                "sources": chat_result["sources"],
                "grounded": chat_result["grounded"],
                "timestamp": datetime.now().isoformat(),
            },
            confidence=0.7,
            supporting_evidence=chat_result["sources"],
            processing_time_ms=1,
            safety_disclaimer=SAFETY_DISCLAIMER,
            source="chat",
        )
        
    except HTTPException:
        return build_error_envelope("Chat request failed", source="chat", disclaimer=SAFETY_DISCLAIMER)
    except Exception as e:
        logger.error(f"❌ Chat error: {e}\n{traceback.format_exc()}")
        return build_error_envelope(f"Chat error: {str(e)}", source="chat", disclaimer=SAFETY_DISCLAIMER)

@app.get("/api/chat/history/{session_id}")
async def get_chat_history(session_id: str, limit: int = 10):
    """Retrieve chat history for a session."""
    try:
        db = get_db()
        history = db.load_chat_history(session_id, limit=limit)
        return build_envelope(
            feature="rag",
            document_id=session_id,
            data={"session_id": session_id, "history": history, "count": len(history)},
            confidence=1.0,
            supporting_evidence=[],
            processing_time_ms=1,
            safety_disclaimer=SAFETY_DISCLAIMER,
            source="chat",
        )
    except Exception as e:
        logger.error(f"❌ History retrieval error: {e}")
        return build_error_envelope(str(e), source="chat", disclaimer=SAFETY_DISCLAIMER)

# ==================== EXPORT ENDPOINTS ====================

@app.get("/api/export/{document_id}")
@app.get("/export/{document_id}")
async def export_analysis(document_id: str, format: str = "pdf"):
    """
    Export analysis results as PDF or CSV.
    Formats: pdf | csv
    """
    try:
        result = analysis_results.get(document_id)
        if not result:
            return JSONResponse(
                status_code=404,
                content=build_error_envelope("Analysis not found for this document_id", source="export", disclaimer=SAFETY_DISCLAIMER),
            )
        
        if format == "pdf":
            with tempfile.NamedTemporaryFile(mode='wb', suffix='.pdf', delete=False) as tmp:
                output_path = tmp.name
            
            if generate_pdf_report(result, output_path):
                logger.info(f"✓ PDF exported for {document_id}")
                return FileResponse(
                    output_path,
                    media_type="application/pdf",
                    filename=f"analysis_{document_id}.pdf"
                )
            return JSONResponse(
                status_code=500,
                content=build_error_envelope("PDF generation failed", source="export", disclaimer=SAFETY_DISCLAIMER),
            )
        
        elif format == "csv":
            with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False) as tmp:
                output_path = tmp.name
            
            if generate_csv_report(result, output_path):
                logger.info(f"✓ CSV exported for {document_id}")
                return FileResponse(
                    output_path,
                    media_type="text/csv",
                    filename=f"analysis_{document_id}.csv"
                )
            return JSONResponse(
                status_code=500,
                content=build_error_envelope("CSV generation failed", source="export", disclaimer=SAFETY_DISCLAIMER),
            )
        
        return JSONResponse(
            status_code=400,
            content=build_error_envelope(f"Unsupported format: {format}", source="export", disclaimer=SAFETY_DISCLAIMER),
        )
    except Exception as e:
        logger.error(f"❌ Export error: {e}")
        return JSONResponse(
            status_code=500,
            content=build_error_envelope(str(e), source="export", disclaimer=SAFETY_DISCLAIMER),
        )

@app.get("/api/health")
async def health_check():
    """Detailed health check"""
    return build_envelope(
        feature="analysis",
        document_id=None,
        data={
            "status": "healthy",
            "api_version": "2.0.0",
            "groq_available": bool(os.getenv("GROQ_API_KEY", "")),
            "timestamp": datetime.now().isoformat(),
        },
        confidence=1.0,
        supporting_evidence=[],
        processing_time_ms=1,
        safety_disclaimer=SAFETY_DISCLAIMER,
        source="health",
    )

# ==================== STATIC FILES ====================

# Serve frontend files
frontend_path = Path(__file__).parent / "frontend"
if frontend_path.exists():
    app.mount("/", StaticFiles(directory=str(frontend_path), html=True), name="frontend")

# ==================== STARTUP/SHUTDOWN ====================

@app.on_event("startup")
async def startup_event():
    """Called when server starts"""
    ensure_required_tables()
    groq_key = os.getenv("GROQ_API_KEY", "")
    if groq_key:
        logger.info("🔐 GROQ key loaded (masked): %s... len=%s", groq_key[:6], len(groq_key))
    else:
        logger.warning("🔐 GROQ key missing at runtime; fallback mode will be used.")
    logger.info("=" * 60)
    logger.info("🚀 Financial Copilot API Server started")
    logger.info("📍 Frontend: http://localhost:8000")
    logger.info("📍 API Docs: http://localhost:8000/docs")
    logger.info(f"🔐 Groq API: {'ENABLED' if USE_GROQ else 'DISABLED'}")
    logger.info("=" * 60)

@app.on_event("shutdown")
async def shutdown_event():
    """Called when server shuts down"""
    logger.info("🛑 Financial Copilot API Server shutting down")

# ==================== ERROR HANDLERS ====================

@app.exception_handler(HTTPException)
async def http_exception_handler(request, exc):
    """Custom HTTP exception handler"""
    return JSONResponse(
        status_code=200,
        content=build_error_envelope(str(exc.detail), source="http", disclaimer=SAFETY_DISCLAIMER),
    )

@app.exception_handler(Exception)
async def general_exception_handler(request, exc):
    """Generic exception handler"""
    logger.error(f"❌ Unhandled exception: {exc}")
    return JSONResponse(
        status_code=200,
        content=build_error_envelope("Internal server error", source="runtime", disclaimer=SAFETY_DISCLAIMER),
    )

# ==================== RUN SERVER ====================

if __name__ == "__main__":
    import uvicorn
    
    uvicorn.run(
        "api_server:app",
        host="127.0.0.1",
        port=8000,
        reload=False,
        log_level="info"
    )
