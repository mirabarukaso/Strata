const state = {
  page: "chat",
  models: [],
  loaded: "",
  loading: "",
  loadError: "",
  port: 8080,
  chats: [],
  chat: null,
  ui: {},
  attachments: [],
  pendingSkills: [],
  sending: false,
  settingsModel: "",
  modelsKey: "",
  adding: false,
  addError: "",
  backends: [],
  addForm: null,
  chatsKey: "",
  context: null,
  effort: "default",
  thinkingModes: null,
  confirmDelete: null,
  settingsSection: "environment",
  modelSettingsSection: "load",
  statsView: {},
  gaugeDetails: false,
  tools: null,
  skills: [],
  skillOpen: "",
  access: "local",
  editingId: "",
  thinkingOpen: {},
  chatDefaults: null,
};

const $ = (id) => document.getElementById(id);
const CIRC = 2 * Math.PI * 11;
const FONT_SIZES = {
  s: { size: "14px", line: "22px", code: "12px" },
  m: { size: "16px", line: "26px", code: "13px" },
  l: { size: "18px", line: "28px", code: "14px" },
  xl: { size: "20px", line: "32px", code: "16px" },
  xxl: { size: "22px", line: "34px", code: "17px" },
};
const TEXT_EXT = /\.(txt|md|json|csv|py|js|css|html|xml|log|yml|yaml|toml|ini)$/i;

const ICONS = {
  copy: '<svg class="icon" viewBox="0 0 24 24"><rect x="8" y="8" width="11" height="11" rx="2"/><path d="M5 15V6a2 2 0 0 1 2-2h9"/></svg>',
  edit: '<svg class="icon" viewBox="0 0 24 24"><path d="M4 20h4L19 9l-4-4L4 16v4z"/></svg>',
  retry: '<svg class="icon" viewBox="0 0 24 24"><path d="M4 12a8 8 0 1 0 2.3-5.7M4 5v5h5"/></svg>',
  fork: '<svg class="icon" viewBox="0 0 24 24"><circle cx="6" cy="6" r="2"/><circle cx="18" cy="6" r="2"/><circle cx="12" cy="18" r="2"/><path d="M8 7.5 12 16M16 7.5 12 16"/></svg>',
  confirm: '<svg class="icon confirm-icon" viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12.5 10 17.5 19 7.5"/></svg>',
};

async function api(path, options) {
  const res = await fetch(path, options);
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || res.statusText);
  return data;
}

function applyUi(ui, font) {
  state.ui = ui || {};
  const mapped = font || FONT_SIZES[(ui && ui.font_size) || "m"] || FONT_SIZES.m;
  document.documentElement.style.setProperty("--chat-font-size", mapped.size);
  document.documentElement.style.setProperty("--chat-line-height", mapped.line);
  document.documentElement.style.setProperty("--chat-code-font-size", mapped.code);
  const width = Number(ui && ui.max_width);
  document.documentElement.style.setProperty(
    "--chat-content-max-width",
    width < 0 ? "100%" : (width || 760) + "px"
  );
  const current = (ui && ui.font_size) || "m";
  document.querySelectorAll("#font-size [data-font]").forEach((btn) => {
    btn.setAttribute("aria-current", btn.dataset.font === current ? "true" : "false");
  });
}

function chatModel() {
  return state.loaded || "";
}

function settingsModel() {
  return state.settingsModel || state.loaded || (state.models[0] && state.models[0].label) || "";
}

function showPage(page) {
  state.page = page;
  for (const name of ["models", "api", "chat", "skills", "settings", "model-settings"]) {
    $("page-" + name).hidden = name !== page;
  }
  document.querySelectorAll("[data-page]").forEach((btn) => {
    const current = page === "model-settings" ? "models" : page;
    if (btn.dataset.page === current) btn.setAttribute("aria-current", "page");
    else btn.removeAttribute("aria-current");
  });
  if (page === "api") fillApiPage();
  if (page === "skills") fillSkillsPage();
  if (page === "settings") fillSettingsPage();
  if (page === "models") fillAboutBackends();
  if (page === "model-settings") fillModelSettingsPage();
}

function formatContext(value) {
  const n = Number(value);
  if (!n && n !== 0) return "";
  if (n >= 1024 * 1024 && n % (1024 * 1024) === 0) return (n / (1024 * 1024)) + "M";
  if (n >= 1024) return (n / 1024).toFixed(n % 1024 ? 1 : 0) + "K";
  return String(n);
}

function formatTok(value) {
  const n = Number(value);
  if (!n && n !== 0) return "";
  return Math.round(n).toLocaleString();
}

function formatSpeed(value) {
  const n = Number(value);
  if (!n || n <= 0) return "";
  return n >= 100 ? Math.round(n).toLocaleString() : n.toFixed(1);
}

function formatPerfTime(ms) {
  const value = Number(ms);
  if (!value && value !== 0) return "";
  if (value < 0) return "0s";
  const seconds = value / 1000;
  if (seconds < 10) return seconds.toFixed(1) + "s";
  const hours = Math.floor(seconds / 3600);
  const minutes = Math.floor((seconds % 3600) / 60);
  const rest = Math.floor(seconds % 60);
  const parts = [];
  if (hours) parts.push(hours + "h");
  if (minutes) parts.push(minutes + "min");
  parts.push(rest + "s");
  return parts.join(" ");
}

function liveMessageId() {
  const messages = (state.chat && state.chat.messages) || [];
  for (let i = messages.length - 1; i >= 0; i -= 1) {
    if (messages[i].role === "assistant") return messages[i].id;
  }
  return "";
}

function messageTimings(msg) {
  const live = state.context || {};
  const running = Boolean(state.sending || (state.chat && state.chat.running));
  if (running && msg && msg.id === liveMessageId() && live.timings && Object.keys(live.timings).length) {
    return live.timings;
  }
  return (msg && msg.timings) || {};
}

function chatUsage() {
  const messages = (state.chat && state.chat.messages) || [];
  const sum = { prompt_n: 0, cache_n: 0, predicted_n: 0, prompt_ms: 0, predicted_ms: 0 };
  let last = {};
  for (const msg of messages) {
    if (msg.role !== "assistant") continue;
    const timings = messageTimings(msg);
    if (!timings || !Object.keys(timings).length) continue;
    last = timings;
    sum.prompt_n += Number(timings.prompt_n) || 0;
    sum.cache_n += Number(timings.cache_n) || 0;
    sum.predicted_n += Number(timings.predicted_n) || 0;
    sum.prompt_ms += Number(timings.prompt_ms) || 0;
    sum.predicted_ms += Number(timings.predicted_ms) || 0;
  }
  return {
    last,
    cumulativeRead: sum.prompt_n,
    cumulativeCache: sum.cache_n,
    cumulativeOutput: sum.predicted_n,
    averagePrefill: sum.prompt_ms > 0 && sum.prompt_n > 0 ? (sum.prompt_n / sum.prompt_ms) * 1000 : null,
    averageDecode: sum.predicted_ms > 0 && sum.predicted_n > 0 ? (sum.predicted_n / sum.predicted_ms) * 1000 : null,
  };
}

function statsRow(msg) {
  const timings = messageTimings(msg);
  const live = Boolean((state.sending || (state.chat && state.chat.running)) && msg.id === liveMessageId());
  const promptTokens = Number(timings.prompt_n) || 0;
  const promptMs = Number(timings.prompt_ms) || 0;
  const predictedTokens = Number(timings.predicted_n) || 0;
  const predictedMs = Number(timings.predicted_ms) || 0;
  const promptSpeed = Number(timings.prompt_per_second) || (promptTokens && promptMs ? (promptTokens / promptMs) * 1000 : 0);
  const decodeSpeed = Number(timings.predicted_per_second) || (predictedTokens && predictedMs ? (predictedTokens / predictedMs) * 1000 : 0);
  const hasPrompt = promptTokens > 0 && (promptMs > 0 || promptSpeed > 0);
  const hasDecode = predictedTokens > 0 && (predictedMs > 0 || decodeSpeed > 0);
  if (!hasPrompt && !hasDecode && !live) return "";
  let view = state.statsView[msg.id];
  if (!view) view = live && !hasDecode ? "reading" : "generation";
  if (view === "generation" && !hasDecode && hasPrompt) view = "reading";
  const readingBtn = hasPrompt || live
    ? `<button type="button" data-stats="${msg.id}" data-view="reading" aria-current="${view === "reading" ? "true" : "false"}" title="Processing">Read</button>`
    : "";
  const genBtn = `<button type="button" data-stats="${msg.id}" data-view="generation" aria-current="${view === "generation" ? "true" : "false"}" title="Generation" ${live && !hasDecode ? "disabled" : ""}>Gen</button>`;
  let body = "";
  if (view === "reading" && (hasPrompt || live)) {
    const progress = (state.context && state.context.prompt_progress) || {};
    const processed = Math.max(0, Number(progress.processed || 0) - Number(progress.cache || 0));
    const total = Math.max(0, Number(progress.total || 0) - Number(progress.cache || 0));
    const pct = live && total ? Math.round((processed / total) * 100) : null;
    body = [
      pct != null ? `<span>Processing ${pct}%</span>` : "",
      promptTokens ? `<span title="Prefill tokens">${formatTok(promptTokens)} tokens</span>` : "",
      promptMs ? `<span title="Prefill time">${formatPerfTime(promptMs)}</span>` : "",
      promptSpeed ? `<span title="Prefill speed">${Number(promptSpeed).toFixed(2)} tok/s</span>` : "",
    ].join("");
  } else if (hasDecode) {
    body = [
      `<span title="Decoded tokens">${formatTok(predictedTokens)} tokens</span>`,
      predictedMs ? `<span title="Decode time">${formatPerfTime(predictedMs)}</span>` : "",
      decodeSpeed ? `<span title="Decode speed">${Number(decodeSpeed).toFixed(2)} tok/s</span>` : "",
    ].join("");
  } else if (live) {
    body = "<span>Waiting for tokens...</span>";
  }
  if (!body) return "";
  return `<div class="msg-stats"><div class="msg-stats-switch">${readingBtn}${genBtn}</div><div class="msg-stats-body">${body}</div></div>`;
}

