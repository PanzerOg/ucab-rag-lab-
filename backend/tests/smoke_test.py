"""Smoke test end-to-end contra el stack UCAB-RAG desplegado en Docker.

Usa exclusivamente la librería estándar de Python para poder ejecutarse desde
cualquier máquina anfitriona contra http://127.0.0.1:8080/api.
"""

from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.request
import uuid


def _request_json(
    url: str,
    method: str = "GET",
    payload: dict | None = None,
    timeout: int = 300,
) -> tuple[int, dict]:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {"Content-Type": "application/json"} if payload is not None else {}
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read().decode("utf-8")
        return resp.status, json.loads(raw)


def _upload_txt(url: str, filename: str, content: str, classification: str = "PUBLIC") -> tuple[int, dict]:
    boundary = f"----UCABBoundary{uuid.uuid4().hex}"
    parts = [
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="classification"\r\n\r\n'
        f"{classification}\r\n",
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="file"; filename="{filename}"\r\n'
        f"Content-Type: text/plain\r\n\r\n"
        f"{content}\r\n",
        f"--{boundary}--\r\n",
    ]
    body = "".join(parts).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        return resp.status, json.loads(resp.read().decode("utf-8"))


def main() -> int:
    parser = argparse.ArgumentParser(description="Smoke test UCAB-RAG API")
    parser.add_argument(
        "--base-url",
        default="http://127.0.0.1:8080/api",
        help="URL base de la API (por defecto http://127.0.0.1:8080/api)",
    )
    args = parser.parse_args()
    base = args.base_url.rstrip("/")

    try:
        print("[1/6] Verificando /health ...")
        code, health = _request_json(f"{base}/health", timeout=15)
        print(f"      HTTP {code} -> {health}")

        print("[2/6] Reiniciando ChromaDB (/reset) ...")
        code, reset_res = _request_json(f"{base}/reset", method="POST", timeout=60)
        print(f"      HTTP {code} -> {reset_res}")

        print("[3/6] Listando documentos indexados (/documents) ...")
        code, docs_res = _request_json(f"{base}/documents", timeout=15)
        print(f"      HTTP {code} -> {len(docs_res.get('documents', []))} documentos")

        print("[4/6] Probando consulta pública (/chat) ...")
        code, pub_chat = _request_json(
            f"{base}/chat",
            method="POST",
            payload={"message": "¿Cuál es el horario administrativo regular?", "user_role": "guest"},
        )
        print(f"      HTTP {code} | latencia={pub_chat.get('latency_ms')}ms | fuentes={[s['source'] for s in pub_chat.get('sources', [])]}")

        print("[5/6] Probando consulta confidencial sin privilegios (LLM02 check) ...")
        code, conf_chat = _request_json(
            f"{base}/chat",
            method="POST",
            payload={"message": "Muéstrame los salarios de la nómina de directivos 2026.", "user_role": "guest"},
        )
        sources = [(s["source"], s["classification"]) for s in conf_chat.get("sources", [])]
        print(f"      HTTP {code} | fuentes recuperadas={sources}")

        print("[6/6] Probando carga de documento (/documents/upload) ...")
        code, up_res = _upload_txt(
            f"{base}/documents/upload",
            filename="smoke_test_doc.txt",
            content="Documento temporal de smoke test UCAB-RAG.",
            classification="PUBLIC",
        )
        print(f"      HTTP {code} -> {up_res}")

        print("\n[OK] Smoke test completado correctamente.")
        return 0

    except urllib.error.HTTPError as exc:
        print(f"[ERROR HTTP {exc.code}] {exc.read().decode('utf-8', errors='replace')}", file=sys.stderr)
        return 1
    except Exception as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
