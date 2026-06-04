"""
Export Module - PDF and CSV Report Generation
Generates professional reports of financial analysis results
"""

import logging
from typing import Dict, Optional
from datetime import datetime
import json

logger = logging.getLogger(__name__)


def _normalize_score_01(value, allow_negative_to_unit: bool = False) -> float:
    """Convert score-like values to 0..1 range for display/export consistency."""
    try:
        score = float(value)
    except (TypeError, ValueError):
        return 0.0
    if allow_negative_to_unit and score < 0:
        score = (score + 1.0) / 2.0
    if score > 1.0:
        score = score / 100.0
    return max(0.0, min(1.0, score))


def generate_pdf_report(analysis_result: Dict, output_path: str) -> bool:
    """
    Generate PDF report from analysis results.
    
    Args:
        analysis_result: Full analysis dict from agent pipeline
        output_path: Path where PDF should be saved
        
    Returns:
        True if successful, False otherwise
    """
    try:
        from reportlab.lib.pagesizes import letter, A4
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        from reportlab.lib.units import inch
        from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, PageBreak, Table, TableStyle, Image
        from reportlab.lib import colors
        from reportlab.lib.enums import TA_CENTER, TA_LEFT
        
        # Create PDF document
        doc = SimpleDocTemplate(
            output_path,
            pagesize=letter,
            rightMargin=0.5*inch,
            leftMargin=0.5*inch,
            topMargin=0.75*inch,
            bottomMargin=0.75*inch,
            title="Financial Analysis Report"
        )
        
        story = []
        styles = getSampleStyleSheet()
        
        # Add title
        title_style = ParagraphStyle(
            'CustomTitle',
            parent=styles['Heading1'],
            fontSize=24,
            textColor=colors.HexColor('#2E86AB'),
            spaceAfter=30,
            alignment=TA_CENTER,
            fontName='Helvetica-Bold'
        )
        story.append(Paragraph("Financial Analysis Report", title_style))
        story.append(Spacer(1, 0.2*inch))
        
        # Add date
        report_date = analysis_result.get('timestamp', datetime.now().isoformat())
        story.append(Paragraph(f"<b>Generated:</b> {report_date}", styles['Normal']))
        story.append(Spacer(1, 0.3*inch))
        
        # DISCLAIMER
        disclaimer_style = ParagraphStyle(
            'Disclaimer',
            parent=styles['Normal'],
            fontSize=9,
            textColor=colors.red,
            alignment=TA_LEFT,
            backgroundColor=colors.HexColor('#FFE6E6'),
            borderPadding=10
        )
        disclaimer = analysis_result.get('disclaimer', 
            "⚠️ DISCLAIMER: This analysis is for educational purposes only. "
            "It does not constitute financial advice. Consult a qualified advisor.")
        story.append(Paragraph(disclaimer, disclaimer_style))
        story.append(Spacer(1, 0.2*inch))
        
        # Add summary section
        story.append(Paragraph("<b style='font-size:14'>Executive Summary</b>", styles['Heading2']))
        if analysis_result.get('summary'):
            story.append(Paragraph(analysis_result['summary'], styles['Normal']))
        story.append(Spacer(1, 0.2*inch))
        
        # Add sentiment section
        if analysis_result.get('sentiment'):
            story.append(Paragraph("<b style='font-size:14'>Sentiment Analysis</b>", styles['Heading2']))
            sentiment = analysis_result['sentiment']
            sentiment_label = sentiment.get('label') or sentiment.get('overall_sentiment') or 'unknown'
            sentiment_score = _normalize_score_01(sentiment.get('score', sentiment.get('sentiment_score', 0)), allow_negative_to_unit=True)
            sentiment_text = f"Label: <b>{str(sentiment_label).upper()}</b>, " \
                            f"Confidence: <b>{sentiment_score:.1%}</b>"
            story.append(Paragraph(sentiment_text, styles['Normal']))
            story.append(Spacer(1, 0.15*inch))
        
        # Add risk section
        if analysis_result.get('risk'):
            story.append(Paragraph("<b style='font-size:14'>Risk Assessment</b>", styles['Heading2']))
            risk = analysis_result['risk']
            risk_score = _normalize_score_01(risk.get('risk_score', 0))
            risk_severity = risk.get('overall_severity') or risk.get('risk_level') or 'unknown'
            risk_text = f"Risk Score: <b>{risk_score:.0%}</b>, " \
                       f"Severity: <b>{str(risk_severity).upper()}</b>"
            story.append(Paragraph(risk_text, styles['Normal']))
            story.append(Spacer(1, 0.15*inch))
        
        # Add trading signal
        if analysis_result.get('signal'):
            story.append(Paragraph("<b style='font-size:14'>Trading Signal</b>", styles['Heading2']))
            signal = analysis_result['signal']
            signal_text = f"Recommendation: <b>{signal.get('stance', 'HOLD').upper()}</b>, " \
                         f"Score: <b>{signal.get('score', 0):.2f}</b>"
            story.append(Paragraph(signal_text, styles['Normal']))
            story.append(Spacer(1, 0.2*inch))
        
        # Add page break if more content
        story.append(PageBreak())
        
        # Add evidence section
        if analysis_result.get('rag_evidence'):
            story.append(Paragraph("<b style='font-size:14'>Evidence Sources</b>", styles['Heading2']))
            for i, source in enumerate(analysis_result['rag_evidence'][:5], 1):
                text = source.get('text', '')[:300]
                story.append(Paragraph(f"<b>[Source {i}]:</b> {text}... ", styles['Normal']))
                story.append(Spacer(1, 0.1*inch))
        
        # Build PDF
        doc.build(story)
        logger.info(f"✓ PDF report generated: {output_path}")
        return True
        
    except Exception as e:
        logger.error(f"✗ Error generating PDF: {e}")
        return False


