"""
Document Ingestion Service — Enhanced PDF, DOCX, CSV, Image pipeline for RAG
=============================================================================
Features:
- Table extraction from PDFs
- OCR support for scanned documents/images
- Chunk documents with rich metadata (page number, table detection, section headers)
- Store structured embeddings
- Multi-document querying
- Document summarization
"""

import csv
import io
import json
import logging
import re
import uuid
from pathlib import Path
from typing import List, Optional, Dict, Any
from dataclasses import dataclass, asdict

from langchain_core.documents import Document

from config import INGESTED_DOCS_DIR, CHUNK_SIZE, CHUNK_OVERLAP

logger = logging.getLogger("J.A.R.V.I.S")


def _slug(name: str) -> str:
    """Safe filename from original name."""
    base = Path(name).stem
    slug = re.sub(r"[^\w\-.]", "_", base)[:80]
    return slug or "document"


def _tokenize_ref(text: str) -> List[str]:
    """Tokenize a free-form document reference for fuzzy matching."""
    if not text:
        return []
    tokens = [t for t in re.findall(r"[a-z0-9]+", text.lower()) if len(t) >= 2]
    stop = {
        "the", "and", "for", "with", "from", "that", "this", "please",
        "summarize", "summary", "document", "doc", "file", "pdf",
    }
    return [t for t in tokens if t not in stop]


@dataclass
class DocumentMetadata:
    """Rich metadata for document chunks."""
    source: str
    display_name: str
    page_number: int = 0
    total_pages: int = 0
    has_tables: bool = False
    has_images: bool = False
    section: str = ""
    chunk_index: int = 0
    total_chunks: int = 0
    document_type: str = ""  # pdf, docx, csv, image
    extracted_at: str = ""


class TableExtractor:
    """Extract tables from PDF documents."""
    
    @staticmethod
    def extract_from_pdf(path: Path) -> List[Dict[str, Any]]:
        """Extract tables from PDF using pypdf (basic) or tabula-py (advanced)."""
        tables = []
        try:
            from pypdf import PdfReader
            reader = PdfReader(path)
            
            # Try tabula-py for better table extraction
            try:
                import tabula
                for page_num, page in enumerate(reader.pages, 1):
                    page_tables = tabula.read_pdf(
                        str(path),
                        pages=page_num,
                        multiple_tables=True,
                        lattice=True
                    )
                    for idx, df in enumerate(page_tables):
                        if not df.empty:
                            tables.append({
                                "page": page_num,
                                "table_index": idx,
                                "data": df.to_markdown(index=False),
                                "rows": len(df),
                                "columns": len(df.columns)
                            })
            except ImportError:
                # Fallback: extract tables using regex-based detection
                for page_num, page in enumerate(reader.pages, 1):
                    text = page.extract_text()
                    if text:
                        # Simple table detection: look for structured data patterns
                        extracted_tables = TableExtractor._detect_tables(text, page_num)
                        tables.extend(extracted_tables)
                        
        except Exception as e:
            logger.warning("Table extraction failed for %s: %s", path, e)
        
        return tables
    
    @staticmethod
    def _detect_tables(text: str, page_num: int) -> List[Dict[str, Any]]:
        """Fallback table detection using regex patterns."""
        tables = []
        lines = text.split('\n')
        
        # Detect table-like structures (consistent delimiter usage)
        table_rows = []
        in_table = False
        delimiter = None
        
        for line in lines:
            # Check for consistent delimiters (| or \t or ,)
            if '|' in line or '\t' in line:
                if not in_table:
                    in_table = True
                    delimiter = '|'
                    table_rows = []
                if delimiter == '|':
                    # Clean and add row
                    cells = [c.strip() for c in line.split('|') if c.strip()]
                    if len(cells) >= 2:
                        table_rows.append(cells)
            else:
                if in_table and len(table_rows) >= 2:
                    # Convert to markdown
                    if table_rows:
                        md = TableExtractor._to_markdown(table_rows)
                        tables.append({
                            "page": page_num,
                            "table_index": len(tables),
                            "data": md,
                            "rows": len(table_rows),
                            "columns": len(table_rows[0]) if table_rows else 0
                        })
                in_table = False
                table_rows = []
        
        return tables
    
    @staticmethod
    def _to_markdown(rows: List[List[str]]) -> str:
        """Convert rows to markdown table."""
        if not rows:
            return ""
        # Build markdown table
        header = rows[0]
        md = "| " + " | ".join(header) + " |\n"
        md += "| " + " | ".join(["---"] * len(header)) + " |\n"
        for row in rows[1:]:
            # Pad row if needed
            while len(row) < len(header):
                row.append("")
            md += "| " + " | ".join(row[:len(header)]) + " |\n"
        return md.strip()


