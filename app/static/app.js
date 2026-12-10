(() => {
  "use strict";

  const state = {
    userId: localStorage.getItem("mem0_user_id") || "default_user",
    provider: localStorage.getItem("mem0_provider") || "",
    mode: localStorage.getItem("mem0_mode") || "oss",
    model: localStorage.getItem("mem0_model") || "",
    theme: localStorage.getItem("mem0_theme") || "dark",
    useMemory: localStorage.getItem("mem0_use_memory") !== "off",
    conversationId: null,
    conversations: [],
    users: ["default_user"],
    memories: [],
    settings: null,
    streaming: false,
    abortController: null,
  };

  const els = {
    sidebar: document.getElementById("sidebar"),
    collapseSidebarBtn: document.getElementById("collapse-sidebar-btn"),
    expandSidebarBtn: document.getElementById("expand-sidebar-btn"),
    newChatBtn: document.getElementById("new-chat-btn"),
    conversationList: document.getElementById("conversation-list"),
    userAvatarInitial: document.getElementById("user-avatar-initial"),
    sidebarUserName: document.getElementById("sidebar-user-name"),
    sidebarProviderSub: document.getElementById("sidebar-provider-sub"),
    themeToggleBtn: document.getElementById("theme-toggle-btn"),
    openSettingsBtn: document.getElementById("open-settings-btn"),
    statusDot: document.getElementById("status-dot"),
    modelSelect: document.getElementById("model-select"),
    toggleInspectorBtn: document.getElementById("toggle-inspector-btn"),
    closeInspectorBtn: document.getElementById("close-inspector-btn"),
    memoryCountBadge: document.getElementById("memory-count-badge"),
    chatScroll: document.getElementById("chat-scroll"),
    welcomeScreen: document.getElementById("welcome-screen"),
    messageList: document.getElementById("message-list"),
    chatForm: document.getElementById("chat-form"),
    chatInput: document.getElementById("chat-input"),
    sendBtn: document.getElementById("send-btn"),
    stopBtn: document.getElementById("stop-btn"),
    inspector: document.getElementById("memory-inspector"),
    backendLabel: document.getElementById("backend-label"),
    refreshMemoriesBtn: document.getElementById("refresh-memories-btn"),
    memorySearchInput: document.getElementById("memory-search-input"),
    addMemoryForm: document.getElementById("add-memory-form"),
    manualMemoryInput: document.getElementById("manual-memory-input"),
    memoryList: document.getElementById("memory-list"),
    clearMemoriesBtn: document.getElementById("clear-memories-btn"),
    settingsModal: document.getElementById("settings-modal"),
    closeSettingsBtn: document.getElementById("close-settings-btn"),
    cancelSettingsBtn: document.getElementById("cancel-settings-btn"),
    settingsForm: document.getElementById("settings-form"),
    userSelect: document.getElementById("user-select"),
    addUserBtn: document.getElementById("add-user-btn"),
    settingsMemoryEnabled: document.getElementById("settings-memory-enabled"),
    statusOllama: document.getElementById("status-ollama"),
    statusOpenai: document.getElementById("status-openai"),
    statusMem0: document.getElementById("status-mem0"),
    statusOss: document.getElementById("status-oss"),
    settingsDefaultProvider: document.getElementById("settings-default-provider"),
    settingsOllamaUrl: document.getElementById("settings-ollama-url"),
    settingsOpenaiKey: document.getElementById("settings-openai-key"),
    settingsMem0Key: document.getElementById("settings-mem0-key"),
    settingsDefaultMode: document.getElementById("settings-default-mode"),
    settingsDefaultModel: document.getElementById("settings-default-model"),
  };

  function escapeHtml(str) {
    return String(str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function renderInlineMarkdown(text) {
    let out = escapeHtml(text);
    out = out.replace(/`([^`]+)`/g, "<code>$1</code>");
    out = out.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
    out = out.replace(/\*([^*]+)\*/g, "<em>$1</em>");
    out = out.replace(
      /\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g,
      '<a href="$2" target="_blank" rel="noopener noreferrer">$1</a>'
    );
    return out;
  }

  function renderMarkdown(markdown) {
    const src = String(markdown || "");
    const parts = src.split(/```/);
    let html = "";

    parts.forEach((segment, idx) => {
      if (idx % 2 === 1) {
        const firstNewline = segment.indexOf("\n");
        const lang = firstNewline >= 0 ? segment.slice(0, firstNewline).trim() : "";
        const code = firstNewline >= 0 ? segment.slice(firstNewline + 1) : segment;
        html += `
          <div class="code-block-wrap">
            <div class="code-block-header">
              <span>${escapeHtml(lang || "code")}</span>
              <button type="button" class="copy-code-btn">Copy</button>
            </div>
            <pre><code>${escapeHtml(code)}</code></pre>
          </div>
        `;
        return;
      }

      const lines = segment.split(/\r?\n/);
      let inUl = false;
      let inOl = false;

      const closeLists = () => {
        if (inUl) {
          html += "</ul>";
          inUl = false;
        }
        if (inOl) {
          html += "</ol>";
          inOl = false;
        }
      };

      for (const rawLine of lines) {
        const line = rawLine.trimEnd();
        if (!line.trim()) {
          closeLists();
          continue;
        }
        if (line.startsWith("### ")) {
          closeLists();
          html += `<h3>${renderInlineMarkdown(line.slice(4))}</h3>`;
        } else if (line.startsWith("## ")) {
          closeLists();
          html += `<h2>${renderInlineMarkdown(line.slice(3))}</h2>`;
        } else if (line.startsWith("# ")) {
          closeLists();
          html += `<h1>${renderInlineMarkdown(line.slice(2))}</h1>`;
        } else if (/^[-*]\s+/.test(line)) {
          if (inOl) {
            html += "</ol>";
            inOl = false;
          }
          if (!inUl) {
            html += "<ul>";
            inUl = true;
          }
          html += `<li>${renderInlineMarkdown(line.replace(/^[-*]\s+/, ""))}</li>`;
        } else if (/^\d+\.\s+/.test(line)) {
          if (inUl) {
            html += "</ul>";
            inUl = false;
          }
          if (!inOl) {
            html += "<ol>";
            inOl = true;
          }
          html += `<li>${renderInlineMarkdown(line.replace(/^\d+\.\s+/, ""))}</li>`;
        } else {
          closeLists();
          html += `<p>${renderInlineMarkdown(line)}</p>`;
        }
      }
      closeLists();
    });

    return html || "<p></p>";
  }

  async function api(url, options = {}) {
    const res = await fetch(url, {
      headers: { "Content-Type": "application/json", ...(options.headers || {}) },
      ...options,
    });
    if (!res.ok) {
      let detail = `Request failed (${res.status})`;
      try {
        const body = await res.json();
        detail = body.detail || detail;
      } catch (_) { }
      throw new Error(detail);
    }
    return res.json();
  }

  function applyTheme(theme) {
    state.theme = theme;
    document.documentElement.setAttribute("data-theme", theme);
    localStorage.setItem("mem0_theme", theme);
  }

  function populateModels(preferredModel = "") {
    const list =
      state.provider === "ollama"
        ? state.settings?.ollama_models || [{ id: "llama3.2", label: "llama3.2" }]
        : state.settings?.openai_models || [{ id: "gpt-4o-mini", label: "GPT-4o mini" }];

    els.modelSelect.innerHTML = "";
    for (const m of list) {
      const opt = document.createElement("option");
      opt.value = m.id;
      opt.textContent = (m.label || m.id).replace(" (Local)", "");
      els.modelSelect.appendChild(opt);
    }

    const ids = list.map((m) => m.id);
    if (preferredModel && ids.includes(preferredModel)) {
      state.model = preferredModel;
    } else if (!ids.includes(state.model)) {
      state.model = ids[0];
    }
    els.modelSelect.value = state.model;
    localStorage.setItem("mem0_model", state.model);
  }

  function updateSidebarFooter() {
    els.sidebarUserName.textContent = state.userId;
    els.userAvatarInitial.textContent = (state.userId[0] || "U").toUpperCase();
    const providerName = state.provider === "ollama" ? "Ollama" : "OpenAI";
    const modeName = state.mode === "cloud" ? "Cloud" : "Local";
    els.sidebarProviderSub.textContent = `${providerName} · ${modeName}`;

    const s = state.settings;
    if (s) {
      const ready =
        state.provider === "ollama"
          ? Boolean(s.ollama_running && s.ollama_chat_ready)
          : Boolean(s.openai_configured);
      els.statusDot.classList.toggle("ready", ready);
    }
  }

  function updateBackendLabel() {
    if (state.mode === "cloud") {
      els.backendLabel.textContent = "Mem0 Cloud";
    } else if (state.settings?.docker_qdrant_reachable) {
      els.backendLabel.textContent = "Docker Qdrant";
    } else {
      els.backendLabel.textContent = "Local Qdrant";
    }
  }

  function scrollToBottom() {
    els.chatScroll.scrollTop = els.chatScroll.scrollHeight;
  }

  function autoResizeInput() {
    els.chatInput.style.height = "auto";
    els.chatInput.style.height = `${Math.min(els.chatInput.scrollHeight, 180)}px`;
    els.sendBtn.disabled = state.streaming || !els.chatInput.value.trim();
  }

  function renderUsers() {
    const set = new Set(["default_user", ...state.users, state.userId]);
    els.userSelect.innerHTML = "";
    for (const u of set) {
      const opt = document.createElement("option");
      opt.value = u;
      opt.textContent = u;
      if (u === state.userId) opt.selected = true;
      els.userSelect.appendChild(opt);
    }
  }

  function renderConversations() {
    els.conversationList.innerHTML = "";
    if (!state.conversations.length) {
      const empty = document.createElement("div");
      empty.style.padding = "14px 10px";
      empty.style.fontSize = "12.5px";
      empty.style.color = "var(--text-muted)";
      empty.textContent = "No conversations yet";
      els.conversationList.appendChild(empty);
      return;
    }

    for (const conv of state.conversations) {
      const row = document.createElement("div");
      row.className = `conv-item ${conv.id === state.conversationId ? "active" : ""}`;

      const title = document.createElement("span");
      title.className = "conv-title";
      title.textContent = conv.title;
      title.title = conv.title;

      const actions = document.createElement("div");
      actions.className = "conv-actions";

      const renameBtn = document.createElement("button");
      renameBtn.className = "conv-action-btn";
      renameBtn.title = "Rename";
      renameBtn.textContent = "✎";
      renameBtn.addEventListener("click", async (e) => {
        e.stopPropagation();
        const nextTitle = window.prompt("Rename conversation:", conv.title);
        if (nextTitle && nextTitle.trim()) {
          await api(`/api/conversations/${conv.id}?user_id=${encodeURIComponent(state.userId)}`, {
            method: "PATCH",
            body: JSON.stringify({ title: nextTitle.trim() }),
          });
          await loadConversations();
        }
      });

      const delBtn = document.createElement("button");
      delBtn.className = "conv-action-btn delete";
      delBtn.title = "Delete";
      delBtn.textContent = "×";
      delBtn.addEventListener("click", async (e) => {
        e.stopPropagation();
        await api(`/api/conversations/${conv.id}?user_id=${encodeURIComponent(state.userId)}`, { method: "DELETE" });
        if (state.conversationId === conv.id) {
          state.conversationId = null;
          showWelcome();
        }
        await loadConversations();
      });

      actions.append(renameBtn, delBtn);
      row.append(title, actions);
      row.addEventListener("click", () => selectConversation(conv.id));
      els.conversationList.appendChild(row);
    }
  }

  function showWelcome() {
    els.welcomeScreen.classList.remove("hidden");
    els.messageList.classList.add("hidden");
    els.messageList.innerHTML = "";
  }

  function showMessages() {
    els.welcomeScreen.classList.add("hidden");
    els.messageList.classList.remove("hidden");
  }

  function renderTraceFooter(recalled, learned) {
    const hasRecalled = Array.isArray(recalled) && recalled.length > 0;
    const hasLearned = Array.isArray(learned) && learned.length > 0;

    let buttons = '<button type="button" class="msg-subtle-btn msg-copy-btn">Copy</button>';
    if (hasRecalled) {
      buttons += `<button type="button" class="msg-subtle-btn trace-toggle" data-trace="recalled">Used ${recalled.length} ${recalled.length === 1 ? "memory" : "memories"}</button>`;
    }
    if (hasLearned) {
      buttons += `<button type="button" class="msg-subtle-btn trace-toggle" data-trace="learned">Saved ${learned.length} ${learned.length === 1 ? "fact" : "facts"}</button>`;
    }

    let details = "";
    if (hasRecalled) {
      const items = recalled.map((m) => `<li>${escapeHtml(m.memory)}</li>`).join("");
      details += `<div class="trace-details hidden" data-panel="recalled"><strong>Recalled:</strong><ul>${items}</ul></div>`;
    }
    if (hasLearned) {
      const items = learned.map((m) => `<li>${escapeHtml(m.memory)}</li>`).join("");
      details += `<div class="trace-details hidden" data-panel="learned"><strong>Saved to memory:</strong><ul>${items}</ul></div>`;
    }

    return { buttons, details };
  }

  function attachMessageInteractions(container, rawText) {
    container.querySelectorAll(".trace-toggle").forEach((btn) => {
      btn.addEventListener("click", () => {
        const key = btn.getAttribute("data-trace");
        const panel = container.querySelector(`.trace-details[data-panel="${key}"]`);
        if (panel) panel.classList.toggle("hidden");
      });
    });

    container.querySelectorAll(".copy-code-btn").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const code = btn.closest(".code-block-wrap")?.querySelector("code")?.textContent || "";
        await navigator.clipboard.writeText(code);
        btn.textContent = "Copied";
        setTimeout(() => {
          btn.textContent = "Copy";
        }, 1400);
      });
    });

    const copyMsgBtn = container.querySelector(".msg-copy-btn");
    if (copyMsgBtn) {
      copyMsgBtn.addEventListener("click", async () => {
        await navigator.clipboard.writeText(rawText());
        copyMsgBtn.textContent = "Copied";
        setTimeout(() => {
          copyMsgBtn.textContent = "Copy";
        }, 1400);
      });
    }
  }

  function appendUserMessage(content) {
    showMessages();
    const row = document.createElement("div");
    row.className = "msg-row user";
    const bubble = document.createElement("div");
    bubble.className = "msg-user-bubble";
    bubble.textContent = content;
    row.appendChild(bubble);
    els.messageList.appendChild(row);
    scrollToBottom();
  }

  function createAssistantMessageNode(content = "", recalled = [], learned = [], isStreaming = false) {
    showMessages();
    const row = document.createElement("div");
    row.className = "msg-row assistant";

    let currentContent = content;
    const footer = renderTraceFooter(recalled, learned);

    row.innerHTML = `
      <div class="msg-assistant-wrap">
        <div class="assistant-avatar">M</div>
        <div class="assistant-body">
          <div class="markdown-body">${renderMarkdown(content)}${isStreaming ? '<span class="typing-cursor"></span>' : ""}</div>
          <div class="msg-footer-actions">${footer.buttons}</div>
          <div class="trace-details-slot">${footer.details}</div>
        </div>
      </div>
    `;

    els.messageList.appendChild(row);
    attachMessageInteractions(row, () => currentContent);
    scrollToBottom();

    return {
      row,
      updateContent(nextText, streaming) {
        currentContent = nextText;
        const body = row.querySelector(".markdown-body");
        body.innerHTML = `${renderMarkdown(nextText)}${streaming ? '<span class="typing-cursor"></span>' : ""}`;
        attachMessageInteractions(row, () => currentContent);
        scrollToBottom();
      },
      updateTraces(nextRecalled, nextLearned) {
        const nextFooter = renderTraceFooter(nextRecalled, nextLearned);
        row.querySelector(".msg-footer-actions").innerHTML = nextFooter.buttons;
        row.querySelector(".trace-details-slot").innerHTML = nextFooter.details;
        attachMessageInteractions(row, () => currentContent);
      },
    };
  }

  async function selectConversation(convId) {
    state.conversationId = convId;
    renderConversations();
    const data = await api(`/api/conversations/${convId}/messages?user_id=${encodeURIComponent(state.userId)}`);
    if (data.conversation?.model) {
      const m = data.conversation.model;
      state.provider = m.startsWith("gpt-") ? "openai" : "ollama";
      localStorage.setItem("mem0_provider", state.provider);
      populateModels(m);
    }
    if (data.conversation?.memory_mode) {
      state.mode = data.conversation.memory_mode;
      localStorage.setItem("mem0_mode", state.mode);
    }
    updateSidebarFooter();
    updateBackendLabel();

    els.messageList.innerHTML = "";
    if (!data.messages.length) {
      showWelcome();
      return;
    }
    for (const msg of data.messages) {
      if (msg.role === "user") {
        appendUserMessage(msg.content);
      } else {
        createAssistantMessageNode(
          msg.content,
          msg.recalled_memories,
          msg.learned_memories,
          false
        );
      }
    }
  }

  async function loadSettings() {
    const data = await api("/api/settings");
    state.settings = data;
    state.users = data.users || ["default_user"];

    if (!state.provider) {
      state.provider = data.default_provider || "ollama";
    }
    if (!localStorage.getItem("mem0_mode") && data.default_mode) {
      state.mode = data.default_mode;
    }

    populateModels(state.model || data.default_model);
    updateSidebarFooter();
    updateBackendLabel();

    els.statusOllama.textContent = data.ollama_running
      ? `Running (${(data.ollama_chat_models || []).length} models)`
      : "Not running";
    els.statusOllama.classList.toggle("ok", Boolean(data.ollama_running && data.ollama_chat_ready));

    els.statusOpenai.textContent = data.openai_configured
      ? `Configured (${data.openai_key_masked})`
      : "Not set";
    els.statusOpenai.classList.toggle("ok", data.openai_configured);

    els.statusMem0.textContent = data.mem0_cloud_configured
      ? `Configured (${data.mem0_key_masked})`
      : "Not set";
    els.statusMem0.classList.toggle("ok", data.mem0_cloud_configured);

    els.statusOss.textContent = data.oss_backend;
    els.settingsDefaultProvider.value = state.provider;
    els.settingsOllamaUrl.value = data.ollama_base_url || "http://localhost:11434";
    els.settingsDefaultMode.value = state.mode;
    els.settingsDefaultModel.value = state.model;
    els.settingsMemoryEnabled.value = state.useMemory ? "on" : "off";

    renderUsers();
  }

  async function loadConversations() {
    const data = await api(`/api/conversations?user_id=${encodeURIComponent(state.userId)}`);
    state.conversations = data.conversations || [];
    renderConversations();
  }

  async function loadMemories(query = "") {
    const params = new URLSearchParams({
      user_id: state.userId,
      mode: state.mode,
      provider: state.provider,
    });
    if (query.trim()) params.set("query", query.trim());

    try {
      const data = await api(`/api/memories?${params.toString()}`);
      state.memories = data.memories || [];
      els.memoryCountBadge.textContent = String(state.memories.length);
      renderMemories(data.error);
    } catch (err) {
      renderMemories(err.message);
    }
  }

  function renderMemories(errorMsg = null) {
    els.memoryList.innerHTML = "";
    if (errorMsg) {
      const box = document.createElement("div");
      box.className = "memory-empty";
      box.textContent = errorMsg;
      els.memoryList.appendChild(box);
      return;
    }
    if (!state.memories.length) {
      const box = document.createElement("div");
      box.className = "memory-empty";
      box.textContent = "No saved memories yet.";
      els.memoryList.appendChild(box);
      return;
    }

    for (const mem of state.memories) {
      const card = document.createElement("div");
      card.className = "memory-card";

      const text = document.createElement("div");
      text.className = "memory-text";
      text.textContent = mem.memory;

      const delBtn = document.createElement("button");
      delBtn.className = "memory-del-btn";
      delBtn.title = "Delete memory";
      delBtn.textContent = "×";
      delBtn.addEventListener("click", async () => {
        if (!mem.id) return;
        await api(
          `/api/memories/${encodeURIComponent(mem.id)}?mode=${encodeURIComponent(state.mode)}&provider=${encodeURIComponent(state.provider)}`,
          { method: "DELETE" }
        );
        await loadMemories(els.memorySearchInput.value);
      });

      card.append(text, delBtn);
      els.memoryList.appendChild(card);
    }
  }

  async function sendMessage(text) {
    const content = text.trim();
    if (!content || state.streaming) return;

    state.streaming = true;
    state.abortController = new AbortController();
    els.sendBtn.classList.add("hidden");
    els.stopBtn.classList.remove("hidden");
    els.chatInput.value = "";
    autoResizeInput();

    appendUserMessage(content);
    const assistantNode = createAssistantMessageNode("", [], [], true);

    let recalledMemories = [];
    let learnedMemories = [];
    let fullText = "";

    try {
      const response = await fetch("/api/chat/stream", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        signal: state.abortController.signal,
        body: JSON.stringify({
          conversation_id: state.conversationId,
          user_id: state.userId,
          message: content,
          provider: state.provider,
          model: state.model,
          memory_mode: state.mode,
          use_memory: state.useMemory,
        }),
      });

      if (!response.ok || !response.body) {
        throw new Error(`Server error (${response.status})`);
      }

      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });

        const frames = buffer.split("\n\n");
        buffer = frames.pop() || "";

        for (const frame of frames) {
          let eventName = "message";
          let dataLine = "";
          for (const line of frame.split("\n")) {
            if (line.startsWith("event:")) {
              eventName = line.slice(6).trim();
            } else if (line.startsWith("data:")) {
              dataLine += line.slice(5).trim();
            }
          }
          if (!dataLine) continue;
          const payload = JSON.parse(dataLine);

          if (eventName === "meta" && payload.conversation) {
            state.conversationId = payload.conversation.id;
          } else if (eventName === "recalled") {
            recalledMemories = payload.memories || [];
          } else if (eventName === "token") {
            fullText += payload.delta || "";
            assistantNode.updateContent(fullText, true);
          } else if (eventName === "text_done") {
            assistantNode.updateContent(fullText || "(No response generated)", false);
            assistantNode.updateTraces(recalledMemories, learnedMemories);
          } else if (eventName === "learned") {
            learnedMemories = payload.memories || [];
          } else if (eventName === "error") {
            fullText += `\n\n> **Error:** ${payload.message || "Generation failed"}`;
            assistantNode.updateContent(fullText, false);
          } else if (eventName === "done") {
            assistantNode.updateContent(fullText, false);
            assistantNode.updateTraces(recalledMemories, learnedMemories);
          }
        }
      }
      assistantNode.updateContent(fullText || "(No response generated)", false);
      assistantNode.updateTraces(recalledMemories, learnedMemories);
    } catch (err) {
      if (err.name === "AbortError") {
        assistantNode.updateContent(fullText || "_Stopped._", false);
      } else {
        assistantNode.updateContent(`**Error:** ${err.message}`, false);
      }
    } finally {
      state.streaming = false;
      state.abortController = null;
      els.stopBtn.classList.add("hidden");
      els.sendBtn.classList.remove("hidden");
      autoResizeInput();
      await loadConversations();
      await loadMemories(els.memorySearchInput.value);
    }
  }

  function openInspector(open) {
    els.inspector.classList.toggle("collapsed", !open);
    els.toggleInspectorBtn.classList.toggle("active", open);
  }

  function openSettingsModal() {
    els.settingsOpenaiKey.value = "";
    els.settingsMem0Key.value = "";
    loadSettings();
    els.settingsModal.classList.remove("hidden");
  }

  function closeSettingsModal() {
    els.settingsModal.classList.add("hidden");
  }

  // Event Listeners
  els.collapseSidebarBtn.addEventListener("click", () => {
    els.sidebar.classList.add("collapsed");
    els.expandSidebarBtn.classList.remove("hidden");
  });

  els.expandSidebarBtn.addEventListener("click", () => {
    els.sidebar.classList.remove("collapsed");
    els.expandSidebarBtn.classList.add("hidden");
  });

  els.newChatBtn.addEventListener("click", () => {
    state.conversationId = null;
    renderConversations();
    showWelcome();
    els.chatInput.focus();
  });

  els.themeToggleBtn.addEventListener("click", () => {
    applyTheme(state.theme === "dark" ? "light" : "dark");
  });

  els.modelSelect.addEventListener("change", () => {
    state.model = els.modelSelect.value;
    localStorage.setItem("mem0_model", state.model);
  });

  els.toggleInspectorBtn.addEventListener("click", () => {
    const isCollapsed = els.inspector.classList.contains("collapsed");
    openInspector(isCollapsed);
  });

  els.closeInspectorBtn.addEventListener("click", () => {
    openInspector(false);
  });

  document.querySelectorAll(".starter-chip").forEach((btn) => {
    btn.addEventListener("click", () => {
      const prompt = btn.getAttribute("data-prompt");
      if (prompt) sendMessage(prompt);
    });
  });

  els.chatInput.addEventListener("input", autoResizeInput);
  els.chatInput.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      if (!els.sendBtn.disabled) sendMessage(els.chatInput.value);
    }
  });

  els.chatForm.addEventListener("submit", (e) => {
    e.preventDefault();
    sendMessage(els.chatInput.value);
  });

  els.stopBtn.addEventListener("click", () => {
    if (state.abortController) state.abortController.abort();
  });

  els.refreshMemoriesBtn.addEventListener("click", () => {
    loadMemories(els.memorySearchInput.value);
  });

  let searchTimer = null;
  els.memorySearchInput.addEventListener("input", () => {
    clearTimeout(searchTimer);
    searchTimer = setTimeout(() => {
      loadMemories(els.memorySearchInput.value);
    }, 300);
  });

  els.addMemoryForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    const text = els.manualMemoryInput.value.trim();
    if (!text) return;
    try {
      await api("/api/memories", {
        method: "POST",
        body: JSON.stringify({
          user_id: state.userId,
          text,
          mode: state.mode,
          provider: state.provider,
          category: "manual",
        }),
      });
      els.manualMemoryInput.value = "";
      await loadMemories(els.memorySearchInput.value);
    } catch (err) {
      window.alert(err.message);
    }
  });

  els.clearMemoriesBtn.addEventListener("click", async () => {
    if (!window.confirm(`Delete all saved memories for "${state.userId}"?`)) {
      return;
    }
    try {
      await api(
        `/api/memories?user_id=${encodeURIComponent(state.userId)}&mode=${encodeURIComponent(state.mode)}&provider=${encodeURIComponent(state.provider)}`,
        { method: "DELETE" }
      );
      await loadMemories();
    } catch (err) {
      window.alert(err.message);
    }
  });

  els.openSettingsBtn.addEventListener("click", openSettingsModal);
  els.closeSettingsBtn.addEventListener("click", closeSettingsModal);
  els.cancelSettingsBtn.addEventListener("click", closeSettingsModal);
  els.settingsModal.addEventListener("click", (e) => {
    if (e.target === els.settingsModal) closeSettingsModal();
  });

  els.addUserBtn.addEventListener("click", () => {
    const name = window.prompt("Enter new user profile ID (e.g. alice, work):");
    if (!name || !name.trim()) return;
    const clean = name.trim().replace(/\s+/g, "_");
    if (!state.users.includes(clean)) state.users.push(clean);
    renderUsers();
    els.userSelect.value = clean;
  });

  els.settingsForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    const nextUser = els.userSelect.value;
    const userChanged = nextUser !== state.userId;
    state.userId = nextUser;
    localStorage.setItem("mem0_user_id", state.userId);

    state.useMemory = els.settingsMemoryEnabled.value !== "off";
    localStorage.setItem("mem0_use_memory", state.useMemory ? "on" : "off");

    const payload = {
      default_provider: els.settingsDefaultProvider.value,
      ollama_base_url: els.settingsOllamaUrl.value.trim(),
      default_mode: els.settingsDefaultMode.value,
      default_model: els.settingsDefaultModel.value.trim(),
    };
    if (els.settingsOpenaiKey.value.trim()) {
      payload.openai_api_key = els.settingsOpenaiKey.value.trim();
    }
    if (els.settingsMem0Key.value.trim()) {
      payload.mem0_api_key = els.settingsMem0Key.value.trim();
    }

    await api("/api/settings", {
      method: "POST",
      body: JSON.stringify(payload),
    });

    state.provider = payload.default_provider;
    state.mode = payload.default_mode;
    localStorage.setItem("mem0_provider", state.provider);
    localStorage.setItem("mem0_mode", state.mode);

    if (userChanged) {
      state.conversationId = null;
      showWelcome();
    }

    closeSettingsModal();
    await loadSettings();
    await loadConversations();
    await loadMemories(els.memorySearchInput.value);
  });

  async function init() {
    applyTheme(state.theme);
    await loadSettings();
    await loadConversations();
    await loadMemories();
    autoResizeInput();
  }

  init().catch((err) => {
    console.error("Failed to initialize Mem0 UI:", err);
  });
})();
