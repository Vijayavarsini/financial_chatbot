# main.py  ← replaces app.py for the FastAPI web edition
"""
Financial Research Copilot — FastAPI Backend
Serves the static HTML/CSS/JS frontend and exposes REST endpoints.
"""

import io
import os
os.environ["ACCELERATE_USE_CPU"] = "true"  # Force CPU to prevent meta-tensor errors
os.environ["TRANSFORMERS_VERBOSITY"] = "error"
import uuid
import logging
import traceback
from typing import Dict, List, Optional

import pandas as pd
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

# ── Local imports ─────────────────────────────────────────────────────────────
from backend.agent           import FinancialAnalysisAgent
from backend.risk_detector   import detect_risks
from backend.chat_engine     import answer_question
from backend.insight_engine  import generate_combined_insight
from backend.technical_analysis import analyze_stock_data
from backend.export          import generate_pdf_report, generate_csv_report

# ── Logging ───────────────────────────────────────────────────────────────────
logging.basicConfig(level=logging.INFO, format="%(levelname)s │ %(name)s │ %(message)s")
logger = logging.getLogger(__name__)

# ── App ───────────────────────────────────────────────────────────────────────
app = FastAPI(
    title="Financial Research Copilot API",
    version="3.0",
    description="AI-powered financial analysis with RAG, risk detection, and chatbot.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── In-memory session store (keyed by session_id) ─────────────────────────────
# Stores per-session: rag_index, chat_history, last_analysis
sessions: Dict[str, Dict] = {}


def _get_or_create_session(session_id: str) -> Dict:
    if session_id not in sessions:
        sessions[session_id] = {
            "rag_index": None,
            "chat_history": [],
            "last_analysis": None,
        }
    return sessions[session_id]


# ─────────────────────────────────────────────────────────────────────────────
# ── Helper: extract text from uploaded file ───────────────────────────────────
# ─────────────────────────────────────────────────────────────────────────────

async def _extract_text(file: UploadFile) -> str:
    content = await file.read()
    fname   = (file.filename or "").lower()

    if fname.endswith(".txt"):
        return content.decode("utf-8", errors="replace")

    if fname.endswith(".pdf"):
        try:
            import PyPDF2
            reader = PyPDF2.PdfReader(io.BytesIO(content))
            return "\n".join(p.extract_text() or "" for p in reader.pages)
        except Exception as e:
            raise HTTPException(400, f"PDF parsing failed: {e}")

    if fname.endswith(".docx"):
        try:
            import docx
            doc  = docx.Document(io.BytesIO(content))
            return "\n".join(p.text for p in doc.paragraphs)
        except Exception as e:
            raise HTTPException(400, f"DOCX parsing failed: {e}")

    # Fallback: try raw UTF-8
    return content.decode("utf-8", errors="replace")


# ─────────────────────────────────────────────────────────────────────────────
# ── Pydantic models ───────────────────────────────────────────────────────────
# ─────────────────────────────────────────────────────────────────────────────

class AnalyzeTextRequest(BaseModel):
    text:               str
    doc_id:             Optional[str] = None
    session_id:         Optional[str] = None
    include_sentiment:  bool = True
    include_emotions:   bool = True
    include_risk:       bool = True
    verify:             bool = True
    fast_mode:          bool = False
    include_explainability: bool = False


class ChatRequest(BaseModel):
    message:    str
    session_id: str


class ClearChatRequest(BaseModel):
    session_id: str


# ─────────────────────────────────────────────────────────────────────────────
# ── Endpoints ─────────────────────────────────────────────────────────────────
# ─────────────────────────────────────────────────────────────────────────────

@app.get("/health")
def health():
    return {"status": "ok", "version": "3.0"}


# ── 1. Analyze pasted text ────────────────────────────────────────────────────

@app.post("/analyze")
async def analyze_text(req: AnalyzeTextRequest):
    """
    Analyze a raw text string.
    Returns summary, sentiment, emotions, risk flags, trading signal,
    RAG evidence, combined insight, and verification.
    """
    if not req.text.strip():
        raise HTTPException(400, "text cannot be empty")

    session_id = req.session_id or str(uuid.uuid4())
    doc_id     = req.doc_id     or f"doc_{session_id[:8]}"
    session    = _get_or_create_session(session_id)

    try:
        agent = FinancialAnalysisAgent()
        report = agent.run_full_pipeline(
            text               = req.text,
            doc_id             = doc_id,
            verify             = req.verify,
            include_sentiment  = req.include_sentiment,
            include_emotions   = req.include_emotions,
            include_price_analysis = False,
            fast_mode          = req.fast_mode,
            include_explainability = req.include_explainability,
        )

        # Risk detection (new)
        risk_result = detect_risks(req.text) if req.include_risk else None

        # Store RAG index in session for chatbot use
        if agent.rag_index and hasattr(agent.rag_index, "docs") and agent.rag_index.docs:
            session["rag_index"] = agent.rag_index

        # Combined insight
        combined = generate_combined_insight(
            sentiment = report.get("sentiment"),
            risk      = risk_result,
            emotions  = report.get("emotions", []),
            technical = None,  # no CSV yet at this stage
            summary   = report.get("summary", ""),
        )

        result = {
            **report,
            "session_id":        session_id,
            "risk":              risk_result,
        }
        if combined:
            result['combined_insight'] = combined

        session["last_analysis"] = result
        return JSONResponse(result)

    except Exception as e:
        logger.error(f"analyze error: {traceback.format_exc()}")
        raise HTTPException(500, f"Analysis failed: {e}")


# ── 2. Analyze uploaded document and optional stock CSV ────────────────────

@app.post("/analyze/file")
async def analyze_file(
    file:              Optional[UploadFile] = File(None),
    stock_file:        Optional[UploadFile] = File(None),
    text:              str        = Form(default=""),
    session_id:        str        = Form(default=""),
    include_sentiment: str        = Form(default="true"),
    include_emotions:  str        = Form(default="true"),
    include_risk:      str        = Form(default="true"),
    verify:            str        = Form(default="true"),
    fast_mode:         str        = Form(default="false"),
    include_explainability: str   = Form(default="false"),
):
    """
    Unified analysis endpoint. 
    Accepts an main document (TXT/PDF/DOCX) OR raw text via form field, 
    AND an optional stock price CSV.
    """
    if file:
        text = await _extract_text(file)
    
    if not text.strip():
        raise HTTPException(400, "No text provided for analysis (provide a file or text field)")

    session_id = session_id or str(uuid.uuid4())
    doc_id     = (file.filename if file else f"doc_{session_id[:8]}") or f"doc_{session_id[:8]}"
    session    = _get_or_create_session(session_id)

    try:
        # 1. Document Analysis
        agent = FinancialAnalysisAgent()
        report = agent.run_full_pipeline(
            text               = text,
            doc_id             = doc_id,
            verify             = verify.lower() == "true",
            include_sentiment  = include_sentiment.lower() == "true",
            include_emotions   = include_emotions.lower() == "true",
            include_price_analysis = False,
            fast_mode          = fast_mode.lower() == "true",
            include_explainability = include_explainability.lower() == "true",
        )

        # 2. Risk detection
        risk_result = detect_risks(text) if include_risk.lower() == "true" else None

        # 3. Store RAG index
        if agent.rag_index and hasattr(agent.rag_index, "docs") and agent.rag_index.docs:
            session["rag_index"] = agent.rag_index

        # 4. Optional Stock Analysis
        stock_result = None
        if stock_file:
            stock_content = await stock_file.read()
            stock_result = analyze_stock_data(stock_content)
            if not stock_result.get("success"):
                logger.warning(f"Stock analysis failed but continuing: {stock_result.get('error')}")
                stock_result = None

        # 5. Combined insight
        combined = generate_combined_insight(
            sentiment = report.get("sentiment"),
            risk      = risk_result,
            emotions  = report.get("emotions", []),
            technical = stock_result,
            summary   = report.get("summary", ""),
        )

        result = {
            **report,
            "session_id":        session_id,
            "risk":              risk_result,
            "technical_analysis": stock_result,
        }
        if combined:
            result['combined_insight'] = combined

        session["last_analysis"] = result
        return JSONResponse(result)

    except Exception as e:
        logger.error(f"Unified analyze error: {traceback.format_exc()}")
        raise HTTPException(500, f"Analysis failed: {e}")


# ── 3. Stock CSV upload & technical analysis ──────────────────────────────────

@app.post("/analyze/stock")
async def analyze_stock(
    file:       UploadFile = File(...),
    session_id: str        = Form(default=""),
):
    """
    Upload a stock price CSV and run technical analysis
    (SMA 10/20/50, RSI, MACD, Bollinger Bands).
    Also regenerates combined insight if a prior document analysis exists.
    """
    content    = await file.read()
    session_id = session_id or str(uuid.uuid4())
    session    = _get_or_create_session(session_id)

    result = analyze_stock_data(content)

    if not result.get("success"):
        raise HTTPException(400, result.get("error", "Stock analysis failed"))

    # Regenerate combined insight merging prior doc analysis + technical
    last = session.get("last_analysis")
    if last:
        combined = generate_combined_insight(
            sentiment = last.get("sentiment"),
            risk      = last.get("risk"),
            emotions  = last.get("emotions", []),
            technical = result,
            summary   = last.get("summary", ""),
        )
        result["combined_insight"] = combined

    result["session_id"] = session_id
    return JSONResponse(result)


# ── 4. Chatbot ────────────────────────────────────────────────────────────────

@app.post("/chat")
async def chat(req: ChatRequest):
    """
    Ask a question about the previously analyzed document.
    Maintains conversation memory per session.
    """
    session = _get_or_create_session(req.session_id)
    rag_index = session.get("rag_index")
    history   = session.get("chat_history", [])
    last_analysis = session.get("last_analysis", {})

    result = answer_question(
        query              = req.message,
        rag_index          = rag_index,
        conversation_history = history,
        analysis_data      = last_analysis,
    )

    # Update history
    history.append({"role": "user",      "content": req.message})
    history.append({"role": "assistant", "content": result["answer"]})
    session["chat_history"] = history[-20:]  # Keep last 20 turns

    return JSONResponse({
        **result,
        "session_id":    req.session_id,
        "history_turns": len(session["chat_history"]) // 2,
    })


@app.post("/chat/clear")
async def clear_chat(req: ClearChatRequest):
    """Clear conversation history for a session."""
    session = _get_or_create_session(req.session_id)
    session["chat_history"] = []
    return {"cleared": True, "session_id": req.session_id}


# ── 5. Export ─────────────────────────────────────────────────────────────────

@app.get("/export/{session_id}")
async def export_analysis(session_id: str, format: str = "pdf"):
    """
    Export the last analysis for the given session as PDF or CSV.
    """
    session = sessions.get(session_id)
    if not session or not session.get("last_analysis"):
        raise HTTPException(404, "No analysis found for this session. Run analysis first.")

    result = session["last_analysis"]
    import tempfile
    tmp_dir = tempfile.gettempdir()
    output_path = os.path.join(tmp_dir, f"analysis_{session_id[:12]}.{format}")

    if format == "pdf":
        ok = generate_pdf_report(result, output_path)
        if ok:
            return FileResponse(output_path, media_type="application/pdf",
                                filename=f"financial_analysis.pdf")
    elif format == "csv":
        ok = generate_csv_report(result, output_path)
        if ok:
            return FileResponse(output_path, media_type="text/csv",
                                filename=f"financial_analysis.csv")
    else:
        raise HTTPException(400, f"Unsupported format: {format}. Use 'pdf' or 'csv'.")

    raise HTTPException(500, "Export generation failed.")


# ── 5. Sample texts ───────────────────────────────────────────────────────────

@app.get("/samples")
def get_samples():
    return {
        "samples": [
            {
                "id": "tech_earnings",
                "title": "🚀 Tech Earnings Beat",
                "category": "Bullish",
                "text": (
                    "Apple Inc. reported record Q4 earnings with 15% YoY revenue growth, reaching $94.9B. "
                    "Strong iPhone 15 sales in emerging markets drove the expansion. "
                    "Gross margin improved to 46.2% from 43.3% last quarter on improved component costs. "
                    "Services revenue hit an all-time high of $23.2B, growing 22% YoY. "
                    "Management raised full-year guidance by 8%, signaling strong confidence in AI integration. "
                    "Cash reserves grew to $162B with $25B returned to shareholders via buybacks. "
                    "Analyst consensus upgraded to Overweight with a price target of $210."
                ),
            },
            {
                "id": "banking_crisis",
                "title": "⚠️ Banking Sector Risk",
                "category": "Bearish",
                "text": (
                    "Regional banks face mounting headwinds as net interest margin compression accelerates. "
                    "Three major lenders issued profit warnings this week citing declining loan demand. "
                    "Credit quality is deteriorating in the commercial real estate segment with a 340bps rise in NPLs. "
                    "There is significant doubt about the ability to continue without covenant waivers from lenders. "
                    "Deposit outflows to Treasury securities reached $48B last quarter, a 23% increase. "
                    "The SEC has opened an inquiry into accounting practices at two regional institutions. "
                    "Risk of cascading defaults in commercial lending is elevated. "
                    "Analysts downgrade sector outlook to Underweight citing recessionary pressure."
                ),
            },
            {
                "id": "clean_energy",
                "title": "🌱 Clean Energy Rally",
                "category": "Bullish",
                "text": (
                    "Renewable energy stocks surged 18% following passage of the Clean Energy Acceleration Act. "
                    "Solar and wind installations exceeded Q3 forecasts by 23%, totaling 42GW of new capacity. "
                    "Battery storage costs declined 15% year-over-year to $137/kWh, approaching grid parity. "
                    "NextEra Energy raised guidance 12%, citing strong power purchase agreement signings. "
                    "Gross margin expanded to 38% from 31% on improved module pricing and supply chain normalization. "
                    "Government ITC incentives are driving a 3x surge in residential solar financing applications. "
                    "Analysts upgrade sector to Overweight with 24-month price targets implying 35% upside."
                ),
            },
            {
                "id": "pharma_risk",
                "title": "💊 Pharma Pipeline Concern",
                "category": "Mixed",
                "text": (
                    "Pfizer's Phase 3 trial for PF-07321332 missed the primary endpoint, sending shares down 14%. "
                    "The company reported a net loss of $2.1B in Q2, its third consecutive quarterly loss. "
                    "Pipeline impairment charges of $3.4B were taken following the trial failure. "
                    "However, the oncology division delivered 28% revenue growth driven by Ibrance. "
                    "Management is evaluating strategic alternatives including asset sales and partnerships. "
                    "Debt-to-equity ratio rose to 2.8x following the recent $8B acquisition of Seagen. "
                    "Uncertainty around FDA review timelines for two other pipeline candidates adds risk."
                ),
            },
        ]
    }


# ── Static files (serve frontend) ────────────────────────────────────────────
# Must be last so API routes take precedence
_FRONTEND_DIR = os.path.join(os.path.dirname(__file__), "frontend")
if os.path.isdir(_FRONTEND_DIR):
    app.mount("/", StaticFiles(directory=_FRONTEND_DIR, html=True), name="static")
else:
    logger.warning(f"Frontend directory not found at {_FRONTEND_DIR}. Static files not served.")


# ─────────────────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app:app", host="localhost", port=8000, reload=True)