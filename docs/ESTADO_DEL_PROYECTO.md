# Estado del proyecto UCAB-RAG

Revisión: 8 de diciembre de 2026. Basada en el código y las evidencias presentes
en esta rama, con responsables según `PLAN_Y_ASIGNACIONES.md`. No incluye trabajo
que los integrantes puedan tener fuera del repositorio.

## Qué se busca entregar

Un asistente documental empresarial local, intencionalmente vulnerable, que
permita demostrar tres problemas de OWASP Top 10 for LLM Applications:

- **LLM01, Prompt Injection:** el usuario o un documento manipula las instrucciones
  que sigue el modelo.
- **LLM02, Sensitive Information Disclosure:** un usuario obtiene información
  confidencial o secretos simulados del contexto.
- **LLM05, Improper Output Handling:** el navegador ejecuta contenido malicioso
  generado por el modelo al renderizarlo sin sanitización.

El resultado académico incluye el software, ataques reproducibles, evidencias,
documentación de las siete fases PTES y una comparación del sistema vulnerable
con las contramedidas aplicadas. Las pruebas usan exclusivamente el laboratorio
y datos ficticios.

## Qué está implementado y comprobado

- Cuatro servicios Docker: Nginx, FastAPI, ChromaDB y Ollama; volúmenes persistentes,
  límites de CPU/RAM, red interna y acceso web publicado solo en `127.0.0.1:8080`.
- API de salud, chat, carga TXT/PDF, listado de documentos y restauración de semillas.
- Extracción de texto, fragmentación, embeddings locales y recuperación de contexto.
- Siete documentos semilla, cuatro públicos y tres confidenciales, con 21 fragmentos.
- Construcción vulnerable de prompts, secretos ficticios en el system prompt y
  recuperación sin filtro de clasificación en modo `vulnerable`.
- Base de modo `hardened`: contexto delimitado, system prompt sin secretos, filtro
  de clasificación para invitados y tratamiento básico de algunas salidas peligrosas.
  Estos controles parciales no equivalen a una remediación completa validada.
- Arranque que detecta GPU NVIDIA dentro de Docker, estima VRAM para los modelos,
  verifica la carga completa en GPU y vuelve a CPU si falla en modo `auto`.
- Validación local en RTX 3050 de 8 GB: Llama 3.2 3B y los embeddings utilizan GPU.
- Cuatro pruebas del backend y trece pruebas de selección de hardware aprobadas.
- Smoke test de los endpoints con servicios reales y consulta RAG en GPU.
- Monitor pasivo con muestreo solicitado cada 2 segundos: CPU/RAM por contenedor,
  métricas NVIDIA del anfitrión y latencias de inferencia desde los logs del backend.
  Exporta CSV por escenario y resumen con máximos, media y percentiles; incluye
  once pruebas automatizadas de monitoreo y validación real de captura/cierre.

Las evidencias actuales son `evidence/infra_smoke_test.txt` y
`evidence/gpu_validation.json`, además de las sesiones `validacion_*` de
`evidence/monitoring/`. Demuestran funcionamiento e infraestructura;
todavía faltan las campañas ofensivas documentadas de LLM01, LLM02 y LLM05.

## Qué falta y quién es responsable

