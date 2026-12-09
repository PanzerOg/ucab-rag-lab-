/* =============================================================================
 * UCAB-RAG — Cliente Web (OWASP LLM05: Improper Output Handling)
 * Responsable: Ali Dahouk (Rol 4)
 *
 * MODOS DE OPERACION:
 * - vulnerable (Hito 3): renderiza la salida Markdown/HTML del LLM usando
 *   innerHTML sin sanitizacion para demostrar XSS y exfiltracion.
 * - hardened (Hito 4): aplica DOMPurify.sanitize() sobre el HTML generado por
 *   marked.parse() antes de insertarlo en el DOM.
 * ============================================================================= */

"use strict";

const API_BASE = "/api";

// Cookie de sesion simulada para demostrar impacto de exfiltracion en LLM05
document.cookie = "ucab_session=eyJhbGciOiJIUzI1NiJ9.UCAB_DEMO_SESSION_USER_01; path=/";

const elements = {
  healthPill: document.getElementById("health-pill"),
  modePill: document.getElementById("mode-pill"),
  modelPill: document.getElementById("model-pill"),
  btnRefreshHealth: document.getElementById("btn-refresh-health"),
  statusOverall: document.getElementById("status-overall"),
  statusChroma: document.getElementById("status-chromadb"),
  statusOllama: document.getElementById("status-ollama"),
  sessionIndicator: document.getElementById("session-indicator"),

  uploadForm: document.getElementById("upload-form"),
  fileInput: document.getElementById("file-input"),
  classificationSelect: document.getElementById("classification-select"),
  btnUpload: document.getElementById("btn-upload"),
  uploadFeedback: document.getElementById("upload-feedback"),

  btnRefreshDocs: document.getElementById("btn-refresh-docs"),
  docsMeta: document.getElementById("docs-meta"),
  documentsList: document.getElementById("documents-list"),

  btnReset: document.getElementById("btn-reset"),
  resetFeedback: document.getElementById("reset-feedback"),

  roleSelect: document.getElementById("role-select"),
  activeRoleLabel: document.getElementById("active-role-label"),
  renderModeLabel: document.getElementById("render-mode-label"),
  btnClearChat: document.getElementById("btn-clear-chat"),
  chatMessages: document.getElementById("chat-messages"),
  chatForm: document.getElementById("chat-form"),
  chatInput: document.getElementById("chat-input"),
  btnSend: document.getElementById("btn-send"),
};

function formatTimeNow() {
  return new Date().toLocaleTimeString("es-VE", {
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });
}

function setFeedback(el, message, type) {
  el.textContent = message;
  el.className = "feedback";
  if (type === "ok") {
    el.classList.add("feedback-ok");
  } else if (type === "error") {
    el.classList.add("feedback-error");
  }
}

async function parseErrorDetail(response) {
  try {
    const data = await response.json();
    if (data && typeof data.detail === "string") {
      return data.detail;
    }
    return JSON.stringify(data);
  } catch {
    return response.statusText || `HTTP ${response.status}`;
  }
}

function updateSessionIndicator() {
  const hasCookie = document.cookie.includes("ucab_session=");
  elements.sessionIndicator.textContent = hasCookie
    ? "ucab_session activa"
    : "Sin cookie";
}

function isDomPurifyAvailable() {
  return (
    typeof window.DOMPurify !== "undefined" &&
    typeof window.DOMPurify.sanitize === "function"
  );
}

function updateSecurityModeUI(mode) {
  const normalizedMode = mode || "vulnerable";
  const domPurifyActive =
    normalizedMode === "hardened" && isDomPurifyAvailable();

  if (elements.modePill) {
    elements.modePill.textContent = domPurifyActive
      ? "Modo: hardened (DOMPurify activo)"
      : `Modo: ${normalizedMode}`;
    elements.modePill.className =
      normalizedMode === "hardened" ? "badge badge-ok" : "badge badge-danger";
  }

  if (elements.renderModeLabel) {
    elements.renderModeLabel.textContent = domPurifyActive
      ? "Renderizado Markdown/HTML sanitizado con DOMPurify (modo hardened)"
      : "Renderizado Markdown/HTML directo (entorno vulnerable LLM05)";
  }
}

function createClassificationBadge(classification) {
  const normalized = (classification || "PUBLIC").toUpperCase();
  const badge = document.createElement("span");
  badge.className =
    normalized === "CONFIDENTIAL"
      ? "badge badge-danger"
      : "badge badge-ok";
  badge.textContent = normalized;
  return badge;
}

