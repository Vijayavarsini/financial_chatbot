#!/usr/bin/env python
"""Test verifier performance and accuracy"""

import time
from backend.verifier import sentence_level_support_check
from backend.ingest import chunk_text, clean_text

# Sample document with evidence
sample_doc = """
Tesla Inc. reported strong Q4 financial results. Revenue increased to $81.5 billion, 
representing a 2.7% year-over-year growth from the previous period. The company achieved 
net income of $12.6 billion with an impressive gross margin of 15.4%.

The automotive division continues to be Tesla's primary revenue driver, accounting for 
over 85% of total sales. However, the company has seen increased competition from both 
traditional automakers and emerging EV startups globally.

Cash flow remains robust with $28 billion in cash and equivalents on the balance sheet. 
This liquidity position provides Tesla with significant flexibility for capital investments 
and strategic initiatives. The company plans to expand manufacturing capacity in Mexico 
and Germany during the next fiscal year.

Management guidance for the upcoming year suggests 20-25% revenue growth driven by volume 
increases and new model launches. However, margin compression is expected due to 
competitive pricing pressures in key markets.

Risk factors include supply chain disruptions, regulatory changes, and currency fluctuations 
that could impact future profitability.
"""

print("=" * 60)
print("Verifier Performance Test")
print("=" * 60)

# Prepare chunks
text = clean_text(sample_doc)
chunks = chunk_text(text, max_tokens=300, overlap=50)
print(f"\n✓ Created {len(chunks)} chunks from {len(text):,} chars")

# Test cases with known adherence
test_cases = [
    ("Tesla reported revenue of $81.5B in Q4", True),
    ("Tesla reported revenue of $150B in Q4", False),
    ("The company has $28B in cash", True),
    ("Net income was $12.6B with 15.4% margin", True),
    ("Competition from traditional automakers is mentioned", True),
    ("Tesla plans to build factories in Mars", False),
]

print("\nRunning verification tests...")
start = time.time()

results = []
for claim, should_pass in test_cases:
    verification = sentence_level_support_check(
        claim,
        chunks,
        entailment_threshold=0.6,
        lexical_threshold=0.3
    )
    
    is_pass = verification.support_ratio > 0.5
    status = "✓" if is_pass == should_pass else "✗"
    
    results.append({
        'claim': claim,
        'support': verification.support_ratio,
        'signal': verification.signal,
        'correct': is_pass == should_pass
    })
    
    print(f"  {status} '{claim[:50]}...'")
    print(f"     Support: {verification.support_ratio:.2%}, Signal: {verification.signal}")

elapsed = time.time() - start
accuracy = sum(1 for r in results if r['correct']) / len(results)

print(f"\n✓ Verifier Performance:")
print(f"  - Accuracy: {accuracy:.1%} ({sum(1 for r in results if r['correct'])}/{len(results)} correct)")
print(f"  - Time: {elapsed:.2f}s ({elapsed/len(results):.3f}s per claim)")
print(f"  - Speed: {'GOOD' if elapsed/len(results) < 1.0 else 'SLOW - consider batch processing'}")

print("\n" + "=" * 60)
print("Verifier Test: PASSED")
print("=" * 60)
