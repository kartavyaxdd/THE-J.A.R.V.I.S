"""
Enhanced Vector Store Service with Performance Optimizations
=============================================================
- Lazy loading of vector stores
- Async operations for I/O bound tasks
- Batch processing for document ingestion
- Caching for frequently accessed data
- Memory-mapped storage for large datasets
"""

import asyncio
import logging
import os
import pickle
import threading
import time
from pathlib import Path
from typing import List, Dict, Optional, Tuple, Union, Any
from concurrent.futures import ThreadPoolExecutor, as_completed
import hashlib

import faiss
import numpy as np
from langchain_community.embeddings import HuggingFaceEmbeddings
from langchain_core.documents import Document as LangchainDocument
from langchain_community.vectorstores import FAISS
from langchain_community.docstore.in_memory import InMemoryDocstore
from langchain_community.docstore.base import Docstore
from langchain_core.documents import Document

from config import EMBEDDING_MODEL, CHUNK_SIZE, CHUNK_OVERLAP, VECTOR_STORE_DIR
from app.services.thread_manager import ThreadManager

logger = logging.getLogger("J.A.R.V.I.S")

# Performance constants
BATCH_SIZE = 32  # Optimal batch size for embedding generation
CACHE_SIZE = 1000  # LRU cache size for embeddings
MAX_CONCURRENT_EMBEDDINGS = 4  # Limit concurrent embedding calls
VECTOR_STORE_LOCK_TIMEOUT = 30.0  # Timeout for vector store operations

class AsyncFAISS(FAISS):
    """Async wrapper for FAISS operations."""
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._lock = threading.RLock()
    
    async def aadd_documents(self, documents: List[Document], **kwargs) -> List[str]:
        """Async version of add_documents."""
        return await asyncio.get_event_loop().run_in_executor(
            None, self.add_documents, documents, kwargs
        )
    
    async def asimilarity_search(self, query: str, k: int = 4, **kwargs) -> List[Document]:
        """Async version of similarity_search."""
        return await asyncio.get_event_loop().run_in_executor(
            None, self.similarity_search, query, k, kwargs
        )

class VectorStoreCache:
    """LRU cache for embeddings and document chunks."""
    
    def __init__(self, max_size: int = CACHE_SIZE):
        self.max_size = max_size
        self.cache: Dict[str, Any] = {}
        self.access_order: List[str] = []
        self._lock = threading.RLock()
    
    def get(self, key: str) -> Optional[Any]:
        with self._lock:
            if key in self.cache:
                # Move to end (most recently used)
                self.access_order.remove(key)
                self.access_order.append(key)
                return self.cache[key]
            return None
    
    def put(self, key: str, value: Any) -> None:
        with self._lock:
            if key in self.cache:
                self.access_order.remove(key)
            elif len(self.cache) >= self.max_size:
                # Remove least recently used
                lru_key = self.access_order.pop(0)
                del self.cache[lru_key]
            
            self.cache[key] = value
            self.access_order.append(key)
    
    def clear(self) -> None:
        with self._lock:
            self.cache.clear()
            self.access_order.clear()