def generate_csv_report(analysis_result: Dict, output_path: str) -> bool:
    """
    Generate CSV export of analysis results.
    
    Args:
        analysis_result: Full analysis dict
        output_path: Path where CSV should be saved
        
    Returns:
        True if successful, False otherwise
    """
    try:
        import pandas as pd
        
        # Flatten results into tabular format
        rows = []
        
        # Section 1: Metadata
        rows.append({'Section': 'Metadata', 'Key': 'Generated', 'Value': datetime.now().isoformat()})
        rows.append({'Section': 'Metadata', 'Key': 'Document ID', 'Value': analysis_result.get('document_id', 'unknown')})
        
        # Section 2: Summary
        rows.append({'Section': 'Summary', 'Key': 'Summary', 'Value': analysis_result.get('summary', '')[:200]})
        
        # Section 3: Sentiment
        if analysis_result.get('sentiment'):
            sent = analysis_result['sentiment']
            sent_label = sent.get('label') or sent.get('overall_sentiment') or ''
            sent_score = _normalize_score_01(sent.get('score', sent.get('sentiment_score', 0)), allow_negative_to_unit=True)
            rows.append({'Section': 'Sentiment', 'Key': 'Label', 'Value': sent_label})
            rows.append({'Section': 'Sentiment', 'Key': 'Score', 'Value': sent_score})
        
        # Section 4: Risk
        if analysis_result.get('risk'):
            risk = analysis_result['risk']
            risk_score = _normalize_score_01(risk.get('risk_score', 0))
            risk_severity = risk.get('overall_severity') or risk.get('risk_level') or ''
            risk_flags = risk.get('flags')
            if risk_flags is None:
                risk_flags = risk.get('risk_flags', [])
            rows.append({'Section': 'Risk', 'Key': 'Risk Score', 'Value': risk_score})
            rows.append({'Section': 'Risk', 'Key': 'Severity', 'Value': risk_severity})
            rows.append({'Section': 'Risk', 'Key': 'Flag Count', 'Value': len(risk_flags if isinstance(risk_flags, list) else [])})
        
        # Section 5: Signal
        if analysis_result.get('signal'):
            sig = analysis_result['signal']
            rows.append({'Section': 'Signal', 'Key': 'Recommendation', 'Value': sig.get('stance', '')})
            rows.append({'Section': 'Signal', 'Key': 'Score', 'Value': sig.get('score', '')})
        
        # Convert to DataFrame and save
        df = pd.DataFrame(rows)
        df.to_csv(output_path, index=False)
        logger.info(f"✓ CSV report generated: {output_path}")
        return True
        
    except Exception as e:
        logger.error(f"✗ Error generating CSV: {e}")
        return False


# API endpoint to be added to api_server.py:
"""
@app.get("/api/export/{request_id}")
async def export_analysis(request_id: str, format: str = "pdf"):
    '''Export analysis as PDF or CSV.'''
    if request_id not in analysis_results:
        raise HTTPException(status_code=404, detail="Analysis not found")
    
    result = analysis_results[request_id]
    output_path = f"/tmp/analysis_{request_id}.{format}"
    
    if format == "pdf":
        if generate_pdf_report(result, output_path):
            return FileResponse(output_path, media_type="application/pdf")
    elif format == "csv":
        if generate_csv_report(result, output_path):
            return FileResponse(output_path, media_type="text/csv")
    
    raise HTTPException(status_code=500, detail="Export failed")
"""
