from transformers import pipeline
from config import (
    SENTIMENT_MODEL,
    EMOTION_MODEL,
    DEVICE,
    MODEL_DTYPE,
    MAX_EMOTION_CHUNKS,
    ENABLE_SENTIMENT_EXPLAINABILITY,
    SENTIMENT_EXPLAINABILITY_MAX_WORDS,
    SENTIMENT_EXPLAINABILITY_NUM_SAMPLES,
    SENTIMENT_EXPLAINABILITY_MAX_CHARS,
    SENTIMENT_EXPLAINABILITY_CACHE_SIZE,
)
import logging
import hashlib
import re
import importlib
from collections import OrderedDict

import threading

def _load_lime_explainer_class():
    try:
        module = importlib.import_module("lime.lime_text")
        return getattr(module, "LimeTextExplainer", None)
    except Exception:  # pragma: no cover - optional dependency
        return None

# Lazy loading: only load models when first used
_sentiment_pipe = None
_emotion_pipe = None
_pipe_lock = threading.Lock()
_explanation_lock = threading.Lock()
_explanation_cache = OrderedDict()

_SENTIMENT_CLASS_ORDER = ["negative", "neutral", "positive"]


def _normalized_word(token: str) -> str:
    return re.sub(r"[^a-z0-9']+", "", (token or "").lower()).strip()


def _prune_explanation_cache() -> None:
    while len(_explanation_cache) > SENTIMENT_EXPLAINABILITY_CACHE_SIZE:
        _explanation_cache.popitem(last=False)


def _predict_sentiment_proba(texts):
    """Return probabilities in fixed class order: negative, neutral, positive."""
    sentiment_pipe = _get_sentiment_pipe()
    outputs = sentiment_pipe(list(texts), top_k=None, truncation=True)

    probs = []
    for item in outputs:
        # HF pipeline can return list[dict] or nested list variants by version.
        row = item[0] if item and isinstance(item, list) and item and isinstance(item[0], list) else item
        if isinstance(row, dict):
            row = [row]
        label_to_score = {}
        for pred in row:
            norm_label = _normalize_sentiment_label(pred.get("label", "neutral"))
            label_to_score[norm_label] = float(pred.get("score", 0.0))
        probs.append([label_to_score.get(cls, 0.0) for cls in _SENTIMENT_CLASS_ORDER])
    return probs


def _build_word_attribution(text: str):
    lime_explainer_cls = _load_lime_explainer_class()
    if lime_explainer_cls is None:
        return []

    cleaned = (text or "")[:SENTIMENT_EXPLAINABILITY_MAX_CHARS]
    if not cleaned.strip():
        return []

    cache_key = hashlib.sha1(cleaned.encode("utf-8", errors="ignore")).hexdigest()
    with _explanation_lock:
        cached = _explanation_cache.get(cache_key)
        if cached is not None:
            _explanation_cache.move_to_end(cache_key)
            return cached

    explainer = lime_explainer_cls(class_names=_SENTIMENT_CLASS_ORDER, random_state=42)

    probs = _predict_sentiment_proba([cleaned])
    best_idx = max(range(len(_SENTIMENT_CLASS_ORDER)), key=lambda i: probs[0][i])

    explanation = explainer.explain_instance(
        cleaned,
        _predict_sentiment_proba,
        labels=[best_idx],
        num_features=SENTIMENT_EXPLAINABILITY_MAX_WORDS,
        num_samples=SENTIMENT_EXPLAINABILITY_NUM_SAMPLES,
    )

    contrib_pairs = explanation.as_list(label=best_idx)
    merged = {}
    for token, weight in contrib_pairs:
        norm = _normalized_word(token)
        if not norm:
            continue
        merged[norm] = merged.get(norm, 0.0) + float(weight)

    if not merged:
        return []

    max_abs = max(abs(v) for v in merged.values()) or 1.0
    items = []
    for word, raw in merged.items():
        norm_score = max(-1.0, min(1.0, raw / max_abs))
        items.append(
            {
                "word": word,
                "score": norm_score,
                "polarity": "positive" if norm_score > 0 else "negative" if norm_score < 0 else "neutral",
            }
        )

    # Highest magnitude first for easier frontend use and debugging.
    items.sort(key=lambda x: abs(x["score"]), reverse=True)
    items = items[:SENTIMENT_EXPLAINABILITY_MAX_WORDS]

    with _explanation_lock:
        _explanation_cache[cache_key] = items
        _prune_explanation_cache()
    return items


def _normalize_sentiment_label(label: str) -> str:
    label_upper = (label or '').upper()
    label_map = {
        'LABEL_0': 'negative',
        'LABEL_1': 'neutral',
        'LABEL_2': 'positive',
        'NEGATIVE': 'negative',
        'NEUTRAL': 'neutral',
        'POSITIVE': 'positive'
    }
    return label_map.get(label_upper, label.lower() if label else 'neutral')

