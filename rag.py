"""
rag.py — RAG over Modern Change Launch & Learn FAQ.pdf using ChromaDB + our own embeddings.
"""
import os
import chromadb
from chromadb.utils.embedding_functions import EmbeddingFunction
from dotenv import load_dotenv
import pypdf

import status
from embeddings import embed_query, embed_documents

load_dotenv()

PERSIST_DIR    = "./chroma_store"
COLLECTION     = "Modern Change Launch & Learn FAQ"
PDF_PATH       = os.path.join(os.path.dirname(__file__), "Modern Change Launch & Learn FAQ.pdf")
CHUNK_SIZE     = 400
CHUNK_OVERLAP  = 80


# ── Embedding function wrapper ChromaDB expects ───────────────────────────────

class _AzureEmbedFn(EmbeddingFunction):
    def __call__(self, input: list[str]) -> list[list[float]]:
        return embed_documents(input)


# ── ChromaDB client ───────────────────────────────────────────────────────────

_chroma    = chromadb.PersistentClient(path=PERSIST_DIR)
_embed_fn  = _AzureEmbedFn()
_col       = _chroma.get_or_create_collection(name=COLLECTION, embedding_function=_embed_fn)


# ── PDF text extraction ───────────────────────────────────────────────────────

def _extract_text(path: str) -> str:
    reader = pypdf.PdfReader(path)
    return "\n".join(page.extract_text() or "" for page in reader.pages)


def _chunk(text: str, size: int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP) -> list[str]:
    chunks, start = [], 0
    while start < len(text):
        chunks.append(text[start: start + size])
        start += size - overlap
    return [c.strip() for c in chunks if c.strip()]


# ── Index building (runs once) ────────────────────────────────────────────────

def build_index() -> None:
    """Extract PDF text, chunk it, and upsert into ChromaDB."""
    if not os.path.exists(PDF_PATH):
        print(f"[RAG] PDF not found at {PDF_PATH}")
        return
    print("[RAG] Building index from Modern Change Launch & Learn FAQ.pdf ...")
    text   = _extract_text(PDF_PATH)
    chunks = _chunk(text)
    ids    = [f"chunk_{i}" for i in range(len(chunks))]
    _col.upsert(documents=chunks, ids=ids)
    print(f"[RAG] Indexed {len(chunks)} chunks.")


def _index_exists() -> bool:
    return _col.count() > 0


# ── Query ─────────────────────────────────────────────────────────────────────

def query_faq(query: str, k: int = 2) -> str:
    """
    Retrieve the top-k relevant chunks from the FAQ and return them joined.
    This is what the CrewAI tool calls.
    """
    status.add_status("looking into internal informations for solutions...")

    if not _index_exists():
        build_index()

    results = _col.query(
        query_embeddings=[embed_query(query)],
        n_results=k,
    )
    docs = results.get("documents", [[]])[0]

    status.add_status("solution found, augumenting...")
    return "\n\n".join(docs) if docs else "No relevant information found."
