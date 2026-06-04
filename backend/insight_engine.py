# backend/insight_engine.py
"""
Combined Insight Engine — merges document analysis + stock data
into a final investment recommendation with full reasoning.
"""

import logging
from typing import Dict, Optional
from backend.hf_inference import get_hf_service
from config import ENABLE_MODELIZED_RECOMMENDATION

logger = logging.getLogger(__name__)

# Weight configuration (must sum to 1.0)
WEIGHTS = {
    "sentiment": 0.30,
    "risk":      0.25,
    "technical": 0.25,
    "emotion":   0.20,
}


def _sentiment_to_score(sentiment: Optional[Dict]) -> float:
    """Convert sentiment dict → [-1, 1] score."""
    if not sentiment:
        return 0.0
    label = sentiment.get("label", "neutral").lower()
    conf  = float(sentiment.get("score", 0.5))
    if label == "positive":
        return conf
    elif label == "negative":
        return -conf
    else:
        return (conf - 0.5) * 0.2


def _risk_to_score(risk: Optional[Dict]) -> float:
    """Convert risk result → [-1, 0] penalty (higher risk = more negative)."""
    if not risk:
        return 0.0
    raw = float(risk.get("risk_score", 0.0))
    # Risk always penalises the score
    return -raw


def _emotion_to_score(emotions: list) -> float:
    """Convert top-3 emotion list → [-1, 1] score."""
    if not emotions:
        return 0.0
    positive_labels = {"joy", "optimism", "trust", "anticipation", "surprise"}
    negative_labels = {"fear", "anger", "sadness", "pessimism", "disgust"}
    pos = sum(e["score"] for e in emotions if e["label"].lower() in positive_labels)
    neg = sum(e["score"] for e in emotions if e["label"].lower() in negative_labels)
    total = pos + neg
    if total == 0:
        return 0.0
    return (pos - neg) / total


def _technical_to_score(technical: Optional[Dict]) -> float:
    """Convert technical signal dict → [-1, 1] score."""
    if not technical:
        return 0.0
    rec = technical.get("signal", {}).get("recommendation", "HOLD").upper()
    score = float(technical.get("signal", {}).get("score", 0.5))
    if rec == "BUY":
        return score
    elif rec == "SELL":
        return -(1.0 - score)
    else:
        return (score - 0.5) * 0.4


