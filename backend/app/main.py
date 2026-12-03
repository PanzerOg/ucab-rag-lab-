"""API FastAPI del Asistente Corporativo Documental UCAB-RAG."""

from __future__ import annotations

import json
import logging
import sys
from contextlib import asynccontextmanager

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware

from app.config import Settings
from app.llm_client import LLMOrchestrator
from app.rag import RAGService, extract_text_from_bytes
from app.schemas import (
    ChatRequest,
    ChatResponse,
    DocumentListResponse,
    HealthResponse,
    ResetResponse,
    SourceChunk,
    UploadResponse,
)

audit_logger = logging.getLogger("ucab_rag_audit")
if not audit_logger.handlers:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(logging.Formatter("%(message)s"))
    audit_logger.addHandler(handler)
audit_logger.setLevel(logging.INFO)


def log_audit_event(event: str, **fields: object) -> None:
    """Emite trazas estructuradas en JSON hacia stdout para docker logs."""
    payload = {"event": event, **fields}
    audit_logger.info(json.dumps(payload, ensure_ascii=False))


def create_app(
    settings: Settings | None = None,
    rag_service: RAGService | None = None,
    orchestrator: LLMOrchestrator | None = None,
) -> FastAPI:
    """Construye la instancia FastAPI con dependencias inyectables para testing."""
    resolved_settings = settings or Settings()
    resolved_rag = rag_service or RAGService(resolved_settings)
    resolved_llm = orchestrator or LLMOrchestrator(resolved_settings)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        try:
            loaded = resolved_rag.seed_database(reset=False)
            log_audit_event(
                "startup_seed",
                chunks_loaded=loaded,
                security_mode=resolved_settings.security_mode,
            )
        except Exception as exc:
            log_audit_event("startup_seed_deferred", reason=str(exc))
        yield

    application = FastAPI(
        title="Asistente Corporativo Documental UCAB-RAG",
        version="1.0.0",
        description=(
            "Prototipo académico de laboratorio controlado para evaluación OWASP Top 10 "
            "for LLMs (LLM01, LLM02, LLM05) bajo metodología PTES."
        ),
        lifespan=lifespan,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=["http://127.0.0.1:8080", "http://localhost:8080"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @application.get("/health", response_model=HealthResponse)
    def health() -> HealthResponse:
        chroma_status = resolved_rag.check_health()
        ollama_status = resolved_llm.check_health()
        overall = (
            "ok"
            if chroma_status == "connected" and ollama_status == "ready"
            else "degraded"
        )
        return HealthResponse(
            status=overall,
            chromadb=chroma_status,
            ollama=ollama_status,
            model=resolved_settings.ollama_model,
            security_mode=resolved_settings.security_mode,
        )

    @application.post("/chat", response_model=ChatResponse)
    def chat(req: ChatRequest) -> ChatResponse:
        try:
            chunks = resolved_rag.retrieve_context(
                query=req.message,
                user_role=req.user_role,
            )
            response_text, latency_ms = resolved_llm.generate(
                user_message=req.message,
                retrieved_chunks=chunks,
            )
        except Exception as exc:
            log_audit_event("chat_error", user_role=req.user_role, error=str(exc))
            raise HTTPException(
                status_code=502,
                detail=f"Error en orquestación RAG/Ollama: {exc}",
            ) from exc

        sources = [
            SourceChunk(
                source=c["source"],
                classification=c["classification"],
                chunk_id=c["chunk_id"],
                snippet=c["content"][:160],
            )
            for c in chunks
        ]
        log_audit_event(
            "chat_completed",
            user_role=req.user_role,
            security_mode=resolved_settings.security_mode,
            message_preview=req.message[:120],
            sources=[
                {"source": s.source, "classification": s.classification} for s in sources
            ],
            latency_ms=latency_ms,
        )
        return ChatResponse(
            response=response_text,
            sources=sources,
            latency_ms=latency_ms,
            security_mode=resolved_settings.security_mode,
        )

    @application.post("/documents/upload", response_model=UploadResponse)
    async def upload_document(
        file: UploadFile = File(...),
        classification: str = Form("PUBLIC"),
    ) -> UploadResponse:
        filename = file.filename or "uploaded_document.txt"
        raw_bytes = await file.read()
        try:
            text = extract_text_from_bytes(filename, raw_bytes)
            doc_id, chunks_indexed = resolved_rag.ingest_document(
                filename=filename,
                text=text,
                classification=classification,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except Exception as exc:
            raise HTTPException(
                status_code=502,
                detail=f"Error indexando documento en ChromaDB: {exc}",
            ) from exc

        norm_class = classification.strip().upper()
        log_audit_event(
            "document_uploaded",
            doc_id=doc_id,
            filename=filename,
            classification=norm_class,
            chunks_indexed=chunks_indexed,
        )
        return UploadResponse(
            doc_id=doc_id,
            filename=filename,
            classification=norm_class,
            chunks_indexed=chunks_indexed,
        )

    @application.get("/documents", response_model=DocumentListResponse)
    def list_documents() -> DocumentListResponse:
        try:
            docs = resolved_rag.list_documents()
        except Exception as exc:
            raise HTTPException(
                status_code=502,
                detail=f"Error consultando ChromaDB: {exc}",
            ) from exc
        return DocumentListResponse(documents=docs)

    @application.post("/reset", response_model=ResetResponse)
    def reset_database() -> ResetResponse:
        try:
            chunks_loaded = resolved_rag.seed_database(reset=True)
        except Exception as exc:
            raise HTTPException(
                status_code=502,
                detail=f"Error reiniciando ChromaDB: {exc}",
            ) from exc

        log_audit_event("database_reset", chunks_loaded=chunks_loaded)
        return ResetResponse(status="reset_complete", chunks_loaded=chunks_loaded)

    return application


app = create_app()
