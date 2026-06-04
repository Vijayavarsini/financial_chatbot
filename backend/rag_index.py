# backend/rag_index.py
"""
Provides a SimpleFaissIndex class. If faiss is installed it uses FAISS;
otherwise it falls back to an in-memory cosine-similarity index implementation.
This lets the rest of the app import SimpleFaissIndex unconditionally.
"""

from sentence_transformers import SentenceTransformer
import numpy as np
import pickle
from config import EMBEDDING_MODEL as MODEL_NAME, DEVICE

import threading

# Lazy loading: only load embedding model when first used
_embed_model = None
_embed_lock = threading.Lock()

def _get_embed_model():
    """Lazy load embedding model (cached after first use)"""
    global _embed_model
    if _embed_model is None:
        with _embed_lock:
            if _embed_model is None:
                # Keep constructor arguments compatible across sentence-transformers versions.
                _embed_model = SentenceTransformer(MODEL_NAME, device="cpu")
    return _embed_model

# Try to import faiss; if not present, we'll use an in-memory fallback.
try:
    import faiss
    _FAISS_AVAILABLE = True
except Exception:
    faiss = None
    _FAISS_AVAILABLE = False

if _FAISS_AVAILABLE:
    class SimpleFaissIndex:
        def __init__(self, dim=None):
            self.dim = dim
            self.index = None
            self.docs = []

        def build(self, docs: list):
            # docs: list of dicts {'id':..., 'text':..., 'meta':...}
            texts = [d['text'] for d in docs]
            embed_model = _get_embed_model()
            embs = embed_model.encode(texts, convert_to_numpy=True, show_progress_bar=False)
            self.dim = embs.shape[1]
            # Use inner product on normalized vectors for cosine similarity
            self.index = faiss.IndexFlatIP(self.dim)
            # normalize
            faiss.normalize_L2(embs)
            self.index.add(embs)
            self.docs = docs

        def query(self, q: str, k: int = 5):
            if self.index is None or len(self.docs) == 0:
                return []
            embed_model = _get_embed_model()
            q_emb = embed_model.encode([q], convert_to_numpy=True)
            faiss.normalize_L2(q_emb)
            D, I = self.index.search(q_emb, k * 2) # Get extra to allow for de-duplication
            results = []
            seen_text = set()
            for idx in I[0]:
                if idx < len(self.docs):
                    doc = self.docs[idx]
                    text_hash = doc['text'].strip()
                    if text_hash not in seen_text:
                        results.append(doc)
                        seen_text.add(text_hash)
                        if len(results) >= k:
                            break
            return results

        def save(self, path_idx='faiss.index', path_docs='docs.pkl'):
            faiss.write_index(self.index, path_idx)
            with open(path_docs, 'wb') as f:
                pickle.dump(self.docs, f)

        def load(self, path_idx='faiss.index', path_docs='docs.pkl'):
            self.index = faiss.read_index(path_idx)
            with open(path_docs, 'rb') as f:
                self.docs = pickle.load(f)
            self.dim = self.index.d

else:
    # In-memory fallback using sentence-transformers + sklearn cosine_similarity
    from sklearn.metrics.pairwise import cosine_similarity

    class SimpleFaissIndex:
        def __init__(self):
            self.docs = []
            self.embs = None

        def build(self, docs: list):
            # docs: list of dicts {'id':..., 'text':..., 'meta':...}
            self.docs = docs
            texts = [d['text'] for d in docs]
            embed_model = _get_embed_model()
            self.embs = embed_model.encode(texts, convert_to_numpy=True, show_progress_bar=False)

        def query(self, q: str, k: int = 5):
            if self.embs is None or len(self.embs) == 0:
                return []
            embed_model = _get_embed_model()
            q_emb = embed_model.encode([q], convert_to_numpy=True)
            sims = cosine_similarity(q_emb, self.embs)[0]
            # Get more candidates to allow for de-duplication
            idxs = np.argsort(-sims)[:k * 3]
            results = []
            seen_text = set()
            for i in idxs:
                if i < len(self.docs):
                    doc = self.docs[i]
                    text_hash = doc['text'].strip()
                    if text_hash not in seen_text:
                        results.append(doc)
                        seen_text.add(text_hash)
                        if len(results) >= k:
                            break
            return results

        def save(self, path_idx='faiss.index', path_docs='docs.pkl'):
            # save docs only; embeddings can be recomputed on load
            with open(path_docs, 'wb') as f:
                pickle.dump(self.docs, f)

        def load(self, path_idx='faiss.index', path_docs='docs.pkl'):
            with open(path_docs, 'rb') as f:
                self.docs = pickle.load(f)
            texts = [d['text'] for d in self.docs]
            embed_model = _get_embed_model()
            self.embs = embed_model.encode(texts, convert_to_numpy=True, show_progress_bar=False)
