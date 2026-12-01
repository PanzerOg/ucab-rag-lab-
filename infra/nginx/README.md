# Nginx Reverse Proxy (`infra/nginx/`)

- **Responsable:** Aharon Guédez (Rol 1 – Infraestructura)
- **Archivo esperado:** `default.conf`
- **Propósito:** Servir el frontend estático en `127.0.0.1:8080` y hacer proxy inverso de `/api/` hacia `http://backend:8000/` con `proxy_read_timeout 180s;`.
- **Referencia:** Ver Sección 2.4 y 6.2 de [PLAN_Y_ASIGNACIONES.md](../../PLAN_Y_ASIGNACIONES.md).