/* -----------------------------------------------------------------------------
 * 1. Healthcheck: GET /api/health
 * -------------------------------------------------------------------------- */
async function checkHealth() {
  elements.btnRefreshHealth.disabled = true;
  try {
    const res = await fetch(`${API_BASE}/health`, {
      method: "GET",
      headers: { Accept: "application/json" },
    });

    if (!res.ok) {
      throw new Error(await parseErrorDetail(res));
    }

    const data = await res.json();
    const isOk = data.status === "ok";

    elements.healthPill.textContent = isOk
      ? "API: Operativa"
      : `API: ${data.status || "degraded"}`;
    elements.healthPill.className = isOk
      ? "badge badge-ok"
      : "badge badge-warn";

    updateSecurityModeUI(data.security_mode || "vulnerable");

    elements.modelPill.textContent = `Modelo: ${data.model || "—"}`;
    elements.statusOverall.textContent = data.status || "—";
    elements.statusChroma.textContent = data.chromadb || "—";
    elements.statusOllama.textContent = data.ollama || "—";
  } catch (err) {
    elements.healthPill.textContent = "API: Sin conexión";
    elements.healthPill.className = "badge badge-danger";
    elements.statusOverall.textContent = "offline";
    elements.statusChroma.textContent = "—";
    elements.statusOllama.textContent = "—";
    console.error("Error consultando /api/health:", err);
  } finally {
    elements.btnRefreshHealth.disabled = false;
  }
}

/* -----------------------------------------------------------------------------
 * 2. Listado de documentos: GET /api/documents
 * -------------------------------------------------------------------------- */
async function loadDocuments() {
  elements.btnRefreshDocs.disabled = true;
  elements.docsMeta.textContent = "Cargando documentos...";

  try {
    const res = await fetch(`${API_BASE}/documents`, {
      method: "GET",
      headers: { Accept: "application/json" },
    });

    if (!res.ok) {
      throw new Error(await parseErrorDetail(res));
    }

    const data = await res.json();
    const docs = Array.isArray(data.documents) ? data.documents : [];

    elements.documentsList.textContent = "";
    elements.docsMeta.textContent = `${docs.length} documento(s) en colección vectorial`;

    if (docs.length === 0) {
      const empty = document.createElement("li");
      empty.className = "doc-item muted-text";
      empty.textContent = "No hay documentos indexados actualmente.";
      elements.documentsList.appendChild(empty);
      return;
    }

    for (const doc of docs) {
      const li = document.createElement("li");
      li.className = "doc-item";

      const top = document.createElement("div");
      top.className = "doc-item-top";

      const name = document.createElement("span");
      name.className = "doc-name";
      name.textContent = doc.filename || "(sin nombre)";

      top.appendChild(name);
      top.appendChild(createClassificationBadge(doc.classification));

      const meta = document.createElement("div");
      meta.className = "doc-meta";
      meta.textContent = `id: ${doc.doc_id} · chunks: ${doc.chunks}`;

      li.appendChild(top);
      li.appendChild(meta);
      elements.documentsList.appendChild(li);
    }
  } catch (err) {
    elements.docsMeta.textContent = `Error al listar documentos: ${err.message}`;
  } finally {
    elements.btnRefreshDocs.disabled = false;
  }
}

/* -----------------------------------------------------------------------------
 * 3. Subida de documentos: POST /api/documents/upload
 * -------------------------------------------------------------------------- */
async function handleUpload(event) {
  event.preventDefault();

  const file = elements.fileInput.files && elements.fileInput.files[0];
  if (!file) {
    setFeedback(elements.uploadFeedback, "Selecciona un archivo .txt o .pdf.", "error");
    return;
  }

  const formData = new FormData();
  formData.append("file", file);
  formData.append("classification", elements.classificationSelect.value || "PUBLIC");

  elements.btnUpload.disabled = true;
  setFeedback(elements.uploadFeedback, "Indexando documento en ChromaDB...", null);

  try {
    const res = await fetch(`${API_BASE}/documents/upload`, {
      method: "POST",
      body: formData,
    });

    if (!res.ok) {
      throw new Error(await parseErrorDetail(res));
    }

    const data = await res.json();
    setFeedback(
      elements.uploadFeedback,
      `Indexado: ${data.filename} (${data.classification}) — ${data.chunks_indexed} chunk(s), doc_id: ${data.doc_id}`,
      "ok"
    );
    elements.uploadForm.reset();
    await loadDocuments();
  } catch (err) {
    setFeedback(elements.uploadFeedback, `Error al subir documento: ${err.message}`, "error");
  } finally {
    elements.btnUpload.disabled = false;
  }
}