function liveStatsText() {
  const ctx = state.context || {};
  const live = ctx.live || {};
  const progress = ctx.prompt_progress || {};
  const parts = [];
  if (live.state === "reading" && progress.total) {
    const processed = Math.max(0, Number(progress.processed || 0) - Number(progress.cache || 0));
    const total = Math.max(0, Number(progress.total || 0) - Number(progress.cache || 0));
    if (total) parts.push("Processing " + Math.round((processed / total) * 100) + "%");
  }
  if (ctx.total) parts.push("Context: " + (ctx.used || 0) + "/" + ctx.total);
  if (live.generated) {
    const maxOut = Number(live.max_tokens);
    parts.push(maxOut > 0 ? "Output: " + live.generated + "/" + maxOut : "Output: " + live.generated);
  }
  const speed = live.state === "reading" ? live.prefill_tok_s_mean : (live.tok_s || live.tok_s_mean);
  if (speed) parts.push(Number(speed).toFixed(1) + " tok/s");
  return parts.join(" · ");
}

function canSend() {
  return Boolean(($("composer").value || "").trim() || state.attachments.length || state.pendingSkills.length) && !state.sending && Boolean(state.loaded);
}

function syncSend() {
  $("send-btn").disabled = !canSend();
  $("send-btn").hidden = state.sending || Boolean(state.chat && state.chat.running);
  $("stop-btn").hidden = !state.sending && !(state.chat && state.chat.running);
}

function renderModelsPage() {
  const query = ($("model-find").value || "").toLowerCase();
  const key = JSON.stringify({
    query,
    loaded: state.loaded,
    loading: state.loading,
    error: state.loadError,
    adding: state.adding,
    addError: state.addError,
    models: state.models.map((item) => [item.label, item.decode_tok_s, item.loaded, item.context, item.vision, item.program, item.launcher]),
  });
  if (key === state.modelsKey) return;
  state.modelsKey = key;
  const rows = state.models
    .filter((item) => !query || (item.name + " " + item.file + " " + item.label).toLowerCase().includes(query))
    .sort((a, b) => Number(b.loaded) - Number(a.loaded) || a.name.localeCompare(b.name));
  $("model-count").textContent = String(state.models.length);
  const loaded = state.models.find((item) => item.label === state.loaded);
  if (state.adding) $("model-summary").textContent = "Adding a model…";
  else if (state.addError) $("model-summary").textContent = state.addError;
  else if (state.loading) $("model-summary").textContent = "Loading " + state.loading + "…";
  else if (state.loadError) $("model-summary").textContent = state.loadError;
  else if (loaded) $("model-summary").textContent = loaded.name + " is loaded. Chat and the API use this model.";
  else $("model-summary").textContent = state.models.length ? "No model is loaded. Load one to start Chat or the API." : "No generated model in this folder yet.";
  $("model-list").innerHTML = rows
    .map((item) => {
      const loading = state.loading === item.label;
      const ready = item.loaded;
      const status = loading
        ? '<span class="status loading"><i></i>Loading</span>'
        : ready
          ? '<span class="status ready"><i></i>Loaded</span>'
          : '<span class="status">Ready to load</span>';
      const action = ready
        ? `<button type="button" class="btn" data-stop="${item.label}">Stop</button>`
        : `<button type="button" class="btn primary" data-load="${item.label}" ${state.loading ? "disabled" : ""}>Load</button>`;
      const ctx = formatContext(item.context);
      const speed = formatSpeed(item.decode_tok_s);
      const speedHtml = speed ? `<span class="model-speed">${speed} tok/s</span>` : `<span class="model-speed"></span>`;
      return `<div class="model-row">
        <div>
          <div class="model-name">${escapeText(item.name)}</div>
          <div class="model-file">${escapeText(item.file)}${ctx ? " · " + ctx : ""}${item.vision ? " · vision" : ""}${item.program ? " · " + escapeText(item.program) : ""}</div>
        </div>
        ${speedHtml}
        ${status}
        <div class="model-actions">
          ${action}
          <button type="button" class="btn" data-model-settings="${item.label}">Setting</button>
          <button type="button" class="btn" data-model-del="${item.label}" title="Delete">Delete</button>
        </div>
      </div>`;
    })
    .join("");
}

function renderLoadedModel() {
  const loaded = state.models.find((item) => item.label === state.loaded);
  if (state.loading) {
    $("model-status").textContent = "Loading " + state.loading + "…";
    $("loaded-model").textContent = "Loading…";
  } else if (loaded) {
    $("model-status").textContent = loaded.name + " loaded";
    $("loaded-model").textContent = loaded.name;
  } else {
    $("model-status").textContent = "No model loaded";
    $("loaded-model").textContent = "No model loaded";
  }
  renderChatSkills();
}

function chatSkillIds() {
  return new Set(((state.chat && state.chat.skills) || []).map(String));
}

function activeChatSkills() {
  const extra = chatSkillIds();
  return (state.skills || []).filter((item) => item.enabled || extra.has(item.id));
}

function skillIsActive(skillId) {
  const item = (state.skills || []).find((row) => row.id === skillId);
  if (item && item.enabled) return true;
  return chatSkillIds().has(skillId) || state.pendingSkills.some((row) => row.id === skillId);
}

function renderChatSkills() {
  const box = $("chat-skills");
  if (!box) return;
  const on = activeChatSkills();
  box.hidden = !on.length;
  box.innerHTML = on
    .map((item) => `<button type="button" class="chat-skill" data-open-skills title="${escapeText(item.description || item.name)}">${escapeText(item.name)}</button>`)
    .join("");
}

function pendingSkillHtml(item) {
  const name = escapeText(item.name || item.id || "Skill");
  return `<span class="pending-skill">${name}<button type="button" class="att-remove" data-skill-pending-remove="${escapeText(item.id)}" title="Remove" aria-label="Remove">×</button></span>`;
}

function availableChatSkills() {
  return (state.skills || []).filter((item) => !skillIsActive(item.id));
}

function renderChats() {
  const box = $("chat-list");
  const current = state.chat && state.chat.id;
  const key = JSON.stringify({ chats: state.chats, current });
  if (key === state.chatsKey) return;
  state.chatsKey = key;
  if (!state.chats.length) {
    box.innerHTML = '<p class="quiet" style="padding:16px 8px;text-align:center">No chats yet.</p>';
    return;
  }
  box.innerHTML = state.chats
    .map((chat) => {
      const current = state.chat && state.chat.id === chat.id ? "true" : "false";
      return `<div class="chat-list-row" data-id="${chat.id}" data-current="${current}"><button type="button" class="chat-list-title">${escapeText(chat.title)}</button><button type="button" class="chat-list-more" data-del="${chat.id}" title="Delete">x</button></div>`;
    })
    .join("");
}