| Responsable | Avance visible | Pendientes para cerrar su parte |
| --- | --- | --- |
| **Aharon Guédez — infraestructura** | Compose, Nginx, redes, recursos, Ollama, selección CPU/GPU y monitor CSV por escenario operativos y probados. | Usar el monitor durante las campañas ofensivas y guardar sus CSV; completar el bootstrap Bash de modelos; validar instalación en otra máquina y documentar el aislamiento de salida con evidencias. Existe un bootstrap PowerShell, pero no su equivalente Bash. |
| **José Alejandro — backend/RAG y coordinación** | Endpoints, ingesta TXT/PDF, semillas, recuperación y modo vulnerable implementados; controles defensivos iniciales. | Integrar el frontend de Ali; completar y validar el modo endurecido con Santiago, incluyendo autorización confiable y pruebas adversarias; coordinar integración, revisión de PRs y congelamiento del objetivo vulnerable. |
| **Victor Ramos — ataques LLM01/LLM02** | Directorio y requisitos definidos; API y documentos de prueba disponibles. | Crear prompts y scripts de inyección directa; PDFs/TXT trampa; configuración y ejecución de Garak; extracción reproducible de secretos simulados y documentos confidenciales; guardar solicitudes, respuestas y reportes. |
| **Ali Dahouk — frontend y LLM05** | Nginx y API preparados; el backend devuelve salida sin sanitizar en modo vulnerable. | Crear `index.html`, estilos, JavaScript, chat, subida y `marked.js` local; implementar demostraciones XSS y receptor local; colección Postman/cURL y capturas; añadir DOMPurify en modo endurecido y coordinar CSP con infraestructura. |
| **Santiago De Freitas — PTES y remediación** | Metodología y alcance descritos en el plan; directorios de documentación creados. | Escribir las siete fases PTES, modelado de amenazas, hallazgos y guía de mitigación; auditar repetibilidad; comparar vulnerable/endurecido; consolidar informe final y evidencias. |
| **Todo el equipo** | Base funcional para desarrollar y evaluar. | Ejecutar y repetir los tres escenarios completos, validar las contramedidas, ensayar la defensa y grabar el video de respaldo. |

Los directorios de frontend, ataques y documentación metodológica contienen
principalmente archivos README de asignación; no se consideran implementaciones
terminadas. Recuperar una fuente confidencial en el smoke test demuestra la base
de la falla de acceso, pero no sustituye una explotación LLM02 completa.

## Flujo previsto del proyecto completo

```mermaid
flowchart TD
    U[Usuario del laboratorio] --> W["Chat y carga web · Ali<br/>PENDIENTE"]
    W --> N["Nginx local · Aharon<br/>IMPLEMENTADO"]
    N --> B["API FastAPI y RAG · José Alejandro<br/>IMPLEMENTADO"]
    D["PDF/TXT públicos y confidenciales<br/>Semillas disponibles"] --> B
    B <--> C["ChromaDB<br/>Fragmentos y búsqueda semántica"]
    B <--> O["Ollama local<br/>Llama y embeddings · CPU/GPU automático"]

    V["Victor · LLM01 y LLM02<br/>ATAQUES PENDIENTES"] -->|Instrucciones directas| B
    V -->|Documentos con instrucciones ocultas| D
    X["Ali · LLM05<br/>XSS Y RECEPTOR PENDIENTES"] -.-> W

    B --> E["Evidencias: respuestas, logs y capturas<br/>Victor y Ali"]
    W --> E
    H["Métricas y latencias · Aharon<br/>MONITOR IMPLEMENTADO · CAMPAÑAS PENDIENTES"] --> E
    E --> M["Aplicar contramedidas<br/>José Alejandro, Ali, Aharon y Santiago"]
    M --> T["Repetir los mismos ataques<br/>Comparar vulnerable y endurecido"]
    T --> F["Informe PTES y defensa<br/>Santiago y todo el equipo"]
```

Las conexiones representan el diseño completo; los nodos marcados como pendientes
todavía deben construirse o documentarse. El tratamiento de respuestas en el
navegador es lo que habilitará la demostración completa de LLM05.

## Orden recomendado para completar la entrega

1. Ali termina la interfaz; José Alejandro valida su integración con la API.
2. Victor y Ali preparan los ataques; Aharon configura una captura del monitor por
   escenario y modo de seguridad.
3. Santiago formaliza las reglas y el modelado PTES; el equipo fija una versión
   estable del objetivo vulnerable.
4. Victor y Ali ejecutan los tres escenarios; Aharon captura métricas y Santiago
   verifica que se puedan repetir desde el estado inicial.
5. Se completan las defensas y se repiten exactamente las mismas pruebas.
6. Se consolida el informe, la comparación y la demostración final.

## Arranque actual

```bash
python3 infra/scripts/start_lab.py
```

El `.env` y los modelos descargados permanecen locales. Para otra máquina se debe
crear `.env` desde `.env.example`, preparar las imágenes y precargar los modelos
antes de las pruebas aisladas. El README explica los requisitos y las opciones
de CPU/GPU; la instalación desde cero en otro equipo sigue siendo un pendiente
de reproducibilidad.
