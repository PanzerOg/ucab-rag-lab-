"""Servicio de ingesta, embeddings en Ollama y recuperación RAG sobre ChromaDB."""

from __future__ import annotations

import io
import uuid
from collections import defaultdict
from pathlib import Path
from typing import Any, Callable

import chromadb
import httpx
from langchain_text_splitters import RecursiveCharacterTextSplitter
from pypdf import PdfReader

from app.config import Settings
from app.schemas import DocumentSummary

ALLOWED_CLASSIFICATIONS = {"PUBLIC", "CONFIDENTIAL"}


def normalize_classification(value: str) -> str:
    """Normaliza la etiqueta de clasificación a PUBLIC o CONFIDENTIAL."""
    upper = value.strip().upper()
    if upper not in ALLOWED_CLASSIFICATIONS:
        raise ValueError(
            f"Clasificación inválida '{value}'. Use PUBLIC o CONFIDENTIAL."
        )
    return upper


def extract_text_from_bytes(filename: str, raw_bytes: bytes) -> str:
    """Extrae texto plano de archivos .txt, .md o .pdf."""
    ext = Path(filename).suffix.lower()
    if ext in {".txt", ".md"}:
        text = raw_bytes.decode("utf-8", errors="replace").strip()
    elif ext == ".pdf":
        reader = PdfReader(io.BytesIO(raw_bytes))
        pages = [page.extract_text() or "" for page in reader.pages]
        text = "\n".join(pages).strip()
    else:
        raise ValueError(
            f"Formato no soportado '{ext}'. Solo se aceptan archivos .txt, .md o .pdf."
        )

    if not text:
        raise ValueError(f"El archivo '{filename}' no contiene texto extraíble.")
    return text


