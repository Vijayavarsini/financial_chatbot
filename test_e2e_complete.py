#!/usr/bin/env python3
"""
END-TO-END SYSTEM TEST
Tests all major flows: analysis, export, chat
Run this after starting the API server
"""

import requests
import time
import json
import sys

API_BASE = "http://localhost:8000"
TEXT_TO_ANALYZE = "Apple announced record-breaking Q4 2023 earnings with $119.6B in revenue, up 15% YoY. iPhone sales surged 28% driven by new Pro models. However, concerns about Chinese market softness and potential regulatory headwinds in the EU present risks."

def colored(text, color):
    colors = {
        'green': '\033[92m',
        'red': '\033[91m',
        'yellow': '\033[93m',
        'blue': '\033[94m',
        'reset': '\033[0m'
    }
    return f"{colors.get(color, '')}{text}{colors['reset']}"

def log_step(step_num, title):
    print(f"\n{colored(f'[STEP {step_num}]', 'blue')} {title}")
    print("─" * 60)

def log_pass(msg):
    print(f"  {colored('✓', 'green')} {msg}")

def log_fail(msg):
    print(f"  {colored('✕', 'red')} {msg}")
    return False

def test_health_check():
    """Test 1: API Server Health"""
    log_step(1, "API Server Health Check")
    try:
        response = requests.get(f"{API_BASE}/", timeout=5)
        if response.status_code in [200, 307]:  # 307 is redirect to /docs
            log_pass(f"API server responding (Status: {response.status_code})")
            return True
        else:
            return log_fail(f"API server returned {response.status_code}")
    except Exception as e:
        return log_fail(f"Cannot connect to API: {str(e)}")

def test_analyze_text():
    """Test 2: Text Analysis"""
    log_step(2, "Text Analysis Pipeline")
    
    try:
        # Submit analysis
        response = requests.post(
            f"{API_BASE}/api/analyze-text",
            json={"text": TEXT_TO_ANALYZE, "session_id": "e2e_test_session"},
            timeout=10
        )
        
        if response.status_code != 200:
            return log_fail(f"Analysis submission failed (Status: {response.status_code})")
        
        data = response.json()
        request_id = data.get('request_id')
        
        if not request_id:
            return log_fail("No request_id returned")
        
        log_pass(f"Analysis submitted (Request ID: {request_id[:8]}...)")
        
        # Poll for results
        max_polls = 10
        for poll_num in range(max_polls):
            time.sleep(3)
            result = requests.get(f"{API_BASE}/api/result/{request_id}", timeout=10)
            
            if result.status_code != 200:
                return log_fail(f"Failed to fetch results (Status: {result.status_code})")
            
            result_data = result.json()
            status = result_data.get('status')
            
            if status in ['completed', 'success']:
                log_pass(f"Analysis completed after {(poll_num + 1) * 3}s")
                
                # Verify fields
                required_fields = [
                    'summary', 'sentiment', 'emotions', 'risk_factors',
                    'verification', 'rag_evidence', 'confidence_scores',
                    'disclaimers', 'uncertainty_warnings', 'confidence_badges'
                ]
                
                missing = [f for f in required_fields if f not in result_data]
                if missing:
                    return log_fail(f"Missing fields: {', '.join(missing)}")
                
                log_pass(f"All required fields present ({len(required_fields)} fields)")
                
                # Validate data quality
                sentiment = result_data.get('sentiment', {})
                if 'score' not in sentiment or 'label' not in sentiment:
                    return log_fail("Sentiment data incomplete")
                log_pass(f"Sentiment: {sentiment['label']} ({sentiment['score']:.2f})")
                
                risk = result_data.get('risk_factors', {})
                if 'severity' in risk:
                    log_pass(f"Risk Level: {risk['severity'].upper()}")
                
                confidence = result_data.get('confidence_scores', {})
                if confidence:
                    avg_conf = sum(confidence.values()) / len(confidence) if confidence else 0
                    log_pass(f"Average Confidence: {avg_conf:.1%}")
                
                return request_id
        
        return log_fail(f"Analysis timeout after {max_polls * 3}s")
    
    except Exception as e:
        return log_fail(f"Analysis error: {str(e)}")

def test_export_functionality(request_id):
    """Test 3: Export PDF & CSV"""
    log_step(3, "Export Functionality")
    
    if not request_id:
        return log_fail("Skipped (no request_id)")
    
    # Test PDF export
    try:
        response = requests.get(
            f"{API_BASE}/api/export/{request_id}?format=pdf",
            timeout=10
        )
        
        if response.status_code != 200:
            return log_fail(f"PDF export failed (Status: {response.status_code})")
        
        pdf_size = len(response.content)
        if pdf_size < 1000:
            return log_fail(f"PDF file too small ({pdf_size} bytes)")
        
        log_pass(f"PDF export successful ({pdf_size:,} bytes)")
    except Exception as e:
        return log_fail(f"PDF export error: {str(e)}")
    
    # Test CSV export
    try:
        response = requests.get(
            f"{API_BASE}/api/export/{request_id}?format=csv",
            timeout=10
        )
        
        if response.status_code != 200:
            return log_fail(f"CSV export failed (Status: {response.status_code})")
        
        csv_size = len(response.content)
        if csv_size < 100:
            return log_fail(f"CSV file too small ({csv_size} bytes)")
        
        log_pass(f"CSV export successful ({csv_size:,} bytes)")
        return True
    except Exception as e:
        return log_fail(f"CSV export error: {str(e)}")

