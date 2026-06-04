# backend/risk_detector.py
"""
Risk Flagging System for Financial Documents.
Detects financial instability, loss trends, debt risks, and unusual statements.
Tags sentences with severity: low / medium / high.
"""

import re
import logging
from typing import List, Dict, Tuple
from config import ENABLE_MODELIZED_RISK_DETECTION
from backend.hf_inference import get_hf_service

logger = logging.getLogger(__name__)

# ── Risk pattern definitions ─────────────────────────────────────────────────

RISK_PATTERNS: List[Dict] = [
    # HIGH severity
    {
        "category": "Financial Instability",
        "severity": "high",
        "patterns": [
            r"\b(going concern|bankruptcy|insolvency|chapter 11|chapter 7|liquidation|default|insolvent)\b",
            r"\b(unable to (meet|service|repay) (its )?(debt|obligations|liabilities))\b",
            r"\b(significant doubt about.{0,30}ability to continue)\b",
        ],
    },
    {
        "category": "Loss Trends",
        "severity": "high",
        "patterns": [
            r"\b(net loss|operating loss|recurring losses?|consecutive (quarter|year)s? of loss)\b",
            r"\b(revenue declin(ed?|ing) (by )?[2-9]\d%|revenue declin(ed?|ing) by 1\d\d%)\b",
            r"\b(impairment (charge|loss)|goodwill write-?down|asset write-?off)\b",
        ],
    },
    {
        "category": "Debt Risk",
        "severity": "high",
        "patterns": [
            r"\b(debt-to-equity ratio (of|above|exceeds?) [3-9][\d.]*|highly leveraged)\b",
            r"\b(covenant (breach|violation|default)|waiver (of|from) lender)\b",
            r"\b(credit (rating|downgrade)|rated (below investment|junk|speculative))\b",
        ],
    },
    # MEDIUM severity
    {
        "category": "Margin Pressure",
        "severity": "medium",
        "patterns": [
            r"\b(margin compression|gross margin (declin|contract|squeez)|declining (profit|operating) margin)\b",
            r"\b(cost (overrun|pressure|increase|inflation)|rising (cost|expense)s?)\b",
            r"\b(earnings (miss|below|shortfall)|profit warning|guidance (cut|reduction|lowered))\b",
        ],
    },
    {
        "category": "Regulatory & Legal Risk",
        "severity": "medium",
        "patterns": [
            r"\b(SEC (investigation|subpoena|enforcement|inquiry)|CFTC|DOJ investigation)\b",
            r"\b(class action|shareholder lawsuit|material litigation|regulatory (fine|penalty|action))\b",
            r"\b(restatement of (earnings|financial|results)|accounting (irregularit|error|fraud))\b",
        ],
    },
    {
        "category": "Market & Competitive Risk",
        "severity": "medium",
        "patterns": [
            r"\b(market share (loss|decline|erosion)|losing (customers?|clients?|contracts?))\b",
            r"\b(competitive (pressure|disadvantage|headwind)|pricing power (declin|ero))\b",
            r"\b(macro(economic)? headwind|recessionary (pressure|environment|signal))\b",
        ],
    },
    # LOW severity
    {
        "category": "Operational Risk",
        "severity": "low",
        "patterns": [
            r"\b(supply chain (disruption|risk|constraint)|inventory (build-?up|obsolescence))\b",
            r"\b(key (employee|personnel|talent) (departure|turnover|retention))\b",
            r"\b(cybersecurity (breach|risk|incident|threat)|data (breach|leak|exposure))\b",
        ],
    },
    {
        "category": "Uncertainty Signals",
        "severity": "low",
        "patterns": [
            r"\b(uncertain(ty)?|unpredictable|volatile|visibility (is )?(limited|low|reduced))\b",
            r"\b(may|might|could|subject to (change|risk|uncertainty)) .{0,30}(impact|affect|harm)\b",
            r"\b(forward-looking (statement|caution)|cautionary (statement|language))\b",
        ],
    },
]

# Pre-compile all patterns
_COMPILED: List[Dict] = []
for rule in RISK_PATTERNS:
    compiled_patterns = [re.compile(p, re.IGNORECASE) for p in rule["patterns"]]
    _COMPILED.append({**rule, "_compiled": compiled_patterns})


def _split_sentences(text: str) -> List[str]:
    """Simple sentence splitter (NLTK-free fallback)."""
    try:
        from nltk.tokenize import sent_tokenize
        return sent_tokenize(text)
    except Exception:
        return [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]