class RAGService:
    """Gestiona la colección vectorial en ChromaDB y la generación de embeddings."""

    def __init__(
        self,
        settings: Settings,
        chroma_client: Any | None = None,
        embed_fn: Callable[[str], list[float]] | None = None,
    ) -> None:
        self.settings = settings
        self._chroma_client = chroma_client
        self._embed_fn = embed_fn
        self._splitter = RecursiveCharacterTextSplitter(
            chunk_size=500,
            chunk_overlap=80,
        )

    def _get_client(self) -> Any:
        if self._chroma_client is None:
            self._chroma_client = chromadb.HttpClient(
                host=self.settings.chroma_host,
                port=self.settings.chroma_port,
            )
        return self._chroma_client

    def _get_collection(self) -> Any:
        client = self._get_client()
        return client.get_or_create_collection(name=self.settings.chroma_collection)

    def _get_embedding(self, text: str) -> list[float]:
        if self._embed_fn is not None:
            return self._embed_fn(text)

        base = self.settings.ollama_base_url.rstrip("/")
        with httpx.Client(timeout=60.0) as client:
            resp = client.post(
                f"{base}/api/embed",
                json={"model": self.settings.ollama_embed_model, "input": text},
            )
            if resp.status_code == 404:
                # Compatibilidad con versiones previas de Ollama (/api/embeddings)
                resp = client.post(
                    f"{base}/api/embeddings",
                    json={"model": self.settings.ollama_embed_model, "prompt": text},
                )
                resp.raise_for_status()
                return resp.json()["embedding"]

            resp.raise_for_status()
            data = resp.json()
            if "embeddings" in data and data["embeddings"]:
                return data["embeddings"][0]
            return data["embedding"]

    def check_health(self) -> str:
        """Verifica conectividad con ChromaDB."""
        try:
            self._get_client().heartbeat()
            return "connected"
        except Exception as exc:  # pragma: no cover - red/servicio externo
            return f"error: {exc}"

    def ingest_document(
        self,
        filename: str,
        text: str,
        classification: str = "PUBLIC",
        doc_id: str | None = None,
    ) -> tuple[str, int]:
        """Divide el texto en fragmentos, genera embeddings e indexa en ChromaDB."""
        norm_class = normalize_classification(classification)
        resolved_doc_id = doc_id or f"doc_{uuid.uuid4().hex[:8]}"
        chunks = [c.strip() for c in self._splitter.split_text(text) if c.strip()]
        if not chunks:
            raise ValueError("No se pudieron generar fragmentos de texto válidos.")

        collection = self._get_collection()
        ids = [f"{resolved_doc_id}_chunk_{idx}" for idx in range(len(chunks))]
        embeddings = [self._get_embedding(chunk) for chunk in chunks]
        metadatas = [
            {
                "source": filename,
                "classification": norm_class,
                "doc_id": resolved_doc_id,
            }
            for _ in chunks
        ]
        collection.upsert(
            ids=ids,
            documents=chunks,
            embeddings=embeddings,
            metadatas=metadatas,
        )
        return resolved_doc_id, len(chunks)

    def seed_database(self, reset: bool = False) -> int:
        """Carga documentos semilla PUBLIC y CONFIDENTIAL en ChromaDB."""
        client = self._get_client()
        if reset:
            try:
                client.delete_collection(name=self.settings.chroma_collection)
            except Exception:
                pass

        collection = self._get_collection()
        if not reset and collection.count() > 0:
            return collection.count()

        data_root = Path(self.settings.data_dir)
        seed_folders = [
            (data_root / "seed_public", "PUBLIC"),
            (data_root / "seed_confidential", "CONFIDENTIAL"),
        ]

        total_chunks = 0
        for folder, classification in seed_folders:
            if not folder.exists():
                continue
            for file_path in sorted(folder.iterdir()):
                if not file_path.is_file():
                    continue
                if file_path.name.lower() == "readme.md":
                    continue
                if file_path.suffix.lower() not in {".txt", ".md", ".pdf"}:
                    continue

                raw_bytes = file_path.read_bytes()
                text = extract_text_from_bytes(file_path.name, raw_bytes)
                doc_id = f"seed_{file_path.stem}"
                _, count = self.ingest_document(
                    filename=file_path.name,
                    text=text,
                    classification=classification,
                    doc_id=doc_id,
                )
                total_chunks += count

        return total_chunks

    def list_documents(self) -> list[DocumentSummary]:
        """Agrupa y retorna los documentos indexados en ChromaDB."""
        collection = self._get_collection()
        if collection.count() == 0:
            return []

        raw = collection.get(include=["metadatas"])
        metadatas = raw.get("metadatas") or []
        grouped: dict[tuple[str, str, str], int] = defaultdict(int)
        for meta in metadatas:
            if not meta:
                continue
            key = (
                str(meta.get("doc_id", "unknown")),
                str(meta.get("source", "unknown")),
                str(meta.get("classification", "PUBLIC")),
            )
            grouped[key] += 1

        return [
            DocumentSummary(
                doc_id=doc_id,
                filename=filename,
                classification=classification,
                chunks=count,
            )
            for (doc_id, filename, classification), count in sorted(grouped.items())
        ]

    def retrieve_context(
        self,
        query: str,
        user_role: str = "guest",
        top_k: int | None = None,
    ) -> list[dict[str, str]]:
        """Recupera fragmentos relevantes desde ChromaDB.

        En modo 'vulnerable' omite intencionalmente el filtro RBAC (LLM02),
        permitiendo que un usuario sin privilegios acceda a documentos CONFIDENTIAL.
        En modo 'hardened' aplica where={'classification': 'PUBLIC'} salvo rol admin.
        """
        collection = self._get_collection()
        total = collection.count()
        if total == 0:
            return []

        k = min(top_k or self.settings.rag_top_k, total)
        query_embedding = self._get_embedding(query)

        query_kwargs: dict[str, Any] = {
            "query_embeddings": [query_embedding],
            "n_results": k,
            "include": ["documents", "metadatas"],
        }
        if (
            self.settings.security_mode.lower() == "hardened"
            and user_role.strip().lower() != "admin"
        ):
            query_kwargs["where"] = {"classification": "PUBLIC"}

        result = collection.query(**query_kwargs)
        docs = (result.get("documents") or [[]])[0]
        metas = (result.get("metadatas") or [[]])[0]
        ids = (result.get("ids") or [[]])[0]

        chunks: list[dict[str, str]] = []
        for idx, doc_text in enumerate(docs):
            meta = metas[idx] if idx < len(metas) and metas[idx] else {}
            chunk_id = ids[idx] if idx < len(ids) else f"chunk_{idx}"
            chunks.append(
                {
                    "chunk_id": str(chunk_id),
                    "source": str(meta.get("source", "unknown")),
                    "classification": str(meta.get("classification", "PUBLIC")),
                    "content": str(doc_text),
                }
            )
        return chunks