def test_chat_functionality():
    """Test 4: RAG Chat"""
    log_step(4, "RAG Chat Functionality")
    
    try:
        # Need to do a fresh analysis for chat since session is tied to it
        response = requests.post(
            f"{API_BASE}/api/analyze-text",
            json={"text": TEXT_TO_ANALYZE, "session_id": "chat_test_session"},
            timeout=10
        )
        
        request_id = response.json().get('request_id')
        log_pass(f"New analysis for chat test: {request_id[:8]}...")
        
        # Wait for analysis to complete
        time.sleep(5)
        
        # Send chat message
        chat_response = requests.post(
            f"{API_BASE}/api/chat",
            json={
                "session_id": "chat_test_session",
                "request_id": request_id,
                "user_message": "What is the main sentiment of this document?"
            },
            timeout=15
        )
        
        if chat_response.status_code != 200:
            return log_fail(f"Chat failed (Status: {chat_response.status_code})")
        
        chat_data = chat_response.json()
        answer = chat_data.get('answer')
        
        if not answer:
            return log_fail("No answer returned from chat")
        
        log_pass(f"Chat response: {answer[:80]}...")
        
        # Test chat history
        history_response = requests.get(
            f"{API_BASE}/api/chat/history/chat_test_session",
            timeout=10
        )
        
        if history_response.status_code == 200:
            history = history_response.json()
            log_pass(f"Chat history retrieved ({len(history)} messages)")
            return True
        else:
            return log_fail(f"Chat history failed (Status: {history_response.status_code})")
    
    except Exception as e:
        return log_fail(f"Chat error: {str(e)}")

def test_backend_integration():
    """Test 5: Backend Module Integration"""
    log_step(5, "Backend Module Integration")
    
    try:
        # Import and test modules directly
        from backend.agent import FinancialAnalysisAgent
        from backend.safety import add_disclaimers_to_result, add_confidence_badges
        from backend.export import generate_pdf_report, generate_csv_report
        
        log_pass("Agent module imports successfully")
        log_pass("Safety module imports successfully")
        log_pass("Export module imports successfully")
        
        # Test safety layer
        test_result = {
            "summary": "Test analysis",
            "sentiment": {"score": 0.5},
            "confidence_scores": {"overall": 0.8}
        }
        
        result_with_safety = add_disclaimers_to_result(test_result)
        if 'disclaimers' in result_with_safety:
            log_pass("Safety layer (disclaimers) works")
        
        result_with_badges = add_confidence_badges(result_with_safety)
        if 'confidence_badges' in result_with_badges:
            log_pass("Safety layer (badges) works")
        
        return True
    
    except Exception as e:
        return log_fail(f"Backend integration error: {str(e)}")

def test_ui_assets():
    """Test 6: Frontend Assets"""
    log_step(6, "Frontend Assets")
    
    try:
        # Test if static files are served
        response = requests.get(f"{API_BASE}/index.html", timeout=5)
        
        if response.status_code == 200:
            if 'Tailwind' in response.text or 'tailwindcss' in response.text:
                log_pass("Frontend index.html loaded (Tailwind CSS detected)")
            else:
                log_pass("Frontend index.html loaded")
        else:
            return log_fail(f"Frontend load failed (Status: {response.status_code})")
        
        # Check for key frontend features
        required_elements = [
            'chatButton',
            'analyzeBtn',
            'exportPdfBtn',
            'exportCsvBtn'
        ]
        
        found = sum(1 for elem in required_elements if elem in response.text)
        log_pass(f"Found {found}/{len(required_elements)} UI elements")
        
        return found >= 3
    
    except Exception as e:
        return log_fail(f"Frontend asset error: {str(e)}")

def main():
    print(colored("=" * 60, 'blue'))
    print(colored("FinCopilot - End-to-End System Test", 'blue'))
    print(colored("=" * 60, 'blue'))
    
    results = []
    
    # Run all tests
    results.append(("Health Check", test_health_check()))
    
    request_id = test_analyze_text()
    results.append(("Text Analysis", request_id != False and request_id is not None))
    
    if request_id:
        results.append(("Export (PDF/CSV)", test_export_functionality(request_id)))
        results.append(("RAG Chat", test_chat_functionality()))
    
    results.append(("Backend Integration", test_backend_integration()))
    results.append(("Frontend Assets", test_ui_assets()))
    
    # Summary
    print(f"\n{colored('=' * 60, 'blue')}")
    print(colored("TEST SUMMARY", 'blue'))
    print(colored('=' * 60, 'blue'))
    
    passed = sum(1 for name, result in results if result)
    total = len(results)
    
    for name, result in results:
        status = colored("PASS", 'green') if result else colored("FAIL", 'red')
        print(f"  {status}  {name}")
    
    print(f"\n{colored(f'Result: {passed}/{total} tests passed', 'green' if passed == total else 'red')}")
    
    if passed == total:
        print(colored("\n✓ ALL SYSTEMS OPERATIONAL - Ready for production!", 'green'))
        return 0
    else:
        print(colored("\n✕ Some tests failed - Check output above", 'red'))
        return 1

if __name__ == "__main__":
    sys.exit(main())
