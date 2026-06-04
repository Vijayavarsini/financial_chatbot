#!/usr/bin/env python
"""
Diagnostic script to verify Groq configuration and test summarization.
Run this to ensure the 7-9 sentence summary fix is working correctly.
"""

import sys
from pathlib import Path

# Add repo to path
sys.path.insert(0, str(Path(__file__).parent))

print("=" * 70)
print("🔍 GROQ SUMMARIZATION DIAGNOSTIC")
print("=" * 70)

# Check 1: Configuration
print("\n1️⃣ CONFIGURATION CHECK:")
from config import (
    USE_GROQ, 
    GROQ_API_KEY, 
    GROQ_MODEL, 
    GROQ_MAX_TOKENS,
    GROQ_SUMMARY_MIN_SENTENCES,
    GROQ_SUMMARY_MAX_SENTENCES
)

print(f"   ✓ USE_GROQ: {USE_GROQ}")
print(f"   ✓ GROQ_API_KEY exists: {bool(GROQ_API_KEY)}")
print(f"   ✓ GROQ_MODEL: {GROQ_MODEL}")
print(f"   ✓ GROQ_MAX_TOKENS: {GROQ_MAX_TOKENS} (should be 1200)")
print(f"   ✓ Min sentences: {GROQ_SUMMARY_MIN_SENTENCES}")
print(f"   ✓ Max sentences: {GROQ_SUMMARY_MAX_SENTENCES}")

if GROQ_MAX_TOKENS < 1000:
    print(f"   ⚠️  WARNING: GROQ_MAX_TOKENS is {GROQ_MAX_TOKENS}, should be 1200!")

# Check 2: Groq API connectivity
print("\n2️⃣ GROQ API CONNECTIVITY:")
try:
    from backend.groq_summarizer import _get_groq_client
    client = _get_groq_client()
    print("   ✓ Groq client initialized successfully")
except Exception as e:
    print(f"   ❌ Failed to initialize Groq client: {e}")
    sys.exit(1)

# Check 3: Test summarization with sample text
print("\n3️⃣ TEST SUMMARIZATION:")
sample_text = """
Revenue Analysis: Q4 2023 revenues reached $2.5 billion, representing a 12% year-over-year increase compared to $2.23 billion in Q4 2022.
Profitability: Operating margin expanded to 18.5%, up from 16.2% in the prior year, driven by cost optimization initiatives and operational leverage.
Market Position: The company maintains its leading market share of 22% in cloud infrastructure, a 200 basis point increase from Q3 2023.
Strategic Initiatives: Management announced a $500 million investment in AI/ML capabilities and a strategic acquisition of TechCorp for $800 million.
Risk Factors: Regulatory headwinds in Europe could impact 8-10% of revenues; supply chain dependencies on semiconductor suppliers persist.
Guidance: Management projects 10-15% revenue growth for FY2024 with operating margins stabilizing around 19-20%.
Cash Position: Strong liquidity with $3.2 billion in cash and $1.8 billion in undrawn credit facilities.
Capital Allocation: Shareholders will receive a $2.50 dividend per share, a 10% increase, with $1.2 billion authorized for share buybacks.
Digital Transformation: 65% of enterprise customers now use the cloud platform, up from 54% last year, indicating strong adoption momentum.
Competitive Landscape: Primary competitors include CloudCo and InfraCorp; the company differentiation lies in enterprise support and 99.99% uptime SLA.
""" * 3  # Repeat to make it longer

try:
    from backend.groq_summarizer import summarize_with_groq
    
    print(f"   📝 Input: {len(sample_text)} chars")
    print(f"   🚀 Calling Groq API...")
    
    summary = summarize_with_groq(sample_text)
    
    # Count sentences properly
    import re
    sentences = re.split(r'(?<=[.!?])\s+', summary.strip())
    sentences = [s for s in sentences if s.strip()]
    
    print(f"   ✅ Output: {len(summary)} chars")
    print(f"   📊 Sentences: {len(sentences)}")
    print(f"\n   📄 SUMMARY TEXT:")
    print("   " + "-" * 66)
    for line in summary.split('\n'):
        if line.strip():
            print(f"   {line}")
    print("   " + "-" * 66)
    
    if len(sentences) >= 7:
        print(f"\n   ✅ SUCCESS: Generated {len(sentences)} sentences (target: 7-9)")
    else:
        print(f"\n   ❌ PROBLEM: Generated {len(sentences)} sentences (target: 7-9)")
        print(f"   This suggests GROQ_MAX_TOKENS may still be too low.")
        
except Exception as e:
    print(f"   ❌ Summarization failed: {e}")
    import traceback
    traceback.print_exc()

print("\n" + "=" * 70)
print("📋 NEXT STEPS:")
print("=" * 70)
print("""
If the summary is still short (< 7 sentences):

1. Check that config.py line ~77 shows: GROQ_MAX_TOKENS = 1200
2. Check that groq_summarizer.py has the updated prompt with "EXACTLY {min_sentences}"
3. Stop Streamlit (Ctrl+C in terminal)
4. Clear Streamlit cache: rm -r ~/.streamlit/cache_* (or delete on Windows)
5. Restart: streamlit run app.py
6. Hard-refresh browser: Ctrl+Shift+R (or Cmd+Shift+R on Mac)
7. Re-upload document and check summary length

If problem persists, run this diagnostic again to confirm configuration.
""")
