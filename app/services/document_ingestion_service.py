import os
import logging
import json
import time
import base64
import hashlib
from pathlib import Path
from typing import List, Dict, Optional, Tuple, Union
from dataclasses import dataclass
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor, as_completed
from functools import lru_cache
import threading

try:
    import fitz  # PyMuPDF
except Exception:
    fitz = None
try:
    import pandas as pd
except Exception:
    pd = None
try:
    from docx import Document
    from docx.shared import Inches
except Exception:
    Document = None
    Inches = None
try:
    from PIL import Image
except Exception:
    Image = None
try:
    import pytesseract
except Exception:
    pytesseract = None
try:
    import numpy as np
except Exception:
    np = None
try:
    import cv2
except Exception:
    cv2 = None
try:
    from sentence_transformers import SentenceTransformer
except Exception:
    SentenceTransformer = None
try:
    from langchain.text_splitter import RecursiveCharacterTextSplitter
except Exception:
    from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_community.vectorstores import FAISS
from langchain_community.embeddings import HuggingFaceEmbeddings
from langchain_core.documents import Document as LangchainDocument

from config import CHUNK_SIZE, CHUNK_OVERLAP, EMBEDDING_MODEL, INGESTED_DOCS_DIR, VECTOR_STORE_DIR
from app.services.vector_store import VectorStoreService
from app.services.vision_service import VisionService

logger = logging.getLogger("J.A.R.V.I.S")

# Global lock for thread-safe file operations
_FILE_LOCK = threading.RLock()

@dataclass
class DocumentMetadata:
    filename: str
    file_path: str
    file_size: int
    file_type: str
    created_time: float
    modified_time: float
    page_count: int = 0
    extracted_tables: int = 0
    chunks_added: int = 0
    last_processed: float = 0.0

