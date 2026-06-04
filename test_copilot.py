#!/usr/bin/env python
# test_copilot.py
"""
Test script for the Financial Research Copilot.
Demonstrates all components working together on sample articles.

Usage:
    python test_copilot.py
"""

import sys
import json
from backend.agent import FinancialAnalysisAgent, analyze_financial_text
from sample_articles import SAMPLE_ARTICLES

def print_section(title):
    """Pretty print a section header."""
    print("\n" + "=" * 70)
    print(f"  {title}")
    print("=" * 70)

def test_single_article(title, text, ticker=None):
    """Test analysis on a single article."""
    print_section(f"Testing: {title}")
    
    print("\n📝 Article Preview:")
    print(text[:200] + "...")
    
    print("\n🔄 Running analysis pipeline...")
    
    try:
        # Run the full pipeline
        agent = FinancialAnalysisAgent(ticker=ticker)
        report = agent.run_full_pipeline(
            text=text,
            ticker=ticker,
            doc_id=title.replace(" ", "_").lower(),
            verify=True
        )
        
        # Display results
        print("\n✅ Analysis Complete!")
        
        print("\n📊 Summary:")
        print(f"   {report['summary']}")
        
        print("\n😊 Sentiment:")
        sent = report['sentiment']
        print(f"   Label: {sent['label']}")
        print(f"   Confidence: {sent['score']:.1%}")
        
        print("\n😠 Top Emotions:")
        for emotion in report['emotions'][:3]:
            print(f"   - {emotion['label'].capitalize()}: {emotion['score']:.1%}")
        
        print("\n💰 Trading Signal:")
        signal = report['signal']
        print(f"   Stance: {signal['stance']}")
        print(f"   Score: {signal['score']:.3f}")
        print(f"   Sentiment Component: {signal['components']['label']}")
        
        if ticker and report['price']:
            print(f"\n💹 Price Data ({ticker}):")
            price = report['price']
            if 'latest_close' in price:
                print(f"   Latest Close: ${price['latest_close']:.2f}")
            if 'sma_10' in price:
                print(f"   SMA-10: ${price['sma_10']:.2f}")
            if 'sma_50' in price:
                print(f"   SMA-50: ${price['sma_50']:.2f}")
            if 'rsi_14' in price:
                print(f"   RSI-14: {price['rsi_14']:.1f}")
        
        print("\n🔍 Verification:")
        verification = report['verification']
        if verification:
            print(f"   Support Ratio: {verification['support_ratio']:.1%}")
            print(f"   Confidence Signal: {verification['signal']}")
            supported = sum(1 for d in verification['details'] if d['supported'])
            total = len(verification['details'])
            print(f"   Supported Claims: {supported}/{total}")
        
        return True
        
    except Exception as e:
        print(f"\n❌ Error: {e}")
        import traceback
        traceback.print_exc()
        return False

def run_test_suite():
    """Run tests on all sample articles."""
    print("\n" + "=" * 70)
    print("  FINANCIAL RESEARCH COPILOT - TEST SUITE")
    print("=" * 70)
    
    results = {}
    
    # Test 1: Tech earnings (with ticker)
    results["tech_earnings"] = test_single_article(
        "Tech Earnings Beat",
        SAMPLE_ARTICLES["tech_earnings_beat"],
        ticker="AAPL"
    )
    
    # Test 2: Bank stress (text only)
    results["bank_stress"] = test_single_article(
        "Bank Sector Stress",
        SAMPLE_ARTICLES["bank_stress"],
        ticker=None
    )
    
    # Test 3: Energy transition (with ticker)
    results["energy"] = test_single_article(
        "Clean Energy Rally",
        SAMPLE_ARTICLES["energy_transition"],
        ticker="TAN"  # Clean Energy ETF
    )
    
    # Test 4: Merger (text only)
    results["merger"] = test_single_article(
        "M&A Announcement",
        SAMPLE_ARTICLES["merger_announcement"],
        ticker=None
    )
    
    # Test 5: Negative macro (with ticker)
    results["macro"] = test_single_article(
        "Macro Weakness",
        SAMPLE_ARTICLES["negative_macro"],
        ticker="SPY"
    )
    
    # Summary
    print_section("TEST SUMMARY")
    
    passed = sum(1 for v in results.values() if v)
    total = len(results)
    
    print(f"\nTests Passed: {passed}/{total}")
    for name, result in results.items():
        status = "✅ PASS" if result else "❌ FAIL"
        print(f"  {name:20} {status}")
    
    if passed == total:
        print("\n🎉 All tests passed! System is operational.")
    else:
        print(f"\n⚠️  {total - passed} test(s) failed. Check logs above.")
    
    return passed == total

if __name__ == "__main__":
    print("\n🚀 Starting Financial Research Copilot Tests...\n")
    
    try:
        success = run_test_suite()
        sys.exit(0 if success else 1)
    except KeyboardInterrupt:
        print("\n\n⚠️ Tests interrupted by user.")
        sys.exit(1)
    except Exception as e:
        print(f"\n\n❌ Critical error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