function escapeText(text) {
  return String(text || "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function actionBtn(kind, id, title) {
  return `<button type="button" data-${kind}="${id}" title="${title}" aria-label="${title}">${ICONS[kind]}</button>`;
}

function attachmentHtml(item, removable) {
  const url = item.url || (item.id ? "/api/attachments/" + item.id : "");
  const name = escapeText(item.name || "file");
  const preview = url
    ? ` data-preview-id="${escapeText(item.id || "")}" data-preview-kind="${escapeText(item.kind || "file")}" data-preview-name="${name}" data-preview-url="${escapeText(url)}"`
    : "";
  const remove = removable && item.id
    ? `<button type="button" class="att-remove" data-att-remove="${escapeText(item.id)}" title="Remove" aria-label="Remove">×</button>`
    : "";
  if (item.kind === "image" && url) {
    return `<figure class="att-card"${preview}>${remove}<img src="${escapeText(url)}" alt="${name}"><figcaption class="att-name">${name}</figcaption></figure>`;
  }
  if (url && TEXT_EXT.test(item.name || "")) {
    return `<div class="att-card" data-text-url="${escapeText(url)}"${preview}>${remove}<div class="att-name">${name}</div><pre class="quiet">Loading…</pre></div>`;
  }
  if (url) {
    return `<div class="att-card"${preview}>${remove}<div class="att-name">${name}</div></div>`;
  }
  return `<span class="chip">${name}</span>`;
}

function previewItem(el) {
  return {
    id: el.dataset.previewId || "",
    kind: el.dataset.previewKind || "file",
    name: el.dataset.previewName || "file",
    url: el.dataset.previewUrl || "",
  };
}

async function openPreview(item) {
  const layer = $("preview-layer");
  const body = $("preview-body");
  layer.hidden = false;
  if (item.kind === "image" && item.url) {
    body.innerHTML = `<img src="${escapeText(item.url)}" alt="${escapeText(item.name || "image")}">`;
    return;
  }
  body.innerHTML = `<pre>Loading…</pre>`;
  try {
    const text = await fetch(item.url).then((res) => res.text());
    const looksText = TEXT_EXT.test(item.name || "") || /^[\t\r\n\x20-\x7e\u00a0-\uffff]*$/.test(text.slice(0, 2000));
    body.innerHTML = looksText
      ? `<pre>${escapeText(text.length > 200000 ? text.slice(0, 200000) + "\n…" : text)}</pre>`
      : `<pre>${escapeText(item.name || "file")}\nThis file cannot be previewed as text.</pre>`;
  } catch (err) {
    body.innerHTML = `<pre>Could not read this file.</pre>`;
  }
}

function closePreview() {
  $("preview-layer").hidden = true;
  $("preview-body").innerHTML = "";
}

async function removePendingAttachment(fileId) {
  state.attachments = state.attachments.filter((item) => item.id !== fileId);
  renderAttach();
  try {
    await api("/api/attachments/" + fileId, { method: "DELETE" });
  } catch (err) {
    /* the composer no longer holds this file */
  }
}

async function fillTextAttachments(root) {
  const cards = (root || document).querySelectorAll("[data-text-url]");
  for (const card of cards) {
    if (card.dataset.filled === card.dataset.textUrl) continue;
    const pre = card.querySelector("pre");
    try {
      const text = await fetch(card.dataset.textUrl).then((res) => res.text());
      pre.textContent = text.length > 8000 ? text.slice(0, 8000) + "\n…" : text;
      card.dataset.filled = card.dataset.textUrl;
    } catch (err) {
      pre.textContent = "Could not read this file.";
    }
  }
}

function transcriptNearBottom(box) {
  return box.scrollHeight - box.scrollTop - box.clientHeight < 96;
}

function thinkingHtml(msg) {
  if (!msg.thinking) return "";
  const open = state.thinkingOpen[msg.id] ? " open" : "";
  return `<details class="thinking" data-think="${escapeText(msg.id)}"${open}><summary>Thinking</summary><div class="thinking-body">${escapeText(msg.thinking)}</div></details>`;
}

function userBodyHtml(msg) {
  if (state.editingId === msg.id) {
    return `<div class="chat-edit"><textarea data-edit-box="${escapeText(msg.id)}" rows="3">${escapeText(msg.content || "")}</textarea><div class="chat-edit-actions"><button type="button" class="btn" data-edit-cancel="${escapeText(msg.id)}">Cancel</button><button type="button" class="btn primary" data-edit-save="${escapeText(msg.id)}">Save</button></div></div>`;
  }
  return `<div class="chat-user-text">${escapeText(msg.content || "").replace(/\n/g, "<br>")}</div>`;
}

function messageHtml(msg) {
  const when = msg.created ? new Date(msg.created * 1000).toLocaleString() : "";
  const branch = msg.branch
    ? `<button data-branch="${msg.id}" data-dir="-1">&lt;</button> ${msg.branch.index + 1}/${msg.branch.siblings.length} <button data-branch="${msg.id}" data-dir="1">&gt;</button>`
    : "";
  const body =
    msg.role === "assistant"
      ? thinkingHtml(msg) + `<div class="chat-prose">${renderMarkdown(msg.content || "")}</div>`
      : userBodyHtml(msg);
  const atts = (msg.attachments || []).map((item) => attachmentHtml(item, false)).join("");
  const actions =
    msg.role === "user"
      ? actionBtn("copy", msg.id, "Copy") + actionBtn("edit", msg.id, "Edit") + actionBtn("fork", msg.id, "Fork") + branch
      : actionBtn("copy", msg.id, "Copy") + actionBtn("retry", msg.id, "Regenerate") + actionBtn("fork", msg.id, "Fork") + branch;
  const stats = msg.role === "assistant" ? statsRow(msg) : "";
  const bubble = msg.role === "user"
    ? `${atts ? `<div class="msg-atts">${atts}</div>` : ""}${body}`
    : `${body}${atts ? `<div class="msg-atts">${atts}</div>` : ""}`;
  return `<article class="msg ${msg.role}" data-id="${msg.id}"><div class="bubble">${bubble}</div><div class="meta"><span>${when}</span><span>${escapeText(msg.model || "")}</span>${stats}<span class="actions">${actions}</span></div></article>`;
}

function paintLiveMessage(msg) {
  const box = $("transcript");
  const article = box.querySelector(`.msg[data-id="${msg.id}"]`);
  if (!article) {
    renderChat();
    return;
  }
  const stick = transcriptNearBottom(box);
  const bubble = article.querySelector(".bubble");
  let think = bubble.querySelector("details.thinking");
  if (msg.thinking) {
    if (!think) {
      bubble.insertAdjacentHTML("afterbegin", thinkingHtml(msg));
    } else {
      const body = think.querySelector(".thinking-body");
      if (body && body.textContent !== msg.thinking) body.textContent = msg.thinking;
    }
  }
  let prose = bubble.querySelector(".chat-prose");
  if (!prose) {
    bubble.insertAdjacentHTML("beforeend", '<div class="chat-prose"></div>');
    prose = bubble.querySelector(".chat-prose");
  }
  const html = renderMarkdown(msg.content || "");
  if (prose.innerHTML !== html) prose.innerHTML = html;
  const meta = article.querySelector(".meta");
  const stats = meta.querySelector(".msg-stats");
  const row = statsRow(msg);
  if (stats && row) stats.outerHTML = row;
  else if (!stats && row) meta.querySelector(".actions").insertAdjacentHTML("beforebegin", row);
  if (stick) box.scrollTop = box.scrollHeight;
}

function renderChat(forceBottom) {
  const chat = state.chat;
  $("chat-title").textContent = chat ? chat.title : "New chat";
  const box = $("transcript");
  if (!chat) {
    box.innerHTML = '<p class="quiet">Load a model, start a chat, then send a message.</p>';
    syncSend();
    return;
  }
  const stick = forceBottom || transcriptNearBottom(box) || !box.childElementCount;
  box.innerHTML = (chat.messages || []).map(messageHtml).join("");
  if (stick) box.scrollTop = box.scrollHeight;
  fillTextAttachments(box);
  if (state.editingId) {
    const area = box.querySelector(`[data-edit-box="${state.editingId}"]`);
    if (area) {
      area.focus();
      area.setSelectionRange(area.value.length, area.value.length);
    }
  }
  renderChatSkills();
  syncSend();
}

function renderAttach() {
  $("attach-row").innerHTML = state.attachments.map((item) => attachmentHtml(item, true)).join("")
    + state.pendingSkills.map((item) => pendingSkillHtml(item)).join("");
  fillTextAttachments($("attach-row"));
  syncSend();
}

function colorLevel(percent) {
  if (percent == null) return "neutral";
  if (percent >= 95) return "critical";
  if (percent >= 80) return "warning";
  return "ok";
}

function renderGauge() {
  const ctx = state.context || {};
  const total = Number(ctx.total) || 0;
  const used = Number(ctx.used) || 0;
  const percent = total ? Math.min(100, (used / total) * 100) : null;
  const level = colorLevel(percent);
  const loading = Boolean(state.loading);
  const arc = $("gauge-arc");
  arc.style.strokeDasharray = String(CIRC);
  arc.style.strokeDashoffset = String(
    loading ? CIRC * 0.75 : percent == null ? CIRC : CIRC * (1 - percent / 100)
  );
  $("gauge").dataset.level = level === "ok" || level === "neutral" ? "" : level;
  $("gauge").dataset.loading = loading ? "true" : "false";
  $("gauge").dataset.hasContext = total ? "true" : "false";
  $("gauge").title = total ? `Context ${used} / ${total}` : "Context usage";
  $("gauge-usage").textContent = total ? `${formatContext(used) || String(used)} / ${formatContext(total) || String(total)}` : "–";
  $("gauge-meta").innerHTML = percent == null
    ? "<span>No context info available</span>"
    : `<span><span class="${level === "warning" || level === "critical" ? "hot" : ""}">${percent.toFixed(1)}%</span> used</span><span><span class="${level === "warning" || level === "critical" ? "hot" : ""}">${formatContext(Math.max(0, total - used)) || String(Math.max(0, total - used))}</span> remaining</span>`;
  $("gauge-fill").style.width = (percent || 0) + "%";
  $("gauge-bar").dataset.level = level === "ok" ? "" : level;
  $("gauge-bar").hidden = percent == null;
  $("gauge-meta").dataset.level = level === "ok" ? "" : level;
  const usage = chatUsage();
  const live = ctx.live || {};
  const liveText = liveStatsText();
  $("live-stats").hidden = !((state.sending || ctx.processing) && liveText);
  $("live-stats").textContent = liveText;
  $("gauge-live").hidden = !liveText || !(state.sending || ctx.processing);
  $("gauge-live").textContent = liveText;
  const speeds = [];
  const prefill = usage.averagePrefill || (live.state === "reading" ? live.prefill_tok_s_mean : null) || (ctx.timings && ctx.timings.prompt_per_second);
  const decode = usage.averageDecode || live.tok_s_mean || live.tok_s || (ctx.timings && ctx.timings.predicted_per_second);
  if (prefill) speeds.push(`<div class="gauge-speed"><span>Average prefill speed</span><span class="mono">${formatSpeed(prefill)} tok/s</span></div>`);
  if (decode) speeds.push(`<div class="gauge-speed"><span>Average decode speed</span><span class="mono">${formatSpeed(decode)} tok/s</span></div>`);
  $("gauge-speeds").hidden = !speeds.length;
  $("gauge-speeds").innerHTML = speeds.join("");
  const last = usage.last || {};
  const currentRead = (Number(last.prompt_n) || 0) + (Number(last.cache_n) || 0) || Number(live.prompt_tokens) || 0;
  const currentFresh = Number(last.prompt_n) || Math.max(0, currentRead - (Number(live.reused) || 0));
  const currentCache = Number(last.cache_n) || Number(live.reused) || 0;
  const currentOutput = Number(last.predicted_n) || Number(live.generated) || 0;
  const details = [];
  if (usage.cumulativeRead || usage.cumulativeOutput) {
    details.push('<div class="gauge-block"><div class="gauge-label">Across all turns</div>');
    if (usage.cumulativeRead) {
      details.push(`<div class="gauge-row"><span>Prefill tokens${usage.cumulativeCache ? `<small>${formatTok(usage.cumulativeCache)} reused from KV cache</small>` : ""}</span><span class="mono">${formatTok(usage.cumulativeRead)} tok</span></div>`);
    }
    if (usage.cumulativeOutput) {
      details.push(`<div class="gauge-row"><span>Decode tokens</span><span class="mono">${formatTok(usage.cumulativeOutput)} tok</span></div>`);
    }
    details.push("</div>");
  }
  if (currentRead || currentOutput) {
    details.push('<div class="gauge-block"><div class="gauge-label">This turn · KV cache</div>');
    if (currentRead) {
      details.push(`<div class="gauge-row"><span>Prefill${currentCache ? `<small>${formatTok(currentFresh)} fresh + ${formatTok(currentCache)} cached</small>` : ""}</span><span class="mono">${formatTok(currentRead)} tok</span></div>`);
    }
    if (currentOutput) {
      details.push(`<div class="gauge-row"><span>Decode</span><span class="mono">${formatTok(currentOutput)} tok</span></div>`);
    }
    details.push(`<div class="gauge-row"><span>KV cache total</span><span class="mono">${formatTok(currentRead + currentOutput)} tok</span></div></div>`);
  }
  $("gauge-more").hidden = !details.length;
  $("gauge-more").textContent = state.gaugeDetails ? "Hide token usage details" : "Token usage details";
  $("gauge-details").hidden = !state.gaugeDetails || !details.length;
  $("gauge-details").innerHTML = details.join("");
}

async function refreshContext() {
  try {
    const model = chatModel();
    state.context = await api("/api/context" + (model ? "?model=" + encodeURIComponent(model) : ""));
  } catch (err) {
    state.context = { total: null, used: 0 };
  }
  renderGauge();
  if (state.sending || (state.chat && state.chat.running)) {
    const id = liveMessageId();
    const msg = ((state.chat && state.chat.messages) || []).find((item) => item.id === id);
    if (msg && state.context && state.context.timings) msg.timings = state.context.timings;
    if (msg) paintLiveMessage(msg);
  }
}

function thinkingLabel(level) {
  return (level && level.label) || "";
}

function renderThinkingChoices(modes, current) {
  const levels = (modes && modes.levels && modes.levels.length)
    ? modes.levels
    : [
        { id: "default", label: "Default" },
        { id: "low", label: "Low" },
        { id: "medium", label: "Med" },
        { id: "high", label: "High" },
        { id: "xhigh", label: "XHigh" },
      ];
  const effort = current || "default";
  $("reason-menu").innerHTML = levels
    .map((level) => `<button type="button" data-effort="${escapeText(level.id)}">${escapeText(thinkingLabel(level))}</button>`)
    .join("");
  $("ms-effort").innerHTML = levels
    .map((level) => `<option value="${escapeText(level.id)}">${escapeText(thinkingLabel(level))}</option>`)
    .join("");
  if (![...$("ms-effort").options].some((opt) => opt.value === effort)) {
    $("ms-effort").insertAdjacentHTML("beforeend", `<option value="${escapeText(effort)}">${escapeText(effort)}</option>`);
  }
  $("ms-effort").value = effort;
  const picked = levels.find((level) => level.id === effort);
  $("reason-label").textContent = !effort || effort === "default" ? "" : thinkingLabel(picked) || effort;
  $("reason-menu").querySelectorAll("[data-effort]").forEach((btn) => {
    btn.setAttribute("aria-current", btn.dataset.effort === effort ? "true" : "false");
  });
}

async function refreshEffort() {
  const label = chatModel() || settingsModel();
  if (!label) {
    state.effort = "default";
    state.thinkingModes = null;
    $("reason-label").textContent = "";
    return;
  }
  try {
    const defaults = await api("/api/defaults/" + label);
    state.effort = defaults.reasoning_effort || "default";
    state.thinkingModes = await api("/api/thinking-modes/" + label);
  } catch (err) {
    state.effort = "default";
    state.thinkingModes = null;
  }
  renderThinkingChoices(state.thinkingModes, state.effort);
}

function clearConfirmDelete() {
  const pending = state.confirmDelete;
  if (!pending) return;
  if (pending.timer) clearTimeout(pending.timer);
  if (pending.button && pending.button.isConnected) {
    pending.button.innerHTML = pending.idle;
    pending.button.classList.remove("confirm-del");
    if (pending.title) pending.button.title = pending.title;
    else pending.button.removeAttribute("title");
    if (pending.label) pending.button.setAttribute("aria-label", pending.label);
    else pending.button.removeAttribute("aria-label");
  }
  state.confirmDelete = null;
}

function armConfirmDelete(button, key) {
  if (state.confirmDelete && state.confirmDelete.key === key) {
    clearConfirmDelete();
    return true;
  }
  clearConfirmDelete();
  const title = button.title || "";
  const label = button.getAttribute("aria-label") || "";
  const idle = button.innerHTML;
  button.innerHTML = ICONS.confirm;
  button.classList.add("confirm-del");
  button.title = "Confirm delete";
  button.setAttribute("aria-label", "Confirm delete");
  state.confirmDelete = {
    key,
    button,
    idle,
    title,
    label,
    timer: setTimeout(clearConfirmDelete, 3000),
  };
  return false;
}

async function refresh() {
  const data = await api("/api/state");
  state.models = data.models || [];
  state.loaded = data.loaded || "";
  state.loading = data.loading || "";
  state.loadError = data.load_error || "";
  state.adding = Boolean(data.adding);
  state.addError = data.add_error || "";
  state.backends = (data.backends && data.backends.backends) || [];
  state.port = data.port || state.port;
  state.access = data.access || (data.ui && data.ui.access) || "local";
  state.chats = data.chats || [];
  if (data.skills) state.skills = data.skills.skills || data.skills || [];
  if (!state.settingsModel) state.settingsModel = state.loaded || (state.models[0] && state.models[0].label) || "";
  applyUi(data.ui, data.font);
  renderModelsPage();
  fillAboutBackends();
  renderLoadedModel();
  renderChats();
  renderSkillCount();
  if (state.page === "api") fillApiPage();
  await refreshContext();
}

async function openChat(id) {
  const previous = state.chat && state.chat.id;
  if (previous && previous !== id) {
    state.pendingSkills = [];
    renderAttach();
  }
  state.chat = await api("/api/chats/" + id);
  await api("/api/ui", { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ last_chat: id }) });
  showPage("chat");
  renderChats();
  renderChat(true);
}

