"""
Safety Module - Disclaimers, Uncertainty Warnings, and Confidence Badges
Provides safety-first analysis output with appropriate uncertainty warnings
"""

import logging
from typing import Dict, List, Tuple

logger = logging.getLogger(__name__)


# Standard disclaimers
DISCLAIMERS = {
    "general": (
        "⚠️ DISCLAIMER: This analysis is for educational purposes only. "
        "It does NOT constitute financial advice, investment advice, or a recommendation to buy/sell. "
        "Consult a qualified financial advisor before making investment decisions."
    ),
    "sentiment": (
        "ⓘ Sentiment analysis uses NLP to classify text tone. "
        "It may not capture nuance, sarcasm, or domain-specific context. "
        "Verify with manual review."
    ),
    "risk": (
        "ⓘ Risk detection uses pattern matching to identify potential concerns. "
        "False positives may occur. Manual review recommended for high-risk flags."
    ),
    "signal": (
        "ⓘ Trading signals are generated from technical indicators and historical patterns. "
        "Past performance does not guarantee future results. Use with caution."
    ),
    "verifier": (
        "ⓘ Evidence verification uses lexical similarity to match claims with sources. "
        "Verification confidence varies; low confidence results should be manually verified."
    ),
}


def add_uncertainty_warning(result: Dict, low_confidence_threshold: float = 0.6) -> Dict:
    """
    Add uncertainty warnings to analysis results where confidence is below threshold.
    
    Args:
        result: Analysis result dict
        low_confidence_threshold: Confidence below this triggers warning (default 0.6)
        
    Returns:
        Updated result dict with uncertainty warnings
    """
    warnings = []
    
    # Check sentiment confidence
    if result.get('sentiment'):
        confidence = result['sentiment'].get('score', 1.0)
        if confidence < low_confidence_threshold:
            warnings.append(
                f"⚠️ UNCERTAIN SENTIMENT: Confidence {confidence:.0%}. "
                f"Classification may be unreliable."
            )
    
    # Check signal confidence
    if result.get('signal'):
        score = result['signal'].get('score', 0.5)
        if 0.4 < score < 0.6:  # Mid-range = uncertain
            warnings.append(
                f"⚠️ UNCERTAIN SIGNAL: Score {score:.2f} (mid-range). "
                f"Recommendation is weak; perform additional analysis."
            )
    
    # Check risk detector confidence
    if result.get('risk'):
        risk_score = result['risk'].get('risk_score', 0)
        if result['risk'].get('flags', []):
            # Check if flags have low verification scores
            low_confidence_flags = [
                f for f in result['risk'].get('flags', [])
                if f.get('verified', False) == False
            ]
            if low_confidence_flags:
                warnings.append(
                    f"⚠️ UNVERIFIED FLAGS: {len(low_confidence_flags)} risk flags "
                    f"could not be verified with sources."
                )
    
    # Check RAG evidence quality
    if result.get('rag_evidence'):
        evidence = result['rag_evidence']
        low_relevance = [e for e in evidence if e.get('similarity', 0) < 0.5]
        if low_relevance:
            warnings.append(
                f"⚠️ LOW RELEVANCE EVIDENCE: {len(low_relevance)} sources had "
                f"similarity <0.5. Grounding may be weak."
            )
    
    result['uncertainty_warnings'] = warnings
    return result


def add_confidence_badges(result: Dict) -> Dict:
    """
    Add confidence metrics as badges throughout analysis.
    
    Args:
        result: Analysis result dict
        
    Returns:
        Updated result with confidence metadata
    """
    badges = {}
    
    # Sentiment badge
    if result.get('sentiment'):
        confidence = result['sentiment'].get('score', 0)
        level = "HIGH" if confidence > 0.8 else "MED" if confidence > 0.6 else "LOW"
        color = "green" if level == "HIGH" else "yellow" if level == "MED" else "red"
        badges['sentiment_confidence'] = {
            'level': level,
            'score': confidence,
            'color': color,
            'text': f"{level} CONFIDENCE ({confidence:.0%})"
        }
    
    # Signal badge
    if result.get('signal'):
        score = result['signal'].get('score', 0.5)
        strength = "STRONG" if abs(score - 0.5) > 0.3 else "WEAK"
        color = "green" if score > 0.6 else "red" if score < 0.4 else "gray"
        badges['signal_confidence'] = {
            'strength': strength,
            'score': score,
            'color': color,
            'text': f"{strength} SIGNAL ({score:.2f})"
        }
    
    # Risk badge
    if result.get('risk'):
        risk_level = result['risk'].get('overall_severity', 'LOW')
        color = "red" if risk_level == "HIGH" else "yellow" if risk_level == "MEDIUM" else "green"
        badges['risk_confidence'] = {
            'level': risk_level,
            'color': color,
            'text': f"{risk_level} RISK"
        }
    
    # Evidence grounding badge
    if result.get('rag_evidence'):
        evidence = result['rag_evidence']
        avg_similarity = sum(e.get('similarity', 0) for e in evidence) / len(evidence) if evidence else 0
        grounding = "STRONG" if avg_similarity > 0.7 else "MED" if avg_similarity > 0.5 else "WEAK"
        color = "green" if grounding == "STRONG" else "yellow" if grounding == "MED" else "red"
        badges['evidence_confidence'] = {
            'grounding': grounding,
            'avg_similarity': avg_similarity,
            'color': color,
            'count': len(evidence),
            'text': f"{grounding} GROUNDING ({avg_similarity:.0%}, {len(evidence)} sources)"
        }
    
    result['confidence_badges'] = badges
    return result


def add_disclaimers_to_result(result: Dict, include_keys: List[str] = None) -> Dict:
    """
    Add relevant disclaimers to analysis result.
    
    Args:
        result: Analysis result dict
        include_keys: Specific disclaimer keys to include. If None, includes all relevant.
        
    Returns:
        Result dict with disclaimers added
    """
    if include_keys is None:
        include_keys = ['general']
        
        # Auto-detect which disclaimers to include based on result content
        if result.get('sentiment'):
            include_keys.append('sentiment')
        if result.get('risk'):
            include_keys.append('risk')
        if result.get('signal'):
            include_keys.append('signal')
        if result.get('rag_evidence'):
            include_keys.append('verifier')
    
    disclaimers_to_add = [DISCLAIMERS.get(key) for key in include_keys if key in DISCLAIMERS]
    result['disclaimers'] = disclaimers_to_add
    
    return result


def calculate_evidence_confidence(evidence_list: List[Dict]) -> Tuple[float, int, int]:
    """
    Calculate confidence metrics for evidence grounding.
    
    Args:
        evidence_list: List of evidence dicts with 'similarity' field
        
    Returns:
        Tuple of (avg_confidence, high_confidence_count, total_count)
    """
    if not evidence_list:
        return 0.0, 0, 0
    
    similarities = [e.get('similarity', 0) for e in evidence_list]
    average = sum(similarities) / len(similarities)
    high_confidence = sum(1 for s in similarities if s > 0.7)
    
    return average, high_confidence, len(evidence_list)


# Integration: Add to agent pipeline after generating result:
"""
# In agent.run_full_pipeline():
result = {...}  # Existing analysis result

# Add safety layer
from backend.safety import (
    add_disclaimers_to_result,
    add_uncertainty_warning,
    add_confidence_badges
)

result = add_disclaimers_to_result(result)
result = add_uncertainty_warning(result, low_confidence_threshold=0.6)
result = add_confidence_badges(result)

return result
"""
