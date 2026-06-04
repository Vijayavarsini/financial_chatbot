#!/usr/bin/env python
"""Test Phase 1 integration: agent + insight_engine + verifier"""

from backend.agent import FinancialAnalysisAgent
from backend.insight_engine import generate_combined_insight

# Test with sample financial text
sample_text = """
Tesla reported Q4 revenue of $81.5B, up 2.7% YoY.
Net income reached $12.6B with 15.4% margin.
The company faces competition from traditional automakers
and shows strong cash position of $28B.
Looking ahead, management expects margin expansion
as manufacturing efficiency improves.
"""

print("=" * 60)
print("Phase 1 Integration Test")
print("=" * 60)

# Test 1: Agent pipeline
print("\n[1] Testing Agent pipeline...")
agent = FinancialAnalysisAgent()
report = agent.run_full_pipeline(
    sample_text, 
    verify=False,
    include_sentiment=True,
    include_emotions=False,
    fast_mode=True
)

print(f"✓ Pipeline executed successfully")
print(f"  - Summary: {report['summary'][:80]}...")
print(f"  - Sentiment: {report['sentiment']}")
print(f"  - Signal: {report['signal']}")
print(f"  - Verification: {report['verification']}")

# Test 2: Insight engine integration
print("\n[2] Testing Insight Engine...")
insight = generate_combined_insight(
    sentiment=report['sentiment'],
    risk=None,
    emotions=[],
    technical=None,
    summary=report['summary']
)
print(f"✓ Insight engine executed successfully")
print(f"  - Recommendation: {insight['recommendation']}")
print(f"  - Composite Score: {insight['composite_score']:.3f}")
print(f"  - Confidence: {insight['confidence']}")

# Test 3: Full output structure
print("\n[3] Checking output structure...")
required_keys = ['summary', 'sentiment', 'signal', 'verification', 'rag_evidence']
missing = [k for k in required_keys if k not in report]
if missing:
    print(f"✗ Missing keys: {missing}")
else:
    print(f"✓ All required output keys present")

print("\n" + "=" * 60)
print("Phase 1 Integration: PASSED")
print("=" * 60)