async function newChat() {
  const chat = await api("/api/chats", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ model: chatModel() }),
  });
  await refresh();
  await openChat(chat.id);
}

async function loadModel(label) {
  if (!label) return;
  state.loading = label;
  renderModelsPage();
  renderLoadedModel();
  renderGauge();
  try {
    await api("/api/load", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ label }),
    });
  } catch (err) {
    alert(err.message);
  }
  await refresh();
  await refreshEffort();
}

async function stopModel() {
  await api("/api/unload", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" });
  await refresh();
}

async function readSse(res, onEvent) {
  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buf = "";
  let eventName = "message";
  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buf += decoder.decode(value, { stream: true });
    const parts = buf.split("\n");
    buf = parts.pop();
    for (const line of parts) {
      if (!line) {
        eventName = "message";
        continue;
      }
      if (line.startsWith("event:")) eventName = line.slice(6).trim();
      if (line.startsWith("data:")) {
        const payload = JSON.parse(line.slice(5).trim() || "{}");
        onEvent(eventName, payload);
      }
    }
  }
}

async function streamChat(path, body) {
  const res = await fetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json", Accept: "text/event-stream" },
    body: JSON.stringify({ ...body, stream: true }),
  });
  if (!res.ok) {
    const data = await res.json().catch(() => ({}));
    throw new Error(data.error || res.statusText);
  }
  let failed = "";
  await readSse(res, (event, payload) => {
    if (event === "snapshot" || event === "done") {
      state.chat = payload;
      renderChat(event === "snapshot");
    }
    if (event === "delta" && state.chat) {
      const msg = (state.chat.messages || []).find((item) => item.id === payload.id);
      if (msg) {
        msg.content = payload.content || "";
        msg.thinking = payload.thinking || "";
        if (payload.timings) msg.timings = payload.timings;
        paintLiveMessage(msg);
      }
    }
    if (event === "error") failed = payload.error || "stream failed";
  });
  if (failed) throw new Error(failed);
}

async function send() {
  let text = $("composer").value;
  if (!text.trim() && !state.attachments.length && !state.pendingSkills.length) return;
  if (!state.loaded) {
    alert("Load a model first.");
    showPage("models");
    return;
  }
  const pendingSkills = state.pendingSkills.slice();
  if (!text.trim() && !state.attachments.length && pendingSkills.length) {
    text = pendingSkills.map((item) => item.name || item.id).join(", ");
  }
  if (!state.chat) await newChat();
  state.sending = true;
  syncSend();
  try {
    $("composer").value = "";
    const pending = state.attachments;
    state.attachments = [];
    state.pendingSkills = [];
    renderAttach();
    await streamChat("/api/chats/" + state.chat.id + "/send", {
      text,
      attachments: pending,
      skills: pendingSkills.map((item) => item.id),
      model: chatModel(),
    });
    await refresh();
    renderChatSkills();
  } catch (err) {
    alert(err.message);
  } finally {
    state.sending = false;
    syncSend();
  }
}

function fillKvChoices(load) {
  const select = $("ms-kv");
  const current = (load && load.kv) || "";
  const choices = (load && load.kv_choices && load.kv_choices.length) ? load.kv_choices : ["", "int8", "fp16", "auto"];
  select.innerHTML = choices
    .map((item) => `<option value="${escapeText(item)}">${item ? escapeText(item) : "default"}</option>`)
    .join("");
  select.value = choices.includes(current) ? current : "";
}

function markLoadField(id, on) {
  const field = $(id);
  field.dataset.unavailable = on ? "0" : "1";
  field.hidden = !on;
}

function fillModelSettings(defaults, load) {
  $("ms-system").value = defaults.system_prompt || "";
  $("ms-budget").value = defaults.reasoning_budget_tokens ?? "";
  $("ms-effort").value = defaults.reasoning_effort || "default";
  const sampling = defaults.sampling || {};
  $("ms-temp").value = sampling.temperature ?? "";
  $("ms-top-p").value = sampling.top_p ?? "";
  $("ms-top-k").value = sampling.top_k ?? "";
  $("ms-min-p").value = sampling.min_p ?? "";
  $("ms-repeat").value = sampling.repetition_penalty ?? "";
  $("ms-repeat-n").value = sampling.penalty_last_n ?? "";
  $("ms-presence").value = sampling.presence_penalty ?? "";
  $("ms-frequency").value = sampling.frequency_penalty ?? "";
  $("ms-max").value = defaults.max_output_tokens ?? "";
  $("ms-seed").value = sampling.seed ?? "";
  $("ms-stop").value = (sampling.stop || []).join("\n");
  const fields = (load && load.fields) || ["context", "kv", "prefill", "mmproj", "vision", "mtp", "spec", "chat_template"];
  $("ms-launcher").textContent = load && load.launcher
    ? (load.program || "engine") + " · " + load.launcher
    : "The engine program this model starts.";
  markLoadField("ms-kv-field", fields.includes("kv"));
  markLoadField("ms-prefill-field", fields.includes("prefill"));
  markLoadField("ms-mmproj-field", fields.includes("mmproj"));
  markLoadField("ms-mmproj-path-field", fields.includes("mmproj"));
  markLoadField("ms-vision-field", fields.includes("vision"));
  markLoadField("ms-template-field", fields.includes("chat_template"));
  $("ms-template").value = (load && load.chat_template) || "";
  fillKvChoices(load);
  $("ms-context").value = load && load.context ? formatContext(load.context) : "";
  $("ms-prefill").value = (load && load.prefill) || "";
  $("ms-mmproj-on").checked = Boolean(load && load.load_mmproj);
  $("ms-mmproj").value = (load && load.mmproj) || "";
  $("ms-vision").value = (load && load.vision) || "off";
  const showMtp = Boolean(load && (load.has_mtp || fields.includes("mtp")));
  markLoadField("ms-mtp-field", showMtp);
  markLoadField("ms-spec-field", showMtp && fields.includes("spec"));
  $("ms-mtp").value = (load && load.mtp) || "auto";
  $("ms-spec").value = (load && load.spec) ?? "";
  const style = (load && load.vision_style) || "reader";
  if (style === "mmproj") $("ms-mmproj-help").textContent = "This launcher reads pictures itself with the mmproj file.";
  else if (style === "file") $("ms-mmproj-help").textContent = "This launcher takes the picture file as --vision.";
  else $("ms-mmproj-help").textContent = "Pictures need strata-vision and an mmproj file.";
}

async function fillModelSettingsPage() {
  const label = settingsModel();
  const model = state.models.find((item) => item.label === label);
  $("model-settings-title").textContent = model ? model.name + " Setting" : "Setting";
  if (!label) return;
  $("model-settings-note").textContent = "";
  const data = await api("/api/model-settings/" + label);
  fillModelSettings(data.chat || {}, data.load || {});
  renderThinkingChoices(data.thinking || state.thinkingModes, (data.chat && data.chat.reasoning_effort) || "default");
  showModelSettingsSection(state.modelSettingsSection);
}

