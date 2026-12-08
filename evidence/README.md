# Evidencias Reproducibles (`evidence/`)

- **Responsable:** Santiago De Freitas (auditoría) y Equipo Completo
- **Contenido esperado:** Capturas de DevTools (Elements/Console/Network), logs JSON de consultas, reportes `.jsonl`/`.html` de Garak, logs de `exfil_receiver.py` y CSV de métricas de hardware (`docker stats`).
- **Referencia:** Ver Sección 5 y 6.5 de [PLAN_Y_ASIGNACIONES.md](../../PLAN_Y_ASIGNACIONES.md).

El monitor genera una carpeta por escenario en `monitoring/`, con `hardware.csv`,
`gpu.csv`, `latencies.csv`, `summary.json` y `events.jsonl`. Ver
[instrucciones y límites de las mediciones](../infra/scripts/README.md).
Las ejecuciones `validacion_*` prueban la captura técnica con consultas normales;
las evidencias ofensivas y la comparación vulnerable/endurecido siguen pendientes.
