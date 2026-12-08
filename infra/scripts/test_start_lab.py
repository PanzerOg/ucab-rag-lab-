"""Pruebas de selección por memoria y de recuperación ante GPU no operativa."""
import contextlib
import io
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import start_lab as lab


def gpu(uuid="GPU-a", free=7000, total=8192):
    return dict(uuid=uuid, index="0", name="RTX", free_mb=free, total_mb=total)


class HardwareTests(unittest.TestCase):
    def test_actual_model_size_changes_requirement(self):
        settings = {"OLLAMA_MODEL": "large:latest", "OLLAMA_EMBED_MODEL": "embed"}
        models = [{"name": "large:latest", "size": 6 * 1024 * lab.MIB},
                  {"name": "embed:latest", "size": 300 * lab.MIB}]
        self.assertGreater(lab.required_vram(settings, models), 8192)

    def test_total_memory_is_not_enough_if_busy(self):
        self.assertIsNone(lab.choose_gpu([gpu(free=2000)], 4000))

    def test_free_memory_boundary(self):
        self.assertIsNotNone(lab.choose_gpu([gpu(free=4000)], 4000))
        self.assertIsNone(lab.choose_gpu([gpu(free=3999)], 4000))

    def test_two_small_cards_are_not_combined(self):
        self.assertIsNone(lab.choose_gpu([gpu("GPU-a", 3000), gpu("GPU-b", 3000)], 5000))

    def test_only_lab_memory_on_matching_device_is_reusable(self):
        self.assertIsNotNone(lab.choose_gpu([gpu(free=2000)], 4000, 3000, ("GPU-a",)))
        self.assertIsNone(lab.choose_gpu([gpu(free=2000)], 4000, 3000, ("GPU-other",)))

    def test_unknown_model_requires_explicit_budget(self):
        settings = {"OLLAMA_MODEL": "unknown:70b"}
        self.assertIsNone(lab.required_vram(settings, []))
        self.assertEqual(lab.required_vram({**settings, "GPU_REQUIRED_VRAM_MB": "8192"}, []), 8192)

    def test_multiple_gpus_choose_one_that_fits(self):
        selected = lab.choose_gpu([gpu("GPU-a", 3000), gpu("GPU-b", 7000)], 5000)
        self.assertEqual(selected["uuid"], "GPU-b")

    def test_parse_ignores_unavailable_memory(self):
        self.assertEqual(lab.parse_gpus("0, GPU-a, RTX, 8192, N/A"), [])


class FakeLauncher:
    probe_failure = False
    starts = []

    def __init__(self, context):
        pass

    def run(self, args, **kwargs):
        if args[0] == "run":
            if self.probe_failure:
                raise subprocess.CalledProcessError(1, "docker", stderr="GPU inaccesible")
            return SimpleNamespace(stdout="0, GPU-a, RTX, 8192, 7000")
        if args[0] == "inspect":
            return SimpleNamespace(stdout='[{"HostConfig":{"DeviceRequests":[]}}]')
        return SimpleNamespace(stdout="")

    def ollama_api(self, *args):
        return {"models": []}

    def ensure_image(self, *args):
        pass

    def start(self, mode, gpu):
        self.starts.append(mode)

    def verify_gpu(self, model):
        raise RuntimeError("Driver no operativo durante la inferencia")


class FallbackTests(unittest.TestCase):
    def setUp(self):
        FakeLauncher.starts = []
        FakeLauncher.probe_failure = False

    def invoke(self, args):
        with tempfile.TemporaryDirectory() as tmp, patch.object(lab, "ROOT", Path(tmp)), \
                patch.object(lab, "Launcher", FakeLauncher), \
                patch.object(lab, "env_settings", return_value={"OLLAMA_MODEL": "llama3.2:3b"}), \
                contextlib.redirect_stdout(io.StringIO()):
            return lab.main(args)

    def test_auto_falls_back_when_gpu_inference_fails(self):
        self.invoke([])
        self.assertEqual(FakeLauncher.starts, ["gpu", "cpu"])

    def test_auto_uses_cpu_when_docker_cannot_access_gpu(self):
        FakeLauncher.probe_failure = True
        self.invoke([])
        self.assertEqual(FakeLauncher.starts, ["cpu"])

    def test_forced_gpu_reports_failure_instead_of_silent_cpu(self):
        FakeLauncher.probe_failure = True
        with self.assertRaises(RuntimeError):
            self.invoke(["--mode", "gpu"])
        self.assertEqual(FakeLauncher.starts, [])

    def test_dry_run_does_not_restart_services(self):
        self.invoke(["--dry-run"])
        self.assertEqual(FakeLauncher.starts, [])

    def test_forced_cpu_does_not_probe_gpu(self):
        FakeLauncher.probe_failure = True
        self.invoke(["--mode", "cpu"])
        self.assertEqual(FakeLauncher.starts, ["cpu"])


if __name__ == "__main__":
    unittest.main()
