"""
Low-latency Hugging Face inference helpers.
Model-first paths use hosted inference; deterministic logic remains as fallback.
"""

from __future__ import annotations

import hashlib
import logging
import os
import threading
import time
from collections import OrderedDict
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
from huggingface_hub import InferenceClient
from transformers import pipeline

logger = logging.getLogger(__name__)


def _cosine_similarity(a: np.ndarray, b: np.ndarray) -> float:
    denom = float(np.linalg.norm(a) * np.linalg.norm(b))
    if denom == 0.0:
        return 0.0
    return float(np.dot(a, b) / denom)


class _TTLCache:
    def __init__(self, max_size: int = 512, ttl_seconds: int = 900):
        self.max_size = max_size
        self.ttl_seconds = ttl_seconds
        self._store: OrderedDict[str, Tuple[float, Any]] = OrderedDict()
        self._lock = threading.Lock()

    def _prune(self) -> None:
        now = time.time()
        expired = [k for k, (ts, _) in self._store.items() if now - ts > self.ttl_seconds]
        for key in expired:
            self._store.pop(key, None)
        while len(self._store) > self.max_size:
            self._store.popitem(last=False)

    def get(self, key: str) -> Any:
        with self._lock:
            self._prune()
            if key not in self._store:
                return None
            ts, value = self._store[key]
            self._store.move_to_end(key)
            return value

    def set(self, key: str, value: Any) -> None:
        with self._lock:
            self._store[key] = (time.time(), value)
            self._store.move_to_end(key)
            self._prune()


