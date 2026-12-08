#!/usr/bin/env bash
# Compatibilidad con el comando anterior.
set -euo pipefail
exec bash "$(dirname "$0")/build_ollama.sh" cpu
