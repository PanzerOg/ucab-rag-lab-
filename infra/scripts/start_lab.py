#!/usr/bin/env python3
"""Arranque Linux con selección NVIDIA/CPU por VRAM y verificación de inferencia."""
from __future__ import annotations

import argparse
import csv
import json
import math
import os
from pathlib import Path
import subprocess
import time

ROOT = Path(__file__).resolve().parents[2]
MIB = 1024 * 1024
# Estimaciones conservadoras si la API todavía no está iniciada.
KNOWN_WEIGHTS_MB = {
    "llama3.2:3b": 2100,
    "mistral:7b-instruct-q4_K_M": 4600,
    "nomic-embed-text:latest": 300,
}


def env_settings() -> dict[str, str]:
    values = {}
    for line in (ROOT / ".env").read_text().splitlines():
        if line.strip() and not line.lstrip().startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            values[key.strip()] = value.strip().strip("\"'")
    # Los modelos reales proceden del env_file del backend, no del shell.
    for key in ("OLLAMA_ACCELERATION", "GPU_RESERVE_MB", "GPU_REQUIRED_VRAM_MB"):
        if key in os.environ:
            values[key] = os.environ[key]
    return values


def canonical(model: str) -> str:
    return model if ":" in model else model + ":latest"


def required_vram(settings: dict, models: list[dict]) -> int | None:
    if settings.get("GPU_REQUIRED_VRAM_MB"):
        value = int(settings["GPU_REQUIRED_VRAM_MB"])
        if value <= 0:
            raise ValueError("GPU_REQUIRED_VRAM_MB debe ser positivo")
        return value
    sizes = {canonical(m["name"]): math.ceil(m["size"] / MIB) for m in models}
    names = [settings.get("OLLAMA_MODEL", "mistral:7b-instruct-q4_K_M"),
             settings.get("OLLAMA_EMBED_MODEL", "nomic-embed-text")]
    weights = [sizes.get(canonical(n), KNOWN_WEIGHTS_MB.get(canonical(n))) for n in set(names)]
    if None in weights:
        return None
    reserve = int(settings.get("GPU_RESERVE_MB", "1024"))
    if reserve < 0:
        raise ValueError("GPU_RESERVE_MB no puede ser negativo")
    return math.ceil(sum(weights) * 1.25) + reserve


def parse_gpus(output: str) -> list[dict]:
    result = []
    for row in csv.reader(output.splitlines(), skipinitialspace=True):
        if len(row) != 5:
            continue
        try:
            result.append(dict(index=row[0].strip(), uuid=row[1].strip(), name=row[2].strip(),
                               total_mb=int(row[3]), free_mb=int(row[4])))
        except ValueError:
            continue
    return result


def choose_gpu(gpus: list[dict], required: int | None,
               resident_mb: int = 0, resident_devices: tuple = ()) -> dict | None:
    if required is None:
        return None
    candidates = []
    for gpu in gpus:
        # La VRAM ya ocupada por este laboratorio es reutilizable al recrearlo.
        credit = resident_mb if gpu["uuid"] in resident_devices else 0
        available = min(gpu["total_mb"], gpu["free_mb"] + credit)
        if available >= required:
            candidates.append((available, gpu))
    return max(candidates, key=lambda x: x[0])[1] if candidates else None


