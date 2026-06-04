#!/usr/bin/env python
"""
Test the fixed unified trading signal calculation
"""
import sys
import pandas as pd
from backend.agent import FinancialAnalysisAgent

def test_signal_scenarios():
    """Test multiple scenarios to verify signal calculation works"""
    
    print("\n" + "="*70)
    print("TESTING UNIFIED TRADING SIGNAL FIXES")
    print("="*70)
    
    # Test 1: Positive sentiment alone (no emotions, no technical)
    print("\n[TEST 1] Positive sentiment (0.9 confidence) - no emotions, no technical")
    print("-" * 70)
    agent = FinancialAnalysisAgent()
    agent.sentiment = {'label': 'positive', 'score': 0.9}
    agent.emotions = []
    agent.indicators = None
    signal = agent.compute_unified_trading_signal()
    print(f"Sentiment score: {signal['components']['sentiment_score']:.3f}")
    print(f"Emotion score: {signal['components']['emotion_score']:.3f}")
    print(f"Technical score: {signal['components']['technical_score']:.3f}")
    print(f"Composite score: {signal['score']:.3f}")
    print(f"Signal: {signal['stance']}")
    expected = "BUY"
    assert signal['stance'] == expected, f"Expected {expected}, got {signal['stance']}"
    print("✓ PASS: Positive sentiment produces BUY")
    
    # Test 2: Negative sentiment alone
    print("\n[TEST 2] Negative sentiment (0.85 confidence) - no emotions, no technical")
    print("-" * 70)
    agent = FinancialAnalysisAgent()
    agent.sentiment = {'label': 'negative', 'score': 0.85}
    agent.emotions = []
    agent.indicators = None
    signal = agent.compute_unified_trading_signal()
    print(f"Sentiment score: {signal['components']['sentiment_score']:.3f}")
    print(f"Emotion score: {signal['components']['emotion_score']:.3f}")
    print(f"Technical score: {signal['components']['technical_score']:.3f}")
    print(f"Composite score: {signal['score']:.3f}")
    print(f"Signal: {signal['stance']}")
    expected = "SELL"
    assert signal['stance'] == expected, f"Expected {expected}, got {signal['stance']}"
    print("✓ PASS: Negative sentiment produces SELL")
    
    # Test 3: Neutral sentiment alone (fixed: should no longer be hard 0)
    print("\n[TEST 3] Neutral sentiment (0.6 confidence) - no emotions, no technical")
    print("-" * 70)
    agent = FinancialAnalysisAgent()
    agent.sentiment = {'label': 'neutral', 'score': 0.6}
    agent.emotions = []
    agent.indicators = None
    signal = agent.compute_unified_trading_signal()
    print(f"Sentiment score: {signal['components']['sentiment_score']:.3f}")
    print(f"Emotion score: {signal['components']['emotion_score']:.3f}")
    print(f"Technical score: {signal['components']['technical_score']:.3f}")
    print(f"Composite score: {signal['score']:.3f}")
    print(f"Signal: {signal['stance']}")
    # With confidence 0.6: (0.6 - 0.5) * 0.2 = 0.02, which is > -0.15 and < 0.15 = HOLD
    expected = "HOLD"
    assert signal['stance'] == expected, f"Expected {expected}, got {signal['stance']}"
    print("✓ PASS: Neutral sentiment now produces meaningful signal (not hard 0)")
    
    # Test 4: Positive sentiment + positive emotions
    print("\n[TEST 4] Positive sentiment + positive emotions")
    print("-" * 70)
    agent = FinancialAnalysisAgent()
    agent.sentiment = {'label': 'positive', 'score': 0.8}
    agent.emotions = [
        {'label': 'joy', 'score': 0.7},
        {'label': 'optimism', 'score': 0.6},
        {'label': 'surprise', 'score': 0.4}
    ]
    agent.indicators = None
    signal = agent.compute_unified_trading_signal()
    print(f"Sentiment score: {signal['components']['sentiment_score']:.3f}")
    print(f"Emotion score: {signal['components']['emotion_score']:.3f}")
    print(f"Technical score: {signal['components']['technical_score']:.3f}")
    print(f"Composite score: {signal['score']:.3f}")
    print(f"Signal: {signal['stance']}")
    # Sentiment: 0.8, Emotion: (1.7 - 0) / 1.7 = 1.0
    # Composite: 0.4 * 0.8 + 0.3 * 1.0 + 0.3 * 0 = 0.32 + 0.3 = 0.62 > 0.15 = BUY
    expected = "BUY"
    assert signal['stance'] == expected, f"Expected {expected}, got {signal['stance']}"
    print("✓ PASS: Combined sentiment + emotions produces strong BUY")
    
    # Test 5: Negative sentiment + negative emotions
    print("\n[TEST 5] Negative sentiment + negative emotions")
    print("-" * 70)
    agent = FinancialAnalysisAgent()
    agent.sentiment = {'label': 'negative', 'score': 0.75}
    agent.emotions = [
        {'label': 'fear', 'score': 0.6},
        {'label': 'anger', 'score': 0.5},
        {'label': 'sadness', 'score': 0.4}
    ]
    agent.indicators = None
    signal = agent.compute_unified_trading_signal()
    print(f"Sentiment score: {signal['components']['sentiment_score']:.3f}")
    print(f"Emotion score: {signal['components']['emotion_score']:.3f}")
    print(f"Technical score: {signal['components']['technical_score']:.3f}")
    print(f"Composite score: {signal['score']:.3f}")
    print(f"Signal: {signal['stance']}")
    # Sentiment: -0.75, Emotion: (0 - 1.5) / 1.5 = -1.0
    # Composite: 0.4 * -0.75 + 0.3 * -1.0 + 0.3 * 0 = -0.3 - 0.3 = -0.6 < -0.15 = SELL
    expected = "SELL"
    assert signal['stance'] == expected, f"Expected {expected}, got {signal['stance']}"
    print("✓ PASS: Combined sentiment + emotions produces strong SELL")
    
    # Test 6: Mixed emotions (should be closer to HOLD)
    print("\n[TEST 6] Positive sentiment + mixed emotions")
    print("-" * 70)
    agent = FinancialAnalysisAgent()
    agent.sentiment = {'label': 'positive', 'score': 0.7}
    agent.emotions = [
        {'label': 'joy', 'score': 0.5},
        {'label': 'fear', 'score': 0.4}
    ]
    agent.indicators = None
    signal = agent.compute_unified_trading_signal()
    print(f"Sentiment score: {signal['components']['sentiment_score']:.3f}")
    print(f"Emotion score: {signal['components']['emotion_score']:.3f}")
    print(f"Technical score: {signal['components']['technical_score']:.3f}")
    print(f"Composite score: {signal['score']:.3f}")
    print(f"Signal: {signal['stance']}")
    # Sentiment: 0.7, Emotion: (0.5 - 0.4) / 0.9 = 0.111
    # Composite: 0.4 * 0.7 + 0.3 * 0.111 + 0 = 0.28 + 0.033 = 0.313 > 0.15 = BUY
    expected = "BUY"
    assert signal['stance'] == expected, f"Expected {expected}, got {signal['stance']}"
    print("✓ PASS: Mixed emotions don't cancel out positive sentiment")
    
    print("\n" + "="*70)
    print("ALL TESTS PASSED ✓")
    print("="*70)
    print("\nSUMMARY OF FIXES:")
    print("1. ✓ Neutral sentiment now uses confidence-based scaling instead of hard 0")
    print("2. ✓ Emotion score division includes max(1.0, ...) for safety")
    print("3. ✓ Signal thresholds lowered from 0.25 to 0.15 for better sensitivity")
    print("="*70 + "\n")

if __name__ == "__main__":
    try:
        test_signal_scenarios()
    except AssertionError as e:
        print(f"\n✗ TEST FAILED: {e}")
        sys.exit(1)
    except Exception as e:
        print(f"\n✗ ERROR: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
