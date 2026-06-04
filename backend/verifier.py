# backend/verifier.py
"""
Hallucination detection and verification module.
Model-first verifier with NLP-only fallback (hosted HF -> local NLI).
"""
import time
from transformers import pipeline
from config import (
    ENABLE_MODELIZED_VERIFIER,
    ENTAILMENT_THRESHOLD,
    ENTAILMENT_WEIGHT,
    NLI_MODEL,
    VERIFIER_SEMANTIC_THRESHOLD,
    VERIFIER_TOP_K_CANDIDATES,
)
import nltk
import numpy as np
import logging
from backend.hf_inference import get_hf_service

logger = logging.getLogger(__name__)

nltk.download('punkt', quiet=True)
import threading
from nltk.tokenize import sent_tokenize

# Lazy-load NLI model for semantic entailment checking
_nli_pipeline = None
_nli_lock = threading.Lock()

def _get_nli_pipeline():
    global _nli_pipeline
    if _nli_pipeline is None:
        with _nli_lock:
            if _nli_pipeline is None:
                try:
                    _nli_pipeline = pipeline(
                        "text-classification",
                        model=NLI_MODEL,
                        device="cpu", # Force string 'cpu'
                        model_kwargs={"low_cpu_mem_usage": False, "device_map": None}
                    )
                    logging.info("Loaded NLI verifier on CPU (forced)")
                except Exception as e:
                    logging.error(f"Failed to load NLI model {NLI_MODEL}: {e}")
                    _nli_pipeline = None
    return _nli_pipeline

# LRU Cache for expensive NLI computations (store last 1000 premise-hypothesis pairs)
from functools import lru_cache
@lru_cache(maxsize=1000)
def _cached_nli_call(premise: str, hypothesis: str) -> str:
    """Cached wrapper for NLI inference to avoid redundant model calls."""
    nli = _get_nli_pipeline()
    if nli is None:
        return "error:0.0"
    try:
        out = nli(premise, hypothesis, truncation=True)
        if out:
            for r in out:
                label = r['label'].lower()
                score = r['score']
                if 'entail' in label:
                    return f"entail:{score:.4f}"
        return "none:0.0"
    except Exception:
        return "error:0.0"

class VerificationReport:
    """Encapsulates verification results."""
    def __init__(self, support_ratio, details, signal):
        self.support_ratio = support_ratio
        self.details = details
        self.signal = signal  # 'HIGH', 'MEDIUM', 'LOW', 'CAUTION'
        
    def __repr__(self):
        return f"VerificationReport(ratio={self.support_ratio:.2%}, signal={self.signal})"

def compute_semantic_entailment(premise: str, hypothesis: str) -> float:
    """
    Compute semantic entailment score using NLI (cached for performance).
    Returns score in [0, 1] where higher = more entailment.
    Uses LRU cache to avoid redundant inference calls.
    """
    cached_result = _cached_nli_call(premise, hypothesis)
    if ':' in cached_result:
        label, score_str = cached_result.split(':')
        if label == 'entail':
            return float(score_str)
    return 0.0