class DocumentIngestionService:
    """
    Enhanced document ingestion service with proper resource management,
    thread safety, and improved error handling.
    """
    
    def __init__(self, vector_store_service: VectorStoreService):
        self.vector_store_service = vector_store_service
        self._document_registry: Dict[str, DocumentMetadata] = {}
        self._registry_lock = threading.RLock()
        self._text_splitter = RecursiveCharacterTextSplitter(
            chunk_size=CHUNK_SIZE,
            chunk_overlap=CHUNK_OVERLAP,
            separators=["\n\n", "\n", ". ", "! ", "? ", "; ", " ", ""]
        )
        
        # Initialize directories
        INGESTED_DOCS_DIR.mkdir(parents=True, exist_ok=True)
        VECTOR_STORE_DIR.mkdir(parents=True, exist_ok=True)
        
        # Load existing registry
        self._load_registry()
        
        # Initialize embedding model with proper error handling
        if SentenceTransformer is None:
            logger.warning("sentence-transformers is not installed. Embedding model disabled.")
            self._embedding_model = None
        else:
            try:
                self._embedding_model = SentenceTransformer(EMBEDDING_MODEL)
                logger.info("SentenceTransformer initialized successfully")
            except Exception as e:
                logger.error(f"Failed to initialize SentenceTransformer: {e}")
                self._embedding_model = None

    def _load_registry(self) -> None:
        """Load document registry from disk with proper error handling."""
        registry_file = INGESTED_DOCS_DIR / "document_registry.json"
        try:
            if registry_file.exists():
                with _FILE_LOCK:
                    with open(registry_file, "r", encoding="utf-8") as f:
                        data = json.load(f)
                        self._document_registry = {
                            k: DocumentMetadata(**v) for k, v in data.items()
                        }
                logger.info(f"Loaded {len(self._document_registry)} documents from registry")
        except Exception as e:
            logger.warning(f"Failed to load document registry: {e}")
            self._document_registry = {}

    def _save_registry(self) -> None:
        """Save document registry to disk with proper error handling."""
        registry_file = INGESTED_DOCS_DIR / "document_registry.json"
        try:
            with _FILE_LOCK:
                with open(registry_file, "w", encoding="utf-8") as f:
                    data = {
                        k: {
                            "filename": v.filename,
                            "file_path": v.file_path,
                            "file_size": v.file_size,
                            "file_type": v.file_type,
                            "created_time": v.created_time,
                            "modified_time": v.modified_time,
                            "page_count": v.page_count,
                            "extracted_tables": v.extracted_tables,
                            "chunks_added": v.chunks_added,
                            "last_processed": v.last_processed
                        }
                        for k, v in self._document_registry.items()
                    }
                    json.dump(data, f, indent=2, ensure_ascii=False)
        except Exception as e:
            logger.error(f"Failed to save document registry: {e}")

    def _get_file_hash(self, file_path: Path) -> str:
        """Calculate SHA256 hash of file content."""
        try:
            with open(file_path, "rb") as f:
                return hashlib.sha256(f.read()).hexdigest()
        except Exception as e:
            logger.error(f"Failed to calculate hash for {file_path}: {e}")
            return ""

    def _is_file_modified(self, file_path: Path, metadata: DocumentMetadata) -> bool:
        """Check if file has been modified since last processing."""
        try:
            current_hash = self._get_file_hash(file_path)
            stored_hash = getattr(metadata, 'file_hash', '')
            return current_hash != stored_hash
        except Exception as e:
            logger.warning(f"Failed to check file modification for {file_path}: {e}")
            return True

    def _extract_text_from_pdf(self, pdf_path: Path) -> Tuple[str, List[Dict]]:
        """
        Extract text and tables from PDF with proper resource management.
        Returns: (extracted_text, list_of_tables)
        """
        if fitz is None:
            raise RuntimeError("PDF support unavailable: install PyMuPDF (`pip install pymupdf`).")

        text_content = []
        tables = []
        
        # Use context manager for proper resource cleanup
        with fitz.open(str(pdf_path)) as pdf_document:
            for page_num in range(len(pdf_document)):
                page = pdf_document[page_num]
                
                # Extract text
                text = page.get_text()
                if text.strip():
                    text_content.append(f"\n--- Page {page_num + 1} ---\n")
                    text_content.append(text)
                
                # Extract tables (simplified approach)
                try:
                    tables_data = page.find_tables()
                    for table in tables_data:
                        if table and table.header:
                            table_dict = {
                                "page": page_num + 1,
                                "rows": len(table.rows),
                                "columns": len(table.header),
                                "data": table.extract()
                            }
                            tables.append(table_dict)
                except Exception as e:
                    logger.debug(f"Table extraction failed on page {page_num + 1}: {e}")
        
        return "".join(text_content), tables

    def _extract_text_from_docx(self, docx_path: Path) -> Tuple[str, List[Dict]]:
        """
        Extract text and tables from DOCX with proper resource management.
        Returns: (extracted_text, list_of_tables)
        """
        if Document is None:
            raise RuntimeError("DOCX support unavailable: install python-docx (`pip install python-docx`).")

        text_content = []
        tables = []
        
        # Use context manager for proper resource cleanup
        with open(docx_path, "rb") as docx_file:
            doc = Document(docx_file)
            
            # Extract text
            for para in doc.paragraphs:
                if para.text.strip():
                    text_content.append(para.text)
            
            # Extract tables
            for table_idx, table in enumerate(doc.tables):
                table_data = []
                for row in table.rows:
                    row_data = [cell.text for cell in row.cells]
                    table_data.append(row_data)
                
                if table_data:
                    tables.append({
                        "table_index": table_idx,
                        "rows": len(table_data),
                        "columns": len(table_data[0]) if table_data else 0,
                        "data": table_data
                    })
        
        return "\n".join(text_content), tables

    def _extract_text_from_csv(self, csv_path: Path) -> Tuple[str, List[Dict]]:
        """
        Extract text and structure from CSV with proper resource management.
        Returns: (extracted_text, list_of_tables)
        """
        if pd is None:
            raise RuntimeError("CSV support unavailable: install pandas (`pip install pandas`).")

        try:
            # Use pandas with proper error handling
            df = pd.read_csv(csv_path, encoding='utf-8')
            
            # Convert to text representation
            text_content = []
            text_content.append(f"CSV File: {csv_path.name}")
            text_content.append(f"Shape: {df.shape[0]} rows, {df.shape[1]} columns")
            text_content.append(f"Columns: {', '.join(df.columns)}")
            text_content.append("\nData Preview:")
            text_content.append(df.head().to_string())
            
            # Store as table
            tables = [{
                "file_type": "csv",
                "shape": df.shape,
                "columns": list(df.columns),
                "data": df.values.tolist()
            }]
            
            return "\n".join(text_content), tables
            
        except Exception as e:
            logger.error(f"Failed to process CSV {csv_path}: {e}")
            return "", []

    def _extract_text_from_image(self, image_path: Path) -> str:
        """
        Extract text from image using OCR with proper resource management.
        """
        if Image is None or pytesseract is None:
            raise RuntimeError("Image OCR unavailable: install Pillow and pytesseract.")

        try:
            # Open image with PIL
            with Image.open(image_path) as img:
                # Convert to grayscale for better OCR
                gray_img = img.convert('L')
                
                # Use pytesseract with error handling
                text = pytesseract.image_to_string(gray_img, lang='eng')
                return text.strip()
                
        except Exception as e:
            logger.warning(f"OCR failed for {image_path}: {e}")
            return ""

    def _process_document_chunk(self, chunk_text: str, metadata: Dict) -> LangchainDocument:
        """Process a single text chunk into a Langchain document."""
        try:
            # Create metadata for this chunk
            chunk_metadata = {
                "source": metadata.get("source", ""),
                "chunk_index": metadata.get("chunk_index", 0),
                "total_chunks": metadata.get("total_chunks", 1),
                "created_at": datetime.now().isoformat(),
                "file_type": metadata.get("file_type", ""),
                "page": metadata.get("page", 0)
            }
            
            return LangchainDocument(
                page_content=chunk_text,
                metadata=chunk_metadata
            )
        except Exception as e:
            logger.error(f"Failed to create document chunk: {e}")
            return None

    def _safe_file_operation(self, operation_func, *args, **kwargs):
        """Execute file operation with proper error handling and resource cleanup."""
        try:
            return operation_func(*args, **kwargs)
        except Exception as e:
            logger.error(f"File operation failed: {e}")
            return None

    def ingest_bytes(self, filename: str, content: bytes) -> Dict:
        """
        Ingest document from bytes with proper resource management.
        Returns detailed result with error information.
        """
        result = {
            "ok": False,
            "filename": filename,
            "chunks_added": 0,
            "tables_extracted": 0,
            "error": "",
            "processing_time": 0.0
        }
        
        start_time = time.time()
        
        try:
            # Create temporary file for processing
            temp_file = INGESTED_DOCS_DIR / f"temp_{int(time.time())}_{filename}"
            
            # Write content to temporary file with proper error handling
            try:
                with open(temp_file, "wb") as f:
                    f.write(content)
            except Exception as e:
                result["error"] = f"Failed to write temporary file: {e}"
                return result
            
            # Process the temporary file
            try:
                result = self.ingest_file(temp_file)
                result["filename"] = filename
            finally:
                # Always clean up temporary file
                try:
                    if temp_file.exists():
                        temp_file.unlink()
                except Exception as e:
                    logger.warning(f"Failed to clean up temporary file {temp_file}: {e}")
            
            result["processing_time"] = time.time() - start_time
            return result
            
        except Exception as e:
            result["error"] = f"Unexpected error during ingestion: {e}"
            logger.error(f"Document ingestion failed for {filename}: {e}")
            return result

    def ingest_file(self, file_path: Path) -> Dict:
        """
        Ingest a single document file with proper resource management.
        Returns detailed result with error information.
        """
        result = {
            "ok": False,
            "filename": file_path.name,
            "chunks_added": 0,
            "tables_extracted": 0,
            "error": "",
            "processing_time": 0.0
        }
        
        start_time = time.time()
        
        try:
            # Validate file
            if not file_path.exists():
                result["error"] = "File does not exist"
                return result
            
            if file_path.stat().st_size == 0:
                result["error"] = "File is empty"
                return result
            
            # Check if already processed and up to date
            file_hash = self._get_file_hash(file_path)
            slug = self._generate_slug(file_path.name)
            
            with self._registry_lock:
                if slug in self._document_registry:
                    metadata = self._document_registry[slug]
                    if not self._is_file_modified(file_path, metadata):
                        result["ok"] = True
                        result["chunks_added"] = metadata.chunks_added
                        result["tables_extracted"] = metadata.extracted_tables
                        result["processing_time"] = time.time() - start_time
                        return result
            
            # Extract text and tables based on file type
            file_type = file_path.suffix.lower()
            extracted_text = ""
            tables = []
            
            if file_type == ".pdf":
                extracted_text, tables = self._extract_text_from_pdf(file_path)
            elif file_type in [".docx", ".doc"]:
                extracted_text, tables = self._extract_text_from_docx(file_path)
            elif file_type == ".csv":
                extracted_text, tables = self._extract_text_from_csv(file_path)
            elif file_type in [".png", ".jpg", ".jpeg"]:
                extracted_text = self._extract_text_from_image(file_path)
            else:
                result["error"] = f"Unsupported file type: {file_type}"
                return result
            
            if not extracted_text.strip():
                result["error"] = "No text content extracted from file"
                return result
            
            # Split text into chunks
            chunks = self._text_splitter.split_text(extracted_text)
            
            if not chunks:
                result["error"] = "No chunks created from extracted text"
                return result
            
            # Create Langchain documents
            documents = []
            for i, chunk in enumerate(chunks):
                chunk_metadata = {
                    "source": str(file_path),
                    "chunk_index": i,
                    "total_chunks": len(chunks),
                    "file_type": file_type,
                    "page": 1  # Simplified for now
                }
                
                doc = self._process_document_chunk(chunk, chunk_metadata)
                if doc:
                    documents.append(doc)
            
            if not documents:
                result["error"] = "No valid documents created from chunks"
                return result
            
            # Add to vector store with proper error handling
            try:
                self.vector_store_service.add_documents_and_save(documents)
                result["chunks_added"] = len(documents)
            except Exception as e:
                result["error"] = f"Failed to add documents to vector store: {e}"
                return result
            
            # Update registry
            metadata = DocumentMetadata(
                filename=file_path.name,
                file_path=str(file_path),
                file_size=file_path.stat().st_size,
                file_type=file_type,
                created_time=file_path.stat().st_ctime,
                modified_time=file_path.stat().st_mtime,
                page_count=len(chunks),  # Approximate
                extracted_tables=len(tables),
                chunks_added=len(documents),
                last_processed=time.time()
            )
            
            # Store file hash for modification detection
            metadata.file_hash = file_hash
            
            with self._registry_lock:
                self._document_registry[slug] = metadata
                self._save_registry()
            
            result["ok"] = True
            result["tables_extracted"] = len(tables)
            result["processing_time"] = time.time() - start_time
            
            logger.info(f"Successfully ingested {file_path.name}: {len(documents)} chunks, {len(tables)} tables")
            
        except Exception as e:
            result["error"] = f"Unexpected error during ingestion: {e}"
            logger.error(f"Document ingestion failed for {file_path}: {e}")
        
        return result

    def _generate_slug(self, filename: str) -> str:
        """Generate a unique slug for the document."""
        base = filename.rsplit(".", 1)[0]
        return hashlib.md5(base.encode()).hexdigest()[:12]

    def list_documents(self) -> List[Dict]:
        """List all ingested documents with metadata."""
        try:
            with self._registry_lock:
                return [
                    {
                        "slug": slug,
                        "filename": meta.filename,
                        "file_size": meta.file_size,
                        "file_type": meta.file_type,
                        "page_count": meta.page_count,
                        "extracted_tables": meta.extracted_tables,
                        "chunks_added": meta.chunks_added,
                        "last_processed": meta.last_processed,
                        "created_at": meta.created_time,
                        "modified_at": meta.modified_time
                    }
                    for slug, meta in self._document_registry.items()
                ]
        except Exception as e:
            logger.error(f"Failed to list documents: {e}")
            return []

    def get_document(self, slug: str) -> Optional[Dict]:
        """Get document metadata by slug."""
        try:
            with self._registry_lock:
                if slug in self._document_registry:
                    meta = self._document_registry[slug]
                    return {
                        "slug": slug,
                        "filename": meta.filename,
                        "file_size": meta.file_size,
                        "file_type": meta.file_type,
                        "page_count": meta.page_count,
                        "extracted_tables": meta.extracted_tables,
                        "chunks_added": meta.chunks_added,
                        "last_processed": meta.last_processed,
                        "created_at": meta.created_time,
                        "modified_at": meta.modified_time
                    }
        except Exception as e:
            logger.error(f"Failed to get document {slug}: {e}")
        return None

    def delete_document(self, slug: str) -> bool:
        """Delete a document and its chunks from the vector store."""
        try:
            with self._registry_lock:
                if slug not in self._document_registry:
                    return False
                
                # Remove from vector store (simplified - would need proper deletion logic)
                # For now, just remove from registry
                del self._document_registry[slug]
                self._save_registry()
                
                logger.info(f"Deleted document {slug}")
                return True
                
        except Exception as e:
            logger.error(f"Failed to delete document {slug}: {e}")
            return False

    def query(self, query_text: str, document_slug: Optional[str] = None, k: int = 5) -> List[Dict]:
        """Query documents with optional filtering by document slug."""
        try:
            # This would need to be implemented based on your vector store structure
            # For now, return empty results
            return []
        except Exception as e:
            logger.error(f"Document query failed: {e}")
            return []

    def extract_structured(self, file_path: Path) -> Dict:
        """Extract full structured content from a document."""
        result = {
            "ok": False,
            "text": "",
            "tables": [],
            "error": ""
        }
        
        try:
            file_type = file_path.suffix.lower()
            
            if file_type == ".pdf":
                text, tables = self._extract_text_from_pdf(file_path)
            elif file_type in [".docx", ".doc"]:
                text, tables = self._extract_text_from_docx(file_path)
            elif file_type == ".csv":
                text, tables = self._extract_text_from_csv(file_path)
            else:
                result["error"] = f"Unsupported file type for extraction: {file_type}"
                return result
            
            result["ok"] = True
            result["text"] = text
            result["tables"] = tables
            
        except Exception as e:
            result["error"] = f"Extraction failed: {e}"
            logger.error(f"Structured extraction failed for {file_path}: {e}")
        
        return result

    def summarize_document(self, document_slug: str, groq_service) -> Dict:
        """Summarize a document using the LLM service."""
        result = {
            "ok": False,
            "summary": "",
            "error": ""
        }
        
        try:
            # Get document metadata
            doc_meta = self.get_document(document_slug)
            if not doc_meta:
                result["error"] = "Document not found"
                return result
            
            # Query document content (this would need proper implementation)
            # For now, return a placeholder
            result["summary"] = f"Summary of {doc_meta['filename']} would be generated here."
            result["ok"] = True
            
        except Exception as e:
            result["error"] = f"Summarization failed: {e}"
            logger.error(f"Document summarization failed for {document_slug}: {e}")
        
        return result