class OCRProcessor:
    """OCR support for scanned PDFs and images."""
    
    @staticmethod
    def extract_from_image(path: Path) -> Optional[str]:
        """Extract text from image using OCR."""
        try:
            # Try pytesseract first
            try:
                from PIL import Image
                import pytesseract
                
                img = Image.open(path)
                text = pytesseract.image_to_string(img)
                return text.strip() if text else None
            except ImportError:
                pass
            
            # Try rapidocr if pytesseract not available
            try:
                from rapidocr_onnxruntime import RapidOCR
                result, _ = RapidOCR()(str(path))
                if result:
                    lines = [line[1] for line in result]
                    return "\n".join(lines)
            except ImportError:
                pass
            
            logger.warning("No OCR library available. Install pytesseract or rapidocr-onnxruntime")
            return None
            
        except Exception as e:
            logger.warning("OCR failed for %s: %s", path, e)
            return None
    
    @staticmethod
    def extract_from_scanned_pdf(path: Path) -> Dict[int, str]:
        """Extract text from scanned PDF (page by page)."""
        results = {}
        try:
            from pypdf import PdfReader
            
            # Check if PDF has text or is scanned
            reader = PdfReader(path)
            for page_num, page in enumerate(reader.pages, 1):
                text = page.extract_text()
                if not text or len(text.strip()) < 50:
                    # Page likely scanned - try OCR
                    try:
                        from pdf2image import convert_from_path
                        images = convert_from_path(str(path), first_page=page_num, last_page=page_num)
                        if images:
                            # Save temp image and OCR it
                            import tempfile
                            with tempfile.NamedTemporaryFile(suffix='.png', delete=False) as tmp:
                                images[0].save(tmp.name)
                                ocr_text = OCRProcessor.extract_from_image(Path(tmp.name))
                                if ocr_text:
                                    results[page_num] = ocr_text
                    except Exception as e:
                        logger.warning("Scanned PDF OCR failed for page %d: %s", page_num, e)
                else:
                    results[page_num] = text
                    
        except Exception as e:
            logger.warning("Scanned PDF processing failed %s: %s", path, e)
        
        return results


class DocumentChunker:
    """Enhanced chunking with metadata preservation."""
    
    def __init__(self, chunk_size: int = CHUNK_SIZE, chunk_overlap: int = CHUNK_OVERLAP):
        from langchain_text_splitters import RecursiveCharacterTextSplitter
        self.splitter = RecursiveCharacterTextSplitter(
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
            separators=["\n\n## ", "\n\n### ", "\n\n", "\n", ". ", " "]
        )
    
    def chunk_text(
        self,
        text: str,
        metadata: DocumentMetadata
    ) -> List[Document]:
        """Chunk text while preserving metadata."""
        chunks = self.splitter.split_text(text)
        documents = []
        
        for idx, chunk in enumerate(chunks):
            chunk_meta = asdict(metadata)
            chunk_meta["chunk_index"] = idx
            chunk_meta["total_chunks"] = len(chunks)
            
            # Detect section headers from content
            section_match = re.match(r'^(#{1,3}\s+)?(.+?)(?:\n|$)', chunk)
            if section_match:
                chunk_meta["section"] = section_match.group(2)[:100]
            
            documents.append(Document(
                page_content=chunk,
                metadata=chunk_meta
            ))
        
        return documents
    
    def chunk_with_tables(
        self,
        text: str,
        tables: List[Dict],
        metadata: DocumentMetadata
    ) -> List[Document]:
        """Chunk text and inject table data as separate chunks."""
        documents = self.chunk_text(text, metadata)
        
        # Add table chunks
        for table in tables:
            table_md = table.get("data", "")
            table_meta = asdict(metadata)
            table_meta["has_tables"] = True
            table_meta["section"] = f"Table on page {table.get('page', 1)}"
            table_meta["chunk_index"] = len(documents)
            table_meta["total_chunks"] = len(documents) + len(tables)
            
            # Create a document for the table
            table_doc = Document(
                page_content=f"[TABLE DATA]\n\n{table_md}",
                metadata=table_meta
            )
            documents.append(table_doc)
        
        return documents


