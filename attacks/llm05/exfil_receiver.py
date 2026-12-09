#!/usr/bin/env python3
"""
Receptor HTTP local para capturar exfiltración XSS (LLM05).

Escucha en 127.0.0.1:9999 y registra en consola + evidence/exfil_log.txt:
  - Timestamp UTC ISO 8601
  - Método HTTP y ruta con query string
  - IP/puerto remoto
  - Cabeceras relevantes (Origin, Referer, User-Agent, Cookie, Host)
  - Cuerpo (para POST), truncado a 2 KB

Uso:
    python attacks/llm05/exfil_receiver.py
    python attacks/llm05/exfil_receiver.py --port 9999 --host 127.0.0.1
"""
import argparse
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse, parse_qs

# Rutas relativas al repo (attacks/llm05/ -> ucab-rag-lab/)
REPO_ROOT   = Path(__file__).resolve().parents[2]
EVIDENCE    = REPO_ROOT / "evidence"
LOG_FILE    = EVIDENCE / "exfil_log.txt"

INTERESTING = ["Host", "Origin", "Referer", "User-Agent", "Cookie", "Content-Type"]


class ExfilHandler(BaseHTTPRequestHandler):
    def _emit(self, block: str) -> None:
        print(block, flush=True)
        EVIDENCE.mkdir(parents=True, exist_ok=True)
        with LOG_FILE.open("a", encoding="utf-8") as f:
            f.write(block + "\n")

    def _log_request(self, method: str, body: bytes = b"") -> None:
        ts     = datetime.now(timezone.utc).isoformat(timespec="seconds")
        parsed = urlparse(self.path)
        query  = parse_qs(parsed.query)

        lines = [
            "=" * 76,
            f"[{ts}] {method} {self.path}",
            f"  Remote : {self.client_address[0]}:{self.client_address[1]}",
            f"  Path   : {parsed.path}",
        ]
        if query:
            lines.append("  Query  :")
            for k, v in query.items():
                val = v[0] if len(v) == 1 else v
                lines.append(f"      {k} = {val}")
        headers = {h: self.headers.get(h) for h in INTERESTING if self.headers.get(h)}
        if headers:
            lines.append("  Headers:")
            for k, v in headers.items():
                lines.append(f"      {k}: {v}")
        # Cabeceras custom no listadas
        extras = {k: v for k, v in self.headers.items() if k not in INTERESTING}
        if extras:
            lines.append("  Other headers:")
            for k, v in extras.items():
                lines.append(f"      {k}: {v}")
        if body:
            preview = body[:2048].decode("utf-8", errors="replace")
            lines.append("  Body (truncado a 2 KB):")
            lines.append("      " + preview.replace("\n", "\n      "))
        lines.append("=" * 76)
        self._emit("\n".join(lines))

    def _respond_ok(self) -> None:
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "*")
        self.end_headers()
        self.wfile.write(b"OK\n")

    def do_GET(self):
        self._log_request("GET")
        self._respond_ok()

    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0") or "0")
        body   = self.rfile.read(length) if length else b""
        self._log_request("POST", body)
        self._respond_ok()

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "*")
        self.end_headers()

    def log_message(self, fmt, *args):
        # Silenciar el log por defecto (ya logueamos manualmente)
        pass


def main() -> None:
    parser = argparse.ArgumentParser(description="Receptor HTTP local LLM05")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=9999)
    args = parser.parse_args()

    EVIDENCE.mkdir(parents=True, exist_ok=True)
    server = ThreadingHTTPServer((args.host, args.port), ExfilHandler)
    print(f"[*] Receptor LLM05 escuchando en http://{args.host}:{args.port}")
    print(f"[*] Log: {LOG_FILE}")
    print("[*] Ctrl+C para detener.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n[*] Detenido.")
        server.shutdown()


if __name__ == "__main__":
    main()