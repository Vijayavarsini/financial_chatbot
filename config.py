# config.py
"""
Configuration for the Financial Research Copilot
Centralized settings for models, thresholds, and hyperparameters
"""

import os
import torch
import logging
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Force CPU usage and disable accelerate-based memory optimizations to prevent 'meta tensor' errors
os.environ["ACCELERATE_USE_CPU"] = "true"
os.environ["USE_ACCELERATE"] = "false" # Explicitly disable accelerate for transformers
os.environ["TRANSFORMERS_VERBOSITY"] = "error"
os.environ["FORCE_CPU"] = "1"

# ==================== API KEYS ====================

GROQ_API_KEY = os.getenv('GROQ_API_KEY')
HUGGINGFACE_API_KEY = os.getenv('HUGGINGFACE_API_KEY')

# ==================== GROQ CONFIGURATION ====================

USE_GROQ = True if GROQ_API_KEY else False
GROQ_MODEL = "llama-3.3-70b-versatile"  # Best for detailed financial analysis
# Alternative models:
# "mixtral-8x7b-32768" - Better for very long contexts
# "llama-3.1-8b-instant" - Faster, lighter model
# NOTE: "llama-3.1-70b-versatile" was decommissioned by Groq

# ==================== DEVICE CONFIGURATION ====================

# Auto-detect GPU availability
USE_GPU = torch.cuda.is_available()
DEVICE = 0 if USE_GPU else -1
MODEL_DTYPE = torch.float16 if USE_GPU else torch.float32

if USE_GPU:
    logging.info(f"🚀 GPU detected: {torch.cuda.get_device_name(0)}")
else:
    logging.info("💻 Using CPU (no CUDA available)")

# ==================== MODEL CONFIGURATION ====================

# Hugging Face hosted inference (modelized replacement for heuristics)
USE_HF_HOSTED_INFERENCE = True if HUGGINGFACE_API_KEY else False
HF_REQUEST_TIMEOUT_SEC = float(os.getenv('HF_REQUEST_TIMEOUT_SEC', '1.4'))
HF_MAX_RETRIES = int(os.getenv('HF_MAX_RETRIES', '1'))
HF_CACHE_SIZE = int(os.getenv('HF_CACHE_SIZE', '512'))
HF_CACHE_TTL_SEC = int(os.getenv('HF_CACHE_TTL_SEC', '900'))

HF_SENTIMENT_MODEL = os.getenv('HF_SENTIMENT_MODEL', 'ProsusAI/finbert')
HF_EMBEDDING_MODEL = os.getenv('HF_EMBEDDING_MODEL', 'sentence-transformers/all-MiniLM-L6-v2')
HF_ZERO_SHOT_MODEL = os.getenv('HF_ZERO_SHOT_MODEL', 'typeform/distilbert-base-uncased-mnli')

# Phased rollout flags for modelized features
ENABLE_MODELIZED_FALLBACK_SENTIMENT = os.getenv('ENABLE_MODELIZED_FALLBACK_SENTIMENT', 'true').lower() == 'true'
ENABLE_MODELIZED_RISK_DETECTION = os.getenv('ENABLE_MODELIZED_RISK_DETECTION', 'true').lower() == 'true'
ENABLE_MODELIZED_RECOMMENDATION = os.getenv('ENABLE_MODELIZED_RECOMMENDATION', 'true').lower() == 'true'
ENABLE_MODELIZED_CHAT_RANKING = os.getenv('ENABLE_MODELIZED_CHAT_RANKING', 'true').lower() == 'true'
ENABLE_MODELIZED_VERIFIER = os.getenv('ENABLE_MODELIZED_VERIFIER', 'true').lower() == 'true'

# Embedding Model
EMBEDDING_MODEL = "all-MiniLM-L6-v2"
EMBEDDING_DIM = 384

# Sentiment Model
SENTIMENT_MODEL = "cardiffnlp/twitter-roberta-base-sentiment"
# Emotion Model
EMOTION_MODEL = "j-hartmann/emotion-english-distilroberta-base"

# Summarization Model (faster default for CPU)
SUMMARIZATION_MODEL = "sshleifer/distilbart-cnn-12-6"

# NLI/Verification Model
NLI_MODEL = os.getenv('NLI_MODEL', 'facebook/bart-large-mnli')

# ==================== CHUNKING PARAMETERS ====================

CHUNK_MAX_TOKENS = 400
CHUNK_OVERLAP_TOKENS = 50

# ==================== RAG PARAMETERS ====================

RAG_TOP_K = 5  # Number of chunks to retrieve
EMBEDDING_BATCH_SIZE = 32

# ==================== SUMMARIZATION PARAMETERS ====================

# Transformer-based summarization (fallback)
SUMMARY_MAX_LENGTH = 140
SUMMARY_MIN_LENGTH = 50

