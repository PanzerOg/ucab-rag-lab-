"""Conversiones, privacidad de evidencias y cierre de sesiones de monitoreo."""
import argparse
import contextlib
import csv
import io
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import monitor_hw as monitor


def stats(name="ucab-backend"):
    return json.dumps(dict(Name=name, CPUPerc="205.50%", MemPerc="12.50%",
                           MemUsage="1.5GiB / 2GiB", PIDs="12"))


def audit(**extra):
    return '2026-12-08T10:00:00.123456789Z ' + json.dumps(dict(
        event="chat_completed", latency_ms=123.5, user_role="guest",
        security_mode="vulnerable", sources=[dict(classification="CONFIDENTIAL")],
        **extra))


class ParsingTests(unittest.TestCase):
    def test_binary_and_decimal_memory(self):
        self.assertEqual(monitor.memory_bytes(" 1.5GiB "), 1610612736)
        self.assertEqual(monitor.memory_bytes("2MB"), 2000000)
        self.assertEqual(monitor.memory_bytes("2MiB"), 2097152)
        self.assertEqual(monitor.memory_bytes("12B"), 12)
        with self.assertRaises(ValueError):
            monitor.memory_bytes("unknown")

    def test_cpu_can_exceed_one_core(self):
        row = monitor.parse_stats(stats())
        self.assertEqual(row["cpu_percent"], 205.5)
        self.assertEqual(row["memory_limit_bytes"], 2147483648)

    def test_missing_cpu_is_not_zero(self):
        with self.assertRaises(ValueError):
            monitor.parse_stats(stats().replace("205.50%", "N/A"))

    def test_nvidia_unavailable_values_stay_absent(self):
        row, = monitor.parse_gpu('0, GPU-a, "RTX, GPU", 0, 18, 8192, 45, [N/A]')
        self.assertEqual(row["gpu_name"], "RTX, GPU")
        self.assertEqual(row["utilization_percent"], 0)
        self.assertIsNone(row["power_w"])

    def test_audit_excludes_prompt_response_and_source_names(self):
        row = monitor.parse_audit(audit(message_preview="SECRET", response="SECRET"))
        self.assertNotIn("SECRET", json.dumps(row))
        self.assertEqual(row["latency_ms"], 123.5)
        self.assertEqual(row["confidential_sources_count"], 1)
        self.assertEqual(row["latency_kind"], "llm_inference")

    def test_error_does_not_invent_latency_or_keep_error_text(self):
        row = monitor.parse_audit('2026-12-08T10:00:00Z ' + json.dumps(
            dict(event="chat_error", error="SECRET")))
        self.assertIsNone(row["latency_ms"])
        self.assertNotIn("SECRET", json.dumps(row))

    def test_unrelated_logs_are_ignored_and_invalid_audits_rejected(self):
        self.assertIsNone(monitor.parse_audit("INFO: server ready"))
        self.assertIsNone(monitor.parse_audit('2026-12-08T10:00:00Z {"event":"upload"}'))
        with self.assertRaises(ValueError):
            monitor.parse_audit(audit().replace('"latency_ms": 123.5', '"latency_ms": null'))

    def test_percentiles_and_no_queries(self):
        result = monitor.latency_summary([30, 10, 20, 40])
        self.assertEqual(result["p50_ms"], 20)
        self.assertEqual(result["p95_ms"], 40)
        self.assertEqual(result["mean_ms"], 25)
        self.assertIsNone(monitor.latency_summary([])["p95_ms"])

    def test_invalid_arguments(self):
        for value in ("nan", "inf", "0", "-1"):
            with self.assertRaises(argparse.ArgumentTypeError):
                monitor.positive(value)
        for value in ("../escape", "two words", ""):
            with self.assertRaises(argparse.ArgumentTypeError):
                monitor.scenario_name(value)


class SessionTests(unittest.TestCase):
    def run_session(self, broken_stats=False):
        log_stream = SimpleNamespace(stdout=io.StringIO(audit(message_preview="SECRET") + "\n"),
                                     poll=lambda: None, terminate=lambda: None,
                                     wait=lambda **kwargs: None)

        def command(args, **kwargs):
            if "inspect" in args:
                return SimpleNamespace(stdout="\n".join(
                    f"/{name} true test-image" for name in monitor.CONTAINERS))
            if broken_stats:
                raise subprocess.TimeoutExpired(args, 15)
            return SimpleNamespace(stdout="\n".join(stats(name) for name in monitor.CONTAINERS))

        with tempfile.TemporaryDirectory() as tmp, \
                patch.object(monitor.subprocess, "run", side_effect=command), \
                patch.object(monitor.subprocess, "Popen", return_value=log_stream), \
                contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            code = monitor.main(["--scenario", "test", "--no-gpu", "--duration", "0.02",
                                 "--interval", "0.005", "--output-dir", tmp])
            directory, = Path(tmp).iterdir()
            summary = json.loads((directory / "summary.json").read_text())
            with (directory / "latencies.csv").open() as file:
                rows = list(csv.DictReader(file))
            content = "".join(p.read_text() for p in directory.iterdir())
            return code, summary, rows, content

    def test_session_flushes_audits_and_summary_without_gpu(self):
        code, summary, rows, content = self.run_session()
        self.assertEqual(code, 0)
        self.assertEqual(summary["latency"]["count"], 1)
        self.assertEqual(summary["gpu_rows"], 0)
        self.assertFalse(summary["gpu_enabled"])
        self.assertEqual(len(summary["container_peaks"]), 4)
        self.assertEqual(len(rows), 1)
        self.assertNotIn("SECRET", content)

    def test_failed_collection_still_writes_summary_and_returns_failure(self):
        code, summary, _, _ = self.run_session(broken_stats=True)
        self.assertEqual(code, 1)
        self.assertGreater(summary["collection_errors"], 0)
        self.assertEqual(summary["hardware_rows"], 0)


if __name__ == "__main__":
    unittest.main()
