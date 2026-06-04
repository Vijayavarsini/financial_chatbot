# backend/ingest.py
import re
from typing import List, Dict
from nltk.tokenize import sent_tokenize
import nltk

_PUNKT_TAB_RESOURCE = "tokenizers/punkt"

def _safe_sent_tokenize(text: str) -> List[str]:
    try:
        nltk.data.find(_PUNKT_TAB_RESOURCE)
    except LookupError:
        try:
            nltk.download("punkt", quiet=True)
        except Exception:
            return [s for s in re.split(r"(?<=[.!?])\s+", text.strip()) if s]
    return sent_tokenize(text)

def clean_text(text: str) -> str:
    text = re.sub(r'\s+', ' ', text).strip()
    return text

def chunk_text(text: str, max_tokens: int = 400, overlap: int = 50, doc_id: str = "default") -> List[Dict]:
    """
    Chunk text into overlapping segments with metadata.
    
    Args:
        text: Raw text to chunk
        max_tokens: Maximum tokens per chunk (word-based approximation)
        overlap: Overlap tokens between chunks
        doc_id: Document identifier for tracking provenance
        
    Returns:
        List of dicts with keys: 'id', 'text', 'position', 'doc_id', 'meta'
    """
    sents = _safe_sent_tokenize(text)
    chunks = []
    cur = []
    cur_len = 0
    chunk_idx = 0
    
    for s in sents:
        l = len(s.split())
        if cur_len + l > max_tokens:
            chunk_text_str = ' '.join(cur)
            chunks.append({
                'id': f"{doc_id}_chunk_{chunk_idx}",
                'text': clean_text(chunk_text_str),
                'position': chunk_idx,
                'doc_id': doc_id,
                'meta': {'chunk_index': chunk_idx, 'token_count': cur_len}
            })
            chunk_idx += 1
            
            # overlap: keep last `overlap` words as new start
            if overlap > 0:
                tail = ' '.join((' '.join(cur)).split()[-overlap:])
                cur = [tail]
                cur_len = len(tail.split())
            else:
                cur = []
                cur_len = 0
        cur.append(s)
        cur_len += l
        
    if cur:
        chunk_text_str = ' '.join(cur)
        chunks.append({
            'id': f"{doc_id}_chunk_{chunk_idx}",
            'text': clean_text(chunk_text_str),
            'position': chunk_idx,
            'doc_id': doc_id,
            'meta': {'chunk_index': chunk_idx, 'token_count': cur_len}
        })
    
    return chunks
