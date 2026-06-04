"""
Database Layer for Fin-Copilot
Supports MongoDB (primary) with SQLite fallback for persistence.
Handles: chat history, analysis cache, user sessions.
"""

import logging
import os
from datetime import datetime
from typing import Dict, List, Optional
from contextlib import contextmanager

logger = logging.getLogger(__name__)

# ════════════════════════════════════════════════════════
# DATABASE CONFIGURATION
# ════════════════════════════════════════════════════════

DB_TYPE = os.getenv("DB_TYPE", "mongodb").lower()  # 'mongodb' or 'sqlite'
MONGODB_URI = os.getenv("MONGODB_URI", None)
SQLITE_PATH = os.getenv("SQLITE_PATH", "./fin_copilot.db")

# MongoDB collections
DB_NAME = "fin_copilot"
CHAT_HISTORY_COLLECTION = "chat_history"
ANALYSIS_CACHE_COLLECTION = "analysis_cache"
USER_SESSIONS_COLLECTION = "user_sessions"

# ════════════════════════════════════════════════════════
# MONGODB LAYER
# ════════════════════════════════════════════════════════

class MongoDBLayer:
    """MongoDB persistence layer for chat history, analysis cache."""
    
    def __init__(self, uri: str):
        """Initialize MongoDB connection."""
        try:
            from pymongo import MongoClient
            self.client = MongoClient(uri, serverSelectionTimeoutMS=5000)
            self.db = self.client[DB_NAME]
            
            # Verify connection
            self.client.server_info()
            logger.info("✓ MongoDB connected successfully")
            self._ensure_indexes()
        except Exception as e:
            logger.error(f"✗ MongoDB connection failed: {e}")
            raise
    
    def _ensure_indexes(self):
        """Create indexes for faster queries."""
        try:
            # Chat history indexes
            chats = self.db[CHAT_HISTORY_COLLECTION]
            chats.create_index("session_id")
            chats.create_index("created_at")
            chats.create_index([("session_id", 1), ("created_at", -1)])
            
            # Analysis cache indexes
            cache = self.db[ANALYSIS_CACHE_COLLECTION]
            cache.create_index("document_hash")
            cache.create_index("created_at")
            cache.create_index("request_id")
            
            logger.info("✓ Database indexes created")
        except Exception as e:
            logger.warning(f"Could not create indexes: {e}")
    
    def save_chat_turn(self, session_id: str, user_message: str, assistant_response: str, 
                      sources: Optional[List[Dict]] = None) -> str:
        """
        Save a single chat turn (user message + assistant response).
        
        Args:
            session_id: Conversation session ID
            user_message: User's message
            assistant_response: Assistant's response
            sources: Optional list of evidence sources
            
        Returns:
            MongoDB document ID
        """
        doc = {
            "session_id": session_id,
            "user_message": user_message,
            "assistant_response": assistant_response,
            "sources": sources or [],
            "created_at": datetime.utcnow(),
            "turn_number": self._get_turn_count(session_id) + 1
        }
        result = self.db[CHAT_HISTORY_COLLECTION].insert_one(doc)
        logger.info(f"Saved chat turn for session {session_id}")
        return str(result.inserted_id)
    
    def load_chat_history(self, session_id: str, limit: int = 10) -> List[Dict]:
        """
        Load chat history for a session.
        
        Args:
            session_id: Conversation session ID
            limit: Maximum number of turns to retrieve (most recent first)
            
        Returns:
            List of chat turns
        """
        turns = list(self.db[CHAT_HISTORY_COLLECTION]
                    .find({"session_id": session_id})
                    .sort("created_at", -1)
                    .limit(limit))
        
        # Convert MongoDB IDs to strings
        for turn in turns:
            turn["_id"] = str(turn["_id"])
        
        logger.info(f"Loaded {len(turns)} chat turns for session {session_id}")
        return list(reversed(turns))  # Return in chronological order
    
    def get_turn_count(self, session_id: str) -> int:
        """Get number of turns in a session."""
        return self.db[CHAT_HISTORY_COLLECTION].count_documents({"session_id": session_id})
    
    def _get_turn_count(self, session_id: str) -> int:
        """Internal helper."""
        return self.get_turn_count(session_id)
    
    def save_analysis(self, request_id: str, document_hash: str, analysis_result: Dict,
                     document_name: str = "") -> str:
        """
        Cache analysis result for future retrieval.
        
        Args:
            request_id: Unique request identifier
            document_hash: Hash of document content (for deduplication)
            analysis_result: Full analysis pipeline output
            document_name: Optional document name/path
            
        Returns:
            MongoDB document ID
        """
        doc = {
            "request_id": request_id,
            "document_hash": document_hash,
            "document_name": document_name,
            "analysis": analysis_result,
            "created_at": datetime.utcnow()
        }
        result = self.db[ANALYSIS_CACHE_COLLECTION].insert_one(doc)
        logger.info(f"Cached analysis {request_id}")
        return str(result.inserted_id)
    
    def load_analysis(self, request_id: str) -> Optional[Dict]:
        """
        Retrieve cached analysis by request ID.
        
        Args:
            request_id: Unique request identifier
            
        Returns:
            Analysis result dict or None if not found
        """
        doc = self.db[ANALYSIS_CACHE_COLLECTION].find_one({"request_id": request_id})
        if doc:
            doc["_id"] = str(doc["_id"])
            logger.info(f"Retrieved cached analysis {request_id}")
            return doc
        logger.warning(f"Analysis {request_id} not found in cache")
        return None
    
    def find_analysis_by_hash(self, document_hash: str) -> Optional[Dict]:
        """
        Check if document was already analyzed (for deduplication).
        
        Args:
            document_hash: Hash of document
            
        Returns:
            Previous analysis if found, None otherwise
        """
        doc = self.db[ANALYSIS_CACHE_COLLECTION].find_one(
            {"document_hash": document_hash},
            sort=[("created_at", -1)]
        )
        if doc:
            doc["_id"] = str(doc["_id"])
            return doc
        return None
    
    def close(self):
        """Close database connection."""
        self.client.close()
        logger.info("MongoDB connection closed")


