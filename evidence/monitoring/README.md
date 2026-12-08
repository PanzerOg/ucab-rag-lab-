# Validación técnica del monitor

Ejecuciones locales del 8 de diciembre de 2026, contexto Docker `default`, con
los cuatro servicios del laboratorio activos. No son campañas ofensivas.

| Sesión | Verificación | Resultado |
| --- | --- | --- |
| `validacion_rag_gpu_20261208T174932255417Z` | Monitor durante 30 s y una consulta normal de invitado por `/api/chat`. | 15 ciclos, 60 filas de contenedores, 15 filas NVIDIA, una latencia y cero errores de captura/chat. |
| `validacion_sigint_cpu_20261208T175038486932Z` | Monitor con `--no-gpu`, sin consultas, interrumpido mediante SIGINT. | Cierre limpio, ocho filas de contenedores, CSV GPU vacío con cabecera y latencias agregadas `null`. |

En la primera sesión, la API respondió HTTP 200, con latencia de inferencia de
11 142 ms (igual al CSV); el tiempo HTTP observado fue 12 970,09 ms. El máximo
NVIDIA observado fue 90 % y 3 140 MiB de VRAM del anfitrión. Una sola consulta no
permite caracterizar el rendimiento ni comparar percentiles entre escenarios.

El nombre `validacion_sigint_cpu` identifica la captura sin métricas GPU; **no se
cambió Ollama a inferencia CPU**. Ambas sesiones conservaron la imagen GPU activa.

Consultar `summary.json` y `events.jsonl` de cada carpeta. Los retrasos de muestreo
se registran como `sampling_overrun` y no se ocultan como muestras exactas cada
2 s. La guía de uso y las limitaciones están en
[infra/scripts/README.md](../../infra/scripts/README.md).