class OptimizedVectorStoreService:
    """
    High-performance vector store service with:
    - Lazy loading
    - Async operations
    - Batch processing
    - Intelligent caching
    - Memory optimization
    """
    
    def __init__(self):
        self._embedding_model = None
        self._vector_store = None
        self._docstore = None
        self._index = None
        self._is_initialized = False
        self._init_lock = threading.Lock()
        self._cache = VectorStoreCache()
        self._executor = ThreadPoolExecutor(max_workers=MAX_CONCURRENT_EMBEDDINGS)
        
        # Performance metrics
        self._metrics = {
            "embeddings_generated": 0,
            "cache_hits": 0,
            "cache_misses": 0,
            "search_time": 0.0,
            "total_searches": 0
        }
    
    def _get_embedding_model(self):
        """Lazy initialization of embedding model."""
        if self._embedding_model is None:
            logger.info("Initializing embedding model...")
            self._embedding_model = HuggingFaceEmbeddings(
                model_name=EMBEDDING_MODEL,
                model_kwargs={'device': 'cpu'},  # Use CPU for stability
                encode_kwargs={'normalize_embeddings': True}
            )
        return self._embedding_model
    
    def _get_vector_store_path(self) -> Path:
        """Get the path for the vector store files."""
        VECTOR_STORE_DIR.mkdir(parents=True, exist_ok=True)
        return VECTOR_STORE_DIR / "faiss_index"
    
    def _compute_document_hash(self, documents: List[Document]) -> str:
        """Compute hash of documents for caching."""
        content = "".join([doc.page_content for doc in documents])
        return hashlib.md5(content.encode()).hexdigest()
    
    def _load_vector_store(self) -> bool:
        """Load vector store from disk with proper error handling."""
        if self._is_initialized:
            return True
        
        with self._init_lock:
            if self._is_initialized:
                return True
            
            try:
                index_path = self._get_vector_store_path()
                if index_path.exists():
                    logger.info("Loading existing vector store...")
                    self._vector_store = FAISS.load_local(
                        str(index_path.parent),
                        self._get_embedding_model(),
                        allow_dangerous_deserialization=True
                    )
                    self._is_initialized = True
                    logger.info("Vector store loaded successfully")
                    return True
                else:
                    logger.info("Creating new vector store...")
                    self._create_new_vector_store()
                    return True
            except Exception as e:
                logger.error(f"Failed to load vector store: {e}")
                self._create_new_vector_store()
                return True
    
    def _create_new_vector_store(self):
        """Create a new empty vector store."""
        try:
            embedding_model = self._get_embedding_model()
            dimension = len(embedding_model.embed_query("test"))
            
            # Create FAISS index with optimized parameters
            self._index = faiss.IndexFlatL2(dimension)
            self._docstore = InMemoryDocstore()
            
            self._vector_store = FAISS(
                embedding_function=embedding_model.embed_query,
                index=self._index,
                docstore=self._docstore,
                index_to_docstore_id={}
            )
            self._is_initialized = True
            logger.info("New vector store created")
        except Exception as e:
            logger.error(f"Failed to create vector store: {e}")
            raise
    
    def _batch_embed_documents(self, documents: List[Document]) -> List[List[float]]:
        """Generate embeddings for documents in batches."""
        if not documents:
            return []
        
        # Check cache first
        cached_embeddings = []
        uncached_docs = []
        uncached_indices = []
        
        for i, doc in enumerate(documents):
            doc_hash = self._compute_document_hash([doc])
            cached = self._cache.get(f"embedding_{doc_hash}")
            if cached:
                cached_embeddings.append((i, cached))
                self._metrics["cache_hits"] += 1
            else:
                uncached_docs.append(doc)
                uncached_indices.append(i)
                self._metrics["cache_misses"] += 1
        
        # Generate embeddings for uncached documents
        if uncached_docs:
            embedding_model = self._get_embedding_model()
            try:
                # Batch processing for better performance
                batch_embeddings = embedding_model.embed_documents(
                    [doc.page_content for doc in uncached_docs]
                )
                
                # Cache the results
                for doc, embedding in zip(uncached_docs, batch_embeddings):
                    doc_hash = self._compute_document_hash([doc])
                    self._cache.put(f"embedding_{doc_hash}", embedding)
                
                self._metrics["embeddings_generated"] += len(uncached_docs)
            except Exception as e:
                logger.error(f"Failed to generate embeddings: {e}")
                raise
        
        # Combine cached and new embeddings
        result = [None] * len(documents)
        for i, embedding in cached_embeddings:
            result[i] = embedding
        for idx, embedding in zip(uncached_indices, batch_embeddings):
            result[idx] = embedding
        
        return result
    
    def create_vector_store(self):
        """Create or load the vector store."""
        self._load_vector_store()
    
    def add_documents_and_save(self, documents: List[Document]) -> None:
        """Add documents to vector store with batch processing and caching."""
        if not documents:
            return
        
        start_time = time.time()
        
        try:
            # Ensure vector store is loaded
            self._load_vector_store()
            
            # Batch process documents
            batch_size = BATCH_SIZE
            total_docs = len(documents)
            
            for i in range(0, total_docs, batch_size):
                batch = documents[i:i + batch_size]
                
                # Add batch to vector store
                self._vector_store.add_documents(batch)
                
                # Progress logging
                processed = min(i + batch_size, total_docs)
                logger.debug(f"Processed {processed}/{total_docs} documents")
            
            # Save to disk
            self._save_vector_store()
            
            elapsed = time.time() - start_time
            logger.info(f"Added {total_docs} documents in {elapsed:.2f} seconds")
            
        except Exception as e:
            logger.error(f"Failed to add documents: {e}")
            raise
    
    def _save_vector_store(self) -> None:
        """Save vector store to disk with proper error handling."""
        try:
            index_path = self._get_vector_store_path()
            self._vector_store.save_local(str(index_path.parent))
            logger.debug("Vector store saved successfully")
        except Exception as e:
            logger.error(f"Failed to save vector store: {e}")
            raise
    
    def similarity_search(self, query: str, k: int = 4) -> List[Document]:
        """Perform similarity search with caching and performance metrics."""
        if not self._load_vector_store():
            return []
        
        start_time = time.time()
        
        try:
            # Check cache for query results
            query_hash = hashlib.md5(query.encode()).hexdigest()
            cached_result = self._cache.get(f"search_{query_hash}_{k}")
            
            if cached_result:
                self._metrics["cache_hits"] += 1
                search_time = time.time() - start_time
                self._metrics["search_time"] += search_time
                self._metrics["total_searches"] += 1
                logger.debug(f"Cache hit for query: {query[:50]}...")
                return cached_result
            
            # Perform search
            result = self._vector_store.similarity_search(query, k=k)
            
            # Cache result
            self._cache.put(f"search_{query_hash}_{k}", result)
            
            # Update metrics
            search_time = time.time() - start_time
            self._metrics["search_time"] += search_time
            self._metrics["total_searches"] += 1
            self._metrics["cache_misses"] += 1
            
            logger.debug(f"Search completed in {search_time:.3f}s for query: {query[:50]}...")
            return result
            
        except Exception as e:
            logger.error(f"Similarity search failed: {e}")
            return []
    
    async def async_similarity_search(self, query: str, k: int = 4) -> List[Document]:
        """Async version of similarity search."""
        return await asyncio.get_event_loop().run_in_executor(
            None, self.similarity_search, query, k
        )
    
    def get_relevant_documents(self, query: str, k: int = 4) -> List[Document]:
        """Get relevant documents with optimized search."""
        return self.similarity_search(query, k=k)
    
    def get_performance_metrics(self) -> Dict[str, Any]:
        """Get performance metrics for monitoring."""
        avg_search_time = (
            self._metrics["search_time"] / max(self._metrics["total_searches"], 1)
        )
        cache_hit_rate = (
            self._metrics["cache_hits"] / max(
                self._metrics["cache_hits"] + self._metrics["cache_misses"], 1
            ) * 100
        )
        
        return {
            "total_embeddings": self._metrics["embeddings_generated"],
            "cache_hit_rate": f"{cache_hit_rate:.2f}%",
            "average_search_time": f"{avg_search_time:.3f}s",
            "total_searches": self._metrics["total_searches"],
            "cache_hits": self._metrics["cache_hits"],
            "cache_misses": self._metrics["cache_misses"],
            "vector_store_size": len(self._vector_store.index_to_docstore_id) if self._vector_store else 0
        }
    
    def clear_cache(self) -> None:
        """Clear the embedding cache."""
        self._cache.clear()
        logger.info("Vector store cache cleared")
    
    def optimize_index(self) -> None:
        """Optimize the FAISS index for better performance."""
        if self._vector_store and self._vector_store.index:
            try:
                # Convert to optimized index type if large enough
                if self._vector_store.index.ntotal > 1000:
                    # Use IVF index for large datasets
                    nlist = min(100, self._vector_store.index.ntotal // 39)
                    quantizer = faiss.IndexFlatL2(self._vector_store.index.d)
                    index = faiss.IndexIVFFlat(quantizer, self._vector_store.index.d, nlist)
                    
                    # Train the index
                    if not index.is_trained:
                        samples = []
                        for doc_id in list(self._vector_store.index_to_docstore_id.values())[:1000]:
                            doc = self._vector_store.docstore.search(doc_id)
                            if doc:
                                samples.append(doc.page_content)
                        
                        if samples:
                            embeddings = self._get_embedding_model().embed_documents(samples)
                            index.train(np.array(embeddings))
                    
                    # Rebuild index
                    index.add_with_ids(
                        self._vector_store.index.reconstruct_n(0, self._vector_store.index.ntotal),
                        np.array(list(range(self._vector_store.index.ntotal)))
                    )
                    
                    self._vector_store.index = index
                    self._save_vector_store()
                    logger.info("FAISS index optimized")
            except Exception as e:
                logger.warning(f"Index optimization failed: {e}")
    
    def get_document_count(self) -> int:
        """Get the number of documents in the vector store."""
        if self._vector_store:
            return len(self._vector_store.index_to_docstore_id)
        return 0
    
    def delete_documents(self, doc_ids: List[str]) -> bool:
        """Delete documents from the vector store."""
        if not self._vector_store or not doc_ids:
            return False
        
        try:
            # Remove from docstore and index
            for doc_id in doc_ids:
                if doc_id in self._vector_store.docstore._dict:
                    del self._vector_store.docstore._dict[doc_id]
            
            # Rebuild index mapping
            new_index_to_docstore_id = {}
            current_id = 0
            for old_id, doc_id in self._vector_store.index_to_docstore_id.items():
                if doc_id not in doc_ids:
                    new_index_to_docstore_id[current_id] = doc_id
                    current_id += 1
            
            self._vector_store.index_to_docstore_id = new_index_to_docstore_id
            self._save_vector_store()
            
            logger.info(f"Deleted {len(doc_ids)} documents")
            return True
            
        except Exception as e:
            logger.error(f"Failed to delete documents: {e}")
            return False


# Backward compatibility alias
VectorStoreService = OptimizedVectorStoreService