# ════════════════════════════════════════════════════════
# SQLITE LAYER (Fallback)
# ════════════════════════════════════════════════════════

class SQLiteLayer:
    """SQLite persistence layer as fallback if MongoDB unavailable."""
    
    def __init__(self, db_path: str = SQLITE_PATH):
        """Initialize SQLite connection."""
        import sqlite3
        self.db_path = db_path
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        logger.info(f"✓ SQLite connected to {db_path}")
        self._create_tables()
    
    def _create_tables(self):
        """Create required tables."""
        cursor = self.conn.cursor()
        
        # Chat history table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS chat_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT NOT NULL,
                user_message TEXT NOT NULL,
                assistant_response TEXT NOT NULL,
                sources TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                turn_number INTEGER
            )
        """)
        
        # Analysis cache table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS analysis_cache (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                request_id TEXT UNIQUE NOT NULL,
                document_hash TEXT NOT NULL,
                document_name TEXT,
                analysis TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        # Create indexes
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_session_id ON chat_history(session_id)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_request_id ON analysis_cache(request_id)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_doc_hash ON analysis_cache(document_hash)")
        
        self.conn.commit()
        logger.info("✓ SQLite tables created")
    
    def save_chat_turn(self, session_id: str, user_message: str, assistant_response: str,
                      sources: Optional[List[Dict]] = None) -> str:
        """Save chat turn to SQLite."""
        import json
        cursor = self.conn.cursor()
        turn_num = self._get_turn_count(session_id) + 1
        cursor.execute("""
            INSERT INTO chat_history (session_id, user_message, assistant_response, sources, turn_number)
            VALUES (?, ?, ?, ?, ?)
        """, (session_id, user_message, assistant_response, json.dumps(sources or []), turn_num))
        self.conn.commit()
        logger.info(f"Saved chat turn for session {session_id}")
        return str(cursor.lastrowid)
    
    def load_chat_history(self, session_id: str, limit: int = 10) -> List[Dict]:
        """Load chat history from SQLite."""
        import json
        cursor = self.conn.cursor()
        cursor.execute("""
            SELECT * FROM chat_history 
            WHERE session_id = ? 
            ORDER BY created_at ASC 
            LIMIT ?
        """, (session_id, limit))
        
        rows = cursor.fetchall()
        result = []
        for row in rows:
            result.append({
                "id": row["id"],
                "session_id": row["session_id"],
                "user_message": row["user_message"],
                "assistant_response": row["assistant_response"],
                "sources": json.loads(row["sources"] or "[]"),
                "created_at": row["created_at"],
                "turn_number": row["turn_number"]
            })
        
        logger.info(f"Loaded {len(result)} chat turns for session {session_id}")
        return result
    
    def get_turn_count(self, session_id: str) -> int:
        """Get turn count for session."""
        cursor = self.conn.cursor()
        cursor.execute("SELECT COUNT(*) as count FROM chat_history WHERE session_id = ?", (session_id,))
        return cursor.fetchone()["count"]
    
    def _get_turn_count(self, session_id: str) -> int:
        """Internal helper."""
        return self.get_turn_count(session_id)
    
    def save_analysis(self, request_id: str, document_hash: str, analysis_result: Dict,
                     document_name: str = "") -> str:
        """Save analysis to SQLite."""
        import json
        cursor = self.conn.cursor()
        cursor.execute("""
            INSERT INTO analysis_cache (request_id, document_hash, document_name, analysis)
            VALUES (?, ?, ?, ?)
        """, (request_id, document_hash, document_name, json.dumps(analysis_result)))
        self.conn.commit()
        logger.info(f"Cached analysis {request_id}")
        return str(cursor.lastrowid)
    
    def load_analysis(self, request_id: str) -> Optional[Dict]:
        """Load analysis from SQLite."""
        import json
        cursor = self.conn.cursor()
        cursor.execute("SELECT * FROM analysis_cache WHERE request_id = ?", (request_id,))
        row = cursor.fetchone()
        
        if row:
            return {
                "id": row["id"],
                "request_id": row["request_id"],
                "document_hash": row["document_hash"],
                "document_name": row["document_name"],
                "analysis": json.loads(row["analysis"]),
                "created_at": row["created_at"]
            }
        return None
    
    def find_analysis_by_hash(self, document_hash: str) -> Optional[Dict]:
        """Find previous analysis by document hash."""
        import json
        cursor = self.conn.cursor()
        cursor.execute("""
            SELECT * FROM analysis_cache 
            WHERE document_hash = ? 
            ORDER BY created_at DESC 
            LIMIT 1
        """, (document_hash,))
        row = cursor.fetchone()
        
        if row:
            return {
                "id": row["id"],
                "request_id": row["request_id"],
                "document_hash": row["document_hash"],
                "document_name": row["document_name"],
                "analysis": json.loads(row["analysis"]),
                "created_at": row["created_at"]
            }
        return None
    
    def close(self):
        """Close database connection."""
        self.conn.close()
        logger.info("SQLite connection closed")


# ════════════════════════════════════════════════════════
# FACTORY: Return appropriate DB layer
# ════════════════════════════════════════════════════════

_db_instance = None

def get_db() -> "MongoDBLayer | SQLiteLayer":
    """Get or initialize database layer."""
    global _db_instance
    
    if _db_instance is not None:
        return _db_instance
    
    try:
        if DB_TYPE == "mongodb" and MONGODB_URI:
            logger.info("Initializing MongoDB layer...")
            _db_instance = MongoDBLayer(MONGODB_URI)
        else:
            logger.info("Initializing SQLite layer (MongoDB not configured)...")
            _db_instance = SQLiteLayer(SQLITE_PATH)
    except Exception as e:
        logger.error(f"Failed to initialize {DB_TYPE}: {e}")
        logger.info("Falling back to SQLite...")
        _db_instance = SQLiteLayer(SQLITE_PATH)
    
    return _db_instance


def close_db():
    """Close database connection."""
    global _db_instance
    if _db_instance:
        _db_instance.close()
        _db_instance = None
