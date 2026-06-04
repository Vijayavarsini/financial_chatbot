# Test if Groq is properly configured
import sys
sys.path.insert(0, 'D:\\fin-copilot')

from config import USE_GROQ, GROQ_API_KEY, GROQ_MODEL

print(f"USE_GROQ: {USE_GROQ}")
print(f"GROQ_API_KEY exists: {bool(GROQ_API_KEY)}")
print(f"GROQ_API_KEY (first 20 chars): {GROQ_API_KEY[:20] if GROQ_API_KEY else 'None'}")
print(f"GROQ_MODEL: {GROQ_MODEL}")

if USE_GROQ:
    print("\n✅ Groq is ENABLED")
    try:
        from backend.groq_summarizer import summarize_text_long_groq
        print("✅ Groq summarizer imported successfully")
        
        # Test with small text
        test_text = "The IASB published the annual IFRS taxonomy in Q1 2024. This taxonomy improves communication between preparers and users of IFRS financial statements. It includes elements for disclosures not specifically required by IFRS but commonly reported in practice."
        print(f"\nTesting Groq with {len(test_text)} char sample...")
        result = summarize_text_long_groq(test_text)
        print(f"✅ Result: {result}")
        print(f"Sentence count: {len([s for s in result.split('.') if s.strip()])}")
    except Exception as e:
        print(f"❌ Error: {e}")
        import traceback
        traceback.print_exc()
else:
    print("\n❌ Groq is DISABLED")