# Groq-based summarization (detailed)
GROQ_SUMMARY_MIN_SENTENCES = 7
GROQ_SUMMARY_MAX_SENTENCES = 9
GROQ_SUMMARY_MIN_WORDS = 150
GROQ_SUMMARY_MAX_WORDS = 300
GROQ_MAX_TOKENS = 1200  # Increased for detailed 7-9 sentence summaries (~800-1000 tokens needed)

# ==================== VERIFICATION PARAMETERS ====================

# Entailment-based verification
ENTAILMENT_THRESHOLD = 0.6
ENTAILMENT_WEIGHT = 0.6

# Lexical overlap verification
LEXICAL_THRESHOLD = 0.3
LEXICAL_WEIGHT = 0.4
VERIFIER_TOP_K_CANDIDATES = int(os.getenv('VERIFIER_TOP_K_CANDIDATES', '4'))
VERIFIER_SEMANTIC_THRESHOLD = float(os.getenv('VERIFIER_SEMANTIC_THRESHOLD', '0.52'))

# ==================== SIGNAL FUSION ====================

# Text sentiment weight vs price momentum weight
SENTIMENT_WEIGHT = 0.7
PRICE_MOMENTUM_WEIGHT = 0.3

# Stance thresholds
BUY_THRESHOLD = 0.25
SELL_THRESHOLD = -0.25

# ==================== PRICE DATA ====================

DEFAULT_PRICE_PERIOD = "3mo"
DEFAULT_PRICE_INTERVAL = "1d"

# Technical indicators
SMA_SHORT_WINDOW = 10
SMA_LONG_WINDOW = 50
RSI_WINDOW = 14

# ==================== TECHNICAL ANALYSIS ====================

# Feature flag for optional stock CSV analysis
ENABLE_TECHNICAL_ANALYSIS = True

# File upload limits
MAX_STOCK_CSV_SIZE = 5 * 1024 * 1024  # 5 MB

# Technical indicator periods
SMA_SHORT_PERIOD = 20   # Short-term moving average
SMA_LONG_PERIOD = 50    # Long-term moving average
RSI_PERIOD = 14         # RSI calculation period
# Data requirements
MIN_STOCK_DATA_ROWS = 14  # Minimum rows needed for RSI calculation

# Trading signal thresholds
RSI_OVERSOLD_THRESHOLD = 30   # Below this = oversold (buy signal)
RSI_OVERBOUGHT_THRESHOLD = 70  # Above this = overbought (sell signal)

# ==================== UI PARAMETERS ====================

# Streamlit page config
STREAMLIT_LAYOUT = "wide"
STREAMLIT_THEME = "light"

# Display options
SHOW_RAG_CHUNKS = True
MAX_CHUNKS_DISPLAY = 5
SHOW_VERIFICATION_DETAILS = True

# ==================== LOGGING ====================

LOG_LEVEL = "INFO"
LOG_FORMAT = "%(asctime)s - %(name)s - %(levelname)s - %(message)s"

# ==================== SAFETY & COMPLIANCE ====================

DISCLAIMER = """
IMPORTANT DISCLAIMER: This system is for educational and informational purposes only.
It does NOT constitute financial advice, investment recommendations, or an offer to buy/sell securities.
Past performance does not guarantee future results. Markets involve substantial risk.
Consult a qualified financial advisor before making trading decisions.
"""

# ==================== FEATURE FLAGS ====================

ENABLE_RAG_RETRIEVAL = True
ENABLE_VERIFICATION = True  # Enabled by default; fast mode can skip
ENABLE_PRICE_DATA = True
ENABLE_SIGNAL_FUSION = True
ENABLE_EMOTION_ANALYSIS = True

# Processing limits
MAX_DOCUMENT_CHARS = 120000  # Reduce upper bound for faster runs
MAX_SUMMARY_CHUNKS = 4  # Fewer chunks = faster summarization
MAX_EMOTION_CHUNKS = 1  # Limit chunks for emotion analysis (optimization)
MAX_EVIDENCE_CHUNKS = 8  # Smaller evidence set for faster verification

# Explainability (LIME on Transformers sentiment pipeline)
ENABLE_SENTIMENT_EXPLAINABILITY = True
SENTIMENT_EXPLAINABILITY_MAX_CHARS = 512
SENTIMENT_EXPLAINABILITY_MAX_WORDS = 45
SENTIMENT_EXPLAINABILITY_NUM_SAMPLES = 500
SENTIMENT_EXPLAINABILITY_CACHE_SIZE = 128

# ==================== TIMEOUTS ====================

MODEL_LOAD_TIMEOUT = 300  # seconds
PRICE_FETCH_TIMEOUT = 30  # seconds
