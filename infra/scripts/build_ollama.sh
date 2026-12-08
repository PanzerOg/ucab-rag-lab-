#!/usr/bin/env bash
# Construye una imagen local de Ollama para CPU o NVIDIA CUDA.
set -euo pipefail

mode="${1:-cpu}"
case "$mode" in cpu|gpu) ;; *) echo "Uso: $0 [cpu|gpu]" >&2; exit 2;; esac
ollama_binary="${OLLAMA_BINARY:-/usr/local/bin/ollama}"
ollama_libraries="${OLLAMA_LIBRARIES:-/usr/local/lib/ollama}"
build_directory="$(mktemp -d)"
trap 'rm -rf "$build_directory"' EXIT

test -x "$ollama_binary"
mkdir -p "$build_directory/lib"
cp "$ollama_binary" "$build_directory/ollama"
cp "$ollama_libraries/libggml-base.so" "$ollama_libraries"/libggml-cpu-*.so "$build_directory/lib/"
cp -L /lib/x86_64-linux-gnu/libstdc++.so.6 \
  /lib/x86_64-linux-gnu/libgcc_s.so.1 \
  /lib/x86_64-linux-gnu/libgomp.so.1 "$build_directory/lib/"

if [[ "$mode" == gpu ]]; then
  cp -a "$ollama_libraries/libggml-cuda.so" "$ollama_libraries"/libcublas*.so* \
    "$ollama_libraries"/libcudart.so* "$build_directory/lib/"
fi

cat > "$build_directory/Dockerfile" <<'EOF'
FROM ubuntu:latest
COPY ollama /bin/ollama
COPY lib/ /usr/lib/ollama/
ENV LD_LIBRARY_PATH=/usr/lib/ollama OLLAMA_HOST=0.0.0.0:11434
ENTRYPOINT ["/bin/ollama"]
CMD ["serve"]
EOF

docker --context "${DOCKER_CONTEXT:-default}" build -t "ucab-ollama-$mode:local" "$build_directory"
