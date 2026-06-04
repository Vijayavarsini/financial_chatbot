#!/usr/bin/env python
"""
End-to-end integration test: Verify API and signal calculation working together
"""
import sys
import json
import time
import requests
import subprocess
import threading
from pathlib import Path

def wait_for_server(url, timeout=30):
    """Wait for server to be ready"""
    start = time.time()
    while time.time() - start < timeout:
        try:
            response = requests.get(f"{url}/docs")
            if response.status_code == 200:
                return True
        except:
            pass
        time.sleep(0.5)
    return False

def test_api_endpoint():
    """Test the /api/analyze endpoint with signal calculation"""
    
    print("\n" + "="*70)
    print("END-TO-END INTEGRATION TEST")
    print("="*70)
    
    api_url = "http://localhost:8000"
    
    # Check if server is already running
    try:
        requests.get(f"{api_url}/docs", timeout=2)
        server_running = True
        print("[INFO] Server already running")
    except:
        server_running = False
        print("[INFO] Starting server...")
        # Note: In real testing, you'd start the server here
        # For now, we'll just document what's needed
    
    if not server_running:
        print("[SKIP] Server not running - please start with: python -m uvicorn api_server:app --reload")
        print("[NOTE] Manual verification required:")
        print("  1. Ensure api_server.py is running")
        print("  2. Navigate to http://localhost:8000")
        print("  3. Upload sample financial text")
        print("  4. Verify signal shows BUY/SELL/HOLD (not always HOLD)")
        return
    
    # Test data
    sample_text = """
    Apple Inc. shows strong growth with positive outlook. The company's innovation 
    pipeline is robust with exciting new products expected. Market sentiment is bullish.
    """
    
    print("\n[1/3] Testing /api/analyze endpoint...")
    print("-" * 70)
    
    try:
        # Create form data with text (no ticker needed)
        files = {'text_input': (None, sample_text)}
        data = {'enable_emotion': True, 'enable_price': False, 'enable_fast_mode': True}
        
        # Send request
        start = time.time()
        response = requests.post(f"{api_url}/api/analyze", files=files, data=data)
        elapsed = time.time() - start
        
        if response.status_code != 200:
            print(f"ERROR: Server returned {response.status_code}")
            print(f"Response: {response.text}")
            return False
        
        result = response.json()
        request_id = result.get('request_id')
        
        print(f"Request ID: {request_id}")
        print(f"Response time: {elapsed:.2f}s")
        print(f"Status: {result.get('status')}")
        
        print("\n[2/3] Polling progress endpoint...")
        print("-" * 70)
        
        # Poll for completion
        max_polls = 60
        poll_count = 0
        while poll_count < max_polls:
            response = requests.get(f"{api_url}/api/progress/{request_id}")
            if response.status_code != 200:
                print(f"ERROR: Progress endpoint returned {response.status_code}")
                return False
            
            progress = response.json()
            status = progress.get('status')
            poll_count += 1
            
            print(f"  Poll {poll_count}: {status} ({progress.get('progress', 0)}%)")
            
            if status == 'completed':
                break
            elif status == 'failed':
                print(f"ERROR: Analysis failed: {progress.get('error')}")
                return False
            
            time.sleep(1)
        
        if status != 'completed':
            print(f"ERROR: Analysis did not complete after {max_polls} polls")
            return False
        
        print("\n[3/3] Fetching results...")
        print("-" * 70)
        
        response = requests.get(f"{api_url}/api/result/{request_id}")
        if response.status_code != 200:
            print(f"ERROR: Result endpoint returned {response.status_code}")
            return False
        
        result = response.json()
        signal = result.get('signal', {})
        
        print(f"Signal stance: {signal.get('stance')}")
        print(f"Signal confidence: {signal.get('score', 0):.3f}")
        
        components = signal.get('components', {})
        print(f"  - Sentiment: {components.get('sentiment_score', 0):.3f}")
        print(f"  - Emotion: {components.get('emotion_score', 0):.3f}")
        print(f"  - Technical: {components.get('technical_score', 0):.3f}")
        
        # Verify signal is not always HOLD
        stance = signal.get('stance', 'UNKNOWN')
        if stance == 'HOLD' and signal.get('score', 0) == 0.0:
            print(f"\nERROR: Signal returned always HOLD with 0.0 score (fix not working)")
            return False
        
        print(f"\n[SUCCESS] Signal calculation working - got {stance}")
        print("="*70 + "\n")
        return True
        
    except Exception as e:
        print(f"ERROR: {e}")
        import traceback
        traceback.print_exc()
        return False

if __name__ == "__main__":
    success = test_api_endpoint()
    sys.exit(0 if success else 1)
