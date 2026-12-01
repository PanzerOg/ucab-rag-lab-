# Cliente Web Vulnerable (`frontend/public/`)

- **Responsable:** Ali Dahouk (Rol 4 – Seguridad Web y Salidas LLM / LLM05)
- **Archivos esperados:** `index.html`, `styles.css`, `app.js`, `vendor/marked.min.js` (y `Dockerfile` en `frontend/`)
- **Propósito:** Interfaz de chat y carga de documentos que renderiza Markdown/HTML directamente con `innerHTML` sin sanitización (LLM05) y mantiene una cookie de sesión simulada para demostrar exfiltración.
- **Referencia:** Ver Sección 6.3 de [PLAN_Y_ASIGNACIONES.md](../../PLAN_Y_ASIGNACIONES.md).
