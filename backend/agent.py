# backend/agent.py
"""
Agentic workflow orchestrating all copilot components.
Implements deterministic reasoning pipeline with explainability.
"""

from typing import Dict, List, Optional, Tuple
import logging
import pandas as pd
import re
from concurrent.futures import ThreadPoolExecutor

from backend.ingest import chunk_text, clean_text
from backend.rag_index import SimpleFaissIndex
from backend.summarizer import summarize_text_long
from backend.sentiment import get_sentiment, get_emotions
from backend.price_utils import fetch_price, add_indicators, simple_fusion_signal
from backend.verifier import sentence_level_support_check
from backend.safety import add_disclaimers_to_result, add_uncertainty_warning, add_confidence_badges
from config import (
    ENABLE_EMOTION_ANALYSIS, 
    ENABLE_PRICE_DATA,
    ENABLE_RAG_RETRIEVAL,
    ENABLE_SIGNAL_FUSION,
    ENABLE_VERIFICATION,
    MAX_DOCUMENT_CHARS, 
    MAX_EVIDENCE_CHUNKS,
    MAX_EMOTION_CHUNKS
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class FinancialAnalysisAgent:
    """
    Main agent that orchestrates financial text analysis with verifiable reasoning.
    
    Pipeline:
    1. Ingest: chunk and clean text
    2. RAG: build index and retrieve relevant context
    3. Summarize: generate concise summary
    4. Sentiment: analyze market mood
    5. Price: compute technical indicators
    6. Fusion: combine signals
    7. Verify: check hallucinations
    8. Output: structured insight with confidence
    """
    
    def __init__(self, ticker: Optional[str] = None):
        self.ticker = ticker
        self.rag_index = SimpleFaissIndex()
        self.index = None  # Store built index for retrieval
        self.documents = []
        self.summary = None
        self.sentiment = None
        self.emotions = None
        self.price_data = None
        self.indicators = None
        self.fusion_signal = None
        self.verification = None
        self.chunks = []
        
    def ingest_and_chunk(self, text: str, doc_id: str = "doc_1") -> List[Dict]:
        """
        Ingest raw text, clean, and create chunks with metadata.
        
        Args:
            text: Raw financial text
            doc_id: Document identifier
            
        Returns:
            List of chunk dicts with metadata
        """
        logger.info(f"Ingesting document: {doc_id}")
        text = clean_text(text)
        # Use larger chunks with more overlap for better performance
        self.chunks = chunk_text(text, max_tokens=600, overlap=100, doc_id=doc_id)
        logger.info(f"Created {len(self.chunks)} chunks")
        return self.chunks
    
    def build_rag_index(self, skip: bool = False) -> SimpleFaissIndex:
        """Build RAG index from chunks."""
        if skip:
            logger.info("Skipping RAG index build (not needed for this pipeline)")
            return self.rag_index
        logger.info("Building RAG index...")
        self.rag_index.build(self.chunks)
        self.index = self.rag_index  # Store for later use
        logger.info(f"RAG index built with {len(self.chunks)} documents")
        return self.rag_index
    
    def _extract_key_sections(self, text: str, max_chars: int = MAX_DOCUMENT_CHARS) -> str:
        """
        Extract key sections from very long documents instead of truncating.
        Uses pattern matching to find financial sections and importance scoring.
        """
        if len(text) <= max_chars:
            return text
        
        logger.info(f"Document is {len(text):,} chars, extracting key sections (max {max_chars:,})")
        
        # Strategy 1: Extract structured sections via regex
        sections = []
        patterns = [
            r"(?i)(executive summary|management discussion|risk factors|financial highlights).*?(?=\n\n|\Z)",
            r"(?i)(revenue|earnings|net income|cash flow|ebitda).*?(?=\n\n|\Z)",
            r"(?i)(outlook|guidance|forecast|future|strategy).*?(?=\n\n|\Z)",
        ]
        
        for pattern in patterns:
            matches = re.findall(pattern, text[:max_chars * 2], re.DOTALL)
            sections.extend(matches[:2])  # Max 2 per category
        
        if sections:
            extracted = ' '.join(sections)
            logger.info(f"Extracted {len(sections)} structured sections ({len(extracted):,} chars)")
            return extracted[:max_chars]
        
        # Strategy 2: Sliding window with balanced sampling
        # Take from beginning (40%), middle (30%), and end (30%)
        window_size = max_chars // 3
        beginning = text[:window_size]
        middle_start = (len(text) - window_size) // 2
        middle = text[middle_start:middle_start + window_size]
        end = text[-window_size:]
        
        combined = beginning + "\n\n[... middle section ...]\n\n" + middle + "\n\n[... end section ...]\n\n" + end
        logger.info(f"Using sliding window: beginning + middle + end = {len(combined):,} chars")
        return combined[:max_chars]
    
    def retrieve_context(self, query: str, k: int = 5) -> List[Dict]:
        """
        Retrieve relevant text chunks for a query.
        
        Args:
            query: Search query
            k: Number of results
            
        Returns:
            List of relevant chunks
        """
        logger.info(f"Retrieving top-{k} chunks for query: {query}")
        results = self.rag_index.query(query, k=k)
        logger.info(f"Retrieved {len(results)} chunks")
        return results
    
    def _select_important_chunks_for_summary(self, query: str = "key financial metrics risks outlook revenue earnings", top_k: int = 15) -> List[Dict]:
        """
        Use RAG to select most important chunks for summarization.
        
        Args:
            query: Financial concepts to prioritize
            top_k: Number of chunks to select
            
        Returns:
            List of important chunks in document order
        """
        if not self.index or not self.chunks:
            # Fallback to first N chunks
            return self.chunks[:top_k]
        
        # Retrieve most relevant chunks
        retrieved = self.index.query(query, k=min(top_k, len(self.chunks)))
        important_chunk_ids = {doc['id'] for doc in retrieved}
        
        # Preserve document order while selecting important chunks
        selected = [chunk for chunk in self.chunks if chunk['id'] in important_chunk_ids]
        
        logger.info(f"Selected {len(selected)} important chunks from {len(self.chunks)} total using RAG")
        return selected[:top_k]
    
    def summarize(self, text: str, use_rag_guidance: bool = True) -> str:
        """
        Generate abstractive summary, optionally using RAG to select important chunks.
        
        Args:
            text: Text to summarize
            use_rag_guidance: If True and index exists, use RAG to select important chunks
        """
        logger.info("Generating summary...")
        
        # If RAG guidance enabled and index exists, select important chunks first
        if use_rag_guidance and self.index and self.chunks:
            logger.info("Using RAG-guided chunk selection for summarization")
            important_chunks = self._select_important_chunks_for_summary(top_k=20)  # Increase chunks for detailed summary
            # Combine important chunks for summarization
            rag_guided_text = ' '.join([c['text'] for c in important_chunks])
            logger.info(f"RAG-guided text: {len(rag_guided_text):,} chars from {len(important_chunks)} chunks")
            self.summary = summarize_text_long(rag_guided_text)
        else:
            logger.info(f"Direct summarization of {len(text):,} chars")
            self.summary = summarize_text_long(text)
        
        logger.info(f"Summary: {self.summary[:100]}...")
        return self.summary
    
    def analyze_sentiment(self, text: str, include_explainability: bool = False) -> Dict:
        """Analyze sentiment and extract polarity."""
        logger.info("Analyzing sentiment...")
        self.sentiment = get_sentiment(text, explain=include_explainability)
        logger.info(f"Sentiment: {self.sentiment['label']}")
        return self.sentiment
    
    def analyze_emotions(self, text: str) -> List[Dict]:
        """Analyze emotional signals."""
        logger.info("Analyzing emotions...")
        self.emotions = get_emotions(text)
        top_emotions = sorted(self.emotions[0], key=lambda x: x['score'], reverse=True)[:3]
        logger.info(f"Top emotions: {[e['label'] for e in top_emotions]}")
        return top_emotions

    def _analyze_emotions_text(self, text: str) -> List[Dict]:
        """Run emotion analysis with chunk limits for performance."""
        logger.info("Running emotion analysis (optimized with chunk limit)")
        emotion_text = ' '.join([c['text'] for c in self.chunks[:MAX_EMOTION_CHUNKS]])
        emotions_raw = get_emotions(emotion_text[:2000])
        if emotions_raw and len(emotions_raw) > 0 and isinstance(emotions_raw[0], list):
            emotions = sorted(emotions_raw[0], key=lambda x: x['score'], reverse=True)[:3]
        else:
            emotions = []
        logger.info(f"Detected {len(emotions)} top emotions")
        return emotions
    
    def fetch_price_data(self, period: str = '3mo') -> Dict:
        """Fetch price data and compute indicators."""
        if not self.ticker:
            logger.warning("No ticker provided; skipping price data")
            return {}
        
        logger.info(f"Fetching price data for {self.ticker}...")
        try:
            self.price_data = fetch_price(self.ticker, period=period)
            if self.price_data is None or self.price_data.empty:
                self.indicators = None
                return {'error': 'No price data available'}

            self.indicators = add_indicators(self.price_data)
            if self.indicators is None or self.indicators.empty:
                return {'error': 'Price indicators unavailable'}

            latest = self.indicators.iloc[-1]
            logger.info(f"Latest price: ${latest['Close']:.2f}, RSI: {latest['rsi_14']:.2f}")
            return {
                'ticker': self.ticker,
                'latest_close': float(latest['Close']),
                'sma_10': float(latest['sma_10']) if pd.notna(latest['sma_10']) else None,
                'sma_50': float(latest['sma_50']) if pd.notna(latest['sma_50']) else None,
                'rsi_14': float(latest['rsi_14']) if pd.notna(latest['rsi_14']) else None,
                'ret_1d': float(latest['ret_1d']) if pd.notna(latest['ret_1d']) else None,
                'data': self.price_data,
                'indicators': self.indicators
            }
        except Exception as e:
            logger.error(f"Error fetching price data: {e}")
            self.indicators = None
            return {'error': f"Price data fetch failed: {e}"}
    
    def compute_fusion_signal(self) -> Dict:
        """
        Combine text sentiment with price momentum.
        Returns interpretable stance and confidence.
        """
        logger.info("Computing fusion signal...")

        # Default sentiment (neutral) if not available
        if not self.sentiment:
            logger.warning("Missing sentiment for fusion; defaulting to neutral")
            self.sentiment = {'label': 'neutral', 'score': 1.0}

        # Sentiment to score
        label = self.sentiment['label'].lower()
        confidence = self.sentiment.get('score', 1.0)
        
        # For neutral sentiment, use confidence directly (0-1 range)
        # For positive/negative, multiply direction by confidence (-1 to 1 range)
        if label == 'neutral':
            sentiment_score = confidence
        elif label == 'positive':
            sentiment_score = 1.0 * confidence
        elif label == 'negative':
            sentiment_score = -1.0 * confidence
        else:
            sentiment_score = 0.0

        # Price momentum (optional)
        if self.indicators is not None and len(self.indicators) > 0:
            latest = self.indicators.iloc[-1]
            stance, score = simple_fusion_signal(sentiment_score, latest)
            momentum_score = float(score) - float(sentiment_score)
        else:
            # Fallback: sentiment only
            if label == 'positive' and sentiment_score > 0.25:
                stance, score = 'BUY', sentiment_score
            elif label == 'negative' and sentiment_score < -0.25:
                stance, score = 'SELL', sentiment_score
            elif label == 'neutral':
                # For neutral sentiment, score represents confidence strength
                stance, score = 'HOLD', sentiment_score
            else:
                stance, score = 'HOLD', 0.0
            momentum_score = None

        components = {
            'sentiment_score': float(sentiment_score),
            'label': self.sentiment['label']
        }
        if momentum_score is not None:
            components['momentum_score'] = float(momentum_score)

        self.fusion_signal = {
            'stance': stance,
            'score': float(score),
            'components': components
        }
        logger.info(f"Fusion signal: {stance} (score={score:.3f})")
        return self.fusion_signal
    
    def _format_signal(self, stance, score):
        """Helper to format signal consistently."""
        return stance, float(score)
    
    def compute_unified_trading_signal(self) -> Dict:
        """
        Unified trading signal combining ALL data sources:
        - Text sentiment
        - Emotion analysis
        - Technical indicators (SMA, RSI) from CSV if available
        
        Returns a single comprehensive BUY/HOLD/SELL stance with composite confidence.
        """
        logger.info("Computing unified trading signal...")
        
        # Initialize sentiment score
        sentiment_score = 0.0
        if self.sentiment:
            label = self.sentiment['label'].lower()
            confidence = self.sentiment.get('score', 0.5)
            if label == 'positive':
                sentiment_score = confidence
            elif label == 'negative':
                sentiment_score = -confidence
            else:
                # Neutral: use confidence-based scaling instead of hard 0
                sentiment_score = (confidence - 0.5) * 0.2  # Scale neutral sentiment
        
        logger.info(f"Sentiment score: {sentiment_score:.3f}")
        
        # Aggregate emotion scores
        emotion_score = 0.0
        if self.emotions:
            # Extract emotion strength: positive emotions (joy, surprise) boost signal, negative emotions (fear, anger, sadness) weaken it
            positive_emotions = {'joy', 'surprise', 'optimism'}
            negative_emotions = {'fear', 'anger', 'sadness', 'pessimism'}
            
            positive_strength = sum(e['score'] for e in self.emotions if e['label'].lower() in positive_emotions)
            negative_strength = sum(e['score'] for e in self.emotions if e['label'].lower() in negative_emotions)
            emotion_score = (positive_strength - negative_strength) / max(1.0, positive_strength + negative_strength)
        
        logger.info(f"Emotion score: {emotion_score:.3f}")
        
        # Technical signal from CSV indicators
        technical_score = 0.0
        technical_signal = None
        if self.indicators is not None and len(self.indicators) > 0:
            latest = self.indicators.iloc[-1]
            
            # RSI signal
            rsi = latest.get('rsi_14')
            if pd.notna(rsi):
                if rsi < 30:
                    rsi_signal = 0.8  # Oversold, strong buy
                elif rsi < 40:
                    rsi_signal = 0.4
                elif rsi > 70:
                    rsi_signal = -0.8  # Overbought, strong sell
                elif rsi > 60:
                    rsi_signal = -0.4
                else:
                    rsi_signal = 0.0  # Neutral
            else:
                rsi_signal = 0.0
            
            # SMA signal (price vs moving averages)
            current_price = latest.get('Close')
            sma_10 = latest.get('sma_10')
            sma_50 = latest.get('sma_50')
            
            sma_signal = 0.0
            if pd.notna(current_price) and pd.notna(sma_10):
                if current_price > sma_10:
                    sma_signal += 0.3
                else:
                    sma_signal -= 0.3
            
            if pd.notna(sma_10) and pd.notna(sma_50):
                if sma_10 > sma_50:
                    sma_signal += 0.2  # Bullish crossover
                else:
                    sma_signal -= 0.2
            
            # Combine technical indicators
            technical_score = (rsi_signal + sma_signal) / 2.0
            
            if technical_score > 0.15:
                technical_signal = 'BUY'
            elif technical_score < -0.15:
                technical_signal = 'SELL'
            else:
                technical_signal = 'HOLD'
            
            logger.info(f"Technical score: {technical_score:.3f} ({technical_signal})")
        
        # Composite signal: 40% sentiment, 30% emotion, 30% technical
        weights = {'sentiment': 0.40, 'emotion': 0.30, 'technical': 0.30}
        composite_score = (
            weights['sentiment'] * sentiment_score +
            weights['emotion'] * emotion_score +
            weights['technical'] * technical_score
        )
        
        # Determine stance (lowered thresholds from 0.25 to 0.15 for better sensitivity)
        if composite_score > 0.15:
            stance = 'BUY'
        elif composite_score < -0.15:
            stance = 'SELL'
        else:
            stance = 'HOLD'
        
        self.fusion_signal = {
            'stance': stance,
            'score': float(composite_score),
            'components': {
                'sentiment_score': float(sentiment_score),
                'emotion_score': float(emotion_score),
                'technical_score': float(technical_score),
                'sentiment_label': self.sentiment['label'] if self.sentiment else 'unknown',
                'technical_signal': technical_signal
            }
        }
        
        logger.info(f"Unified signal: {stance} (composite score={composite_score:.3f})")
        return self.fusion_signal
    
    def verify_output(self, output_text: str, max_evidence_chunks: int = 20) -> Dict:
        """
        Check generated output against retrieved documents.
        Computes support ratio and flags hallucinations.
        """
        logger.info("Verifying output...")
        
        if not self.chunks:
            logger.warning("No documents available for verification")
            return {'support_ratio': 0.0, 'signal': 'UNKNOWN', 'details': []}
        
        # Use RAG retrieval to find most relevant evidence chunks instead of first N
        if self.index and output_text:
            logger.info("Using RAG to retrieve relevant evidence chunks")
            evidence_chunks = self.index.query(output_text, k=min(max_evidence_chunks, 30))
        else:
            # Fallback: use configured chunk limit
            evidence_chunks = self.chunks[:max_evidence_chunks]
        
        logger.info(f"Using {len(evidence_chunks)} chunks for verification (of {len(self.chunks)} total)")
        
        verification = sentence_level_support_check(
            output_text,
            evidence_chunks,
            entailment_threshold=0.6,
            lexical_threshold=0.3
        )
        
        self.verification = {
            'support_ratio': verification.support_ratio,
            'signal': verification.signal,
            'details': verification.details
        }
        
        logger.info(f"Verification complete: {verification.signal} confidence ({verification.support_ratio:.1%} supported)")
        return self.verification
    
    def run_full_pipeline(
        self,
        text: str,
        ticker: Optional[str] = None,
        doc_id: str = "doc_1",
        verify: bool = False,
        include_sentiment: bool = True,
        include_emotions: bool = False,
        include_price_analysis: bool = False,
        fast_mode: bool = False,
        include_explainability: bool = False,
    ) -> Dict:
        """
        Execute full analysis pipeline and return structured output.
        
        Args:
            text: Financial document text
            ticker: Optional stock ticker
            doc_id: Document identifier
            verify: Whether to verify output
            
        Returns:
            Comprehensive analysis report
        """
        logger.info("=" * 60)
        logger.info("Starting Financial Analysis Pipeline")
        logger.info("=" * 60)
        
        self.ticker = None

        use_sentiment = include_sentiment
        use_emotions = include_emotions and ENABLE_EMOTION_ANALYSIS and not fast_mode
        use_price = False
        use_verify = verify and ENABLE_VERIFICATION and not fast_mode
        use_rag = ENABLE_RAG_RETRIEVAL and not fast_mode
        
        # Step 1: Ingest
        self.ingest_and_chunk(text, doc_id)

        text_for_summary = self._extract_key_sections(text)

        sentiment = None
        emotions = []
        price_info = {}

        # Step 2: Run independent tasks in parallel (RAG, sentiment, emotions)
        with ThreadPoolExecutor(max_workers=3) as executor:
            rag_future = executor.submit(self.build_rag_index, skip=not use_rag) if use_rag else None
            sentiment_future = executor.submit(self.analyze_sentiment, text[:1000], include_explainability) if use_sentiment else None
            emotion_future = executor.submit(self._analyze_emotions_text, text) if use_emotions else None

            # Step 3: Summarize (wait for RAG if needed for guidance)
            if use_rag and rag_future:
                rag_future.result()
            summary = self.summarize(text_for_summary, use_rag_guidance=use_rag)

            if sentiment_future:
                sentiment = sentiment_future.result()

            if emotion_future:
                emotions = emotion_future.result()
            else:
                if not include_emotions:
                    logger.info("Emotion analysis skipped by request")
                elif not ENABLE_EMOTION_ANALYSIS:
                    logger.info("Emotion analysis disabled in config")
                else:
                    logger.info("Emotion analysis skipped in fast mode")
        price_summary = None
        price_error = None
        
        # Step 7: Unified trading signal
        if ENABLE_SIGNAL_FUSION and use_sentiment:
            fusion = self.compute_unified_trading_signal()
        else:
            fusion = None
        
        # Step 8: Verification using RAG-retrieved context
        if use_verify:
            logger.info("Running verification with RAG-retrieved evidence")
            verification = self.verify_output(summary, max_evidence_chunks=MAX_EVIDENCE_CHUNKS)
        else:
            signal = 'FAST_MODE' if fast_mode else 'SKIPPED'
            verification = {'support_ratio': 1.0, 'signal': signal, 'details': []}

        rag_evidence = []
        if use_rag and self.index and summary:
            query = summary[:500]
            evidence_chunks = self.index.query(query, k=5)
            rag_evidence = [
                {
                    'id': c.get('id'),
                    'doc_id': c.get('doc_id'),
                    'position': c.get('position'),
                    'text': c.get('text')
                }
                for c in evidence_chunks
            ]
        
        # Step 9: Compile report
        report = {
            'status': 'success',
            'document_id': doc_id,
            'chunks_count': len(self.chunks),
            'summary': summary,
            'sentiment': {
                'label': sentiment['label'],
                'score': float(sentiment['score']),
                'word_attribution': sentiment.get('word_attribution', []) if include_explainability else []
            } if sentiment else None,
            'emotions': [
                {'label': e['label'], 'score': float(e['score'])}
                for e in emotions
            ],
            'price': price_summary,
            'price_error': price_error,
            'signal': fusion,
            'verification': verification,
            'rag_evidence': rag_evidence,
            'options': {
                'fast_mode': fast_mode,
                'include_sentiment': include_sentiment,
                'include_emotions': include_emotions,
                'include_price_analysis': include_price_analysis,
                'verify': verify,
                'include_explainability': include_explainability,
            },
            'disclaimer': (
                "DISCLAIMER: This analysis is for educational and informational purposes only. "
                "It does not constitute financial advice, investment recommendation, or an offer to buy/sell. "
                "Past performance does not guarantee future results. Consult a qualified financial advisor before trading."
            )
        }
        
        logger.info("=" * 60)
        logger.info("Pipeline Complete")
        logger.info("=" * 60)
        
        # Phase 5: Integrate Safety Layer (disclaimers, confidence badges, warnings)
        report = add_disclaimers_to_result(report)
        report = add_uncertainty_warning(report, low_confidence_threshold=0.6)
        report = add_confidence_badges(report)
        
        return report


# Helper function for direct usage
def analyze_financial_text(
    text: str,
    ticker: Optional[str] = None,
    doc_id: str = "default"
) -> Dict:
    """Convenience function to run full pipeline."""
    agent = FinancialAnalysisAgent(ticker=ticker)
    return agent.run_full_pipeline(text, ticker=ticker, doc_id=doc_id)