def sentence_level_support_check(
    answer: str,
    retrieved_docs: list,
    entailment_threshold: float = ENTAILMENT_THRESHOLD,
    entailment_weight: float = ENTAILMENT_WEIGHT,
    lexical_weight: float = 0.0,
) -> VerificationReport:
    """
    Verify answer claims against retrieved documents.
    Uses NLP-only path with hosted/local model failover.
    
    Args:
        answer: Generated answer to verify
        retrieved_docs: List of dicts with 'text' key (from RAG)
        entailment_threshold: Threshold for NLI entailment
        entailment_weight: Weight for semantic signal
        lexical_weight: Reserved for compatibility; unused in NLP-only mode.
        
    Returns:
        VerificationReport with support_ratio and detailed breakdowns
    """
    started = time.perf_counter()
    sents = sent_tokenize(answer)
    support = []
    doc_texts = [d.get('text', '') for d in retrieved_docs]

    model_attempted = False
    model_succeeded = 0
    fallback_count = 0
    fallback_reason = None

    hf = get_hf_service()
    use_modelized = ENABLE_MODELIZED_VERIFIER and bool(getattr(hf, 'enabled', False))
    
    for s in sents:
        s = s.strip()
        if not s:
            continue
            
        # Semantic entailment check (local fallback path)
        best_entailment_score = 0.0
        best_entailment_doc = None
        lexical_score = 0.0
        semantic_similarity = 0.0
        model_source = "local_nli"
        sentence_fallback_reason = None

        if use_modelized and doc_texts:
            model_attempted = True
            try:
                ranked = hf.rank_by_similarity(s, doc_texts, top_k=max(1, VERIFIER_TOP_K_CANDIDATES))
                if ranked is not None and ranked:
                    semantic_similarity = float(ranked[0][1])
                    entailment_source = "hf_hosted"
                    for doc_idx, _ in ranked:
                        entail_out = hf.score_entailment_with_source(doc_texts[doc_idx], s)
                        if entail_out is None:
                            continue
                        entail = float(entail_out.get("score", 0.0))
                        entailment_source = str(entail_out.get("source", entailment_source))
                        if entail > best_entailment_score:
                            best_entailment_score = float(entail)
                            best_entailment_doc = int(doc_idx)
                    model_source = entailment_source
                    model_succeeded += 1
                else:
                    sentence_fallback_reason = "embedding_ranking_unavailable"
            except Exception as e:
                sentence_fallback_reason = f"hf_error:{type(e).__name__}"

        if model_source != "hf_hosted":
            fallback_count += 1
            if sentence_fallback_reason:
                fallback_reason = sentence_fallback_reason

            # Local NLP fallback: NLI model only (no lexical heuristics).
            for i, doc in enumerate(retrieved_docs):
                score = compute_semantic_entailment(doc['text'], s)
                if score > best_entailment_score:
                    best_entailment_score = score
                    best_entailment_doc = i

        if model_source == "hf_hosted":
            composite_score = (entailment_weight * best_entailment_score) + (lexical_weight * semantic_similarity)
            is_supported = (
                best_entailment_score >= entailment_threshold
                or semantic_similarity >= VERIFIER_SEMANTIC_THRESHOLD
            )
        else:
            composite_score = entailment_weight * best_entailment_score
            is_supported = best_entailment_score >= entailment_threshold

        evidence_doc = None
        if best_entailment_doc is not None:
            evidence_doc = retrieved_docs[best_entailment_doc]
        
        support.append({
            'sentence': s,
            'supported': is_supported,
            'composite_score': float(composite_score),
            'entailment_score': float(best_entailment_score),
            'lexical_score': float(lexical_score),
            'semantic_similarity': float(semantic_similarity),
            'model_source': model_source,
            'fallback_reason': sentence_fallback_reason,
            'evidence': evidence_doc,
        })
    
    # Overall metrics
    supported_count = sum(1 for s in support if s['supported'])
    support_ratio = supported_count / max(1, len(support))
    
    # Determine trust signal
    if support_ratio >= 0.8:
        signal = 'HIGH'
    elif support_ratio >= 0.6:
        signal = 'MEDIUM'
    elif support_ratio >= 0.4:
        signal = 'LOW'
    else:
        signal = 'CAUTION'
    
    elapsed_ms = int((time.perf_counter() - started) * 1000)
    logger.info(
        "Verifier completed: sentences=%d supported=%d ratio=%.3f signal=%s model_attempted=%s model_succeeded=%d fallback_count=%d latency_ms=%d fallback_reason=%s",
        len(support),
        supported_count,
        support_ratio,
        signal,
        model_attempted,
        model_succeeded,
        fallback_count,
        elapsed_ms,
        fallback_reason,
    )

    return VerificationReport(
        support_ratio=support_ratio,
        details=support,
        signal=signal
    )
