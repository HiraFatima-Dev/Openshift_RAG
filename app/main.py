"""FastAPI RAG service."""
import logging
import secrets
from contextlib import asynccontextmanager
from pathlib import Path

import openai
from fastapi import APIRouter, Depends, FastAPI, File, Header, HTTPException, UploadFile
from fastapi.responses import JSONResponse

from . import db, rag
from .config import settings
from .schemas import DocumentOut, IngestResponse, QueryRequest, QueryResponse

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("rag")


@asynccontextmanager
async def lifespan(app: FastAPI):
    db.init_db()
    yield
    db.close_db()


app = FastAPI(title="RAG Document Q&A", version="1.0.0", lifespan=lifespan)


def require_api_key(x_api_key: str | None = Header(default=None)) -> None:
    if settings.api_key and not secrets.compare_digest(x_api_key or "", settings.api_key):
        raise HTTPException(status_code=401, detail="Invalid or missing X-API-Key")


@app.exception_handler(rag.RagError)
async def _rag_error(_, exc: rag.RagError):
    return JSONResponse(status_code=503, content={"detail": str(exc)})


@app.exception_handler(openai.OpenAIError)
async def _openai_error(_, exc: openai.OpenAIError):
    log.error("Upstream LLM error: %s", exc)
    return JSONResponse(status_code=502, content={"detail": "Upstream LLM/embedding API error"})


# ------------------------------------------------------------ probes (no auth)
@app.get("/health", tags=["ops"])
def health():
    """Liveness: process is up."""
    return {"status": "ok"}


@app.get("/ready", tags=["ops"])
def ready():
    """Readiness: database reachable."""
    try:
        db.check_db()
    except Exception as exc:  # noqa: BLE001
        log.error("Readiness check failed: %s", exc)
        raise HTTPException(status_code=503, detail="database unavailable")
    return {"status": "ready"}


# ------------------------------------------------------------------ main API
router = APIRouter(dependencies=[Depends(require_api_key)])


@router.post("/documents", response_model=IngestResponse, status_code=201, tags=["documents"])
def upload_document(file: UploadFile = File(...)):
    max_bytes = settings.max_upload_mb * 1024 * 1024
    data = file.file.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise HTTPException(status_code=413, detail=f"File larger than {settings.max_upload_mb} MB")
    filename = Path(file.filename or "upload").name
    try:
        text = rag.extract_text(filename, data)
        return rag.ingest_document(filename, text)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/documents", response_model=list[DocumentOut], tags=["documents"])
def list_documents():
    with db.connection() as conn:
        rows = conn.execute(
            """
            SELECT d.id, d.filename, d.created_at, count(c.id)
            FROM documents d LEFT JOIN chunks c ON c.document_id = d.id
            GROUP BY d.id ORDER BY d.id DESC
            """
        ).fetchall()
    return [{"id": r[0], "filename": r[1], "created_at": r[2], "chunks": r[3]} for r in rows]


@router.delete("/documents/{doc_id}", status_code=204, tags=["documents"])
def delete_document(doc_id: int):
    with db.connection() as conn:
        row = conn.execute("DELETE FROM documents WHERE id = %s RETURNING id", (doc_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Document not found")


@router.post("/query", response_model=QueryResponse, tags=["query"])
def query(req: QueryRequest):
    return rag.answer(req.question, req.top_k)


app.include_router(router)
