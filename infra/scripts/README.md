# Scripts de Infraestructura y Monitoreo (`infra/scripts/`)

- **Responsable:** Aharon Guédez (Rol 1 – Infraestructura)
- **Archivos esperados:** `bootstrap_models.sh`, `monitor_hw.py`
- **Propósito:** Pre-descargar los modelos de Ollama (`mistral:7b-instruct-q4_K_M`, `llama3.2:3b`, `nomic-embed-text`) antes de aislar la red, y capturar métricas de CPU/RAM (`docker stats`) durante las pruebas.
- **Referencia:** Ver Sección 6.2 de [PLAN_Y_ASIGNACIONES.md](../../PLAN_Y_ASIGNACIONES.md).
