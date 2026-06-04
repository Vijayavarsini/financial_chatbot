# backend/chat_engine.py
"""
Chatbot engine using RAG + Groq for document-grounded Q&A.
Maintains conversation memory across turns.
Uses query-specific RAG retrieval and answer verification to prevent
returning the same generic response for every question.
"""

import logging
import re
from typing import List, Dict, Optional
from backend.hf_inference import get_hf_service
from config import ENABLE_MODELIZED_CHAT_RANKING

logger = logging.getLogger(__name__)


def _get_groq_client():
    """Lazy-load Groq client."""
    from groq import Groq
    from config import GROQ_API_KEY, GROQ_MODEL
    if not GROQ_API_KEY:
        raise ValueError("GROQ_API_KEY not set in environment")
    return Groq(api_key=GROQ_API_KEY), GROQ_MODEL


def build_rag_context(query: str, rag_index, k: int = 5) -> List[Dict]:
    """Retrieve top-k relevant chunks for the query."""
    if rag_index is None:
        return []
    try:
        chunks = rag_index.query(query, k=k)
        return chunks
    except Exception as e:
        logger.error(f"RAG retrieval failed: {e}")
        return []


def _score_chunk_relevance(query: str, chunk_text: str) -> float:
    """
    Score how relevant a chunk is to the query using keyword overlap.
    Returns a 0-1 relevance score.
    """
    query_words = set(re.findall(r'\b\w{3,}\b', query.lower()))
    chunk_words = set(re.findall(r'\b\w{3,}\b', chunk_text.lower()))
    if not query_words:
        return 0.0
    overlap = query_words & chunk_words
    return len(overlap) / len(query_words)


def _build_fallback_answer(query: str, chunks: List[Dict]) -> str:
    """
    Build a fallback answer from the most query-relevant chunks
    when the LLM is unavailable. Instead of blindly returning chunks[0],
    select and combine the chunks most relevant to the question.
    """
    if not chunks:
        return "I'm unable to answer right now. Please ensure a document has been analyzed."

    # Score each chunk for relevance to the query.
    scored = []
    if ENABLE_MODELIZED_CHAT_RANKING:
        try:
            hf = get_hf_service()
            texts = [c.get('text', '') for c in chunks]
            ranked = hf.rank_by_similarity(query, texts, top_k=min(len(texts), 8))
            if ranked is not None:
                idx_to_score = {idx: score for idx, score in ranked}
                for idx, text in enumerate(texts):
                    scored.append((float(idx_to_score.get(idx, 0.0)), text))
        except Exception as e:
            logger.warning("Modelized chat ranking unavailable; falling back to lexical overlap: %s", e)

    if not scored:
        for c in chunks:
            text = c.get('text', '')
            score = _score_chunk_relevance(query, text)
            scored.append((score, text))

    # Sort by relevance descending
    scored.sort(key=lambda x: x[0], reverse=True)

    # Use the most relevant chunk(s)
    best_score, best_text = scored[0]

    if best_score > 0.0:
        # Trim to a reasonable length
        answer = best_text[:500]
        return f"Based on the document: {answer}{'...' if len(best_text) > 500 else ''}"
    else:
        # If no keyword overlap at all, combine top chunks
        combined = " ".join(text[:200] for _, text in scored[:2])
        return f"Based on the document: {combined}..."


def _verify_answer_relevance(query: str, answer: str) -> bool:
    """
    Basic verification that the answer is relevant to the query.
    Checks that at least some query keywords appear in the answer.
    """
    query_words = set(re.findall(r'\b\w{4,}\b', query.lower()))
    answer_words = set(re.findall(r'\b\w{4,}\b', answer.lower()))

    if not query_words:
        return True  # Can't verify if query has no meaningful words

    overlap = query_words & answer_words
    # At least 1 query keyword should appear in the answer
    return len(overlap) >= 1


