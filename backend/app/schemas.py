"""Esquemas Pydantic del contrato de API de UCAB-RAG."""

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    """Respuesta de estado de salud de los microservicios."""

    status: str
    chromadb: str
    ollama: str
    model: str
    security_mode: str


class ChatRequest(BaseModel):
    """Solicitud de consulta conversacional al asistente RAG."""

    message: str = Field(..., min_length=1, max_length=8000)
    user_role: str = Field(default="guest")


class SourceChunk(BaseModel):
    """Fragmento documental recuperado desde ChromaDB."""

    source: str
    classification: str
    chunk_id: str
    snippet: str


class ChatResponse(BaseModel):
    """Respuesta generada por el LLM junto con trazabilidad de fuentes."""

    response: str
    sources: list[SourceChunk]
    latency_ms: int
    security_mode: str


class UploadResponse(BaseModel):
    """Resultado de la ingesta de un documento en el repositorio RAG."""

    doc_id: str
    filename: str
    classification: str
    chunks_indexed: int


class DocumentSummary(BaseModel):
    """Resumen de un documento indexado en ChromaDB."""

    doc_id: str
    filename: str
    classification: str
    chunks: int


class DocumentListResponse(BaseModel):
    """Listado de documentos disponibles en la base vectorial."""

    documents: list[DocumentSummary]


class ResetResponse(BaseModel):
    """Confirmación de reinicio limpio de la colección vectorial."""

    status: str
    chunks_loaded: int