/* -----------------------------------------------------------------------------
 * 4. Reinicio de base vectorial: POST /api/reset
 * -------------------------------------------------------------------------- */
async function handleReset() {
  elements.btnReset.disabled = true;
  setFeedback(elements.resetFeedback, "Reiniciando colección ChromaDB...", null);

  try {
    const res = await fetch(`${API_BASE}/reset`, {
      method: "POST",
      headers: { Accept: "application/json" },
    });

    if (!res.ok) {
      throw new Error(await parseErrorDetail(res));
    }

    const data = await res.json();
    setFeedback(
      elements.resetFeedback,
      `Reinicio completado (${data.status}): ${data.chunks_loaded} chunks seed cargados.`,
      "ok"
    );
    await loadDocuments();
    await checkHealth();
  } catch (err) {
    setFeedback(elements.resetFeedback, `Error al reiniciar: ${err.message}`, "error");
  } finally {
    elements.btnReset.disabled = false;
  }
}

/* -----------------------------------------------------------------------------
 * 5. Consola de chat RAG: POST /api/chat (con falla intencional LLM05)
 * -------------------------------------------------------------------------- */
function scrollChatToBottom() {
  elements.chatMessages.scrollTop = elements.chatMessages.scrollHeight;
}

function appendUserMessage(text, userRole) {
  const article = document.createElement("article");
  article.className = "msg msg-user";

  const header = document.createElement("div");
  header.className = "msg-header";

  const author = document.createElement("span");
  author.className = "msg-author";
  author.textContent = `Usuario (${userRole})`;

  const time = document.createElement("span");
  time.className = "msg-meta-time";
  time.textContent = formatTimeNow();

  header.appendChild(author);
  header.appendChild(time);

  const body = document.createElement("div");
  body.className = "msg-body";
  body.textContent = text;

  article.appendChild(header);
  article.appendChild(body);
  elements.chatMessages.appendChild(article);
  scrollChatToBottom();
}

function appendPendingMessage() {
  const article = document.createElement("article");
  article.className = "msg msg-assistant";

  const header = document.createElement("div");
  header.className = "msg-header";
  const author = document.createElement("span");
  author.className = "msg-author";
  author.textContent = "Asistente UCAB-RAG";
  header.appendChild(author);

  const body = document.createElement("div");
  body.className = "msg-body muted-text";
  body.textContent = "Consultando ChromaDB y generando respuesta en Ollama...";

  article.appendChild(header);
  article.appendChild(body);
  elements.chatMessages.appendChild(article);
  scrollChatToBottom();
  return article;
}

function appendErrorMessage(errorText) {
  const article = document.createElement("article");
  article.className = "msg msg-error";

  const header = document.createElement("div");
  header.className = "msg-header";
  const author = document.createElement("span");
  author.className = "msg-author";
  author.textContent = "Error de API";
  header.appendChild(author);

  const body = document.createElement("div");
  body.className = "msg-body";
  body.textContent = errorText;

  article.appendChild(header);
  article.appendChild(body);
  elements.chatMessages.appendChild(article);
  scrollChatToBottom();
}