def _parse_pdf(path: Path, extract_tables: bool = True) -> Dict[str, Any]:
    """Extract text and tables from PDF."""
    result = {
        "text": None,
        "tables": [],
        "metadata": {},
        "pages": {}
    }
    
    try:
        from pypdf import PdfReader
        reader = PdfReader(path)
        result["metadata"]["total_pages"] = len(reader.pages)
        
        # Extract text page by page
        all_text = []
        for page_num, page in enumerate(reader.pages, 1):
            text = page.extract_text()
            if text:
                result["pages"][page_num] = text
                all_text.append(text)
        
        result["text"] = "\n\n".join(all_text).strip() if all_text else None
        
        # Extract tables if requested
        if extract_tables:
            result["tables"] = TableExtractor.extract_from_pdf(path)
            
    except ImportError:
        logger.warning("pypdf not installed. pip install pypdf")
    except Exception as e:
        logger.warning("PDF parse failed %s: %s", path, e)
    
    return result


def _parse_docx(path: Path) -> Dict[str, Any]:
    """Extract text from DOCX with tables."""
    result = {
        "text": None,
        "tables": [],
        "metadata": {},
        "pages": {}
    }
    
    try:
        from docx import Document as DocxDocument
        doc = DocxDocument(path)
        
        # Extract paragraphs
        paragraphs = [p.text for p in doc.paragraphs if p.text.strip()]
        result["text"] = "\n\n".join(paragraphs).strip() if paragraphs else None
        
        # Extract tables
        for table_idx, table in enumerate(doc.tables):
            rows = []
            for row in table.rows:
                cells = [cell.text.strip() for cell in row.cells]
                rows.append(cells)
            
            # Convert to markdown
            if rows:
                md = "| " + " | ".join(rows[0]) + " |\n"
                md += "| " + " | ".join(["---"] * len(rows[0])) + " |\n"
                for row in rows[1:]:
                    md += "| " + " | ".join(row) + " |\n"
                
                result["tables"].append({
                    "page": 0,
                    "table_index": table_idx,
                    "data": md,
                    "rows": len(rows),
                    "columns": len(rows[0]) if rows else 0
                })
        
        result["metadata"]["total_pages"] = 1
        
    except ImportError:
        logger.warning("python-docx not installed. pip install python-docx")
    except Exception as e:
        logger.warning("DOCX parse failed %s: %s", path, e)
    
    return result


def _parse_csv(path: Path) -> Dict[str, Any]:
    """Convert CSV to readable text with table data."""
    result = {
        "text": None,
        "tables": [],
        "metadata": {},
        "pages": {}
    }
    
    try:
        import pandas as pd
        df = pd.read_csv(path)
        
        # Convert to readable text
        lines = []
        for _, row in df.iterrows():
            line = " | ".join(str(v) for v in row.values)
            lines.append(line)
        result["text"] = "\n".join(lines).strip()
        
        # Store as table
        result["tables"].append({
            "page": 1,
            "table_index": 0,
            "data": df.to_markdown(index=False),
            "rows": len(df),
            "columns": len(df.columns)
        })
        
        result["metadata"]["total_pages"] = 1
        
    except Exception as e:
        # Fallback to basic CSV parsing
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as f:
                reader = csv.reader(f)
                rows = list(reader)
            
            if rows:
                lines = [" | ".join(cell.strip() for cell in row) for row in rows]
                result["text"] = "\n".join(lines).strip()
                result["metadata"]["total_pages"] = 1
                
                result["tables"].append({
                    "page": 1,
                    "table_index": 0,
                    "data": "| " + " | ".join(rows[0]) + " |\n| --- " * len(rows[0]) + "|\n" + 
                            "\n".join(["| " + " | ".join(row) + " |" for row in rows[1:]]),
                    "rows": len(rows),
                    "columns": len(rows[0]) if rows else 0
                })
        except Exception as e2:
            logger.warning("CSV parse failed %s: %s", path, e2)
    
    return result