def detect_risks(text: str) -> Dict:
    """
    Scan document text for risk signals sentence-by-sentence.

    Returns:
        {
          "risk_score": float (0-1),
          "overall_severity": "low"|"medium"|"high"|"none",
          "flags": [
            {
              "sentence": str,
              "category": str,
              "severity": "low"|"medium"|"high",
              "matched_pattern": str
            }, ...
          ],
          "summary": str
        }
    """
    sentences = _split_sentences(text)

    if ENABLE_MODELIZED_RISK_DETECTION:
        try:
            hf = get_hf_service()
            model_flags = hf.classify_risk_sentences(sentences[:32])
            if model_flags:
                # Normalize modelized output to legacy schema.
                flags = [
                    {
                        "sentence": f["sentence"],
                        "category": f["category"],
                        "severity": f["severity"],
                        "matched_text": f.get("matched_text", "semantic-match"),
                        "similarity": f.get("similarity", 0.0),
                        "source": f.get("source", "hf_hosted"),
                    }
                    for f in model_flags
                ]

                severity_weights = {"high": 1.0, "medium": 0.5, "low": 0.2}
                raw_score = sum(severity_weights.get(f["severity"], 0.2) for f in flags)
                risk_score = min(1.0, raw_score / 10.0)

                high_count = sum(1 for f in flags if f["severity"] == "high")
                med_count = sum(1 for f in flags if f["severity"] == "medium")
                if high_count >= 2:
                    overall_severity = "high"
                elif high_count == 1 or med_count >= 3:
                    overall_severity = "medium"
                elif flags:
                    overall_severity = "low"
                else:
                    overall_severity = "none"

                category_counts: Dict[str, int] = {}
                for f in flags:
                    category_counts[f["category"]] = category_counts.get(f["category"], 0) + 1

                if not flags:
                    summary = "No significant risk indicators detected in the document."
                else:
                    top_cats = sorted(category_counts.items(), key=lambda x: -x[1])[:3]
                    cat_str = ", ".join(f"{c} ({n})" for c, n in top_cats)
                    summary = (
                        f"Detected {len(flags)} risk signal(s) across {len(category_counts)} category/categories. "
                        f"Top risk areas: {cat_str}. "
                        f"Overall risk level: {overall_severity.upper()}."
                    )

                logger.info(
                    "Risk detection (modelized): %d flags, score=%.2f, severity=%s",
                    len(flags),
                    risk_score,
                    overall_severity,
                )

                return {
                    "risk_score": round(risk_score, 3),
                    "overall_severity": overall_severity,
                    "flags": flags,
                    "summary": summary,
                    "category_counts": category_counts,
                }
        except Exception as e:
            logger.warning("Modelized risk detection unavailable, falling back to regex rules: %s", e)
    flags: List[Dict] = []
    seen: set = set()  # Avoid duplicate sentences

    for sentence in sentences:
        sentence = sentence.strip()
        if not sentence or sentence.lower() in seen:
            continue
        seen.add(sentence.lower())

        for rule in _COMPILED:
            for pat in rule["_compiled"]:
                m = pat.search(sentence)
                if m:
                    flags.append(
                        {
                            "sentence": sentence,
                            "category": rule["category"],
                            "severity": rule["severity"],
                            "matched_text": m.group(0),
                        }
                    )
                    break  # One match per sentence per rule is enough

    # Compute risk score (weighted by severity)
    severity_weights = {"high": 1.0, "medium": 0.5, "low": 0.2}
    raw_score = sum(severity_weights[f["severity"]] for f in flags)

    # Normalize to 0-1 (cap at 10 weighted points = score 1.0)
    risk_score = min(1.0, raw_score / 10.0)

    # Overall severity label
    high_count = sum(1 for f in flags if f["severity"] == "high")
    med_count = sum(1 for f in flags if f["severity"] == "medium")

    if high_count >= 2:
        overall_severity = "high"
    elif high_count == 1 or med_count >= 3:
        overall_severity = "medium"
    elif flags:
        overall_severity = "low"
    else:
        overall_severity = "none"

    # Human-readable summary
    category_counts: Dict[str, int] = {}
    for f in flags:
        category_counts[f["category"]] = category_counts.get(f["category"], 0) + 1

    if not flags:
        summary = "No significant risk indicators detected in the document."
    else:
        top_cats = sorted(category_counts.items(), key=lambda x: -x[1])[:3]
        cat_str = ", ".join(f"{c} ({n})" for c, n in top_cats)
        summary = (
            f"Detected {len(flags)} risk signal(s) across {len(category_counts)} category/categories. "
            f"Top risk areas: {cat_str}. "
            f"Overall risk level: {overall_severity.upper()}."
        )

    logger.info(
        f"Risk detection: {len(flags)} flags, score={risk_score:.2f}, severity={overall_severity}"
    )

    return {
        "risk_score": round(risk_score, 3),
        "overall_severity": overall_severity,
        "flags": flags,
        "summary": summary,
        "category_counts": category_counts,
    }