class HFInferenceService:
    def __init__(self) -> None:
        self.api_key = os.getenv("HUGGINGFACE_API_KEY", "").strip()
        self.enabled = bool(self.api_key)
        self.request_timeout = float(os.getenv("HF_REQUEST_TIMEOUT_SEC", "1.4"))
        self.max_retries = int(os.getenv("HF_MAX_RETRIES", "1"))

        self.sentiment_model = os.getenv("HF_SENTIMENT_MODEL", "ProsusAI/finbert")
        self.embedding_model = os.getenv("HF_EMBEDDING_MODEL", "sentence-transformers/all-MiniLM-L6-v2")
        self.zero_shot_model = os.getenv("HF_ZERO_SHOT_MODEL", "typeform/distilbert-base-uncased-mnli")
        self.local_zero_shot_model = os.getenv("HF_LOCAL_ZERO_SHOT_MODEL", "typeform/distilbert-base-uncased-mnli")

        self._client: Optional[InferenceClient] = None
        if self.enabled:
            self._client = InferenceClient(token=self.api_key, timeout=self.request_timeout)

        self._local_zero_shot = None
        self._local_zero_shot_lock = threading.Lock()

        cache_size = int(os.getenv("HF_CACHE_SIZE", "512"))
        cache_ttl = int(os.getenv("HF_CACHE_TTL_SEC", "900"))
        self._cache = _TTLCache(max_size=cache_size, ttl_seconds=cache_ttl)

    def _get_local_zero_shot_pipeline(self):
        if self._local_zero_shot is None:
            with self._local_zero_shot_lock:
                if self._local_zero_shot is None:
                    self._local_zero_shot = pipeline(
                        "zero-shot-classification",
                        model=self.local_zero_shot_model,
                        device="cpu",
                    )
                    logger.info("Loaded local zero-shot fallback model=%s", self.local_zero_shot_model)
        return self._local_zero_shot

    def _cache_key(self, prefix: str, payload: str) -> str:
        digest = hashlib.sha1(payload.encode("utf-8", errors="ignore")).hexdigest()
        return f"{prefix}:{digest}"

    def _run_with_retry(self, fn, *args, **kwargs):
        last_err = None
        attempts = max(1, self.max_retries + 1)
        for _ in range(attempts):
            try:
                return fn(*args, **kwargs)
            except Exception as err:
                last_err = err
        raise last_err  # type: ignore[misc]

    def _normalize_embedding_response(self, payload: Any) -> np.ndarray:
        arr = np.array(payload, dtype=np.float32)
        if arr.ndim == 1:
            return arr.reshape(1, -1)
        if arr.ndim == 2:
            return arr
        if arr.ndim == 3:
            # Token-level embeddings -> mean pool over token axis.
            return arr.mean(axis=1)
        raise ValueError("Unexpected embedding payload shape")

    def embed_texts(self, texts: List[str]) -> Optional[np.ndarray]:
        if not self.enabled or not self._client or not texts:
            return None

        safe_texts = [str(t or "")[:2000] for t in texts]
        cache_key = self._cache_key("embed", "\n".join(safe_texts))
        cached = self._cache.get(cache_key)
        if cached is not None:
            return cached

        start = time.perf_counter()
        payload = self._run_with_retry(
            self._client.feature_extraction,
            safe_texts,
            model=self.embedding_model,
        )
        vectors = self._normalize_embedding_response(payload)
        self._cache.set(cache_key, vectors)
        elapsed_ms = int((time.perf_counter() - start) * 1000)
        logger.info("HF embed model=%s texts=%d latency_ms=%d", self.embedding_model, len(safe_texts), elapsed_ms)
        return vectors

    def rank_by_similarity(self, query: str, texts: List[str], top_k: int = 3) -> Optional[List[Tuple[int, float]]]:
        if not texts:
            return []
        vectors = self.embed_texts([query] + texts)
        if vectors is None or len(vectors) < 2:
            return None

        q = vectors[0]
        results: List[Tuple[int, float]] = []
        for idx, v in enumerate(vectors[1:]):
            score = _cosine_similarity(q, v)
            results.append((idx, score))
        results.sort(key=lambda x: x[1], reverse=True)
        return results[:max(1, top_k)]

    def classify_sentiment(self, text: str) -> Optional[Dict[str, Any]]:
        if not self.enabled or not self._client:
            return None
        safe_text = str(text or "")[:3000]
        cache_key = self._cache_key("sentiment", safe_text)
        cached = self._cache.get(cache_key)
        if cached is not None:
            return cached

        start = time.perf_counter()
        raw = self._run_with_retry(
            self._client.text_classification,
            safe_text,
            model=self.sentiment_model,
            top_k=None,
        )
        elapsed_ms = int((time.perf_counter() - start) * 1000)
        logger.info("HF sentiment model=%s latency_ms=%d", self.sentiment_model, elapsed_ms)

        rows = raw if isinstance(raw, list) else [raw]
        label_map = {
            "LABEL_0": "negative",
            "LABEL_1": "neutral",
            "LABEL_2": "positive",
            "NEGATIVE": "negative",
            "NEUTRAL": "neutral",
            "POSITIVE": "positive",
        }

        best_label = "neutral"
        best_score = -1.0
        for row in rows:
            label = label_map.get(str(row.get("label", "")).upper(), str(row.get("label", "neutral")).lower())
            score = float(row.get("score", 0.0))
            if score > best_score:
                best_score = score
                best_label = label

        result = {"label": best_label, "score": max(0.0, min(1.0, best_score)), "source": "hf_hosted"}
        self._cache.set(cache_key, result)
        return result

    def recommend_action(self, feature_text: str) -> Optional[Dict[str, Any]]:
        safe_text = str(feature_text or "")[:2200]
        cache_key = self._cache_key("recommend", safe_text)
        cached = self._cache.get(cache_key)
        if cached is not None:
            return cached

        labels: List[str] = []
        scores: List[float] = []

        if self.enabled and self._client:
            try:
                start = time.perf_counter()
                out = self._run_with_retry(
                    self._client.zero_shot_classification,
                    safe_text,
                    candidate_labels=["BUY", "HOLD", "SELL"],
                    model=self.zero_shot_model,
                    multi_label=False,
                )
                elapsed_ms = int((time.perf_counter() - start) * 1000)
                logger.info("HF zero-shot model=%s task=recommend latency_ms=%d", self.zero_shot_model, elapsed_ms)
                labels = [str(x).upper() for x in out.get("labels", [])]
                scores = [float(x) for x in out.get("scores", [])]
                if labels and scores:
                    best_idx = int(np.argmax(np.array(scores, dtype=np.float32)))
                    result = {
                        "recommendation": labels[best_idx],
                        "confidence": max(0.0, min(1.0, scores[best_idx])),
                        "labels": labels,
                        "scores": scores,
                        "source": "hf_hosted",
                    }
                    self._cache.set(cache_key, result)
                    return result
            except Exception as e:
                logger.warning("Hosted recommendation model failed; trying local fallback: %s", e)

        try:
            local = self._get_local_zero_shot_pipeline()
            start = time.perf_counter()
            out = local(
                safe_text,
                candidate_labels=["BUY", "HOLD", "SELL"],
                multi_label=False,
            )
            elapsed_ms = int((time.perf_counter() - start) * 1000)
            logger.info("Local zero-shot model=%s task=recommend latency_ms=%d", self.local_zero_shot_model, elapsed_ms)
            labels = [str(x).upper() for x in out.get("labels", [])]
            scores = [float(x) for x in out.get("scores", [])]
            if not labels or not scores:
                return None
            best_idx = int(np.argmax(np.array(scores, dtype=np.float32)))
            result = {
                "recommendation": labels[best_idx],
                "confidence": max(0.0, min(1.0, scores[best_idx])),
                "labels": labels,
                "scores": scores,
                "source": "local_transformers",
            }
            self._cache.set(cache_key, result)
            return result
        except Exception as e:
            logger.error("Local recommendation fallback failed: %s", e)
            return None

    def score_entailment(self, premise: str, hypothesis: str) -> Optional[float]:
        scored = self.score_entailment_with_source(premise, hypothesis)
        if scored is None:
            return None
        return float(scored.get("score", 0.0))

    def score_entailment_with_source(self, premise: str, hypothesis: str) -> Optional[Dict[str, Any]]:
        safe_premise = str(premise or "")[:1800]
        safe_hypothesis = str(hypothesis or "")[:700]
        if not safe_premise or not safe_hypothesis:
            return None

        payload = f"Premise: {safe_premise}\nHypothesis: {safe_hypothesis}"
        cache_key = self._cache_key("entailment", payload)
        cached = self._cache.get(cache_key)
        if cached is not None:
            if isinstance(cached, dict):
                return cached
            return {"score": float(cached), "source": "unknown_cached"}

        entailment_score = 0.0

        if self.enabled and self._client:
            try:
                start = time.perf_counter()
                out = self._run_with_retry(
                    self._client.zero_shot_classification,
                    payload,
                    candidate_labels=["ENTAILMENT", "NOT_ENTAILMENT"],
                    model=self.zero_shot_model,
                    multi_label=False,
                )
                elapsed_ms = int((time.perf_counter() - start) * 1000)
                logger.info("HF zero-shot model=%s task=entailment latency_ms=%d", self.zero_shot_model, elapsed_ms)
                if isinstance(out, list) and out:
                    if isinstance(out[0], dict) and "labels" in out[0]:
                        out = out[0]
                    elif isinstance(out[0], dict) and "label" in out[0]:
                        labels = [str(x.get("label", "")).upper() for x in out]
                        scores = [float(x.get("score", 0.0)) for x in out]
                        out = {"labels": labels, "scores": scores}
                labels = [str(x).upper() for x in out.get("labels", [])]
                scores = [float(x) for x in out.get("scores", [])]
                for label, score in zip(labels, scores):
                    if "ENTAILMENT" == label:
                        entailment_score = score
                        break
                entailment_score = max(0.0, min(1.0, entailment_score))
                result = {"score": entailment_score, "source": "hf_hosted"}
                self._cache.set(cache_key, result)
                return result
            except Exception as e:
                logger.warning("Hosted entailment failed; trying local fallback: %s", e)

        try:
            local = self._get_local_zero_shot_pipeline()
            start = time.perf_counter()
            out = local(
                payload,
                candidate_labels=["ENTAILMENT", "NOT_ENTAILMENT"],
                multi_label=False,
            )
            elapsed_ms = int((time.perf_counter() - start) * 1000)
            logger.info("Local zero-shot model=%s task=entailment latency_ms=%d", self.local_zero_shot_model, elapsed_ms)
            labels = [str(x).upper() for x in out.get("labels", [])]
            scores = [float(x) for x in out.get("scores", [])]
            for label, score in zip(labels, scores):
                if "ENTAILMENT" == label:
                    entailment_score = score
                    break
        except Exception as e:
            logger.error("Local entailment fallback failed: %s", e)
            return None

        entailment_score = max(0.0, min(1.0, entailment_score))
        result = {"score": entailment_score, "source": "local_transformers"}
        self._cache.set(cache_key, result)
        return result

    def classify_risk_sentences(self, sentences: List[str]) -> Optional[List[Dict[str, Any]]]:
        if not self.enabled or not self._client or not sentences:
            return None

        trimmed = [str(s or "").strip()[:800] for s in sentences if str(s or "").strip()]
        if not trimmed:
            return []

        labels = {
            "Financial Instability": "bankruptcy insolvency default going concern debt distress",
            "Loss Trends": "losses declining revenue impairment earnings miss guidance cut",
            "Debt Risk": "leverage covenant breach refinancing credit downgrade debt burden",
            "Regulatory & Legal Risk": "lawsuit investigation penalty sec legal regulatory",
            "Operational Risk": "supply chain outage cyber incident operational disruption",
            "Market & Competitive Risk": "market share competition pricing pressure macro headwinds",
            "Uncertainty Signals": "uncertainty volatility caution forward-looking risk statements",
        }

        label_names = list(labels.keys())
        label_texts = [labels[name] for name in label_names]

        vectors = self.embed_texts(trimmed + label_texts)
        if vectors is None:
            return None

        sent_vectors = vectors[: len(trimmed)]
        label_vectors = vectors[len(trimmed) :]

        results: List[Dict[str, Any]] = []
        for sentence, svec in zip(trimmed, sent_vectors):
            sims = [_cosine_similarity(svec, lvec) for lvec in label_vectors]
            best_idx = int(np.argmax(np.array(sims, dtype=np.float32)))
            best_score = float(sims[best_idx])

            if best_score >= 0.68:
                severity = "high"
            elif best_score >= 0.55:
                severity = "medium"
            elif best_score >= 0.42:
                severity = "low"
            else:
                continue

            results.append(
                {
                    "sentence": sentence,
                    "category": label_names[best_idx],
                    "severity": severity,
                    "matched_text": "semantic-match",
                    "similarity": round(best_score, 4),
                    "source": "hf_hosted",
                }
            )

        return results


_service: Optional[HFInferenceService] = None
_service_lock = threading.Lock()


def get_hf_service() -> HFInferenceService:
    global _service
    if _service is None:
        with _service_lock:
            if _service is None:
                _service = HFInferenceService()
    return _service