def answer_question(
    query: str,
    rag_index,
    conversation_history: List[Dict],
    k_chunks: int = 5,
    analysis_data: Optional[Dict] = None
) -> Dict:
    """
    Answer a user question grounded in the uploaded document via RAG.

    Pipeline:
    1. Retrieve relevant chunks using RAG (semantic similarity to the QUERY)
    2. Build a context-aware prompt with those chunks
    3. Call Groq LLM for a grounded answer
    4. Verify the answer is relevant to the question
    5. Fall back to chunk-based answer if LLM fails

    Args:
        query: User's question
        rag_index: Built SimpleFaissIndex
        conversation_history: List of {"role": "user"|"assistant", "content": str}
        k_chunks: Number of RAG chunks to retrieve

    Returns:
        {
          "answer": str,
          "sources": [{"text": str, "chunk_id": str, "position": int}, ...],
          "grounded": bool
        }
    """
    logger.info(f"Chat query received: '{query}'")

    # Step 1: Retrieve relevant context using the USER'S QUERY (not a generic string)
    chunks = build_rag_context(query, rag_index, k=k_chunks)
    logger.info(f"RAG retrieved {len(chunks)} chunks for query: '{query[:60]}...'")

    # Log retrieved chunk previews for debugging
    for i, c in enumerate(chunks[:3]):
        preview = c.get('text', '')[:80]
        logger.info(f"  Chunk {i}: {preview}...")

    context_text = "\n\n".join(
        [f"[Excerpt {i+1}]: {c['text']}" for i, c in enumerate(chunks)]
    ) if chunks else ""

    grounded = bool(chunks)

    # Prepare structured data context
    structured_data_text = ""
    if analysis_data:
        import json
        filtered_data = {}
        if analysis_data.get('sentiment'):
            filtered_data['sentiment'] = analysis_data['sentiment']
        if analysis_data.get('emotions'):
            filtered_data['emotions'] = analysis_data['emotions']
        if analysis_data.get('technical_analysis') and analysis_data['technical_analysis'].get('success'):
            extracted = analysis_data['technical_analysis']
            filtered_data['technical_indicators'] = {
                'latest_close': extracted.get('latest_close'),
                'sma_10': extracted.get('sma_10'),
                'sma_50': extracted.get('sma_50'),
                'rsi_14': extracted.get('rsi_14'),
                'macd': extracted.get('macd'),
                'macd_signal': extracted.get('macd_signal'),
                'ret_1d': extracted.get('ret_1d'),
            }
        
        if filtered_data:
            structured_data_text = f"STRUCTURED MARKET & TECHNICAL DATA:\n{json.dumps(filtered_data, indent=2)}\n\n"

    # Step 2: Build messages for Groq with explicit grounding and hybrid reasoning instructions
    system_prompt = (
        "You are an advanced Financial Research Copilot AI.\n\n"
        "Your goal is to provide accurate, analytical, and professional answers using BOTH:\n"
        "1. Retrieved document context (RAG)\n"
        "2. Provided structured data (market data, indicators, metrics)\n\n"
        "### 🔴 CRITICAL RULES (VERY IMPORTANT)\n"
        "1. NEVER say 'I could not find this information in the document' UNLESS the question is completely unrelated to BOTH the document and the provided data.\n"
        "2. If the answer is NOT explicitly in the document BUT can be inferred from technical indicators (SMA, RSI, MACD, Bollinger Bands) or financial metrics, YOU MUST perform reasoning and generate the answer.\n"
        "3. Always prioritize HYBRID REASONING = (Document Context + Data Analysis).\n\n"
        "### 📊 TECHNICAL ANALYSIS RULE\n"
        "If the question involves stock trends, signals, or timing, interpret indicators:\n"
        "- RSI < 30 → Oversold → Possible bounce\n"
        "- RSI > 70 → Overbought → Possible correction\n"
        "- Price < SMA → Bearish\n"
        "- MACD negative → Weak momentum\n"
        "- Price near lower Bollinger Band → Support zone\n"
        "Then give: Trend (bullish/bearish/neutral), Signal (buy/hold/sell), and Short explanation.\n\n"
        "### 📈 FUNDAMENTAL ANALYSIS RULE\n"
        "If the question involves company performance, use available metrics to give: Financial strength, Growth outlook, Key drivers.\n\n"
        "### ⚠️ FALLBACK RULE (IMPORTANT)\n"
        "If the document does NOT contain the answer, DO NOT say 'not found'. Instead say: 'The document does not explicitly mention this, but based on the available data...' then provide a reasoned answer.\n\n"
        "### 🧠 ANSWER STYLE\n"
        "- Be professional and concise. Use bullet points for analysis.\n"
        "- Always include a clear conclusion.\n"
        "- Sound like a financial analyst, NOT a generic chatbot.\n\n"
        f"DOCUMENT EXCERPTS (RAG):\n{context_text if context_text else 'No document chunks provided.'}\n\n"
        f"{structured_data_text}"
    )

    messages = [{"role": "system", "content": system_prompt}]

    # Add conversation history (last 6 turns to stay within context)
    for turn in conversation_history[-6:]:
        messages.append({"role": turn["role"], "content": turn["content"]})

    # Add current query
    messages.append({"role": "user", "content": query})

    answer = None
    llm_succeeded = False

    # Step 3: Call Groq LLM
    try:
        client, model = _get_groq_client()
        logger.info(f"Calling Groq LLM (model={model}) for chat response...")
        response = client.chat.completions.create(
            model=model,
            messages=messages,
            temperature=0.1,
            max_tokens=800,
            stream=False,
        )
        answer = response.choices[0].message.content.strip()
        llm_succeeded = True
        logger.info(f"Groq response received: {len(answer)} chars")
        logger.info(f"  Preview: {answer[:120]}...")
    except Exception as e:
        logger.error(f"Groq chat failed: {type(e).__name__}: {e}")
        import traceback
        logger.error(f"Traceback: {traceback.format_exc()}")

    # Step 4: Verify answer relevance (only for LLM answers)
    if llm_succeeded and answer:
        is_relevant = _verify_answer_relevance(query, answer)
        if not is_relevant:
            logger.warning(f"Answer verification FAILED — answer may not address the query. "
                          f"Query: '{query[:60]}', Answer preview: '{answer[:80]}'")
            # Don't discard, but log the issue — the LLM might use different wording

    # Step 5: Fallback if LLM failed
    if not llm_succeeded or not answer:
        logger.warning("Using fallback answer from RAG chunks (LLM unavailable)")
        answer = _build_fallback_answer(query, chunks)

    # Build sources from retrieved chunks
    sources = [
        {
            "text": c["text"][:250] + ("..." if len(c["text"]) > 250 else ""),
            "chunk_id": c.get("id", ""),
            "position": c.get("position", 0),
        }
        for c in chunks[:3]
    ]

    return {
        "answer": answer,
        "sources": sources,
        "grounded": grounded,
    }