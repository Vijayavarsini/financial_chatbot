# backend/groq_summarizer.py
"""
Groq API-based summarization for detailed financial analysis
Uses Groq's fast inference with Llama 3.1 or Mixtral models
"""

from groq import Groq
import logging
from typing import Optional
from config import (
    GROQ_API_KEY, 
    GROQ_MODEL, 
    GROQ_SUMMARY_MIN_SENTENCES,
    GROQ_SUMMARY_MAX_SENTENCES,
    GROQ_MAX_TOKENS
)

logger = logging.getLogger(__name__)

# Lazy loading
_groq_client = None

def _get_groq_client():
    """Lazy load Groq client"""
    global _groq_client
    if _groq_client is None:
        if not GROQ_API_KEY:
            raise ValueError("GROQ_API_KEY not found in environment variables")
        _groq_client = Groq(api_key=GROQ_API_KEY)
        logger.info(f"✅ Initialized Groq client with model: {GROQ_MODEL}")
    return _groq_client

def summarize_with_groq(
    text: str, 
    min_sentences: int = GROQ_SUMMARY_MIN_SENTENCES, 
    max_sentences: int = GROQ_SUMMARY_MAX_SENTENCES,
    model: str = GROQ_MODEL,
    retry_count: int = 0
) -> str:
    """
    Generate detailed financial summary using Groq API
    
    Args:
        text: Input document text
        min_sentences: Minimum sentences in summary (default: 7)
        max_sentences: Maximum sentences in summary (default: 9)
        model: Groq model to use
        
    Returns:
        Detailed summary string (7-9 sentences)
    """
    try:
        logger.info(f"🔍 Groq summarization starting...")
        logger.info(f"📝 Input text length: {len(text):,} chars")
        logger.info(f"🎯 Target: {min_sentences}-{max_sentences} sentences")
        
        client = _get_groq_client()
        
        # Truncate if too long (Groq models have token limits)
        # Llama 3.1 70B has 131k context, we use 50k chars (~12.5k tokens) for good context
        max_chars = 50000  # ~12.5k tokens, well within Llama 3.1's 131k limit
        if len(text) > max_chars:
            logger.info(f"Truncating text from {len(text):,} to {max_chars:,} chars for Groq")
            text = text[:max_chars]
        
        # Financial-specific prompt for detailed analysis with strict sentence count
        prompt = f"""You are a professional financial analyst specializing in detailed document analysis.

⚠️ CRITICAL REQUIREMENTS - STRICTLY ENFORCE:
1. Write EXACTLY {min_sentences} complete sentences (not more, not less)
2. Start each sentence with its number: "1. ", "2. ", "3. ", etc.
3. Every sentence must contain specific financial data (numbers, percentages, metrics, figures)
4. Each sentence must be substantive and logically complete
5. Mandatory topics: revenue/earnings trends, profitability, risks, market position, strategic priorities
6. Use professional financial terminology and analytical tone
7. VERIFY YOUR OUTPUT: Count your sentences before responding. If not exactly {min_sentences}-{max_sentences}, recount and adjust.

Document to analyze:
{text}

Executive Summary (output EXACTLY {min_sentences} numbered sentences, each containing financial data):
1. """

        logger.info(f"Requesting {min_sentences}-{max_sentences} sentence summary from Groq ({model})...")
        
        response = client.chat.completions.create(
            model=model,
            messages=[
                {
                    "role": "system",
                    "content": "You are a professional financial analyst providing detailed, fact-based executive summaries of financial documents. You MUST follow all numbered requirements exactly, especially sentence count."
                },
                {
                    "role": "user",
                    "content": prompt
                }
            ],
            temperature=0.2,  # Very low temperature for strict adherence to instructions
            max_tokens=GROQ_MAX_TOKENS,   # Allow longer summaries
            top_p=0.85,  # Slightly lower for more deterministic output
            stream=False
        )
        
        summary = response.choices[0].message.content.strip()
        
        # Remove numbering if present (1., 2., 3., etc.)
        import re
        summary = re.sub(r'^\d+\.\s*', '', summary, flags=re.MULTILINE)
        summary = ' '.join(line.strip() for line in summary.split('\n') if line.strip())
        
        # Count sentences - count periods followed by space or end
        import re as regex_module
        sentence_count = len(regex_module.split(r'(?<=[.!?])\s+', summary.strip()))
        if sentence_count == 1 and '.' not in summary:
            sentence_count = 1
        elif sentence_count == 0:
            sentence_count = len([s for s in summary.split('.') if s.strip()])
        
        logger.info(f"✅ Groq response: {sentence_count} sentences, {len(summary)} chars")
        logger.info(f"📄 Preview: {summary[:150]}...")
        
        # Validate sentence count and retry if insufficient
        if sentence_count < min_sentences and retry_count < 2:
            logger.warning(f"⚠️  Only {sentence_count} sentences (need {min_sentences}-{max_sentences}). Retrying...")
            return summarize_with_groq(text, min_sentences, max_sentences, model, retry_count + 1)
        
        if sentence_count < min_sentences:
            logger.error(f"❌ Failed to generate {min_sentences}-{max_sentences} sentences after retries. Got {sentence_count}.")
        
        return summary
        
    except Exception as e:
        logger.error(f"❌ Groq summarization failed: {e}")
        raise  # Re-raise to trigger fallback in caller

def summarize_text_long_groq(text: str) -> str:
    """
    Wrapper function compatible with existing summarizer interface.
    Generates 7-9 sentence detailed summary using Groq.
    
    Args:
        text: Input document text
        
    Returns:
        Detailed executive summary (7-9 sentences)
    """
    return summarize_with_groq(
        text, 
        min_sentences=GROQ_SUMMARY_MIN_SENTENCES, 
        max_sentences=GROQ_SUMMARY_MAX_SENTENCES
    )
