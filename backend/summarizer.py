# backend/summarizer.py
import re
from transformers import pipeline
from config import SUMMARIZATION_MODEL, DEVICE, MODEL_DTYPE, MAX_SUMMARY_CHUNKS
import logging

# Check if Groq is available and configured
try:
    from config import USE_GROQ, GROQ_API_KEY
    if USE_GROQ and GROQ_API_KEY:
        from backend.groq_summarizer import summarize_text_long_groq
        USE_GROQ_SUMMARIZATION = True
        logging.info("✅ Groq API enabled for summarization (detailed 7-9 sentence summaries)")
    else:
        USE_GROQ_SUMMARIZATION = False
        logging.info("ℹ️ Groq API not configured, using Hugging Face transformers")
except (ImportError, Exception) as e:
    USE_GROQ_SUMMARIZATION = False
    logging.info(f"ℹ️ Groq not available ({e}), using transformers")

# Prefer a higher-quality summarizer; fall back to a lighter model if needed
_FALLBACK_MODEL = "sshleifer/distilbart-cnn-12-6"

import threading

# Lazy load the summarizer
_summarizer = None
_sum_lock = threading.Lock()

def _split_sentences(text: str):
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+", text.strip()) if s.strip()]

def _enforce_sentence_count(summary: str, source_text: str, min_sent: int = 7, max_sent: int = 9) -> str:
    sentences = _split_sentences(summary)
    if len(sentences) >= min_sent:
        return ' '.join(sentences[:max_sent])

    source_sentences = _split_sentences(source_text)
    existing = set(s.lower() for s in sentences)
    for s in source_sentences:
        if len(sentences) >= min_sent:
            break
        if s.lower() in existing:
            continue
        sentences.append(s)
        existing.add(s.lower())

    return ' '.join(sentences[:max_sent])

def _get_summarizer():
    """Lazy load summarizer pipeline (cached after first use)"""
    global _summarizer
    if _summarizer is None:
        with _sum_lock:
            if _summarizer is None:
                try:
                    # Explicitly force CPU and disable low_cpu_mem_usage to prevent meta-tensor errors
                    _summarizer = pipeline(
                        "summarization", 
                        model=SUMMARIZATION_MODEL, 
                        device="cpu", # Force string 'cpu'
                        model_kwargs={"low_cpu_mem_usage": False, "device_map": None}
                    )
                    logging.info("Loaded summarizer on CPU (forced)")
                except Exception as e:
                    logging.warning(f"Failed to load {SUMMARIZATION_MODEL}: {e}. Falling back to {_FALLBACK_MODEL}.")
                    _summarizer = pipeline(
                        "summarization", 
                        model=_FALLBACK_MODEL, 
                    )
    return _summarizer

def summarize_text_long(text: str, max_length: int = 120, min_length: int = 40) -> str:
    """
    Generate high-quality abstractive summary.
    
    Uses Groq API (Llama 3.1 70B) for detailed 7-9 sentence summaries when available.
    Falls back to transformer-based summarization (BART) if Groq fails or is unavailable.
    
    Args:
        text: Input text to summarize
        max_length: Maximum summary length (tokens) - used for transformer fallback
        min_length: Minimum summary length (tokens) - used for transformer fallback
    
    Returns:
        Concise abstractive summary (7-9 sentences with Groq, shorter with transformers)
    """
    
    # Try Groq first if available (detailed 7-9 sentence summary)
    if USE_GROQ_SUMMARIZATION:
        try:
            logging.info("🚀 Using Groq API for detailed 7-9 sentence summarization...")
            summary = summarize_text_long_groq(text)
            logging.info(f"✅ Groq summary generated: {len(summary)} chars, {len(summary.split('.'))} sentences")
            return _enforce_sentence_count(summary, text)
        except Exception as e:
            logging.error(f"❌ Groq summarization failed: {type(e).__name__}: {e}")
            import traceback
            logging.error(f"Traceback: {traceback.format_exc()}")
            # Continue to transformer-based summarization below
    else:
        logging.info("ℹ️ Groq not enabled, using transformer summarization")
    
    # Transformer-based summarization (original implementation)
    from backend.ingest import chunk_text
    
    # For short documents, summarize directly
    if len(text.split()) < 150:
        try:
            summarizer = _get_summarizer()
            out = summarizer(text, max_length=max_length, min_length=min_length, truncation=True)
            return _enforce_sentence_count(out[0]['summary_text'], text)
        except Exception as e:
            logging.error(f"Summarization failed: {e}")
            return text[:max_length * 4]
    
    # Hierarchical chunking: Use semantic boundaries with controlled overlap
    # Use fewer, larger chunks for faster processing
    chunks = chunk_text(text, max_tokens=800, overlap=100)
    total_chunks = len(chunks)
    
    # Adaptive chunk limit based on document length and processing budget
    def _adaptive_chunk_limit(total_chunks: int, max_chunks_config: int = MAX_SUMMARY_CHUNKS) -> int:
        """Calculate optimal chunk count based on document size"""
        if total_chunks <= 5:
            return total_chunks
        elif total_chunks <= 20:
            return min(10, max_chunks_config)
        else:
            # For very long documents, use configured max
            return min(15, max_chunks_config)
    
    chunk_limit = _adaptive_chunk_limit(len(chunks))
    chunks = chunks[:chunk_limit]
    logging.info(f"Processing {len(chunks)} of {total_chunks} total chunks")
    
    # Stage 1: Summarize individual chunks
    summarizer = _get_summarizer()
    chunk_summaries = []
    for i, chunk in enumerate(chunks):
        try:
            out = summarizer(
                chunk["text"],
                max_length=max_length,
                min_length=min(30, min_length),
                truncation=True,
                do_sample=False  # Deterministic output
            )
            chunk_summaries.append(out[0]['summary_text'])
        except Exception as e:
            logging.warning(f"Chunk {i} summarization failed: {e}")
            chunk_summaries.append(chunk["text"][:max_length * 4])
    
    # Early exit for short chunk summaries
    if len(chunk_summaries) <= 2:
        return _enforce_sentence_count(' '.join(chunk_summaries), text)
    
    # Stage 2: Aggregate chunk summaries into final summary
    # Concatenate with explicit separators for clarity
    aggregate = ' '.join(chunk_summaries)
    
    try:
        final = summarizer(
            aggregate,
            max_length=140,
            min_length=50,
            truncation=True,
            do_sample=False
        )
        return _enforce_sentence_count(final[0]['summary_text'], text)
    except Exception as e:
        logging.error(f"Final summarization failed: {e}")
        # Fallback: return top chunk summary
        fallback = chunk_summaries[0] if chunk_summaries else text[:140 * 4]
        return _enforce_sentence_count(fallback, text)