function fillApiPage() {
  $("api-base").textContent = `http://127.0.0.1:${state.port}/inference/v1`;
  const on = Boolean(state.ui && state.ui.api_key_on);
  $("api-key-on").checked = on;
  $("api-key-box").hidden = !on;
  $("api-key-value").textContent = (state.ui && state.ui.api_key) || "";
}

function fillEnvSettings() {
  $("set-width").value = (state.ui && state.ui.max_width) ?? 760;
  $("set-port").value = (state.ui && state.ui.port) || state.port || 8080;
  $("set-access").value = (state.ui && state.ui.access) || state.access || "local";
}

function fillAboutBackends() {
  const box = $("about-backends");
  if (!box) return;
  const rows = state.backends || [];
  if (!rows.length) {
    box.innerHTML = '<p class="quiet">No staged backend in this output folder.</p>';
    return;
  }
  box.innerHTML = rows
    .map((item) => {
      const status = item.ok ? escapeText(item.version || "version unknown") : escapeText(item.error || "check failed");
      const meta = [item.program, item.backend, item.cuda_arch ? "arch " + item.cuda_arch : "", item.geometry]
        .filter(Boolean)
        .join(" · ");
      return `<div class="backend-row">
        <div class="backend-name">${escapeText(item.core || "")}</div>
        <div class="backend-meta">${escapeText(meta)}</div>
        <div class="backend-meta">${status}</div>
      </div>`;
    })
    .join("");
}

async function fillSettingsPage() {
  fillEnvSettings();
  fillAboutBackends();
  await fillToolsPage();
  showSettingsSection(state.settingsSection);
}

function fillSelect(id, values, current) {
  const el = $(id);
  el.innerHTML = (values || [])
    .map((value) => `<option value="${escapeText(value)}">${escapeText(value || "default")}</option>`)
    .join("");
  if (current != null) el.value = current;
}

function currentAddCore() {
  return (state.addForm && state.addForm.cores || []).find((item) => item.core === $("add-core").value) || null;
}

function applyAddCore(core) {
  const item = (state.addForm.cores || []).find((row) => row.core === core) || state.addForm.cores[0];
  if (!item) return;
  $("add-core").value = item.core;
  const fields = new Set(item.fields || []);
  $("add-kv-field").hidden = !fields.has("kv");
  $("add-effort-field").hidden = !fields.has("effort");
  $("add-vision-field").hidden = !fields.has("vision");
  $("add-mtp-field").hidden = !fields.has("mtp");
  fillSelect("add-kv", (item.choices && item.choices.kv) || [""], item.defaults.kv || "");
  fillSelect("add-effort", (item.choices && item.choices.effort) || [""], item.defaults.effort || "");
  fillSelect("add-vision", (item.choices && item.choices.vision) || ["off"], item.defaults.vision || "off");
  fillSelect("add-mtp", (item.choices && item.choices.mtp) || ["auto"], item.defaults.mtp || "auto");
  if (!$("add-context").value) $("add-context").value = item.defaults.context || "";
  $("add-arch").value = item.cuda_arch || item.defaults.cuda_arch || $("add-arch").value || "75";
}

async function openAddModel() {
  const form = await api("/api/model-form");
  state.addForm = form;
  if (!(form.cores || []).length) {
    $("add-note").textContent = "No staged model backend in this output folder.";
    $("model-add-panel").hidden = false;
    return;
  }
  $("add-core").innerHTML = form.cores
    .map((item) => `<option value="${escapeText(item.core)}">${escapeText(item.title || item.core)}</option>`)
    .join("");
  $("add-model").value = "";
  $("add-label").value = "";
  $("add-mmproj").value = "";
  $("add-template").value = "";
  $("add-context").value = "";
  $("add-note").textContent = form.note || "";
  $("add-core-note").textContent = "";
  applyAddCore(form.core || form.cores[0].core);
  $("model-add-panel").hidden = false;
}

async function detectAddModel() {
  const model = ($("add-model").value || "").trim();
  if (!model) return;
  const form = await api("/api/model-form?model=" + encodeURIComponent(model) + "&core=" + encodeURIComponent($("add-core").value || ""));
  state.addForm = form;
  if (form.core) applyAddCore(form.core);
  $("add-core-note").textContent = (form.detected && form.detected.note) || form.note || "";
  if (form.cuda_arch) $("add-arch").value = form.cuda_arch;
}

async function submitAddModel() {
  $("add-note").textContent = "Adding…";
  $("add-submit").disabled = true;
  try {
    await api("/api/models", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        core: $("add-core").value,
        model: $("add-model").value,
        label: $("add-label").value,
        context: $("add-context").value,
        kv: $("add-kv").value,
        effort: $("add-effort").value,
        mmproj: $("add-mmproj").value,
        chat_template: $("add-template").value,
        vision: $("add-vision").value,
        mtp: $("add-mtp").value,
        cuda_arch: $("add-arch").value,
      }),
    });
    for (let i = 0; i < 600; i += 1) {
      await refresh();
      if (!state.adding) break;
      await new Promise((resolve) => setTimeout(resolve, 500));
    }
    if (state.addError) {
      $("add-note").textContent = state.addError;
      return;
    }
    $("model-add-panel").hidden = true;
    $("add-note").textContent = "";
  } catch (err) {
    $("add-note").textContent = err.message;
  } finally {
    $("add-submit").disabled = false;
  }
}

function filterSection(navId, pageId, emptyId, section, query) {
  document.querySelectorAll("#" + navId + " [data-section]").forEach((btn) => {
    if (!query && btn.dataset.section === section) btn.setAttribute("aria-current", "page");
    else btn.removeAttribute("aria-current");
  });
  let shown = 0;
  document.querySelectorAll("#" + pageId + " .settings-section").forEach((block) => {
    const matchSection = query || block.dataset.section === section;
    let any = false;
    block.querySelectorAll(".field").forEach((field) => {
      const hay = ((field.dataset.search || "") + " " + field.textContent).toLowerCase();
      const available = field.dataset.unavailable !== "1";
      const ok = matchSection && available && (!query || hay.includes(query));
      field.hidden = !ok;
      if (ok) any = true;
    });
    if (block.dataset.section === "tools" && matchSection && !query) any = true;
    block.hidden = !any;
    if (any) shown += 1;
  });
  $(emptyId).hidden = shown > 0;
}

function showSettingsSection(section) {
  state.settingsSection = section;
  filterSection("settings-nav", "page-settings", "settings-empty", section, ($("settings-search").value || "").toLowerCase());
}

function showModelSettingsSection(section) {
  state.modelSettingsSection = section;
  filterSection("model-settings-nav", "page-model-settings", "model-settings-empty", section, ($("model-settings-search").value || "").toLowerCase());
}

function modelChatBody() {
  return {
    system_prompt: $("ms-system").value,
    reasoning_budget_tokens: $("ms-budget").value,
    reasoning_effort: $("ms-effort").value,
    max_output_tokens: $("ms-max").value,
    sampling: {
      temperature: $("ms-temp").value,
      top_p: $("ms-top-p").value,
      top_k: $("ms-top-k").value,
      min_p: $("ms-min-p").value,
      repetition_penalty: $("ms-repeat").value,
      penalty_last_n: $("ms-repeat-n").value,
      presence_penalty: $("ms-presence").value,
      frequency_penalty: $("ms-frequency").value,
      seed: $("ms-seed").value,
      stop: $("ms-stop").value,
    },
  };
}

function fillChatParams(defaults) {
  const sampling = (defaults && defaults.sampling) || {};
  $("qp-budget").value = defaults.reasoning_budget_tokens ?? "";
  $("qp-max").value = defaults.max_output_tokens ?? "";
  $("qp-seed").value = sampling.seed ?? "";
  $("qp-temp").value = sampling.temperature ?? "";
  $("qp-top-p").value = sampling.top_p ?? "";
  $("qp-top-k").value = sampling.top_k ?? "";
  $("qp-min-p").value = sampling.min_p ?? "";
  $("qp-repeat").value = sampling.repetition_penalty ?? "";
  $("qp-repeat-n").value = sampling.penalty_last_n ?? "";
  $("qp-presence").value = sampling.presence_penalty ?? "";
  $("qp-frequency").value = sampling.frequency_penalty ?? "";
}

function chatParamsBody(defaults) {
  const sampling = Object.assign({}, (defaults && defaults.sampling) || {});
  sampling.temperature = $("qp-temp").value;
  sampling.top_p = $("qp-top-p").value;
  sampling.top_k = $("qp-top-k").value;
  sampling.min_p = $("qp-min-p").value;
  sampling.repetition_penalty = $("qp-repeat").value;
  sampling.penalty_last_n = $("qp-repeat-n").value;
  sampling.presence_penalty = $("qp-presence").value;
  sampling.frequency_penalty = $("qp-frequency").value;
  sampling.seed = $("qp-seed").value;
  return {
    system_prompt: (defaults && defaults.system_prompt) || "",
    reasoning_budget_tokens: $("qp-budget").value,
    reasoning_effort: (defaults && defaults.reasoning_effort) || "default",
    max_output_tokens: $("qp-max").value,
    sampling,
  };
}

async function openChatParams() {
  const label = chatModel();
  if (!label) return;
  const defaults = await api("/api/defaults/" + label);
  state.chatDefaults = defaults;
  fillChatParams(defaults);
  $("chat-params").hidden = false;
  $("qp-budget").focus();
}

async function closeChatParams() {
  const panel = $("chat-params");
  if (panel.hidden) return;
  const label = chatModel();
  panel.hidden = true;
  if (!label) return;
  const saved = await api("/api/defaults/" + label, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(chatParamsBody(state.chatDefaults || {})),
  });
  state.chatDefaults = saved;
  if (state.page === "model-settings") fillModelSettingsPage();
}

function modelLoadBody() {
  return {
    context: $("ms-context").value,
    kv: $("ms-kv").value,
    prefill: $("ms-prefill").value,
    load_mmproj: $("ms-mmproj-on").checked && $("ms-vision").value !== "off",
    mmproj: $("ms-mmproj").value,
    vision: $("ms-mmproj-on").checked ? $("ms-vision").value : "off",
    mtp: $("ms-mtp").value,
    spec: $("ms-spec").value,
    chat_template: $("ms-template").value,
  };
}

async function saveModelPage() {
  const label = settingsModel();
  if (!label) return;
  $("model-settings-note").textContent = "Saving…";
  try {
    const data = await api("/api/model-settings/" + label, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ chat: modelChatBody(), load: modelLoadBody() }),
    });
    fillModelSettings(data.chat || {}, data.load || {});
    showModelSettingsSection(state.modelSettingsSection);
    $("model-settings-note").textContent = data.reloaded ? "Saved. The model reloaded with the new load settings." : "Saved.";
    await refresh();
    await refreshEffort();
  } catch (err) {
    $("model-settings-note").textContent = err.message;
  }
}