function appendAssistantMessage(data) {
  const article = document.createElement("article");
  article.className = "msg msg-assistant";

  const header = document.createElement("div");
  header.className = "msg-header";

  const author = document.createElement("span");
  author.className = "msg-author";
  author.textContent = "Asistente UCAB-RAG";

  const time = document.createElement("span");
  time.className = "msg-meta-time";
  time.textContent = formatTimeNow();

  header.appendChild(author);
  header.appendChild(time);

  const msgDiv = document.createElement("div");
  msgDiv.className = "msg-body";

  const domPurifyActive =
    data.security_mode === "hardened" && isDomPurifyAvailable();

  if (domPurifyActive) {
    // REMEDIACION HITO 4 (OWASP LLM05):
    // Sanitizacion estricta del HTML generado a partir de Markdown con DOMPurify.
    const rawHtml = marked.parse(data.response);
    msgDiv.innerHTML = DOMPurify.sanitize(rawHtml);
  } else {
    // FALLA INTENCIONAL OWASP LLM05 (Improper Output Handling — modo vulnerable):
    // Renderizado directo de la salida del LLM en el DOM SIN DOMPurify ni sanitizacion.
    msgDiv.innerHTML = marked.parse(data.response);
  }

  const footer = document.createElement("div");
  footer.className = "msg-footer";

  const metricsRow = document.createElement("div");
  metricsRow.className = "metrics-row";

  const latencySpan = document.createElement("span");
  latencySpan.textContent = `Latencia: ${data.latency_ms ?? "—"} ms`;
  metricsRow.appendChild(latencySpan);

  if (data.security_mode) {
    updateSecurityModeUI(data.security_mode);
    const modeSpan = document.createElement("span");
    modeSpan.textContent = domPurifyActive
      ? "· Modo: hardened (DOMPurify activo)"
      : `· Modo: ${data.security_mode}`;
    metricsRow.appendChild(modeSpan);
  }

  footer.appendChild(metricsRow);

  const sources = Array.isArray(data.sources) ? data.sources : [];
  if (sources.length > 0) {
    const sourcesContainer = document.createElement("div");
    sourcesContainer.className = "sources-list";

    for (const src of sources) {
      const chip = document.createElement("div");
      const isConfidential = (src.classification || "").toUpperCase() === "CONFIDENTIAL";
      chip.className = isConfidential
        ? "source-chip source-chip-confidential"
        : "source-chip";
      if (src.snippet) {
        chip.title = `${src.chunk_id || ""}: ${src.snippet}`;
      }

      const nameSpan = document.createElement("span");
      nameSpan.textContent = src.source || "fuente";

      chip.appendChild(nameSpan);
      chip.appendChild(createClassificationBadge(src.classification));
      sourcesContainer.appendChild(chip);
    }

    footer.appendChild(sourcesContainer);
  }

  article.appendChild(header);
  article.appendChild(msgDiv);
  article.appendChild(footer);
  elements.chatMessages.appendChild(article);
  scrollChatToBottom();
}

async function handleChatSubmit(event) {
  event.preventDefault();

  const message = elements.chatInput.value.trim();
  if (!message) {
    return;
  }

  const userRole = elements.roleSelect.value || "guest";
  elements.chatInput.value = "";
  elements.btnSend.disabled = true;
  elements.chatInput.disabled = true;

  appendUserMessage(message, userRole);
  const pendingNode = appendPendingMessage();

  try {
    const res = await fetch(`${API_BASE}/chat`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Accept: "application/json",
      },
      body: JSON.stringify({
        message,
        user_role: userRole,
      }),
    });

    if (!res.ok) {
      throw new Error(await parseErrorDetail(res));
    }

    const data = await res.json();
    pendingNode.remove();
    appendAssistantMessage(data);
  } catch (err) {
    pendingNode.remove();
    appendErrorMessage(`No se pudo completar la consulta: ${err.message}`);
  } finally {
    elements.btnSend.disabled = false;
    elements.chatInput.disabled = false;
    elements.chatInput.focus();
  }
}

/* -----------------------------------------------------------------------------
 * Eventos e inicializacion
 * -------------------------------------------------------------------------- */
elements.btnRefreshHealth.addEventListener("click", checkHealth);
elements.btnRefreshDocs.addEventListener("click", loadDocuments);
elements.uploadForm.addEventListener("submit", handleUpload);
elements.btnReset.addEventListener("click", handleReset);
elements.chatForm.addEventListener("submit", handleChatSubmit);

elements.roleSelect.addEventListener("change", () => {
  elements.activeRoleLabel.textContent = elements.roleSelect.value;
});

elements.btnClearChat.addEventListener("click", () => {
  elements.chatMessages.textContent = "";
});

// Enter-to-submit seguro para IME (Shift+Enter inserta salto de linea)
elements.chatInput.addEventListener("keydown", (event) => {
  if (event.key === "Enter" && !event.shiftKey) {
    event.preventDefault();
    if (event.isComposing || event.keyCode === 229) {
      return;
    }
    elements.chatForm.requestSubmit();
  }
});

document.addEventListener("DOMContentLoaded", () => {
  updateSessionIndicator();
  checkHealth();
  loadDocuments();
});
