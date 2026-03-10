"""
Codebase indexing and repository understanding service.
"""

from __future__ import annotations

import ast
import bisect
import logging
import os
import re
import shutil
import threading
import time
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Set

import faiss
import numpy as np
from langchain_community.docstore.in_memory import InMemoryDocstore
from langchain_community.vectorstores import FAISS
from langchain_core.documents import Document
try:
    from langchain_huggingface import HuggingFaceEmbeddings
except ImportError:  # pragma: no cover - compatibility fallback for stale environments
    from langchain_community.embeddings import HuggingFaceEmbeddings

from config import BASE_DIR, EMBEDDING_MODEL

logger = logging.getLogger("J.A.R.V.I.S")


class CodebaseService:
    """Index source code and answer repository understanding queries."""

    SKIP_DIRS = {"node_modules", ".git", "__pycache__", ".venv", "dist", "build"}
    MAX_CHARS = 1000
    OVERLAP = 150
    INDEX_DIR = BASE_DIR / "database" / "code_index"
    SUMMARY_DIR = INDEX_DIR / "summaries"

    LANGUAGE_MAP = {
        ".py": "python",
        ".js": "javascript",
        ".jsx": "javascript",
        ".ts": "typescript",
        ".tsx": "typescript",
        ".java": "java",
        ".kt": "kotlin",
        ".kts": "kotlin",
        ".go": "go",
        ".rs": "rust",
        ".cpp": "cpp",
        ".cc": "cpp",
        ".cxx": "cpp",
        ".c": "c",
        ".h": "c",
        ".hpp": "cpp",
        ".cs": "csharp",
        ".php": "php",
        ".rb": "ruby",
        ".swift": "swift",
        ".html": "html",
        ".css": "css",
        ".scss": "scss",
        ".json": "json",
        ".yaml": "yaml",
        ".yml": "yaml",
        ".md": "markdown",
        ".sql": "sql",
        ".sh": "shell",
        ".ps1": "powershell",
    }

    SYMBOL_PATTERN = re.compile(
        r"(?:function|class|def)\s+([A-Za-z_][A-Za-z0-9_]*)|"
        r"const\s+([A-Za-z_][A-Za-z0-9_]*)\s*=|"
        r"let\s+([A-Za-z_][A-Za-z0-9_]*)\s*=|"
        r"var\s+([A-Za-z_][A-Za-z0-9_]*)\s*=|"
        r"([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(?:async\s*)?\(",
        re.MULTILINE,
    )

    def __init__(self, groq_service: Optional[Any] = None):
        self.groq_service = groq_service
        self._embedding_model: Optional[HuggingFaceEmbeddings] = None
        self._vector_store: Optional[FAISS] = None
        self._index_lock = threading.RLock()
        self._query_cache: Dict[tuple, tuple[List[Dict[str, Any]], float]] = {}
        self._query_cache_lock = threading.RLock()
        self._query_cache_ttl = 120
        self.INDEX_DIR.mkdir(parents=True, exist_ok=True)
        self.SUMMARY_DIR.mkdir(parents=True, exist_ok=True)

    def index_codebase(self, root_path: str) -> Dict[str, Any]:
        """Scan a repository, chunk code, embed it, and save a dedicated FAISS index."""
        root = Path(root_path).expanduser().resolve()
        if not root.exists():
            raise FileNotFoundError(f"Path not found: {root}")
        if not root.is_dir():
            raise ValueError(f"Path is not a directory: {root}")

        logger.info("Indexing codebase at %s", root)
        documents: List[Document] = []
        languages_found: Set[str] = set()
        files_indexed = 0

        for file_path in self._iter_source_files(root):
            language = self._detect_language(file_path)
            if not language:
                continue

            text = self._read_text_file(file_path)
            if not text.strip():
                continue

            chunks = self._chunk_file(file_path, text, language)
            if not chunks:
                continue

            documents.extend(chunks)
            languages_found.add(language)
            files_indexed += 1

        with self._index_lock:
            self._reset_index_store()
            self._create_vector_store()
            if documents:
                self._vector_store.add_documents(documents)
                self._vector_store.save_local(
                    str(self.INDEX_DIR),
                    index_name="code_faiss",
                )

        logger.info(
            "Codebase indexing complete: %s files, %s chunks",
            files_indexed,
            len(documents),
        )
        return {
            "files_indexed": files_indexed,
            "chunks_created": len(documents),
            "languages_found": sorted(languages_found),
        }

    def query_codebase(self, query: str, top_k: int = 5) -> List[Dict[str, Any]]:
        """Run semantic search over the indexed codebase."""
        if not (query or "").strip():
            return []
        cache_key = ("query", query.strip(), max(1, top_k))
        cached = self._cache_get(cache_key)
        if cached is not None:
            return cached
        store = self._load_vector_store()
        if not store:
            return []

        results = store.similarity_search_with_score(query, k=max(1, top_k))
        payload: List[Dict[str, Any]] = []
        for document, score in results:
            payload.append({
                "file_path": document.metadata.get("file_path", ""),
                "language": document.metadata.get("language", ""),
                "start_line": document.metadata.get("start_line"),
                "end_line": document.metadata.get("end_line"),
                "function_name": document.metadata.get("function_name"),
                "content": document.page_content,
                "similarity_score": float(1.0 / (1.0 + score)),
            })
        self._cache_put(cache_key, payload)
        return payload

    def find_usages(self, symbol: str) -> List[Dict[str, Any]]:
        """Find indexed chunks that mention a symbol and rank them by semantic similarity."""
        if not (symbol or "").strip():
            return []
        cache_key = ("usage", symbol.strip())
        cached = self._cache_get(cache_key)
        if cached is not None:
            return cached
        store = self._load_vector_store()
        if not store:
            return []

        matcher = self._build_symbol_matcher(symbol)
        matches: List[Document] = []
        for document in self._iter_index_documents(store):
            if matcher(document.page_content):
                matches.append(document)

        if not matches:
            return []

        scores = self._score_documents(symbol, matches)
        ranked = sorted(zip(matches, scores), key=lambda item: item[1], reverse=True)
        results: List[Dict[str, Any]] = []
        for document, score in ranked[:20]:
            results.append({
                "file_path": document.metadata.get("file_path", ""),
                "start_line": document.metadata.get("start_line"),
                "end_line": document.metadata.get("end_line"),
                "line_context": document.page_content,
                "similarity_score": float(score),
            })
        self._cache_put(cache_key, results)
        return results

    def get_file_summary(self, file_path: str) -> str:
        """Summarize an indexed file with the fast Groq model and cache the result on disk."""
        if not self.groq_service:
            raise RuntimeError("Groq service is not available")

        normalized = str(Path(file_path).expanduser().resolve())
        cache_path = self.SUMMARY_DIR / f"{self._sanitize_file_name(normalized)}.txt"
        source_path = Path(normalized)
        if cache_path.exists() and (
            not source_path.exists() or cache_path.stat().st_mtime >= source_path.stat().st_mtime
        ):
            return cache_path.read_text(encoding="utf-8")

        store = self._load_vector_store()
        if not store:
            raise FileNotFoundError("Code index not found. Run /code/index first.")

        chunks = [
            document for document in self._iter_index_documents(store)
            if document.metadata.get("file_path") == normalized
        ]
        if not chunks:
            raise FileNotFoundError(f"File not found in code index: {normalized}")

        ordered_chunks = sorted(
            chunks,
            key=lambda item: (
                int(item.metadata.get("start_line", 0)),
                int(item.metadata.get("end_line", 0)),
            ),
        )
        combined = "\n\n".join(chunk.page_content for chunk in ordered_chunks)
        prompt = (
            "Summarize this source file in 3-5 sentences. "
            "Focus on purpose, key responsibilities, and important integrations.\n\n"
            f"File: {normalized}\n\n"
            f"{combined[:12000]}"
        )
        summary = self.groq_service._get_completion(
            [
                {
                    "role": "system",
                    "content": "You summarize code files concisely and accurately.",
                },
                {"role": "user", "content": prompt},
            ],
            model_task="fast",
        ).strip()

        if not summary:
            raise RuntimeError("Failed to generate file summary")

        cache_path.parent.mkdir(parents=True, exist_ok=True)
        cache_path.write_text(summary, encoding="utf-8")
        return summary

    def get_dependency_map(self, root_path: str) -> Dict[str, List[str]]:
        """Build a local Python import map for a repository."""
        root = Path(root_path).expanduser().resolve()
        if not root.exists():
            raise FileNotFoundError(f"Path not found: {root}")
        if not root.is_dir():
            raise ValueError(f"Path is not a directory: {root}")

        python_files = [path for path in self._iter_source_files(root) if path.suffix == ".py"]
        module_map = self._build_python_module_map(root, python_files)
        dependency_map: Dict[str, List[str]] = {}

        for file_path in python_files:
            relative_file = self._relative_path(file_path, root)
            dependency_map[relative_file] = self._extract_local_imports(file_path, root, module_map)

        return dependency_map

    def _iter_source_files(self, root: Path) -> Iterable[Path]:
        for current_root, dirs, files in os.walk(root):
            dirs[:] = [item for item in dirs if item not in self.SKIP_DIRS]
            base = Path(current_root)
            for file_name in files:
                yield base / file_name

    def _detect_language(self, file_path: Path) -> Optional[str]:
        return self.LANGUAGE_MAP.get(file_path.suffix.lower())

    def _read_text_file(self, file_path: Path) -> str:
        try:
            raw = file_path.read_bytes()
        except OSError as exc:
            logger.warning("Skipping unreadable file %s: %s", file_path, exc)
            return ""

        if b"\x00" in raw:
            return ""

        for encoding in ("utf-8", "utf-8-sig", "latin-1"):
            try:
                return raw.decode(encoding)
            except UnicodeDecodeError:
                continue
        return ""

    def _chunk_file(self, file_path: Path, text: str, language: str) -> List[Document]:
        symbols = self._extract_python_symbols(text) if language == "python" else []
        line_offsets = self._build_line_offsets(text)
        chunks: List[Document] = []
        start = 0
        step = self.MAX_CHARS - self.OVERLAP

        while start < len(text):
            end = min(len(text), start + self.MAX_CHARS)
            chunk_text = text[start:end]
            start_line = self._char_to_line(start, line_offsets)
            end_line = self._char_to_line(max(end - 1, start), line_offsets)
            function_name = self._resolve_chunk_symbol(
                chunk_text=chunk_text,
                language=language,
                start_line=start_line,
                end_line=end_line,
                python_symbols=symbols,
            )
            chunks.append(Document(
                page_content=chunk_text,
                metadata={
                    "file_path": str(file_path.resolve()),
                    "language": language,
                    "start_line": start_line,
                    "end_line": end_line,
                    "function_name": function_name,
                },
            ))
            if end >= len(text):
                break
            start += step

        return chunks

    def _extract_python_symbols(self, text: str) -> List[Dict[str, Any]]:
        try:
            tree = ast.parse(text)
        except SyntaxError:
            return []

        symbols: List[Dict[str, Any]] = []
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                symbols.append({
                    "name": node.name,
                    "kind": "function",
                    "start_line": getattr(node, "lineno", 1),
                    "end_line": getattr(node, "end_lineno", getattr(node, "lineno", 1)),
                })
            elif isinstance(node, ast.ClassDef):
                symbols.append({
                    "name": node.name,
                    "kind": "class",
                    "start_line": getattr(node, "lineno", 1),
                    "end_line": getattr(node, "end_lineno", getattr(node, "lineno", 1)),
                })
        return sorted(symbols, key=lambda item: (item["start_line"], item["end_line"], item["name"]))

    def _resolve_chunk_symbol(
        self,
        chunk_text: str,
        language: str,
        start_line: int,
        end_line: int,
        python_symbols: List[Dict[str, Any]],
    ) -> Optional[str]:
        if language == "python":
            overlapping = [
                f"{symbol['kind']}:{symbol['name']}"
                for symbol in python_symbols
                if symbol["start_line"] <= end_line and symbol["end_line"] >= start_line
            ]
            return ", ".join(overlapping[:3]) if overlapping else None

        match = self.SYMBOL_PATTERN.search(chunk_text)
        if not match:
            return None
        for group in match.groups():
            if group:
                return group
        return None

    def _build_line_offsets(self, text: str) -> List[int]:
        offsets = [0]
        for index, char in enumerate(text):
            if char == "\n":
                offsets.append(index + 1)
        return offsets

    def _char_to_line(self, char_index: int, line_offsets: List[int]) -> int:
        return bisect.bisect_right(line_offsets, char_index)

    def _reset_index_store(self) -> None:
        if self.INDEX_DIR.exists():
            shutil.rmtree(self.INDEX_DIR, ignore_errors=True)
        self.INDEX_DIR.mkdir(parents=True, exist_ok=True)
        self.SUMMARY_DIR.mkdir(parents=True, exist_ok=True)
        self._vector_store = None
        with self._query_cache_lock:
            self._query_cache.clear()

    def _get_embedding_model(self) -> HuggingFaceEmbeddings:
        if self._embedding_model is None:
            self._embedding_model = HuggingFaceEmbeddings(
                model_name=EMBEDDING_MODEL,
                model_kwargs={"device": "cpu"},
                encode_kwargs={"normalize_embeddings": True},
            )
        return self._embedding_model

    def _create_vector_store(self) -> None:
        embeddings = self._get_embedding_model()
        dimension = len(embeddings.embed_query("code"))
        index = faiss.IndexFlatL2(dimension)
        self._vector_store = FAISS(
            embedding_function=embeddings,
            index=index,
            docstore=InMemoryDocstore(),
            index_to_docstore_id={},
        )

    def _load_vector_store(self) -> Optional[FAISS]:
        with self._index_lock:
            if self._vector_store is not None:
                return self._vector_store

            faiss_path = self.INDEX_DIR / "code_faiss.faiss"
            pkl_path = self.INDEX_DIR / "code_faiss.pkl"
            if not faiss_path.exists() or not pkl_path.exists():
                return None

            self._vector_store = FAISS.load_local(
                str(self.INDEX_DIR),
                self._get_embedding_model(),
                index_name="code_faiss",
                allow_dangerous_deserialization=True,
            )
            return self._vector_store

    def _iter_index_documents(self, store: FAISS) -> Iterable[Document]:
        docs = getattr(store.docstore, "_dict", {})
        for document in docs.values():
            if isinstance(document, Document):
                yield document

    def _build_symbol_matcher(self, symbol: str):
        escaped = re.escape(symbol)
        if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", symbol):
            pattern = re.compile(rf"(?<![A-Za-z0-9_]){escaped}(?![A-Za-z0-9_])")
            return lambda content: bool(pattern.search(content))
        return lambda content: symbol in content

    def _score_documents(self, query: str, documents: List[Document]) -> List[float]:
        embeddings = self._get_embedding_model()
        query_vector = np.array(embeddings.embed_query(query), dtype=np.float32)
        doc_vectors = np.array(
            embeddings.embed_documents([document.page_content for document in documents]),
            dtype=np.float32,
        )
        return list(np.dot(doc_vectors, query_vector))

    def _sanitize_file_name(self, file_path: str) -> str:
        return re.sub(r"[^A-Za-z0-9._-]", "_", file_path)

    def _cache_get(self, key: tuple) -> Optional[List[Dict[str, Any]]]:
        with self._query_cache_lock:
            cached = self._query_cache.get(key)
            if not cached:
                return None
            value, created_at = cached
            if time.time() - created_at > self._query_cache_ttl:
                self._query_cache.pop(key, None)
                return None
            return list(value)

    def _cache_put(self, key: tuple, value: List[Dict[str, Any]]) -> None:
        with self._query_cache_lock:
            self._query_cache[key] = (list(value), time.time())

    def _relative_path(self, path: Path, root: Path) -> str:
        return str(path.resolve().relative_to(root.resolve())).replace("\\", "/")

    def _build_python_module_map(self, root: Path, python_files: List[Path]) -> Dict[str, str]:
        module_map: Dict[str, str] = {}
        for file_path in python_files:
            relative = file_path.resolve().relative_to(root.resolve())
            parts = list(relative.with_suffix("").parts)
            if parts[-1] == "__init__":
                parts = parts[:-1]
            if not parts:
                continue
            module_map[".".join(parts)] = self._relative_path(file_path, root)
        return module_map

    def _extract_local_imports(
        self,
        file_path: Path,
        root: Path,
        module_map: Dict[str, str],
    ) -> List[str]:
        text = self._read_text_file(file_path)
        if not text.strip():
            return []

        try:
            tree = ast.parse(text)
        except SyntaxError:
            logger.warning("Skipping dependency parsing for invalid Python file %s", file_path)
            return []

        current_module = ".".join(file_path.resolve().relative_to(root.resolve()).with_suffix("").parts)
        if current_module.endswith(".__init__"):
            current_module = current_module[: -len(".__init__")]

        imports: Set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    local_target = self._resolve_local_module(alias.name, module_map)
                    if local_target:
                        imports.add(local_target)
            elif isinstance(node, ast.ImportFrom):
                candidates = self._resolve_from_import_candidates(node, current_module)
                for candidate in candidates:
                    local_target = self._resolve_local_module(candidate, module_map)
                    if local_target:
                        imports.add(local_target)

        return sorted(imports)

    def _resolve_from_import_candidates(self, node: ast.ImportFrom, current_module: str) -> List[str]:
        base_module = node.module or ""
        package_parts = current_module.split(".")[:-1] if current_module else []
        if node.level:
            trim = max(len(package_parts) - (node.level - 1), 0)
            package_parts = package_parts[:trim]
        prefix = ".".join(part for part in package_parts if part)

        candidates: List[str] = []
        joined = ".".join(part for part in [prefix, base_module] if part)
        if joined:
            candidates.append(joined)
        elif prefix:
            candidates.append(prefix)

        for alias in node.names:
            alias_name = alias.name
            expanded = ".".join(part for part in [joined, alias_name] if part)
            if expanded:
                candidates.append(expanded)
        return candidates

    def _resolve_local_module(self, module_name: str, module_map: Dict[str, str]) -> Optional[str]:
        if module_name in module_map:
            return module_map[module_name]

        parts = module_name.split(".")
        while parts:
            candidate = ".".join(parts)
            if candidate in module_map:
                return module_map[candidate]
            parts.pop()
        return None