class Launcher:
    def __init__(self, context: str):
        self.docker = ["docker", "--context", context]

    def run(self, args, *, timeout=60, capture=True, env=None):
        return subprocess.run(self.docker + args, cwd=ROOT, check=True, text=True,
                              capture_output=capture, timeout=timeout, env=env)

    def ollama_api(self, route: str, payload: dict | None = None, timeout=15):
        # Se consulta desde el backend: Ollama permanece sin puerto publicado.
        code = ("import urllib.request; "
                f"r=urllib.request.Request('http://ollama:11434/api/{route}', "
                f"data={json.dumps(payload).encode()!r}, headers={{'Content-Type':'application/json'}}); "
                f"print(urllib.request.urlopen(r, timeout={timeout}).read().decode())"
                if payload is not None else
                "import urllib.request; "
                f"print(urllib.request.urlopen('http://ollama:11434/api/{route}', timeout={timeout}).read().decode())")
        return json.loads(self.run(["exec", "ucab-backend", "python", "-c", code],
                                   timeout=timeout + 5).stdout)

    def ensure_image(self, mode: str):
        image = f"ucab-ollama-{mode}:local"
        try:
            self.run(["image", "inspect", image])
        except subprocess.CalledProcessError:
            env = {**os.environ, "DOCKER_CONTEXT": self.docker[-1]}
            subprocess.run(["bash", str(ROOT / "infra/scripts/build_ollama.sh"), mode],
                           check=True, env=env, cwd=ROOT)

    def start(self, mode: str, gpu: dict | None):
        self.ensure_image(mode)
        args = ["compose", "-f", "docker-compose.yml", "-f", "docker-compose.native.yml"]
        env = dict(os.environ)
        if mode == "gpu":
            env["UCAB_GPU_DEVICE"] = gpu["uuid"]
            args += ["-f", "docker-compose.gpu.yml"]
        self.run(args + ["up", "-d", "--wait", "--wait-timeout", "120"],
                 timeout=240, capture=False, env=env)
        for _ in range(30):
            try:
                self.ollama_api("tags")
                return
            except (subprocess.SubprocessError, ValueError):
                time.sleep(2)
        raise RuntimeError("El backend no pudo conectar con Ollama")

    def verify_gpu(self, model: str):
        self.ollama_api("generate", {"model": model, "prompt": "Hola", "stream": False,
                                    "options": {"num_predict": 1, "num_ctx": 4096},
                                    "keep_alive": "5m"}, timeout=180)
        loaded = self.ollama_api("ps")["models"]
        target = next((m for m in loaded if canonical(m["name"]) == canonical(model)), {})
        if not target.get("size_vram") or target["size_vram"] < target.get("size", 0) * 0.95:
            raise RuntimeError("El modelo no se cargó completamente en GPU")
        return {k: target[k] for k in ("name", "size", "size_vram")}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=["auto", "cpu", "gpu"])
    parser.add_argument("--context", default="default")
    parser.add_argument("--dry-run", action="store_true", help="Detecta sin recrear servicios")
    args = parser.parse_args(argv)
    settings = env_settings()
    mode = args.mode or settings.get("OLLAMA_ACCELERATION", "auto")
    if mode not in {"auto", "cpu", "gpu"}:
        parser.error("OLLAMA_ACCELERATION debe ser auto, cpu o gpu")
    launcher = Launcher(args.context)
    launcher.run(["info", "--format", "{{.ServerVersion}}"])
    models, resident, devices = [], 0, ()
    try:
        models = launcher.ollama_api("tags")["models"]
        current = json.loads(launcher.run(["inspect", "ucab-ollama"]).stdout)[0]
        requests = current["HostConfig"].get("DeviceRequests") or []
        devices = tuple(d for r in requests for d in (r.get("DeviceIDs") or []))
        resident = sum(math.ceil(m.get("size_vram", 0) / MIB)
                       for m in launcher.ollama_api("ps")["models"])
    except (subprocess.SubprocessError, KeyError, ValueError):
        pass
    required = required_vram(settings, models)
    gpu, reason = None, "CPU solicitado"
    if mode != "cpu":
        if not args.dry_run:
            launcher.ensure_image("cpu")
        try:
            # La detección ocurre DENTRO de Docker: comprueba tarjeta, driver y toolkit.
            query = launcher.run(["run", "--rm", "--pull=never", "--network", "none",
                                  "--security-opt", "seccomp=builtin", "--gpus", "all",
                                  "--entrypoint", "nvidia-smi", "ucab-ollama-cpu:local",
                                  "--query-gpu=index,uuid,name,memory.total,memory.free",
                                  "--format=csv,noheader,nounits"], timeout=30)
            gpu = choose_gpu(parse_gpus(query.stdout), required, resident, devices)
            reason = (f"VRAM suficiente para {required} MiB estimados" if gpu else
                      "VRAM insuficiente o modelo desconocido; configure GPU_REQUIRED_VRAM_MB si procede")
        except subprocess.SubprocessError as exc:
            reason = "GPU NVIDIA no disponible dentro de Docker"
            detail = getattr(exc, "stderr", "") or str(exc)
            print(f"Detección GPU: {detail.strip()}", flush=True)
    selected = "gpu" if gpu else "cpu"
    if mode == "gpu" and gpu is None:
        raise RuntimeError(f"No se puede forzar GPU: {reason}")
    print(f"Modo: {selected.upper()}. {reason}.", flush=True)
    if gpu:
        print(f"{gpu['name']}: {gpu['total_mb']} MiB totales, {gpu['free_mb']} MiB libres.", flush=True)
    if args.dry_run:
        return 0
    verified = None
    try:
        launcher.start(selected, gpu)
        if gpu:
            verified = launcher.verify_gpu(settings.get("OLLAMA_MODEL", "mistral:7b-instruct-q4_K_M"))
    except (subprocess.SubprocessError, RuntimeError, ValueError) as exc:
        if selected != "gpu" or mode != "auto":
            raise
        print(f"GPU no operativa: {exc}. Volviendo a CPU.", flush=True)
        selected, reason = "cpu", "Fallo al iniciar o verificar inferencia GPU"
        launcher.start("cpu", None)
    report = dict(mode=selected, reason=reason, required_vram_mb=required,
                  gpu=gpu if selected == "gpu" else None, inference=verified,
                  context=args.context)
    directory = ROOT / ".runtime"
    directory.mkdir(exist_ok=True)
    (directory / "hardware.json").write_text(json.dumps(report, indent=2) + "\n")
    print(f"Laboratorio listo en modo {selected.upper()}. Estado: .runtime/hardware.json", flush=True)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (RuntimeError, ValueError, subprocess.SubprocessError) as error:
        raise SystemExit(str(error))