def _get_sentiment_pipe():
    """Lazy load sentiment pipeline (cached after first use)"""
    global _sentiment_pipe
    if _sentiment_pipe is None:
        with _pipe_lock:
            if _sentiment_pipe is None:
                # Explicitly force CPU and disable low_cpu_mem_usage to prevent meta-tensor errors
                _sentiment_pipe = pipeline(
                    "sentiment-analysis", 
                    model=SENTIMENT_MODEL, 
                    device="cpu", # Force string 'cpu'
                    model_kwargs={"low_cpu_mem_usage": False, "device_map": None}
                )
                logging.info("Loaded sentiment analyzer on CPU (forced)")
    return _sentiment_pipe

def _get_emotion_pipe():
    """Lazy load emotion pipeline (cached after first use)"""
    global _emotion_pipe
    if _emotion_pipe is None:
        with _pipe_lock:
            if _emotion_pipe is None:
                # Explicitly force CPU and disable low_cpu_mem_usage to prevent meta-tensor errors
                _emotion_pipe = pipeline(
                    "text-classification", 
                    model=EMOTION_MODEL, 
                    top_k=None, 
                    device="cpu",
                    model_kwargs={"low_cpu_mem_usage": False, "device_map": None}
                )
                logging.info("Loaded emotion analyzer on CPU (forced)")
    return _emotion_pipe

def get_sentiment(text: str, explain: bool = False):
    """
    Extract sentiment from text (sample-based for long documents).
    Truncates to first 512 chars for transformer model compatibility.
    """
    try:
        sentiment_pipe = _get_sentiment_pipe()
        sample = (text or "")[:SENTIMENT_EXPLAINABILITY_MAX_CHARS]
        result = sentiment_pipe(sample)[0]
        result['label'] = _normalize_sentiment_label(result.get('label'))
        if explain and ENABLE_SENTIMENT_EXPLAINABILITY:
            try:
                result['word_attribution'] = _build_word_attribution(sample)
            except Exception as expl_err:
                logging.warning(f"Word attribution skipped: {expl_err}")
                result['word_attribution'] = []
        return result
    except Exception as e:
        logging.error(f"Sentiment analysis failed: {e}")
        fallback = {'label': 'NEUTRAL', 'score': 0.5}
        if explain:
            fallback['word_attribution'] = []
        return fallback


def get_emotions(text: str):
    """
    Extract emotions from full document via hierarchical chunking.
    Aggregates emotion scores across chunks for comprehensive emotion detection.
    
    Instead of truncating to 512 chars, this analyzes multiple chunks and
    returns aggregated emotion scores weighted by relevance.
    
    Returns:
        List of dicts with emotion labels and aggregated scores across document
    """
    try:
        emotion_pipe = _get_emotion_pipe()
        # For short texts, analyze directly
        if len(text) <= 512:
            return emotion_pipe(text[:512])
        
        # For long texts, use multi-chunk aggregation (optimized with chunk limit)
        from backend.ingest import chunk_text
        
        chunks = chunk_text(text, max_tokens=300, overlap=30)
        
        # Limit chunks analyzed for performance (configurable in config.py)
        chunks = chunks[:MAX_EMOTION_CHUNKS]
        logging.info(f"Analyzing emotions from {len(chunks)} chunks")
        
        # Collect emotions from all chunks
        all_emotions = {}
        chunk_count = 0
        
        for chunk in chunks:
            try:
                chunk_emotions = emotion_pipe(chunk['text'][:512])
                if chunk_emotions and len(chunk_emotions) > 0:
                    for emotion_dict in chunk_emotions[0]:  # emotion_pipe returns [[{emotion results}]]
                        label = emotion_dict['label']
                        score = emotion_dict['score']
                        if label not in all_emotions:
                            all_emotions[label] = []
                        all_emotions[label].append(score)
                    chunk_count += 1
            except Exception as e:
                logging.warning(f"Chunk emotion analysis failed: {e}")
                continue
        
        # Aggregate: average scores across chunks
        if not all_emotions or chunk_count == 0:
            # Fallback to direct analysis if chunking fails
            return emotion_pipe(text[:512])
        
        aggregated = [
            {
                'label': label,
                'score': sum(scores) / len(scores)  # Average across chunks
            }
            for label, scores in all_emotions.items()
        ]
        
        # Return in same format as emotion_pipe (list of list of dicts)
        return [aggregated]
    
    except Exception as e:
        logging.error(f"Emotion analysis failed: {e}")
        # Fallback: return neutral emotions
        return [[
            {'label': 'neutral', 'score': 1.0},
            {'label': 'sadness', 'score': 0.0},
            {'label': 'joy', 'score': 0.0}
        ]]