def generate_combined_insight(
    sentiment: Optional[Dict],
    risk:       Optional[Dict],
    emotions:   list,
    technical:  Optional[Dict],
    summary:    str = "",
) -> Dict:
    """
    Merge all analysis streams into a single investment recommendation.

    Returns:
        {
          "recommendation": "BUY"|"HOLD"|"SELL",
          "composite_score": float,   # -1 to 1
          "confidence": "high"|"medium"|"low",
          "reasoning": [str, ...],    # human-readable bullets
          "risk_summary": str,
          "components": { ... }
        }
    """
    s_score = _sentiment_to_score(sentiment)
    r_score = _risk_to_score(risk)
    e_score = _emotion_to_score(emotions)
    t_score = _technical_to_score(technical)

    composite = (
        WEIGHTS["sentiment"] * s_score +
        WEIGHTS["risk"]      * r_score +
        WEIGHTS["emotion"]   * e_score +
        WEIGHTS["technical"] * t_score
    )

    recommendation = "HOLD"
    confidence = "medium"
    model_confidence = None
    model_source = "rules"

    if ENABLE_MODELIZED_RECOMMENDATION:
        try:
            hf = get_hf_service()
            model_features = (
                f"sentiment_score={s_score:.4f}; risk_score={r_score:.4f}; "
                f"emotion_score={e_score:.4f}; technical_score={t_score:.4f}; "
                f"summary={str(summary or '')[:500]}"
            )
            model_out = hf.recommend_action(model_features)
            if model_out:
                recommendation = str(model_out.get("recommendation", "HOLD")).upper()
                model_confidence = float(model_out.get("confidence", 0.5))
                if model_confidence >= 0.75:
                    confidence = "high"
                elif model_confidence >= 0.50:
                    confidence = "medium"
                else:
                    confidence = "low"
                model_source = "hf_hosted"
        except Exception as e:
            logger.warning("Modelized combined insight unavailable; using deterministic fallback: %s", e)

    if model_source == "rules":
        if composite > 0.18:
            recommendation = "BUY"
        elif composite < -0.18:
            recommendation = "SELL"
        else:
            recommendation = "HOLD"

        available_signals = sum([
            sentiment is not None,
            risk is not None,
            bool(emotions),
            technical is not None,
        ])
        signal_scores = [s_score, e_score, t_score]
        all_same_direction = all(x > 0 for x in signal_scores) or all(x < 0 for x in signal_scores)

        if available_signals >= 3 and all_same_direction:
            confidence = "high"
        elif available_signals >= 2:
            confidence = "medium"
        else:
            confidence = "low"

    # Build reasoning bullets
    reasoning = []

    if sentiment:
        label = sentiment.get("label", "neutral").capitalize()
        score_pct = int(sentiment.get("score", 0) * 100)
        reasoning.append(
            f"Document sentiment is {label} ({score_pct}% confidence), "
            + ("supporting a bullish view." if s_score > 0 else "suggesting caution.")
        )

    if risk:
        sev = risk.get("overall_severity", "none")
        n_flags = len(risk.get("flags", []))
        if sev == "none":
            reasoning.append("No material risk flags detected in the document.")
        else:
            reasoning.append(
                f"Risk detector flagged {n_flags} issue(s) with {sev.upper()} overall severity — "
                "this weighs negatively on the recommendation."
            )

    if emotions:
        top = emotions[0] if emotions else {}
        label = top.get("label", "").capitalize()
        pct   = int(top.get("score", 0) * 100)
        reasoning.append(f"Dominant emotion detected: {label} ({pct}%).")

    if technical:
        tech_rec   = technical.get("signal", {}).get("recommendation", "HOLD")
        tech_expl  = technical.get("signal", {}).get("explanation", "")
        if tech_expl:
            reasoning.append(f"Technical analysis: {tech_expl}")
        else:
            reasoning.append(f"Technical indicators suggest: {tech_rec}.")

    if not reasoning:
        reasoning.append("Insufficient data for detailed reasoning. Upload a document and stock CSV for full analysis.")

    # Create a Fused Summary if both document and technical data are present
    fused_summary = summary
    if technical and technical.get("success"):
        tech_sig = technical.get("signal", {})
        ind = technical.get("indicators", {})
        ticker = technical.get("ticker", "stock")
        price = ind.get("current_price", 0)
        rec = tech_sig.get("recommendation", "HOLD")
        
        fusion_prefix = (
            f"**Market Context:** {ticker.upper()} is currently trading at ${price:.2f} with a **{rec}** technical profile. "
            f"{tech_sig.get('explanation', '')} "
        )
        # Prepend to existing summary to provide unified context
        fused_summary = f"{fusion_prefix}\n\n**Document Insights:** {summary}"

    # Risk summary for UI
    if risk and risk.get("overall_severity", "none") != "none":
        top_cats = sorted(
            risk.get("category_counts", {}).items(), key=lambda x: -x[1]
        )[:2]
        risk_summary = f"Key risks: {', '.join(c for c, _ in top_cats)}."
    else:
        risk_summary = "No significant risks flagged."

    return {
        "recommendation": recommendation,
        "composite_score": round(composite, 4),
        "confidence": confidence,
        "model_confidence": None if model_confidence is None else round(model_confidence, 4),
        "model_source": model_source,
        "reasoning": reasoning,
        "risk_summary": risk_summary,
        "fused_summary": fused_summary,
        "components": {
            "sentiment_score": round(s_score, 4),
            "risk_score":      round(r_score, 4),
            "emotion_score":   round(e_score, 4),
            "technical_score": round(t_score, 4),
        },
    }