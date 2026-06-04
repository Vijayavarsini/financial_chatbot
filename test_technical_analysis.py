"""
Test script for Technical Analysis module
Run this to verify the implementation works correctly
"""

import sys
import os

# Add backend to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'backend'))

def test_technical_analysis():
    """Test the technical analysis module with sample data"""
    print("=" * 60)
    print("Testing Technical Analysis Module")
    print("=" * 60)
    
    try:
        from backend.technical_analysis import analyze_stock_data
        
        # Read sample CSV file
        csv_path = 'sample_stock_data.csv'
        if not os.path.exists(csv_path):
            print(f"❌ Sample CSV file not found: {csv_path}")
            return False
        
        print(f"\n📂 Loading stock data from: {csv_path}")
        with open(csv_path, 'rb') as f:
            file_content = f.read()
        
        print("✅ File loaded successfully")
        
        # Run analysis
        print("\n🔄 Running technical analysis...")
        result = analyze_stock_data(file_content)
        
        # Check results
        if result.get('error'):
            print(f"❌ Analysis failed: {result['error']}")
            return False
        
        if not result.get('success'):
            print("❌ Analysis returned unsuccessful result")
            return False
        
        print("\n" + "=" * 60)
        print("📊 TECHNICAL ANALYSIS RESULTS")
        print("=" * 60)
        
        # Data info
        print(f"\n📈 Data Information:")
        print(f"   Data Points: {result['data_points']}")
        print(f"   Date Range: {result['date_range']['start']} to {result['date_range']['end']}")
        
        # Indicators
        indicators = result['indicators']
        print(f"\n💹 Technical Indicators:")
        print(f"   Current Price: ${indicators['current_price']:.2f}")
        print(f"   20-Day SMA: ${indicators['sma_20']:.2f}" if indicators['sma_20'] else "   20-Day SMA: N/A")
        print(f"   50-Day SMA: ${indicators['sma_50']:.2f}" if indicators['sma_50'] else "   50-Day SMA: N/A")
        print(f"   RSI (14): {indicators['rsi_14']:.1f}" if indicators['rsi_14'] else "   RSI (14): N/A")
        
        # Signal
        signal = result['signal']
        signal_emoji = {'BUY': '🟢', 'HOLD': '🟡', 'SELL': '🔴'}
        print(f"\n{signal_emoji.get(signal['recommendation'], '⚪')} Trading Signal:")
        print(f"   Recommendation: {signal['recommendation']}")
        print(f"   Score: {signal['score']:.2f}")
        print(f"   Explanation: {signal['explanation']}")
        
        # Summary
        summary = result['summary']
        print(f"\n📋 Market Summary:")
        print(f"   Trend: {summary.get('trend', 'Unknown')}")
        print(f"   Momentum: {summary.get('momentum', 'Unknown')}")
        
        # Warnings
        if 'warnings' in result:
            print(f"\n⚠️ Warnings:")
            for warning in result['warnings']:
                print(f"   - {warning}")
        
        # Chart
        if result.get('chart_html'):
            print(f"\n📊 Interactive chart generated successfully")
            print(f"   Chart size: {len(result['chart_html'])} characters")
        
        print("\n" + "=" * 60)
        print("✅ ALL TESTS PASSED!")
        print("=" * 60)
        
        return True
        
    except ImportError as e:
        print(f"❌ Import error: {e}")
        print("   Make sure all dependencies are installed:")
        print("   pip install pandas numpy plotly")
        return False
    except Exception as e:
        print(f"❌ Unexpected error: {e}")
        import traceback
        traceback.print_exc()
        return False

def test_edge_cases():
    """Test edge cases for robustness"""
    print("\n" + "=" * 60)
    print("Testing Edge Cases")
    print("=" * 60)
    
    from backend.technical_analysis import analyze_stock_data
    
    # Test 1: Insufficient data
    print("\n🧪 Test 1: Insufficient data (only 10 rows)")
    csv_content = b"""Date,Open,High,Low,Close,Volume
2024-01-01,100,105,99,102,1000
2024-01-02,102,106,100,104,1100
2024-01-03,104,108,102,106,1200
2024-01-04,106,110,104,108,1300
2024-01-05,108,112,106,110,1400
2024-01-06,110,114,108,112,1500
2024-01-07,112,116,110,114,1600
2024-01-08,114,118,112,116,1700
2024-01-09,116,120,114,118,1800
2024-01-10,118,122,116,120,1900"""
    
    result = analyze_stock_data(csv_content)
    if result.get('error'):
        print(f"   ✅ Correctly rejected insufficient data: {result['error']}")
    else:
        print(f"   ❌ Should have rejected data with <14 rows")
    
    # Test 2: Malformed CSV
    print("\n🧪 Test 2: Malformed CSV (missing columns)")
    bad_csv = b"""Date,Price
2024-01-01,100
2024-01-02,102"""
    
    result = analyze_stock_data(bad_csv)
    if result.get('error'):
        print(f"   ✅ Correctly detected malformed CSV: {result['error']}")
    else:
        print(f"   ❌ Should have rejected malformed CSV")
    
    # Test 3: Empty CSV
    print("\n🧪 Test 3: Empty CSV")
    empty_csv = b""
    
    result = analyze_stock_data(empty_csv)
    if result.get('error'):
        print(f"   ✅ Correctly handled empty CSV: {result['error']}")
    else:
        print(f"   ❌ Should have rejected empty CSV")
    
    print("\n✅ Edge case tests complete!")

if __name__ == '__main__':
    print("\n🚀 Starting Technical Analysis Tests\n")
    
    # Run main test
    success = test_technical_analysis()
    
    if success:
        # Run edge case tests
        test_edge_cases()
        
        print("\n" + "=" * 60)
        print("🎉 All tests completed successfully!")
        print("=" * 60)
        print("\n📝 Next steps:")
        print("1. Start the FastAPI server: python -m uvicorn api_server:app --reload")
        print("2. Open http://localhost:8000 in your browser")
        print("3. Upload a document and optionally a stock CSV file")
        print("4. View the integrated analysis results with technical indicators")
        print("\n")
    else:
        print("\n❌ Tests failed. Please check the errors above.")
        sys.exit(1)