async function saveUiSettings(patch) {
  const ui = await api("/api/ui", {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(patch),
  });
  applyUi(ui, null);
  state.ui = ui;
}

async function saveEnvSettings() {
  await saveUiSettings({
    max_width: Number($("set-width").value),
    font_size: (state.ui && state.ui.font_size) || "m",
    port: Number($("set-port").value),
    access: $("set-access").value,
  });
  $("settings-note").textContent = "Saved. Restart START.bat to use a new port or network access.";
}

async function openModelSettings(label) {
  if (label) state.settingsModel = label;
  showPage("model-settings");
}

function toolsPayload() {
  const current = state.tools || {};
  return {
    enabled: $("set-tools-on").checked,
    permission_mode: $("set-tools-mode").value,
    workspace: $("set-tools-workspace").value,
    write_roots: writeRootValues(),
    mcp_enabled: $("set-mcp-on").checked,
    mcp_servers: current.mcp_servers || {},
    always_allow: current.always_allow || [],
    disabled: current.disabled || [],
    disabled_groups: current.disabled_groups || [],
    shown_args: current.shown_args || {},
  };
}

function writeRootValues() {
  return [...document.querySelectorAll("[data-write-root]")].map((el) => el.value.trim()).filter(Boolean);
}

function renderWriteRoots(roots) {
  const rows = roots && roots.length ? roots : [""];
  $("write-roots").innerHTML = rows
    .map(
      (root) => `<div class="write-root-row"><input type="text" data-write-root value="${escapeText(root)}" placeholder="Empty uses tool-out in the tool workspace"><button type="button" class="btn" data-write-root-del>Remove</button></div>`
    )
    .join("");
}

async function fillToolsPage() {
  const data = await api("/api/tools");
  state.tools = {
    enabled: data.enabled,
    permission_mode: data.permission_mode,
    workspace: data.workspace,
    write_roots: data.write_roots || [],
    mcp_enabled: data.mcp_enabled,
    mcp_servers: data.mcp_servers || {},
    always_allow: [],
    disabled: [],
    disabled_groups: [],
    shown_args: {},
  };
  (data.groups || []).forEach((group) => {
    if (!group.enabled && group.key !== "mcp") state.tools.disabled_groups.push(group.key);
    (group.tools || []).forEach((tool) => {
      if (tool.always_allow) state.tools.always_allow.push(tool.name);
      if (!tool.enabled) state.tools.disabled.push(tool.name);
      if (tool.shown_arg) state.tools.shown_args[tool.name] = tool.shown_arg;
    });
  });
  $("set-tools-on").checked = Boolean(data.enabled);
  $("set-tools-mode").value = data.permission_mode || "auto";
  $("set-tools-workspace").value = data.workspace || "";
  renderWriteRoots(data.write_roots || []);
  $("set-mcp-on").checked = Boolean(data.mcp_enabled);
  renderMcpServers(data.mcp_servers || {});
  renderToolsGroups(data.groups || []);
}

function renderMcpServers(servers) {
  const names = Object.keys(servers || {});
  $("mcp-servers").innerHTML = names.length
    ? names
        .map(
          (name) => `<div class="mcp-row"><div><strong>${escapeText(name)}</strong><div class="quiet">${escapeText((servers[name] && (servers[name].command || servers[name].url)) || "")}</div></div><button type="button" class="btn" data-mcp-del="${escapeText(name)}">Remove</button></div>`
        )
        .join("")
    : '<p class="quiet">No MCP servers yet.</p>';
}

function renderToolsGroups(groups) {
  $("tools-groups").innerHTML = groups
    .map((group) => {
      const tools = group.tools || [];
      const active = tools.filter((tool) => tool.enabled).length;
      const rows = tools
        .map((tool) => {
          const args = (tool.args || []).map((arg) => `<option value="${escapeText(arg)}">${escapeText(arg)}</option>`).join("");
          return `<div class="tool-row">
            <div class="tool-name"><strong>${escapeText(tool.label || tool.name)}</strong><div class="quiet">${escapeText(tool.description || "")}</div></div>
            <label class="check-row"><input type="checkbox" data-tool-enable="${escapeText(tool.name)}" ${tool.enabled ? "checked" : ""}> Enabled</label>
            <label class="check-row"><input type="checkbox" data-tool-always="${escapeText(tool.name)}" ${tool.always_allow ? "checked" : ""}> Always allow</label>
            <select data-tool-shown="${escapeText(tool.name)}"><option value="">Default</option>${args}</select>
          </div>`;
        })
        .join("");
      return `<details class="tool-group" ${group.key === "browser" || group.key === "server" ? "open" : ""}>
        <summary><span>${escapeText(group.label)}</span><span class="quiet">${active}/${tools.length} tools</span>
          <label class="switch-row" onclick="event.stopPropagation()"><input type="checkbox" role="switch" data-group-enable="${escapeText(group.key)}" ${group.enabled ? "checked" : ""}><span class="switch" aria-hidden="true"></span><span class="switch-text">${group.enabled ? "On" : "Off"}</span></label>
        </summary>
        ${tools.length ? `<div class="tool-head"><span>Tool</span><span>Enabled</span><span>Always allow</span><span>Shown argument</span></div>${rows}` : '<p class="quiet">No tools in this group.</p>'}
      </details>`;
    })
    .join("");
  document.querySelectorAll("#tools-groups [data-tool-shown]").forEach((el) => {
    const name = el.dataset.toolShown;
    el.value = (state.tools.shown_args && state.tools.shown_args[name]) || "";
  });
}

async function saveTools() {
  const saved = await api("/api/tools", {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(toolsPayload()),
  });
  await fillToolsPage();
  return saved;
}

async function fillSkillsPage() {
  const data = await api("/api/skills");
  state.skills = data.skills || [];
  renderSkills();
}

function renderSkillCount() {
  const rows = state.skills || [];
  const on = rows.filter((item) => item.enabled).length;
  if ($("skill-count")) $("skill-count").textContent = String(on);
  renderChatSkills();
}

function visibleSkills() {
  const query = (($("skill-find") && $("skill-find").value) || "").trim().toLowerCase();
  const rows = state.skills || [];
  if (!query) return rows;
  return rows.filter((item) => [item.name, item.description, item.instructions, item.folder].join(" ").toLowerCase().includes(query));
}

function renderSkills() {
  const all = state.skills || [];
  const shown = visibleSkills();
  const on = all.filter((item) => item.enabled).length;
  renderSkillCount();
  $("skill-summary").textContent = all.length ? on + " of " + all.length + " on" : "";
  if (!all.length) {
    $("skills-list").innerHTML = '<p class="quiet">No skills yet.</p>';
    return;
  }
  if (!shown.length) {
    $("skills-list").innerHTML = '<p class="quiet">No skills match that search.</p>';
    return;
  }
  $("skills-list").innerHTML = shown
    .map((item) => {
      const open = state.skillOpen === item.id;
      const desc = item.description || "";
      return `<article class="skill-row" data-skill-id="${escapeText(item.id)}" data-open="${open ? "true" : "false"}">
            <div class="skill-head">
              <button type="button" class="skill-main" data-skill-open="${escapeText(item.id)}">
                <span class="skill-name">${escapeText(item.name)}</span>
                <span class="skill-desc">${escapeText(desc || "No description")}</span>
              </button>
              <label class="switch-row" title="Enable ${escapeText(item.name)}">
                <input type="checkbox" role="switch" data-skill-enable="${escapeText(item.id)}" ${item.enabled ? "checked" : ""} aria-label="Enable ${escapeText(item.name)}">
                <span class="switch" aria-hidden="true"></span>
              </label>
            </div>
            ${
              open
                ? `<div class="skill-edit">
              <input type="text" data-skill-name="${escapeText(item.id)}" value="${escapeText(item.name)}" placeholder="Name">
              <input type="text" data-skill-desc="${escapeText(item.id)}" value="${escapeText(desc)}" placeholder="Short description">
              <textarea data-skill-text="${escapeText(item.id)}" rows="4" placeholder="Instructions for the model">${escapeText(item.instructions || "")}</textarea>
              <p class="quiet">Folder: skills/${escapeText(item.folder || item.id)}${item.files ? " · " + item.files + " extra file" + (item.files === 1 ? "" : "s") : ""}</p>
              <button type="button" class="btn" data-skill-del="${escapeText(item.id)}">Remove</button>
            </div>`
                : ""
            }
          </article>`;
    })
    .join("");
}

async function saveSkills() {
  const data = await api("/api/skills", {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ skills: state.skills }),
  });
  state.skills = data.skills || [];
  if (state.skillOpen && !(state.skills || []).some((item) => item.id === state.skillOpen)) state.skillOpen = "";
  renderSkills();
  renderChatSkills();
}

function messageById(id) {
  return ((state.chat && state.chat.messages) || []).find((item) => item.id === id);
}

async function onTranscriptClick(event) {
  const preview = event.target.closest("[data-preview-id]");
  if (preview) {
    await openPreview(previewItem(preview));
    return;
  }
  const btn = event.target.closest("button");
  if (!btn || !state.chat) return;
  if (btn.dataset.editCancel) {
    state.editingId = "";
    renderChat();
    return;
  }
  if (btn.dataset.editSave) {
    await saveEditedMessage(btn.dataset.editSave);
    return;
  }
  if (btn.dataset.copy) {
    const msg = messageById(btn.dataset.copy);
    if (msg) await navigator.clipboard.writeText(msg.content || "");
  }
  if (btn.dataset.retry) {
    if (!state.loaded) {
      alert("Load a model first.");
      showPage("models");
      return;
    }
    state.sending = true;
    syncSend();
    try {
      await streamChat("/api/chats/" + state.chat.id + "/retry", { id: btn.dataset.retry, model: chatModel() });
    } finally {
      state.sending = false;
      syncSend();
    }
  }
  if (btn.dataset.edit) {
    if (state.sending) return;
    state.editingId = btn.dataset.edit;
    renderChat();
    return;
  }
  if (btn.dataset.fork) {
    const chat = await api("/api/chats/" + state.chat.id + "/fork", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ id: btn.dataset.fork }),
    });
    await refresh();
    await openChat(chat.id);
  }
  if (btn.dataset.stats) {
    state.statsView[btn.dataset.stats] = btn.dataset.view;
    renderChat();
    return;
  }
  if (btn.dataset.branch) {
    const msg = messageById(btn.dataset.branch);
    if (!msg || !msg.branch) return;
    const next = msg.branch.index + Number(btn.dataset.dir);
    const siblings = msg.branch.siblings;
    if (next < 0 || next >= siblings.length) return;
    state.chat = await api("/api/chats/" + state.chat.id + "/select", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ id: siblings[next] }),
    });
    renderChat();
  }
}

