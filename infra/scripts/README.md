# Infraestructura y monitoreo

Responsable: **Aharon Guédez**. Referencia: sección 6.2 de
[PLAN_Y_ASIGNACIONES.md](../../PLAN_Y_ASIGNACIONES.md).

`start_lab.py` selecciona CPU/GPU y levanta el laboratorio; `build_ollama.sh`
construye las imágenes. El bootstrap Bash para precargar modelos sigue pendiente.

## Capturar una prueba

Requiere Python 3 (biblioteca estándar, sin paquetes adicionales), Docker CLI y
los cuatro contenedores activos. `nvidia-smi` es opcional para medir GPU NVIDIA.
Desde la raíz del repositorio:

```bash
python3 infra/scripts/monitor_hw.py --scenario llm01_directa_vulnerable
```

Cuando aparezca `Monitoreando`, ejecutar el escenario en otra terminal o desde la
interfaz. Al terminar las consultas, pulsar **Ctrl+C** en el monitor para cerrar
los archivos y generar el resumen. También acepta SIGTERM. El monitor es pasivo:
no envía consultas, modifica documentos ni reinicia servicios.

Para una captura acotada, otro contexto Docker o un equipo sin métricas NVIDIA:

```bash
python3 infra/scripts/monitor_hw.py --scenario llm02_hardened --duration 120
python3 infra/scripts/monitor_hw.py --scenario prueba_cpu --no-gpu
python3 infra/scripts/monitor_hw.py --scenario prueba --context desktop-linux
```

El contexto predeterminado es `default`, el daemon nativo usado por este equipo.
`--interval` vale **2 segundos** por defecto. `--output-dir` permite cambiar la
carpeta de destino. Los nombres de escenario admiten letras, números, `_` y `-`
(1–64 caracteres). Usar nombres diferentes para ataque y modo; cada ejecución
crea una carpeta única con fecha UTC, sin sobrescribir evidencias anteriores.

## Archivos producidos

Se guardan en `evidence/monitoring/<escenario>_<fechaUTC>/`:

| Archivo | Contenido |
| --- | --- |
| `hardware.csv` | CPU, RAM usada/límite en bytes, porcentaje de memoria y procesos de cada uno de los cuatro contenedores. |
| `gpu.csv` | Uso de GPU, VRAM usada/total en MiB, temperatura y potencia por GPU NVIDIA del anfitrión. |
| `latencies.csv` | Eventos `chat_completed`/`chat_error` emitidos durante la captura, rol, modo, latencia y conteos de fuentes. |
| `summary.json` | Imágenes utilizadas, contexto Docker, duración, errores, máximos por contenedor/GPU y latencia media, mínima, máxima, p50 y p95. |
| `events.jsonl` | Inicio, cierre, errores de captura y retrasos de muestreo. |

Todos los CSV incluyen identificador de ejecución, escenario, fecha UTC y segundos
transcurridos. Los archivos se vacían a disco en cada ciclo. El resumen se escribe
al cerrar normalmente; una terminación forzada con SIGKILL o un corte de energía
puede impedirlo.

## Interpretar correctamente los resultados

- La latencia procede de los logs JSON del backend y mide **inferencia del LLM**;
  excluye recuperación RAG, embeddings y transporte HTTP. Se etiqueta
  `llm_inference`. Cada consulta produce un evento, independientemente del muestreo
  de hardware. Esperar a que termine la última consulta antes de cerrar el monitor.
- No se guardan preguntas, respuestas, texto de errores ni nombres/contenido de
  documentos. Los logs originales del backend siguen su política existente.
- CPU usa la convención de Docker: **100 % equivale a un núcleo**, por lo que un
  contenedor puede superar 100 %. La RAM representa la métrica de `docker stats`.
- GPU mide **todo el anfitrión**, incluidos otros procesos; no atribuye consumo
  exclusivamente a Ollama. Sin `nvidia-smi`, o con `--no-gpu`, `gpu.csv` conserva
  solo la cabecera y `gpu_enabled` es `false`.
- Campos ausentes o `N/A` quedan vacíos (JSON: `null`). Sin consultas, el conteo es
  cero y las latencias agregadas son `null`. Los errores de chat se cuentan aparte.
  p50/p95 usan rango más próximo (`nearest_rank`); conviene comparar campañas con
  suficientes consultas y la misma carga/modelo.
- El intervalo solicitado es de 2 s; Docker/NVIDIA pueden tardar más. El monitor
  registra `sampling_overrun` y las marcas temporales reales, sin inventar muestras.
  La duración puede excederse por una captura en curso (timeouts de 15 s Docker y
  10 s NVIDIA). `timestamp_utc` de hardware identifica el inicio de cada ciclo;
  en latencias es la fecha del evento Docker y `elapsed_s` su recepción.
- Una captura incompleta produce avisos, `collection_errors` mayor que cero y
  salida **1**, conservando los datos recogidos. Salida **0** indica captura sin
  errores; los `chat_error` son resultados del escenario y no fallas del monitor.

## Verificación

```bash
python3 -m unittest discover -s infra/scripts -p 'test_*.py' -v
```

Incluye conversiones de memoria, datos NVIDIA ausentes, privacidad, percentiles,
argumentos inválidos y sesiones con fallas de captura. Las carpetas
`evidence/monitoring/validacion_*` contienen comprobaciones reales del monitor;
no sustituyen las campañas ofensivas de Victor y Ali.