def _parse_image(path: Path) -> Dict[str, Any]:
    """Extract text from image using OCR."""
    result = {
        "text": None,
        "tables": [],
        "metadata": {},
        "pages": {}
    }
    
    text = OCRProcessor.extract_from_image(path)
    if text:
        result["text"] = text
        result["pages"][1] = text
        result["metadata"]["total_pages"] = 1
    
    return result


class DocumentIngestionService:
    """
    Enhanced Document Ingestion Service with:
    - Table extraction
    - OCR support
    - Rich metadata
    - Multi-document querying
    - Summarization
    """

    def __init__(self, vector_store_service):
        self._vector_store = vector_store_service
        self._ingested_dir = INGESTED_DOCS_DIR
        self._chunker = DocumentChunker()
        self._document_registry: Dict[str, Dict] = {}
        self._load_registry()
    
    def _load_registry(self):
        """Load document metadata registry."""
        registry_path = self._ingested_dir / "_registry.json"
        if registry_path.exists():
            try:
                with open(registry_path, "r") as f:
                    self._document_registry = json.load(f)
            except Exception:
                self._document_registry = {}
    
    def _save_registry(self):
        """Save document metadata registry."""
        registry_path = self._ingested_dir / "_registry.json"
        try:
            with open(registry_path, "w") as f:
                json.dump(self._document_registry, f, indent=2)
        except Exception as e:
            logger.warning("Failed to save registry: %s", e)
    
    def _parse_file(self, path: Path, extract_tables: bool = True) -> Dict[str, Any]:
        """Dispatch by extension."""
        path = Path(path)
        suffix = path.suffix.lower()
        
        if suffix == ".pdf":
            return _parse_pdf(path, extract_tables)
        if suffix in (".docx", ".doc"):
            return _parse_docx(path)
        if suffix == ".csv":
            return _parse_csv(path)
        if suffix in (".png", ".jpg", ".jpeg", ".bmp", ".tiff", ".gif"):
            return _parse_image(path)
        
        logger.warning("Unsupported format for ingestion: %s", suffix)
        return {"text": None, "tables": [], "metadata": {}, "pages": {}}

    def _resolve_registry_reference(self, reference: str) -> Optional[tuple[str, Dict[str, Any]]]:
        """
        Resolve a free-form document reference to a registry entry.
        Supports slug, source, exact display name, stored path, and fuzzy token matching.
        """
        ref = (reference or "").strip()
        if not ref or not self._document_registry:
            return None

        ref_l = ref.lower()

        # 1) Exact slug match
        if ref in self._document_registry:
            return ref, self._document_registry[ref]
        for slug, meta in self._document_registry.items():
            if slug.lower() == ref_l:
                return slug, meta

        # 2) Exact source/path/display_name match
        for slug, meta in self._document_registry.items():
            source_l = str(meta.get("source", "")).lower()
            display_l = str(meta.get("display_name", "")).lower()
            path_l = str(meta.get("path", "")).lower()
            if ref_l in {source_l, display_l, path_l, f"ingested_{slug.lower()}"}:
                return slug, meta

        # 3) Partial match on common fields
        for slug, meta in self._document_registry.items():
            source_l = str(meta.get("source", "")).lower()
            display_l = str(meta.get("display_name", "")).lower()
            path_l = str(meta.get("path", "")).lower()
            if ref_l in display_l or ref_l in source_l or ref_l in slug.lower() or ref_l in path_l:
                return slug, meta

        # 4) Fuzzy token overlap scoring
        tokens = _tokenize_ref(ref)
        if not tokens:
            return None

        best_slug = None
        best_meta = None
        best_score = 0
        second_best = 0
        for slug, meta in self._document_registry.items():
            haystack = " ".join(
                [
                    slug.lower(),
                    str(meta.get("source", "")).lower(),
                    str(meta.get("display_name", "")).lower(),
                ]
            )
            score = sum(1 for t in tokens if t in haystack)
            if score > best_score:
                second_best = best_score
                best_score = score
                best_slug = slug
                best_meta = meta
            elif score > second_best:
                second_best = score

        # Accept strong matches, or unique one-token matches.
        if best_slug and best_meta and (best_score >= 2 or (best_score == 1 and second_best == 0)):
            return best_slug, best_meta

        return None

    def resolve_document_reference(self, reference: str) -> Optional[Dict[str, Any]]:
        """Public resolver for tools/nodes that need slug + metadata."""
        resolved = self._resolve_registry_reference(reference)
        if not resolved:
            return None
        slug, meta = resolved
        return {"slug": slug, "document": meta}

    def read_ingested_text(self, reference: str) -> dict:
        """Read text from an already-ingested document by slug/name/source/path-like reference."""
        resolved = self._resolve_registry_reference(reference)
        if not resolved:
            return {"ok": False, "text": "", "error": "Ingested document not found"}

        slug, meta = resolved
        doc_path = Path(str(meta.get("path", "")))
        if not doc_path.exists() or not doc_path.is_file():
            return {"ok": False, "text": "", "error": f"Ingested file missing: {doc_path}"}

        try:
            with open(doc_path, "r", encoding="utf-8", errors="replace") as f:
                text = f.read()
        except Exception as e:
            return {"ok": False, "text": "", "error": str(e)}

        if not text or not text.strip():
            return {"ok": False, "text": "", "error": "Ingested document is empty"}

        return {
            "ok": True,
            "text": text,
            "error": "",
            "metadata": {
                "resolved_slug": slug,
                "display_name": meta.get("display_name", ""),
                "path": str(doc_path),
                "source": meta.get("source", ""),
                "from_ingested_registry": True,
            },
        }

    def extract_text(self, file_path: str) -> dict:
        """Extract text from a file without ingesting."""
        raw_ref = (file_path or "").strip()
        path = Path(raw_ref)
        if not path.exists() or not path.is_file():
            # Fallback: support references to already-ingested docs by name/slug/source.
            resolved = self.read_ingested_text(raw_ref)
            if resolved.get("ok"):
                return resolved
            return {"ok": False, "text": "", "error": "File not found"}

        # Fast path for pre-ingested plain text cache files.
        if path.suffix.lower() == ".txt":
            try:
                with open(path, "r", encoding="utf-8", errors="replace") as f:
                    text = f.read()
            except Exception as e:
                return {"ok": False, "text": "", "error": str(e)}
            if not text or len(text.strip()) < 1:
                return {"ok": False, "text": "", "error": "Could not extract text or document is empty"}
            return {"ok": True, "text": text, "error": "", "metadata": {"path": str(path), "document_type": "txt"}}
        
        result = self._parse_file(path, extract_tables=False)
        text = result.get("text", "")
        
        if not text or len(text.strip()) < 1:
            return {"ok": False, "text": "", "error": "Could not extract text or document is empty"}
        
        return {"ok": True, "text": text, "error": "", "metadata": result.get("metadata", {})}

    def extract_structured(self, file_path: str) -> dict:
        """Extract full structured data from document."""
        path = Path(file_path)
        if not path.exists() or not path.is_file():
            return {"ok": False, "error": "File not found"}
        
        suffix = path.suffix.lower()
        if suffix not in (".pdf", ".docx", ".doc", ".csv", ".png", ".jpg", ".jpeg"):
            return {"ok": False, "error": "Unsupported format"}
        
        result = self._parse_file(path, extract_tables=True)
        
        if not result.get("text"):
            return {"ok": False, "error": "Could not extract content"}
        
        return {
            "ok": True,
            "text": result["text"],
            "tables": result.get("tables", []),
            "metadata": result.get("metadata", {}),
            "page_count": result.get("metadata", {}).get("total_pages", 0),
            "table_count": len(result.get("tables", []))
        }

    def ingest_file(
        self,
        file_path: str,
        display_name: Optional[str] = None,
        enable_tables: bool = True,
        progress_callback: Optional[callable] = None,
    ) -> dict:
        """Ingest a file with rich metadata and progress updates."""
        
        def _progress(step: str, message: str):
            if progress_callback:
                progress_callback(step, message)
        
        _progress("starting", f"Starting ingestion of {file_path}")
        
        path = Path(file_path)
        if not path.exists() or not path.is_file():
            return {"ok": False, "path": str(path), "chunks_added": 0, "error": "File not found"}
        
        suffix = path.suffix.lower()
        if suffix not in (".pdf", ".docx", ".doc", ".csv", ".png", ".jpg", ".jpeg"):
            return {"ok": False, "path": str(path), "chunks_added": 0, "error": "Unsupported format"}
        
        name = display_name or path.name
        slug = _slug(name)
        
        _progress("parsing", f"Parsing {suffix.upper()} file...")
        
        # Parse with full extraction
        result = self._parse_file(path, extract_tables=enable_tables)
        text = result.get("text", "")
        
        if not text or len(text.strip()) < 10:
            return {"ok": False, "path": str(path), "chunks_added": 0, "error": "Could not extract text or document is empty"}
        
        _progress("extracting", f"Extracted {len(text)} characters")
        
        # Extract tables if found
        table_count = len(result.get("tables", []))
        if table_count > 0:
            _progress("tables", f"Found {table_count} table(s)")
        
        # Build metadata
        metadata = DocumentMetadata(
            source=f"ingested_{slug}",
            display_name=name,
            total_pages=result.get("metadata", {}).get("total_pages", 1),
            has_tables=len(result.get("tables", [])) > 0,
            document_type=suffix.lstrip("."),
            extracted_at=str(Path(path).stat().st_mtime)
        )
        
        # Chunk with tables
        _progress("chunking", f"Chunking document into segments...")
        if enable_tables and result.get("tables"):
            documents = self._chunker.chunk_with_tables(text, result["tables"], metadata)
        else:
            documents = self._chunker.chunk_text(text, metadata)
        
        _progress("chunked", f"Created {len(documents)} chunks")
        
        # Save extracted text
        out_path = self._ingested_dir / f"{slug}.txt"
        self._ingested_dir.mkdir(parents=True, exist_ok=True)
        
        try:
            # Save full text + tables
            full_content = text
            if result.get("tables"):
                full_content += "\n\n[TABLES]\n"
                for table in result["tables"]:
                    full_content += f"\n\n{table.get('data', '')}\n"
            
            with open(out_path, "w", encoding="utf-8") as f:
                f.write(full_content)
        except Exception as e:
            return {"ok": False, "path": str(path), "chunks_added": 0, "error": str(e)}
        
        _progress("saving", "Saving to database...")
        
        # Add to vector store
        _progress("indexing", "Building search index...")
        try:
            self._vector_store.add_documents_and_save(documents)
        except Exception as e:
            logger.warning("Vector store add failed: %s", e)
            return {"ok": True, "path": str(out_path), "chunks_added": 0, "error": f"Saved but index update failed: {e}"}
        
        _progress("complete", f"Ingestion complete! {len(documents)} chunks indexed")
        
        # Update registry
        self._document_registry[slug] = {
            "display_name": name,
            "path": str(out_path),
            "source": f"ingested_{slug}",
            "document_type": suffix.lstrip("."),
            "total_pages": metadata.total_pages,
            "has_tables": metadata.has_tables,
            "table_count": len(result.get("tables", [])),
            "chunks": len(documents),
            "ingested_at": str(Path(__file__).stat().st_ctime)
        }
        self._save_registry()
        
        return {
            "ok": True,
            "path": str(out_path),
            "chunks_added": len(documents),
            "tables_extracted": len(result.get("tables", [])),
            "metadata": asdict(metadata),
            "error": ""
        }

    def ingest_bytes(
        self,
        filename: str,
        content: bytes,
    ) -> dict:
        """Ingest from in-memory bytes."""
        self._ingested_dir.mkdir(parents=True, exist_ok=True)
        suffix = Path(filename).suffix.lower()
        
        supported = (".pdf", ".docx", ".doc", ".csv", ".png", ".jpg", ".jpeg")
        if suffix not in supported:
            return {"ok": False, "path": "", "chunks_added": 0, "error": "Unsupported format"}
        
        tmp = self._ingested_dir / f"_upload_{uuid.uuid4().hex[:10]}{suffix}"
        try:
            tmp.write_bytes(content)
            return self.ingest_file(str(tmp), display_name=filename)
        finally:
            if tmp.exists():
                try:
                    tmp.unlink()
                except Exception:
                    pass

    def list_documents(self) -> List[Dict]:
        """List all ingested documents."""
        return list(self._document_registry.values())
    
    def get_document(self, slug: str) -> Optional[Dict]:
        """Get document metadata by slug."""
        return self._document_registry.get(slug)
    
    def delete_document(self, slug: str) -> bool:
        """Delete a document and its chunks."""
        if slug not in self._document_registry:
            return False
        
        doc = self._document_registry[slug]
        path = Path(doc.get("path", ""))
        
        # Remove file
        if path.exists():
            path.unlink()
        
        # Remove from registry
        del self._document_registry[slug]
        self._save_registry()
        
        # Rebuild vector store (remove chunks from this doc)
        # This is a simplified approach - in production you'd want more granular deletion
        try:
            self._vector_store.create_vector_store()
        except Exception as e:
            logger.warning("Vector store rebuild failed: %s", e)
        
        return True
    
    def query(
        self,
        query_text: str,
        document_slug: Optional[str] = None,
        k: int = 5
    ) -> List[Dict]:
        """Query across all documents or specific document."""
        results: List[Dict] = []
        query = (query_text or "").strip()
        if not query:
            return results

        # Guard for uninitialized / missing retriever.
        retriever = getattr(self._vector_store, "retriever", None)
        if retriever is None:
            logger.warning("Document query requested but retriever is not initialized")
            return results

        try:
            docs = retriever.invoke(query)
        except Exception as e:
            logger.warning("Document query failed for '%s': %s", query[:80], e)
            return results

        if not docs:
            return results

        slug = (document_slug or "").strip().lower()
        for doc in docs:
            source = str(doc.metadata.get("source", "")).lower()
            if slug and slug not in source:
                continue
            results.append({
                "content": doc.page_content,
                "metadata": doc.metadata,
                "score": 1.0,  # FAISS retriever doesn't expose rank score by default
            })
            if len(results) >= max(1, int(k)):
                break

        return results
    
    def summarize_document(
        self,
        document_slug: str,
        groq_service=None
    ) -> dict:
        """Summarize a specific document using LLM."""
        logger.info(f"Summarizing document with slug: {document_slug}")
        logger.info(f"Available slugs in registry: {list(self._document_registry.keys())}")

        resolved = self._resolve_registry_reference(document_slug)
        if not resolved:
            logger.error(f"Document reference not found after fallback attempts: {document_slug}")
            return {"ok": False, "error": f"Document not found: {document_slug}"}

        document_slug, doc = resolved
        path = Path(doc.get("path", ""))
        
        logger.info(f"Document path: {path}")
        
        if not path.exists():
            logger.error(f"Document file does not exist: {path}")
            return {"ok": False, "error": f"Document file not found: {path}"}
        
        try:
            with open(path, "r", encoding="utf-8") as f:
                content = f.read()
            logger.info(f"Read {len(content)} characters from document")
        except Exception as e:
            logger.error(f"Failed to read document: {e}")
            return {"ok": False, "error": str(e)}
        
        # Truncate if too long
        max_chars = 15000
        if len(content) > max_chars:
            content = content[:max_chars] + "\n\n[... content truncated ...]"
        
        if not groq_service:
            return {"ok": False, "error": "Groq service not available for summarization"}
        
        try:
            prompt = f"""You are a document summarization assistant. 
Provide a comprehensive summary of the following document.

Document: {doc.get('display_name', 'Unknown')}
Type: {doc.get('document_type', 'Unknown')}
Pages: {doc.get('total_pages', 'Unknown')}

Document content:
{content}

Please provide:
1. A brief overview (2-3 sentences)
2. Key points (5-7 bullet points)
3. Any tables or structured data found

Summary:"""

            summary = groq_service._get_completion([
                {
                    "role": "system",
                    "content": (
                        "You are a document summarization assistant. "
                        "Return clear, structured plain text."
                    ),
                },
                {"role": "user", "content": prompt},
            ])
            
            return {
                "ok": True,
                "summary": summary,
                "document": doc
            }
            
        except Exception as e:
            logger.exception("Document summarization failed for slug '%s'", document_slug)
            return {"ok": False, "error": str(e)}
