"""RAG core: text extraction, chunking, embedding, retrieval, generation."""
import io
import logging
import re

from openai import OpenAI
from pgvector import Vector
from pypdf import PdfReader

from . import db
from .config import settings

log = logging.getLogger(__name__)

SYSTEM_PROMPT = (
    "You are a helpful assistant that answers questions using ONLY the provided context. "
    "If the answer is not in the context, say you don't know. "
    "Cite the sources you used like [1], [2] using the numbers in the context."
)

_client: OpenAI | None = None


class RagError(Exception):
    """Configuration / dependency problem (maps to HTTP 503)."""


def _openai() -> OpenAI:
    global _client
    if _client is None:
        if not settings.openai_api_key:
            raise RagError("OPENAI_API_KEY is not configured")
        kwargs = {"api_key": settings.openai_api_key}
        if settings.openai_base_url:
            kwargs["base_url"] = settings.openai_base_url
        _client = OpenAI(**kwargs)
    return _client


# ---------------------------------------------------------------- extraction
def extract_text(filename: str, data: bytes) -> str:
    name = filename.lower()
    if name.endswith(".pdf"):
        reader = PdfReader(io.BytesIO(data))
        text = "\n\n".join((page.extract_text() or "") for page in reader.pages)
    elif name.endswith((".txt", ".md", ".markdown")):
        text = data.decode("utf-8", errors="replace")
    else:
        raise ValueError("Unsupported file type. Use .pdf, .txt or .md")
    return text.replace("\x00", "")  # Postgres text cannot contain NUL


# ------------------------------------------------------------------ chunking
def chunk_text(text: str, size: int = 800, overlap: int = 150) -> list[str]:
    """Split text into ~`size`-char chunks with `overlap`, preferring natural breaks."""
    if overlap >= size:
        raise ValueError("overlap must be smaller than size")
    text = re.sub(r"[ \t]+", " ", text).strip()
    if not text:
        return []

    chunks: list[str] = []
    start, n = 0, len(text)
    while start < n:
        end = min(start + size, n)
        if end < n:
            window_start = start + int(size * 0.6)
            for sep in ("\n\n", "\n", ". ", " "):
                idx = text.rfind(sep, window_start, end)
                if idx != -1:
                    end = idx + len(sep)
                    break
        chunk = text[start:end].strip()
        if chunk:
            chunks.append(chunk)
        if end >= n:
            break
        start = max(end - overlap, start + 1)
    return chunks


# ----------------------------------------------------------------- embedding
def embed_texts(texts: list[str]) -> list[list[float]]:
    kwargs = {}
    if settings.embedding_model.startswith("text-embedding-3"):
        kwargs["dimensions"] = settings.embedding_dim
    out: list[list[float]] = []
    for i in range(0, len(texts), 64):
        batch = texts[i : i + 64]
        resp = _openai().embeddings.create(model=settings.embedding_model, input=batch, **kwargs)
        out.extend(d.embedding for d in resp.data)
    return out


# ----------------------------------------------------------------- ingestion
def ingest_document(filename: str, text: str) -> dict:
    chunks = chunk_text(text, settings.chunk_size, settings.chunk_overlap)
    if not chunks:
        raise ValueError("No extractable text found in document")
    embeddings = embed_texts(chunks)

    with db.connection() as conn:
        doc_id = conn.execute(
            "INSERT INTO documents (filename) VALUES (%s) RETURNING id", (filename,)
        ).fetchone()[0]
        with conn.cursor() as cur:
            cur.executemany(
                "INSERT INTO chunks (document_id, chunk_index, content, embedding) "
                "VALUES (%s, %s, %s, %s)",
                [(doc_id, i, c, Vector(e)) for i, (c, e) in enumerate(zip(chunks, embeddings))],
            )
    return {"id": doc_id, "filename": filename, "chunks": len(chunks)}


# ----------------------------------------------------------------- retrieval
_SEARCH_SQL = """
SELECT c.content, d.filename, c.chunk_index, 1 - (c.embedding <=> %s) AS score
FROM chunks c
JOIN documents d ON d.id = c.document_id
ORDER BY c.embedding <=> %s
LIMIT %s
"""


def retrieve(question: str, k: int | None = None) -> list[dict]:
    k = k or settings.top_k
    qvec = Vector(embed_texts([question])[0])
    with db.connection() as conn:
        rows = conn.execute(_SEARCH_SQL, (qvec, qvec, k)).fetchall()
    return [
        {"content": r[0], "filename": r[1], "chunk_index": r[2], "score": float(r[3])}
        for r in rows
    ]


# ---------------------------------------------------------------- generation
def answer(question: str, top_k: int | None = None) -> dict:
    sources = retrieve(question, top_k)
    if not sources:
        return {"answer": "No documents have been ingested yet. Upload one first.", "sources": []}

    context = "\n\n".join(
        f"[{i}] ({s['filename']}#{s['chunk_index']})\n{s['content']}"
        for i, s in enumerate(sources, 1)
    )
    resp = _openai().chat.completions.create(
        model=settings.chat_model,
        temperature=0.1,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": f"Context:\n{context}\n\nQuestion: {question}"},
        ],
    )
    return {"answer": resp.choices[0].message.content or "", "sources": sources}
