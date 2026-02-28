import json
import logging
from pathlib import Path
from typing import List, Optional

from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_huggingface import HuggingFaceEmbeddings
from langchain_community.vectorstores import FAISS
from langchain_core.documents import Document

from config import (
    LEARNING_DATA_DIR,
    CHATS_DATA_DIR,
    VECTOR_STORE_DIR,
    INGESTED_DOCS_DIR,
    EMBEDDING_MODEL,
    CHUNK_SIZE,
    CHUNK_OVERLAP,
)

logger = logging.getLogger("J.A.R.V.I.S")

# ==================================================================================
# VECTOR STORE SERVICE CLASS
# ==================================================================================

class VectorStoreService:
    """
    Builds a FAISS index from learning_data .txt files and chats_data .json files,
    and provides a retriever to fetch the k most relevant chunks for a query.
    """

    def __init__(self):
        """Create the embedding model (local) and text splitter; vector store is set in create_vector_store()."""
        # Embeddings run locally (no API key); used to convert text into vectors for similarity search.
        self.embeddings = HuggingFaceEmbeddings(
            model_name=EMBEDDING_MODEL,
            model_kwargs={"device": "cpu"},
        )
        self.text_splitter = RecursiveCharacterTextSplitter(
            chunk_size=CHUNK_SIZE,
            chunk_overlap=CHUNK_OVERLAP,
        )
        self.vector_store: Optional[FAISS] = None

    # ==================================================================================
    # LOAD DOCUMENTS FROM DISK
    # ==================================================================================

    def load_learning_data(self) -> List[Document]:
        """Read all .txt files in database/learning_data/ and return one Document per file (content + source name)."""
        documents = []
        for file_path in list(LEARNING_DATA_DIR.glob("*.txt")):
            try:
                with open(file_path, "r", encoding="utf-8") as f:
                    content = f.read().strip()
                    if content:
                        documents.append(Document(page_content=content, metadata={"source": str(file_path.name)}))
            except Exception as e:
                logger.warning("Could not load learning data file %s: %s", file_path, e)
        return documents

    def load_chat_history(self) -> List[Document]:
        """Read all .json files in database/chats_data/; turn each into one Document (User/Assistant: lines)."""
        documents = []
        for file_path in list(CHATS_DATA_DIR.glob("*.json")):
            try:
                with open(file_path, "r", encoding="utf-8") as f:
                    chat_data = json.load(f)
                    messages = chat_data.get("messages", [])
                    # Format as "User: ...", "Assistant: ..." so the retriever can match past conversations.
                    chat_content = "\n".join([
                        f"User: {msg.get('content', '')}" if msg.get("role") == "user"
                        else f"Assistant: {msg.get('content', '')}"
                        for msg in messages
                    ])
                    if chat_content.strip():
                        documents.append(Document(page_content=chat_content, metadata={"source": f"chat_{file_path.stem}"}))
            except Exception as e:
                logger.warning("Could not load chat history file %s: %s", file_path, e)
        return documents

    def load_ingested_docs(self) -> List[Document]:
        """Read all .txt files in database/ingested_docs/ (extracted from PDF/DOCX/CSV)."""
        documents = []
        for file_path in list(INGESTED_DOCS_DIR.glob("*.txt")):
            try:
                with open(file_path, "r", encoding="utf-8") as f:
                    content = f.read().strip()
                    if content:
                        documents.append(Document(page_content=content, metadata={"source": f"ingested_{file_path.name}"}))
            except Exception as e:
                logger.warning("Could not load ingested doc %s: %s", file_path, e)
        return documents

    # ==================================================================================
    # BUILD AND SAVE FAISS INDEX
    # ==================================================================================

    def create_vector_store(self) -> FAISS:
        """
        Load learning_data + chats_data + ingested_docs, chunk, embed, build FAISS index, save to disk.
        Called at startup and after ingestion. If there are no documents we create a tiny placeholder index.
        """
        learning_docs = self.load_learning_data()
        chat_docs = self.load_chat_history()
        ingested_docs = self.load_ingested_docs()
        all_documents = learning_docs + chat_docs + ingested_docs

        if not all_documents:
            # Placeholder so get_retriever() never fails; returns this single chunk for any query.
            self.vector_store = FAISS.from_texts(["No data available yet."], self.embeddings)
        else:
            chunks = self.text_splitter.split_documents(all_documents)
            self.vector_store = FAISS.from_documents(chunks, self.embeddings)

        self.save_vector_store()
        return self.vector_store

    def add_documents_and_save(self, documents: List[Document]) -> None:
        """
        Add new documents to the existing FAISS index (chunk, embed, merge, save).
        Use after ingesting a new PDF/DOCX/CSV so it is searchable without full rebuild.
        """
        if not documents:
            return
        chunks = self.text_splitter.split_documents(documents)
        if not self.vector_store:
            self.vector_store = FAISS.from_documents(chunks, self.embeddings)
        else:
            self.vector_store.add_documents(chunks)
        self.save_vector_store()
        logger.info("Added %d chunks from %d doc(s) to vector store", len(chunks), len(documents))

    def save_vector_store(self):
        """Write the current FAISS index to database/vector_store/. On error we only log."""
        if self.vector_store:
            try:
                self.vector_store.save_local(str(VECTOR_STORE_DIR))
            except Exception as e:
                logger.error("Failed to save vector store to disk: %s", e)

    # ==================================================================================
    # RETRIEVER FOR CONTEXT
    # ==================================================================================

    def get_retriever(self, k: int = 10):
        """Return a retriever that returns the k most similar chunks for a query string."""
        if not self.vector_store:
            raise RuntimeError("Vector store not initialized. This should not happen.")
        return self.vector_store.as_retriever(search_kwargs={"k": k})