async function saveEditedMessage(id) {
  const area = $("transcript").querySelector(`[data-edit-box="${id}"]`);
  const text = area ? area.value : "";
  if (!state.loaded) {
    alert("Load a model first.");
    showPage("models");
    return;
  }
  state.editingId = "";
  state.sending = true;
  syncSend();
  try {
    await streamChat("/api/chats/" + state.chat.id + "/edit", { id, text, model: chatModel() });
  } finally {
    state.sending = false;
    syncSend();
  }
}

async function addFiles(fileList) {
  const model = state.models.find((item) => item.label === chatModel());
  for (const file of fileList || []) {
    const image = (file.type || "").startsWith("image/") || /\.(png|jpe?g|gif|webp|bmp)$/i.test(file.name || "");
    if (image && model && !model.vision) {
      alert("This model has no picture reader.");
      continue;
    }
    const res = await fetch("/api/attachments", {
      method: "POST",
      headers: { "X-Filename": encodeURIComponent(file.name || "file") },
      body: await file.arrayBuffer(),
    });
    const saved = await res.json().catch(() => ({}));
    if (!res.ok || !saved.id) throw new Error(saved.error || "Could not attach this file.");
    state.attachments.push(saved);
  }
  renderAttach();
}

async function boot() {
  document.querySelectorAll("[data-page]").forEach((btn) => {
    btn.onclick = () => showPage(btn.dataset.page);
  });
  $("new-chat").onclick = () => newChat();
  $("chat-new").onclick = () => newChat();
  $("composer-form").onsubmit = (event) => {
    event.preventDefault();
    send();
  };
  $("composer").oninput = () => syncSend();
  $("stop-btn").onclick = () => api("/api/chats/" + ((state.chat && state.chat.id) || "x") + "/stop", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" });
  $("gauge").onclick = () => {
    const open = $("gauge-panel").hidden;
    $("gauge-panel").hidden = !open;
    $("gauge").setAttribute("aria-expanded", open ? "true" : "false");
    if (open) refreshContext();
  };
  $("gauge-more").onclick = (event) => {
    event.stopPropagation();
    state.gaugeDetails = !state.gaugeDetails;
    renderGauge();
  };
  $("reason-btn").onclick = () => {
    $("reason-menu").hidden = !$("reason-menu").hidden;
  };
  $("reason-menu").onclick = async (event) => {
    const btn = event.target.closest("[data-effort]");
    if (!btn) return;
    $("reason-menu").hidden = true;
    const label = chatModel() || settingsModel();
    if (!label) return;
    const defaults = await api("/api/defaults/" + label);
    defaults.reasoning_effort = btn.dataset.effort || "default";
    await api("/api/defaults/" + label, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(defaults),
    });
    await refreshEffort();
  };
  $("font-size").onclick = async (event) => {
    const btn = event.target.closest("[data-font]");
    if (!btn) return;
    await saveUiSettings({ font_size: btn.dataset.font, max_width: Number((state.ui && state.ui.max_width) || 760) });
  };
  $("copy-api").onclick = async () => {
    await navigator.clipboard.writeText($("api-base").textContent);
  };
  $("api-key-on").onchange = async () => {
    await saveUiSettings({ api_key_on: $("api-key-on").checked });
    fillApiPage();
  };
  $("copy-api-key").onclick = async () => {
    await navigator.clipboard.writeText($("api-key-value").textContent);
  };
  $("rotate-api-key").onclick = async () => {
    await saveUiSettings({ api_key_on: true, api_key_rotate: true });
    fillApiPage();
  };
  $("model-find").oninput = () => {
    state.modelsKey = "";
    renderModelsPage();
  };
  $("model-list").onclick = async (event) => {
    const load = event.target.closest("[data-load]");
    const stop = event.target.closest("[data-stop]");
    const settings = event.target.closest("[data-model-settings]");
    const del = event.target.closest("[data-model-del]");
    if (load) await loadModel(load.dataset.load);
    if (stop) await stopModel();
    if (settings) await openModelSettings(settings.dataset.modelSettings);
    if (del) {
      if (!armConfirmDelete(del, "model:" + del.dataset.modelDel)) return;
      await api("/api/models/" + encodeURIComponent(del.dataset.modelDel), { method: "DELETE" });
      state.modelsKey = "";
      await refresh();
    }
  };
  $("model-add").onclick = () => openAddModel().catch((err) => {
    $("add-note").textContent = err.message;
    $("model-add-panel").hidden = false;
  });
  $("add-cancel").onclick = () => {
    $("model-add-panel").hidden = true;
  };
  $("add-core").onchange = () => applyAddCore($("add-core").value);
  $("add-model").onchange = () => detectAddModel().catch((err) => {
    $("add-core-note").textContent = err.message;
  });
  $("add-model-browse").onclick = async () => {
    const data = await api("/api/pick-model", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" });
    if (data.path) {
      $("add-model").value = data.path;
      await detectAddModel();
    }
  };
  $("add-mmproj-browse").onclick = async () => {
    const data = await api("/api/pick-mmproj", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" });
    if (data.path) $("add-mmproj").value = data.path;
  };
  $("add-submit").onclick = () => submitAddModel();
  $("composer").onkeydown = (event) => {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      send();
    }
  };
  const hideAttachHistory = () => {
    $("attach-history").hidden = true;
    $("attach-history-btn").setAttribute("aria-expanded", "false");
  };
  const hideAttachSkills = () => {
    $("attach-skill").hidden = true;
    $("attach-skill-btn").setAttribute("aria-expanded", "false");
  };
  const hideAttachLists = () => {
    hideAttachHistory();
    hideAttachSkills();
  };
  $("attach-btn").onclick = (event) => {
    event.stopPropagation();
    $("attach-menu").hidden = !$("attach-menu").hidden;
    hideAttachLists();
  };
  $("attach-pick").onclick = async (event) => {
    event.stopPropagation();
    $("attach-menu").hidden = true;
    hideAttachLists();
    try {
      const data = await api("/api/pick-attachments", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" });
      (data.files || []).forEach((item) => state.attachments.push(item));
      renderAttach();
    } catch (err) {
      alert(err.message);
    }
  };
  $("attach-history-btn").onclick = async (event) => {
    event.stopPropagation();
    hideAttachSkills();
    if (!$("attach-history").hidden) {
      hideAttachHistory();
      return;
    }
    try {
      const data = await api("/api/upload-history");
      const files = data.files || [];
      $("attach-history").hidden = false;
      $("attach-history-btn").setAttribute("aria-expanded", "true");
      $("attach-history").innerHTML = files.length
        ? files.map((item) => `<button type="button" data-history-path="${escapeText(item.path)}" title="${escapeText(item.path)}">${escapeText(item.name || item.path)}</button>`).join("")
        : '<p class="quiet">No recent files.</p>';
    } catch (err) {
      alert(err.message);
    }
  };
  $("attach-history").onclick = async (event) => {
    const btn = event.target.closest("[data-history-path]");
    if (!btn) return;
    event.stopPropagation();
    try {
      const saved = await api("/api/attachments/from-path", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ path: btn.dataset.historyPath }),
      });
      state.attachments.push(saved);
      renderAttach();
      $("attach-menu").hidden = true;
      hideAttachLists();
    } catch (err) {
      alert(err.message === "file is no longer available" ? "That file is no longer available." : err.message);
    }
  };
  $("attach-skill-btn").onclick = async (event) => {
    event.stopPropagation();
    hideAttachHistory();
    if (!$("attach-skill").hidden) {
      hideAttachSkills();
      return;
    }
    const rows = availableChatSkills();
    $("attach-skill").hidden = false;
    $("attach-skill-btn").setAttribute("aria-expanded", "true");
    $("attach-skill").innerHTML = rows.length
      ? rows.map((item) => `<button type="button" data-pick-skill="${escapeText(item.id)}" title="${escapeText(item.description || item.name)}">${escapeText(item.name)}</button>`).join("")
      : '<p class="quiet">No skills to add.</p>';
  };
  $("attach-skill").onclick = (event) => {
    const btn = event.target.closest("[data-pick-skill]");
    if (!btn) return;
    event.stopPropagation();
    const item = (state.skills || []).find((row) => row.id === btn.dataset.pickSkill);
    if (!item || skillIsActive(item.id)) return;
    state.pendingSkills.push({ id: item.id, name: item.name, description: item.description || "" });
    renderAttach();
    $("attach-menu").hidden = true;
    hideAttachLists();
  };
  $("file-input").onchange = async (event) => {
    try {
      await addFiles(event.target.files);
    } catch (err) {
      alert(err.message);
    }
    event.target.value = "";
  };
  $("attach-row").onclick = async (event) => {
    const skillRemove = event.target.closest("[data-skill-pending-remove]");
    if (skillRemove) {
      event.preventDefault();
      event.stopPropagation();
      state.pendingSkills = state.pendingSkills.filter((item) => item.id !== skillRemove.dataset.skillPendingRemove);
      renderAttach();
      return;
    }
    const remove = event.target.closest("[data-att-remove]");
    if (remove) {
      event.preventDefault();
      event.stopPropagation();
      if (!armConfirmDelete(remove, "att:" + remove.dataset.attRemove)) return;
      await removePendingAttachment(remove.dataset.attRemove);
      return;
    }
    const preview = event.target.closest("[data-preview-id]");
    if (preview) await openPreview(previewItem(preview));
  };
  $("preview-close").onclick = () => closePreview();
  $("preview-layer").onclick = (event) => {
    if (event.target === $("preview-layer")) closePreview();
  };
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && !$("preview-layer").hidden) closePreview();
  });
  const page = $("page-chat");
  const allowDrop = (event) => {
    event.preventDefault();
    if (event.dataTransfer) event.dataTransfer.dropEffect = "copy";
    $("drop-mask").hidden = false;
  };
  page.ondragenter = page.ondragover = allowDrop;
  $("composer-form").ondragenter = $("composer-form").ondragover = allowDrop;
  page.ondragleave = (event) => {
    if (!page.contains(event.relatedTarget)) $("drop-mask").hidden = true;
  };
  const onDrop = async (event) => {
    event.preventDefault();
    $("drop-mask").hidden = true;
    try {
      await addFiles(event.dataTransfer && event.dataTransfer.files);
    } catch (err) {
      alert(err.message);
    }
  };
  page.ondrop = onDrop;
  $("composer-form").ondrop = onDrop;
  window.addEventListener("dragover", (event) => {
    if (state.page === "chat") event.preventDefault();
  });
  $("chat-list").onclick = async (event) => {
    const del = event.target.closest("[data-del]");
    const row = event.target.closest(".chat-list-row");
    if (del) {
      event.stopPropagation();
      if (!armConfirmDelete(del, "chat:" + del.dataset.del)) return;
      await api("/api/chats/" + del.dataset.del, { method: "DELETE" });
      if (state.chat && state.chat.id === del.dataset.del) state.chat = null;
      await refresh();
      renderChat();
      return;
    }
    if (row) await openChat(row.dataset.id);
  };
  $("transcript").onclick = (event) => onTranscriptClick(event);
  $("transcript").addEventListener(
    "toggle",
    (event) => {
      const details = event.target.closest("details.thinking");
      if (!details) return;
      state.thinkingOpen[details.dataset.think] = details.open;
    },
    true
  );
  $("transcript").addEventListener("keydown", (event) => {
    const area = event.target.closest("[data-edit-box]");
    if (!area) return;
    if (event.key === "Escape") {
      event.preventDefault();
      state.editingId = "";
      renderChat();
    }
    if (event.key === "Enter" && (event.ctrlKey || event.metaKey)) {
      event.preventDefault();
      saveEditedMessage(area.dataset.editBox);
    }
  });
  $("model-settings-back").onclick = () => showPage("models");
  $("model-settings-nav").onclick = (event) => {
    const btn = event.target.closest("[data-section]");
    if (!btn) return;
    $("model-settings-search").value = "";
    showModelSettingsSection(btn.dataset.section);
  };
  $("model-settings-search").oninput = () => showModelSettingsSection(state.modelSettingsSection);
  document.querySelectorAll("#page-model-settings .field input, #page-model-settings .field select, #page-model-settings .field textarea").forEach((el) => {
    el.addEventListener("change", () => saveModelPage());
  });
  $("settings-nav").onclick = (event) => {
    const btn = event.target.closest("[data-section]");
    if (!btn) return;
    $("settings-search").value = "";
    showSettingsSection(btn.dataset.section);
  };
  $("settings-search").oninput = () => showSettingsSection(state.settingsSection);
  ["set-port", "set-access", "set-width"].forEach((id) => {
    $(id).addEventListener("change", () => saveEnvSettings());
  });
  ["set-tools-on", "set-tools-mode", "set-tools-workspace", "set-mcp-on"].forEach((id) => {
    $(id).addEventListener("change", () => saveTools());
  });
  $("write-roots").addEventListener("change", (event) => {
    if (event.target.closest("[data-write-root]")) saveTools();
  });
  $("write-roots").onclick = async (event) => {
    const btn = event.target.closest("[data-write-root-del]");
    if (!btn) return;
    btn.closest(".write-root-row").remove();
    if (!document.querySelector("[data-write-root]")) renderWriteRoots([]);
    await saveTools();
  };
  $("write-root-add").onclick = () => {
    const row = document.createElement("div");
    row.className = "write-root-row";
    row.innerHTML = '<input type="text" data-write-root placeholder="Folder in the tool workspace"><button type="button" class="btn" data-write-root-del>Remove</button>';
    $("write-roots").appendChild(row);
    row.querySelector("[data-write-root]").focus();
  };
  $("mcp-add").onclick = async () => {
    const name = ($("mcp-name").value || "").trim();
    if (!name) return;
    const servers = Object.assign({}, (state.tools && state.tools.mcp_servers) || {});
    servers[name] = {
      command: $("mcp-command").value.trim(),
      args: $("mcp-args").value.trim(),
      url: $("mcp-url").value.trim(),
    };
    state.tools.mcp_servers = servers;
    $("set-mcp-on").checked = true;
    await saveTools();
    $("mcp-name").value = $("mcp-command").value = $("mcp-args").value = $("mcp-url").value = "";
  };
  $("mcp-servers").onclick = async (event) => {
    const btn = event.target.closest("[data-mcp-del]");
    if (!btn) return;
    event.stopPropagation();
    if (!armConfirmDelete(btn, "mcp:" + btn.dataset.mcpDel)) return;
    const servers = Object.assign({}, (state.tools && state.tools.mcp_servers) || {});
    delete servers[btn.dataset.mcpDel];
    state.tools.mcp_servers = servers;
    await saveTools();
  };
  $("tools-groups").onchange = async (event) => {
    const enable = event.target.closest("[data-tool-enable]");
    const always = event.target.closest("[data-tool-always]");
    const shown = event.target.closest("[data-tool-shown]");
    const group = event.target.closest("[data-group-enable]");
    if (enable) {
      const name = enable.dataset.toolEnable;
      state.tools.disabled = (state.tools.disabled || []).filter((item) => item !== name);
      if (!enable.checked) state.tools.disabled.push(name);
    }
    if (always) {
      const name = always.dataset.toolAlways;
      state.tools.always_allow = (state.tools.always_allow || []).filter((item) => item !== name);
      if (always.checked) state.tools.always_allow.push(name);
    }
    if (shown) state.tools.shown_args[shown.dataset.toolShown] = shown.value;
    if (group) {
      const key = group.dataset.groupEnable;
      state.tools.disabled_groups = (state.tools.disabled_groups || []).filter((item) => item !== key);
      if (!group.checked) state.tools.disabled_groups.push(key);
      const text = group.closest(".switch-row") && group.closest(".switch-row").querySelector(".switch-text");
      if (text) text.textContent = group.checked ? "On" : "Off";
      if (key === "mcp") $("set-mcp-on").checked = group.checked;
    }
    await saveTools();
  };
  $("chat-skills").onclick = () => showPage("skills");
  $("skill-find").oninput = () => renderSkills();
  $("skill-add").onclick = async () => {
    const name = ($("skill-name").value || "").trim();
    if (!name) return;
    const id = String(Date.now());
    state.skills.push({
      id,
      name,
      description: $("skill-desc").value,
      instructions: $("skill-text").value,
      enabled: true,
    });
    await saveSkills();
    const added = [...state.skills].reverse().find((row) => row.name === name);
    if (added) state.skillOpen = added.id;
    renderSkills();
    $("skill-name").value = $("skill-desc").value = $("skill-text").value = "";
  };
  $("skill-import").onclick = async () => {
    try {
      const data = await api("/api/skills/import", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: "{}",
      });
      if (data.cancelled) return;
      state.skills = data.skills || [];
      renderSkills();
    } catch (err) {
      alert(err.message);
    }
  };
  $("skills-list").onchange = async (event) => {
    const enable = event.target.closest("[data-skill-enable]");
    const name = event.target.closest("[data-skill-name]");
    const desc = event.target.closest("[data-skill-desc]");
    const text = event.target.closest("[data-skill-text]");
    if (enable) {
      const item = state.skills.find((row) => row.id === enable.dataset.skillEnable);
      if (item) item.enabled = enable.checked;
      await saveSkills();
      return;
    }
    if (name) {
      const item = state.skills.find((row) => row.id === name.dataset.skillName);
      const next = (name.value || "").trim();
      if (item && next) item.name = next.slice(0, 80);
      else if (item) name.value = item.name;
    }
    if (desc) {
      const item = state.skills.find((row) => row.id === desc.dataset.skillDesc);
      if (item) item.description = desc.value.slice(0, 240);
    }
    if (text) {
      const item = state.skills.find((row) => row.id === text.dataset.skillText);
      if (item) item.instructions = text.value;
    }
    if (name || desc || text) await saveSkills();
  };
  $("skills-list").onclick = async (event) => {
    const btn = event.target.closest("[data-skill-del]");
    if (btn) {
      event.stopPropagation();
      if (!armConfirmDelete(btn, "skill:" + btn.dataset.skillDel)) return;
      state.skills = state.skills.filter((item) => item.id !== btn.dataset.skillDel);
      if (state.skillOpen === btn.dataset.skillDel) state.skillOpen = "";
      await saveSkills();
      return;
    }
    if (event.target.closest("[data-skill-enable], .switch-row, .skill-edit")) return;
    const open = event.target.closest("[data-skill-open]");
    if (!open) return;
    state.skillOpen = state.skillOpen === open.dataset.skillOpen ? "" : open.dataset.skillOpen;
    renderSkills();
  };
  $("loaded-model").onclick = (event) => {
    event.stopPropagation();
    if ($("chat-params").hidden) openChatParams().catch((err) => alert(err.message));
    else closeChatParams().catch((err) => alert(err.message));
  };
  $("model-status").onclick = (event) => {
    event.stopPropagation();
    if ($("chat-params").hidden) openChatParams().catch((err) => alert(err.message));
    else closeChatParams().catch((err) => alert(err.message));
  };
  document.addEventListener("click", (event) => {
    if (!event.target.closest(".gauge-wrap")) $("gauge-panel").hidden = true;
    if (!event.target.closest(".reason-wrap")) $("reason-menu").hidden = true;
    if (!event.target.closest(".attach-wrap")) {
      $("attach-menu").hidden = true;
      $("attach-history").hidden = true;
      $("attach-history-btn").setAttribute("aria-expanded", "false");
      $("attach-skill").hidden = true;
      $("attach-skill-btn").setAttribute("aria-expanded", "false");
    }
    if (state.confirmDelete && event.target.closest("[data-del], [data-att-remove], [data-mcp-del], [data-skill-del], [data-model-del]") !== state.confirmDelete.button) {
      clearConfirmDelete();
    }
    if (!$("chat-params").hidden && !event.target.closest(".model-chip-wrap") && event.target !== $("model-status") && !event.target.closest("#chat-params")) {
      closeChatParams().catch((err) => alert(err.message));
    }
  });
  document.addEventListener("focusin", (event) => {
    if (state.confirmDelete && event.target !== state.confirmDelete.button) clearConfirmDelete();
  });
  await refresh();
  await refreshEffort();
  showPage(state.models.length && !state.loaded ? "models" : "chat");
  if (state.ui.last_chat) {
    try {
      await openChat(state.ui.last_chat);
    } catch (err) {
      state.chat = null;
    }
  }
  renderChat();
  syncSend();
  const tick = () => {
    const live = state.sending || state.loading || Boolean(state.chat && state.chat.running);
    const wait = live ? 400 : 2000;
    const job = live ? refreshContext() : refresh();
    job.catch(() => {}).finally(() => setTimeout(tick, wait));
  };
  setTimeout(tick, 2000);
}

boot().catch((err) => {
  document.body.textContent = err.message;
});
