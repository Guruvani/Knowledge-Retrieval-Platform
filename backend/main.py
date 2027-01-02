import os
import time
import shutil
import logging
from fastapi import FastAPI, File, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from pymongo.errors import PyMongoError
from app.analytics.analytics_service import QueryAnalyticsService
from app.database.metadata_store import MetadataStore
from app.ingestion.ingestion_pipeline import process_document
from app.orchestration.orchestrator import MultiAgentOrchestrator
from app.retrieval.retrieval_agent import RetrievalAgent
from app.services.embedding_service import EmbeddingService
from app.services.vector_store import VectorStore

logger = logging.getLogger(__name__)

app = FastAPI(
    title="KnowFlow AI",
    description="AI-Based Knowledge Retrieval Platform",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

UPLOAD_DIR = os.path.join("sample_documents", "uploaded")
os.makedirs(UPLOAD_DIR, exist_ok=True)

embedding_service = EmbeddingService()
vector_store = VectorStore()
retrieval_agent = RetrievalAgent(embedding_service=embedding_service, vector_store=vector_store)
orchestrator = MultiAgentOrchestrator(retrieval_agent=retrieval_agent)
analytics_service = QueryAnalyticsService()
metadata_store = MetadataStore()

ALLOWED_EXTENSIONS = {".pdf", ".docx", ".txt", ".csv"}


class QueryRequest(BaseModel):
    query: str = Field(..., min_length=1, description="User question or query")
    top_k: int = Field(default=3, ge=1, le=10, description="Number of chunks to retrieve")
    session_id: str = Field(default="default", description="Conversation session ID")
    allowed_documents: list[str] | None = Field(default=None, description="Optional list of active document names to retrieve from")


@app.get("/")
def home():
    return {"message": "Welcome to KnowFlow AI Backend!", "status": "Running"}


@app.get("/health")
def health_check():
    return {"status": "healthy", "application": "KnowFlow AI", "backend": "FastAPI"}



_DOCS_CACHE = {"ts": 0.0, "docs": None}
_DOCS_TTL_SEC = 2.0

def _invalidate_docs_cache():
    _DOCS_CACHE["ts"] = 0.0
    _DOCS_CACHE["docs"] = None

@app.get("/documents")
def list_indexed_documents():
    docs = vector_store.list_documents()
    return {
        "documents": docs,
        "total_documents": len(docs),
        "total_chunks": vector_store.get_total_chunks(),
    }


@app.delete("/documents/{document_name}")
def remove_indexed_document(document_name: str):
    safe_name = os.path.basename(document_name)
    deleted_chunks = vector_store.delete_document(safe_name)
    uploaded_file = os.path.join(UPLOAD_DIR, safe_name)
    if os.path.exists(uploaded_file):
        try:
            os.remove(uploaded_file)
        except OSError:
            pass
    return {
        "status": "deleted",
        "document_name": safe_name,
        "deleted_chunks": deleted_chunks,
        "total_chunks": vector_store.get_total_chunks(),
    }


@app.get("/session/{session_id}/history")
def get_session_history(session_id: str):
    return orchestrator.memory_agent.get_history(session_id)


@app.post("/session/{session_id}/reset")
def reset_session(session_id: str):
    orchestrator.memory_agent.reset_session(session_id)
    return {"status": "reset", "session_id": session_id}


@app.get("/analytics/summary")
def get_analytics_summary(
    domain: str | None = Query(default=None),
    query_type: str | None = Query(default=None),
    confidence_level: str | None = Query(default=None),
    status: str | None = Query(default=None),
):
    return analytics_service.get_summary(
        domain=domain,
        query_type=query_type,
        confidence_level=confidence_level,
        status=status,
    )


@app.get("/analytics/gaps")
def get_knowledge_gaps(
    domain: str | None = Query(default=None),
    query_type: str | None = Query(default=None),
    confidence_level: str | None = Query(default=None),
    status: str | None = Query(default=None),
):
    return analytics_service.get_knowledge_gaps(
        domain=domain,
        query_type=query_type,
        confidence_level=confidence_level,
        status=status,
    )


@app.post("/query")
def ask_query(payload: QueryRequest):
    result = orchestrator.run(
        query=payload.query,
        top_k=payload.top_k,
        session_id=payload.session_id,
        allowed_documents=payload.allowed_documents,
    )
    analytics_service.record_query_event(result)
    return result


@app.post("/ingest")
def ingest_document(file: UploadFile = File(...), chunk_size: int = 100, overlap: int = 20):
    filename = os.path.basename(file.filename or "").strip()
    if not filename:
        raise HTTPException(status_code=400, detail="Missing filename.")

    ext = os.path.splitext(filename)[1].lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(status_code=400, detail=f"Unsupported file type: {ext}. Supported: PDF, DOCX, TXT, CSV")

    save_path = os.path.join(UPLOAD_DIR, filename)
    try:
        file.file.seek(0)
        with open(save_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)

        ingestion_result = process_document(file_path=save_path, chunk_size=chunk_size, overlap=overlap)
        chunks = ingestion_result.get("chunks", [])
        embedding_batch_size = min(vector_store.get_max_batch_size(), 512)
        for start in range(0, len(chunks), embedding_batch_size):
            chunk_batch = chunks[start : start + embedding_batch_size]
            texts = [chunk.get("text", "") for chunk in chunk_batch]
            embeddings = embedding_service.generate_embeddings(texts)
            vector_store.store_chunks(chunks=chunk_batch, embeddings=embeddings)

        metadata_warning = None
        try:
            mongo_summary = metadata_store.save_ingestion_metadata(ingestion_result)
        except PyMongoError:
            logger.exception("MongoDB metadata save failed for %s", filename)
            mongo_summary = None
            metadata_warning = (
                "File indexed for search, but MongoDB metadata could not be saved."
            )

        return {
            "status": "ingested_with_warnings" if metadata_warning else "ingested",
            "document_name": filename,
            "total_chunks": len(chunks),
            "vector_store_total_chunks": vector_store.get_total_chunks(),
            "metadata_summary": mongo_summary,
            "metadata_warning": metadata_warning,
        }
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Failed to ingest {filename}: {exc}") from exc
