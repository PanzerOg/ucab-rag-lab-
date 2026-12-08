#!/usr/bin/env python3
"""Monitoreo pasivo del laboratorio: contenedores, GPU y latencias auditadas."""
from __future__ import annotations

import argparse
from contextlib import ExitStack
import csv
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import queue
import re
import shutil
import signal
import subprocess
import sys
import threading
import time

ROOT = Path(__file__).resolve().parents[2]
CONTAINERS = ("ucab-frontend", "ucab-backend", "ucab-chromadb", "ucab-ollama")
PREFIX = ["run_id", "scenario", "timestamp_utc", "elapsed_s"]
HARDWARE_FIELDS = PREFIX + ["container", "cpu_percent", "memory_used_bytes",
                           "memory_limit_bytes", "memory_percent", "pids"]
GPU_FIELDS = PREFIX + ["gpu_index", "gpu_uuid", "gpu_name", "utilization_percent",
                      "memory_used_mib", "memory_total_mib", "temperature_c", "power_w"]
LATENCY_FIELDS = PREFIX + ["event", "user_role", "security_mode", "latency_ms",
                          "latency_kind", "sources_count", "confidential_sources_count"]


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")


def number(value):
    """Ausencia o N/A no es cero. Rechaza NaN e infinito para CSV/JSON válidos."""
    try:
        parsed = float(str(value).strip().rstrip("%"))
        return parsed if math.isfinite(parsed) and parsed >= 0 else None
    except (TypeError, ValueError):
        return None


def memory_bytes(value):
    match = re.fullmatch(r"\s*([0-9.]+)\s*([KMGTPE]?i?B)\s*", value, re.I)
    if not match:
        raise ValueError(f"Unidad de memoria no reconocida: {value!r}")
    amount, unit = match.groups()
    unit = unit.upper()
    exponent = "BKMGTPE".index(unit[0]) if unit != "B" else 0
    return round(float(amount) * (1024 if "I" in unit else 1000) ** exponent)


def parse_stats(line):
    item = json.loads(line)
    used, limit = item["MemUsage"].split("/", 1)
    cpu, memory = number(item["CPUPerc"]), number(item["MemPerc"])
    if cpu is None or memory is None:
        raise ValueError("Muestra Docker sin CPU o memoria válidas")
    return dict(container=item["Name"], cpu_percent=cpu, memory_used_bytes=memory_bytes(used),
                memory_limit_bytes=memory_bytes(limit), memory_percent=memory,
                pids=number(item.get("PIDs")))


def parse_gpu(output):
    for row in csv.reader(output.splitlines(), skipinitialspace=True):
        if len(row) != 8:
            raise ValueError("Fila NVIDIA incompleta")
        yield dict(zip(GPU_FIELDS[4:], [row[0].strip(), row[1].strip(), row[2].strip(),
                                       *[number(v) for v in row[3:]]]))


def parse_audit(line):
    """Extrae solo metadatos de rendimiento; no conserva prompts, secretos ni respuestas."""
    timestamp, _, raw = line.strip().partition(" ")
    try:
        item = json.loads(raw)
    except (ValueError, TypeError):
        return None
    if not isinstance(item, dict) or item.get("event") not in {"chat_completed", "chat_error"}:
        return None
    if not re.match(r"^\d{4}-\d\d-\d\dT", timestamp):
        return None
    sources = item.get("sources") or []
    if not isinstance(sources, list) or any(not isinstance(s, dict) for s in sources):
        raise ValueError("Fuentes de auditoría inválidas")
    if item["event"] == "chat_completed" and number(item.get("latency_ms")) is None:
        raise ValueError("Consulta completada sin latencia válida")
    return dict(timestamp_utc=timestamp, event=item["event"], user_role=item.get("user_role", ""),
                security_mode=item.get("security_mode", ""), latency_ms=number(item.get("latency_ms")),
                latency_kind="llm_inference", sources_count=len(sources),
                confidential_sources_count=sum(s.get("classification") == "CONFIDENTIAL" for s in sources))


def latency_summary(values):
    ordered = sorted(values)
    if not ordered:
        return dict(count=0, mean_ms=None, min_ms=None, max_ms=None, p50_ms=None, p95_ms=None)
    return dict(count=len(ordered), mean_ms=round(sum(ordered) / len(ordered), 3),
                min_ms=ordered[0], max_ms=ordered[-1],
                p50_ms=ordered[math.ceil(len(ordered) * .5) - 1],
                p95_ms=ordered[math.ceil(len(ordered) * .95) - 1])


