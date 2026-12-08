# Asistente Corporativo Documental UCAB-RAG

Laboratorio académico de **Ciberseguridad Ofensiva** (UCAB – Facultad de Ingeniería – Informática) orientado a la evaluación y explotación controlada de aplicaciones basadas en Modelos de Lenguaje Extensos (LLMs) con arquitectura RAG.

> **Aviso Ético y de Alcance:** Este sistema es **intencionalmente vulnerable** y está diseñado para ejecutarse **exclusivamente en entorno de laboratorio local aislado** (`127.0.0.1` y red Docker interna `llm_lab_net`). Queda estrictamente prohibido utilizar las técnicas o scripts de este repositorio contra sistemas, APIs o infraestructuras de terceros.

## Alcance Normativo y Metodología
- **Estándar exclusivo:** OWASP Top 10 for LLM Applications
  - `LLM01`: Prompt Injection (Directa e Indirecta)
  - `LLM02`: Sensitive Information Disclosure
  - `LLM05`: Improper Output Handling
- **Metodología:** PTES (*Penetration Testing Execution Standard*, 7 fases)

## Stack Tecnológico
- **Frontend:** HTML5 / CSS3 / JavaScript (`marked.js` local) servido por Nginx (`127.0.0.1:8080`)
- **Backend & Orquestador:** Python 3.12 + FastAPI
- **Base Vectorial:** ChromaDB (`chromadb/chroma:0.6.3`)
- **Motor LLM Local (Offline):** Ollama (`mistral:7b-instruct-q4_K_M` / `llama3.2:3b` + `nomic-embed-text`)
- **Contenerización:** Docker & Docker Compose (`llm_lab_net` aislada)

## Equipo del Proyecto

| Integrante | Rol | Rama Git | % |
| :--- | :--- | :--- | :---: |
| Aharon Guédez | Rol 1: Infraestructura, Docker, Red Aislada y Ollama | `infra/docker-ollama` | 20% |
| Victor Ramos | Rol 2: Seguridad Ofensiva, Prompt Injection (LLM01) y Garak | `sec/attacks-llm01-llm02` | 20% |
| José Alejandro Montes de Oca Tineo | Rol 3: Líder de Proyecto y Backend FastAPI / ChromaDB (LLM02) | `feat/backend-rag` | 20% |
| Ali Dahouk | Rol 4: Frontend Vulnerable, Salidas LLM (LLM05) y Postman/cURL | `feat/frontend-xss` | 20% |
| Santiago De Freitas | Rol 5: Metodología PTES, Calidad y Remediación | `docs/ptes-remediation` | 20% |

## Documentación Principal
Consulta [PLAN_Y_ASIGNACIONES.md](./PLAN_Y_ASIGNACIONES.md) para ver el contrato congelado de la API, el cronograma por hitos y las instrucciones paso a paso de cada integrante.

Consulta [Estado del proyecto](docs/ESTADO_DEL_PROYECTO.md) para revisar lo implementado,
los pendientes por responsable y el diagrama del flujo completo.

## Arranque automático en Linux: CPU o NVIDIA GPU

```bash
python3 infra/scripts/start_lab.py
curl http://127.0.0.1:8080/api/health
```

El lanzador usa Docker Engine nativo (`--context default`) y comprueba la GPU
**desde un contenedor**, incluyendo el acceso del driver y NVIDIA Container
Toolkit. Selecciona una sola tarjeta con VRAM libre suficiente para el modelo
configurado en `.env` y sus embeddings. El presupuesto inicial es el tamaño
real de los pesos × 1,25 más `GPU_RESERVE_MB` (1024 MiB por defecto). Si Ollama
aún no responde, usa estimaciones conservadoras para los modelos del proyecto.
Para modelos desconocidos se requiere `GPU_REQUIRED_VRAM_MB` o se usa CPU.

Este presupuesto es una estimación: al arrancar en GPU realiza una inferencia
corta con contexto de 4096 tokens y comprueba en `/api/ps` que el modelo esté
cargado completamente en VRAM. Si la GPU no está disponible, no tiene memoria
suficiente o falla esta comprobación, el modo `auto` vuelve a CPU. La memoria
que ya ocupa este mismo laboratorio en la tarjeta se considera reutilizable.
La selección se repite al ejecutar el lanzador; no cambia de modo durante un chat.
Las tarjetas AMD/Intel utilizan CPU con este lanzador.

```bash
# Inspeccionar la decisión sin recrear servicios
python3 infra/scripts/start_lab.py --dry-run
# Forzar CPU; GPU exige acceso y memoria suficientes y comunica los fallos
python3 infra/scripts/start_lab.py --mode cpu
python3 infra/scripts/start_lab.py --mode gpu
```

`.env` define `OLLAMA_ACCELERATION=auto`, `GPU_RESERVE_MB=1024` y, opcionalmente,
`GPU_REQUIRED_VRAM_MB`. Estas tres opciones también se pueden pasar como variables
del shell. El lanzador conserva los modelos elegidos en `.env`; no descarga ni
cambia modelos automáticamente. El resultado se guarda en `.runtime/hardware.json`.
Si cambia el contexto de inferencia, debe ajustar el presupuesto de VRAM.

Las imágenes locales `ucab-ollama-cpu:local` y `ucab-ollama-gpu:local` se construyen
si faltan, usando el binario y las bibliotecas de Ollama instalados en este Linux
x86_64 (`/usr/local/bin/ollama` y `/usr/local/lib/ollama`). La variante GPU incluye
las bibliotecas CUDA; requiere el driver NVIDIA y NVIDIA Container Toolkit
configurados en Docker. Puede reconstruirlas con:

```bash
bash infra/scripts/build_ollama.sh cpu
bash infra/scripts/build_ollama.sh gpu
```

Los modelos están precargados en el volumen persistente. `docker-compose.native.yml`
usa el perfil seccomp incorporado de Docker para evitar el perfil personalizado
incompatible del anfitrión. `docker-compose.gpu.yml` añade la reserva del dispositivo
seleccionado. Se conserva la red interna sin puertos publicados para Ollama.

Para consultar el estado o detener el laboratorio, independientemente del modo:

```bash
docker --context default compose -f docker-compose.yml -f docker-compose.native.yml ps
docker --context default compose -f docker-compose.yml -f docker-compose.native.yml stop
```

Para capturar CPU/RAM, GPU y latencias durante un escenario:

```bash
python3 infra/scripts/monitor_hw.py --scenario llm01_directa_vulnerable
```

Ejecutar las consultas en otra terminal y cerrar el monitor con Ctrl+C. Genera
CSV y un resumen en `evidence/monitoring/`. La latencia registrada corresponde a
inferencia del LLM; la GPU corresponde al anfitrión completo. Opciones y formato
en [la guía de monitoreo](infra/scripts/README.md).

Las pruebas de selección de hardware y monitoreo se ejecutan con:

```bash
python3 -m unittest discover -s infra/scripts -p 'test_*.py' -v
```

La página de chat aún depende de los archivos pendientes de `frontend/public/`.
La API se accede mediante `/api/` en `127.0.0.1:8080`.
