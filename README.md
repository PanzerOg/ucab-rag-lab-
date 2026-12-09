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
| Santiago De Freitas | Rol 5: Metodología PTES, Calidad e Informe Técnico. | `docs/ptes-remediation` | 20% |

## Documentación Principal
Consulta [PLAN_Y_ASIGNACIONES.md](./PLAN_Y_ASIGNACIONES.md) para ver el contrato congelado de la API, el cronograma por hitos y las instrucciones paso a paso de cada integrante.