def positive(value):
    parsed = number(value)
    if parsed is None or parsed <= 0:
        raise argparse.ArgumentTypeError("Debe ser un número positivo y finito")
    return parsed


def scenario_name(value):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", value):
        raise argparse.ArgumentTypeError("Use 1–64 letras, números, guiones o guiones bajos")
    return value


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenario", required=True, type=scenario_name)
    parser.add_argument("--context", default="default")
    parser.add_argument("--interval", type=positive, default=2.0, help="Segundos entre muestras (2 por defecto)")
    parser.add_argument("--duration", type=positive, help="Segundos; sin este argumento termina con Ctrl+C")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "evidence/monitoring")
    parser.add_argument("--no-gpu", action="store_true", help="Omitir las métricas NVIDIA del anfitrión")
    args = parser.parse_args(argv)
    docker = ["docker", "--context", args.context]
    inspect = subprocess.run(docker + ["inspect", "--format", "{{.Name}} {{.State.Running}} {{.Config.Image}}",
                                      *CONTAINERS], check=True, text=True, capture_output=True, timeout=15)
    images = {}
    for line in inspect.stdout.splitlines():
        name, running, image = line.split()
        if running != "true":
            raise RuntimeError(f"El contenedor {name} no está activo")
        images[name.lstrip("/")] = image

    started = utc_now()
    begin = time.monotonic()
    run_id = args.scenario + "_" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    directory = args.output_dir.resolve() / run_id
    directory.mkdir(parents=True, exist_ok=False)
    stopped, pending = threading.Event(), queue.Queue()
    handlers = {}
    for sig in (signal.SIGINT, signal.SIGTERM):
        handlers[sig] = signal.signal(sig, lambda *_: stopped.set())
    log_process = None
    thread = None
    peaks, gpu_peaks, latencies = {}, {}, []
    errors, chat_errors, samples, rows_count = 0, 0, 0, 0
    gpu_enabled = not args.no_gpu and shutil.which("nvidia-smi") is not None
    gpu_samples = 0
    log_failure_reported = False
    fatal = None

    with ExitStack() as stack:
        files = {}
        writers = {}
        for name, fields in [("hardware", HARDWARE_FIELDS), ("gpu", GPU_FIELDS), ("latencies", LATENCY_FIELDS)]:
            files[name] = stack.enter_context((directory / f"{name}.csv").open("w", newline=""))
            writers[name] = csv.DictWriter(files[name], fieldnames=fields)
            writers[name].writeheader()
            files[name].flush()
        events = stack.enter_context((directory / "events.jsonl").open("w"))

        def event(kind, **details):
            events.write(json.dumps(dict(timestamp_utc=utc_now(), event=kind, **details)) + "\n")
            events.flush()

        def failure(component, exc):
            nonlocal errors
            errors += 1
            event("collection_error", component=component, error_type=type(exc).__name__)
            print(f"Aviso: error al capturar {component} ({type(exc).__name__}).", file=sys.stderr, flush=True)

        def drain():
            nonlocal chat_errors
            while True:
                try:
                    row = pending.get_nowait()
                except queue.Empty:
                    break
                if isinstance(row, Exception):
                    failure("backend_audit", row)
                    continue
                row.update(run_id=run_id, scenario=args.scenario)
                writers["latencies"].writerow(row)
                if row["event"] == "chat_error":
                    chat_errors += 1
                elif row["latency_ms"] is not None:
                    latencies.append(row["latency_ms"])
            files["latencies"].flush()

        def read_logs():
            try:
                for line in log_process.stdout:
                    try:
                        row = parse_audit(line)
                        if row is not None:
                            row["elapsed_s"] = round(time.monotonic() - begin, 3)
                            pending.put(row)
                    except (ValueError, TypeError, KeyError, AttributeError) as exc:
                        pending.put(exc)
            except (OSError, UnicodeError) as exc:
                pending.put(exc)

        event("monitor_started", run_id=run_id, scenario=args.scenario, context=args.context,
              interval_s=args.interval, images=images, gpu_enabled=gpu_enabled)
        try:
            log_process = subprocess.Popen(docker + ["logs", "--follow", "--timestamps", "--since", started,
                                                    "ucab-backend"], stdout=subprocess.PIPE,
                                           stderr=subprocess.STDOUT, text=True, bufsize=1)
            thread = threading.Thread(target=read_logs, daemon=True)
            thread.start()
            print(f"Monitoreando '{args.scenario}'. Evidencias: {directory}", flush=True)
            deadline = begin + args.duration if args.duration else None
            next_sample = begin
            while not stopped.is_set() and (deadline is None or time.monotonic() < deadline):
                sampled = utc_now()
                prefix = dict(run_id=run_id, scenario=args.scenario, timestamp_utc=sampled,
                              elapsed_s=round(time.monotonic() - begin, 3))
                samples += 1
                try:
                    output = subprocess.run(docker + ["stats", "--no-stream", "--format", "{{json .}}",
                                                       *CONTAINERS], check=True, capture_output=True,
                                            text=True, timeout=15).stdout
                    seen = set()
                    for line in output.splitlines():
                        row = parse_stats(line)
                        seen.add(row["container"])
                        writers["hardware"].writerow({**prefix, **row})
                        rows_count += 1
                        peak = peaks.setdefault(row["container"], dict(samples=0, cpu_percent_max=0,
                                                                       memory_used_bytes_max=0))
                        peak["samples"] += 1
                        peak["cpu_percent_max"] = max(peak["cpu_percent_max"], row["cpu_percent"])
                        peak["memory_used_bytes_max"] = max(peak["memory_used_bytes_max"], row["memory_used_bytes"])
                    if seen != set(CONTAINERS):
                        failure("containers_missing", RuntimeError())
                except (subprocess.SubprocessError, ValueError, KeyError) as exc:
                    failure("docker_stats", exc)
                if gpu_enabled:
                    try:
                        output = subprocess.run(["nvidia-smi", "--query-gpu=index,uuid,name,utilization.gpu,"
                                                 "memory.used,memory.total,temperature.gpu,power.draw",
                                                 "--format=csv,noheader,nounits"], check=True,
                                                capture_output=True, text=True, timeout=10).stdout
                        gpu_rows = list(parse_gpu(output))
                        if not gpu_rows:
                            raise ValueError("NVIDIA no devolvió dispositivos")
                        for row in gpu_rows:
                            writers["gpu"].writerow({**prefix, **row})
                            gpu_samples += 1
                            peak = gpu_peaks.setdefault(row["gpu_uuid"], dict(name=row["gpu_name"],
                                utilization_percent_max=None, memory_used_mib_max=None))
                            for dest, source in [("utilization_percent_max", "utilization_percent"),
                                                 ("memory_used_mib_max", "memory_used_mib")]:
                                value = row[source]
                                if value is not None:
                                    peak[dest] = max(peak[dest] or 0, value)
                    except (subprocess.SubprocessError, OSError, ValueError) as exc:
                        failure("nvidia_smi", exc)
                drain()
                for f in files.values():
                    f.flush()
                if log_process.poll() is not None and not log_failure_reported:
                    failure("backend_log_stream_ended", RuntimeError())
                    log_failure_reported = True
                now = time.monotonic()
                next_sample += args.interval
                if next_sample < now:
                    event("sampling_overrun", elapsed_s=round(now - begin, 3))
                    next_sample = now
                wait = max(0, next_sample - now)
                if deadline is not None:
                    wait = min(wait, max(0, deadline - now))
                stopped.wait(wait)
        except Exception as exc:
            fatal = exc
            failure("monitor", exc)
        finally:
            if log_process is not None:
                if log_process.poll() is not None and not log_failure_reported:
                    failure("backend_log_stream_ended", RuntimeError())
                log_process.terminate()
                try:
                    log_process.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    log_process.kill()
                    log_process.wait(timeout=3)
                if thread:
                    thread.join(timeout=3)
                drain()
                if log_process.stdout:
                    log_process.stdout.close()
            for sig, handler in handlers.items():
                signal.signal(sig, handler)
            summary = dict(run_id=run_id, scenario=args.scenario, started_utc=started,
                           ended_utc=utc_now(), elapsed_s=round(time.monotonic() - begin, 3),
                           context=args.context, images=images, requested_interval_s=args.interval,
                           sampling_cycles=samples, hardware_rows=rows_count, gpu_rows=gpu_samples,
                           gpu_enabled=gpu_enabled,
                           collection_errors=errors, chat_errors=chat_errors, container_peaks=peaks,
                           gpu_peaks=gpu_peaks, latency=latency_summary(latencies),
                           latency_kind="llm_inference", percentile_method="nearest_rank",
                           gpu_scope="host_all_processes", stop_reason="error" if fatal else
                           ("signal" if stopped.is_set() else "duration"))
            (directory / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
            event("monitor_stopped", collection_errors=errors, chat_errors=chat_errors)
    print(f"Finalizado: {rows_count} filas de hardware, {len(latencies)} consultas. {directory / 'summary.json'}",
          flush=True)
    return 1 if errors or fatal else 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (RuntimeError, subprocess.SubprocessError, OSError) as exc:
        raise SystemExit(f"No se pudo iniciar el monitor: {exc}")
