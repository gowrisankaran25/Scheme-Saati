/* Scheme Saathi — shared UI behaviour. */
(function () {
  "use strict";

  const SS = window.SS || {};
  const lang = SS.lang || "en";

  /* ---------------------------------------------------------------- shell */
  function setupSidebar() {
    const toggle = document.querySelector("[data-sidebar-toggle]");
    const closers = document.querySelectorAll("[data-sidebar-close]");
    if (!toggle) return;
    toggle.addEventListener("click", () => {
      const open = document.body.classList.toggle("sidebar-open");
      toggle.setAttribute("aria-expanded", open ? "true" : "false");
    });
    closers.forEach((el) => el.addEventListener("click", () => {
      document.body.classList.remove("sidebar-open");
      toggle.setAttribute("aria-expanded", "false");
    }));
    document.addEventListener("keydown", (event) => {
      if (event.key === "Escape") {
        document.body.classList.remove("sidebar-open");
        toggle.setAttribute("aria-expanded", "false");
      }
    });
  }

  /* ------------------------------------------------------------ dropzone */
  function setupDropzones() {
    document.querySelectorAll("[data-dropzone]").forEach((zone) => {
      const input = zone.querySelector("[data-dropzone-input]") || zone.parentElement.querySelector("input[type=file]");
      const label = zone.querySelector("[data-dropzone-label]") || zone.querySelector("strong");
      if (!input) return;
      const show = () => {
        if (input.files && input.files.length) {
          if (label) label.textContent = input.files[0].name;
          zone.classList.add("has-file");
        }
      };
      input.addEventListener("change", show);
      ["dragenter", "dragover"].forEach((name) =>
        zone.addEventListener(name, (event) => {
          event.preventDefault();
          zone.classList.add("dragover");
        })
      );
      ["dragleave", "drop"].forEach((name) =>
        zone.addEventListener(name, (event) => {
          event.preventDefault();
          zone.classList.remove("dragover");
        })
      );
      zone.addEventListener("drop", (event) => {
        if (event.dataTransfer && event.dataTransfer.files.length) {
          input.files = event.dataTransfer.files;
          show();
        }
      });
    });
  }

  /* ------------------------------------------------------- semantic search */
  function setupSemanticSearch() {
    const input = document.querySelector("[data-semantic-search]");
    const panel = document.querySelector("[data-semantic-results]");
    if (!input || !panel || !SS.urls || !SS.urls.semantic) return;
    let timer = null;
    let seq = 0;

    function hide() {
      panel.hidden = true;
      panel.innerHTML = "";
    }

    function render(results) {
      if (!results.length) {
        panel.hidden = true;
        return;
      }
      panel.hidden = false;
      panel.innerHTML =
        '<div class="card-ss p-2 mt-1" style="position:relative;z-index:5;box-shadow:var(--ss-shadow)">' +
        results
          .map(
            (item) =>
              '<a class="d-flex justify-content-between align-items-center gap-2 px-2 py-2 text-decoration-none rounded" style="color:var(--ss-ink)" href="/schemes/' +
              encodeURIComponent(item.slug) +
              '"><span class="min-w-0"><strong class="d-block fs-13 text-navy text-truncate">' +
              escapeHtml(item.name) +
              '</strong><span class="text-muted-2 fs-12">' +
              escapeHtml(item.category || "") +
              '</span></span><span class="badge-soft green">' +
              Math.round((item.score || 0) * 100) +
              "%</span></a>"
          )
          .join("") +
        "</div>";
    }

    input.addEventListener("input", () => {
      clearTimeout(timer);
      const query = input.value.trim();
      if (query.length < 3) {
        hide();
        return;
      }
      timer = setTimeout(async () => {
        const local = ++seq;
        try {
          const response = await fetch(SS.urls.semantic + "?q=" + encodeURIComponent(query), {
            headers: { Accept: "application/json" },
          });
          if (!response.ok || local !== seq) return;
          const data = await response.json();
          render(data.results || []);
        } catch (error) {
          hide();
        }
      }, 320);
    });

    input.addEventListener("blur", () => setTimeout(hide, 220));
    input.addEventListener("focus", () => {
      if (panel.innerHTML) panel.hidden = false;
    });
  }

  /* --------------------------------------------------------------- helpers */
  function escapeHtml(value) {
    return String(value == null ? "" : value)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function inline(text) {
    return text
      .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
      .replace(/(^|[\s(])_([^_]+)_(?=[\s.,;:)]|$)/g, "$1<em>$2</em>");
  }

  function renderMarkdown(raw) {
    const lines = escapeHtml(raw).split(/\r?\n/);
    let html = "";
    let list = null;

    const closeList = () => {
      if (list) {
        html += "</" + list + ">";
        list = null;
      }
    };

    lines.forEach((line) => {
      const trimmed = line.trim();
      if (!trimmed) {
        closeList();
        return;
      }
      const bullet = trimmed.match(/^[•\-]\s+(.*)$/);
      const numbered = trimmed.match(/^\d+[.)]\s+(.*)$/);
      if (bullet || numbered) {
        const kind = bullet ? "ul" : "ol";
        if (list !== kind) {
          closeList();
          list = kind;
          html += "<" + kind + ">";
        }
        html += "<li>" + inline(bullet ? bullet[1] : numbered[1]) + "</li>";
        return;
      }
      closeList();
      html += "<p>" + inline(trimmed) + "</p>";
    });
    closeList();
    return html;
  }

  function speak(text) {
    if (!("speechSynthesis" in window)) return;
    window.speechSynthesis.cancel();
    const utterance = new SpeechSynthesisUtterance(String(text || ""));
    const map = { ta: "ta-IN", hi: "hi-IN", en: "en-IN" };
    utterance.lang = map[lang] || "en-IN";
    utterance.rate = 0.98;
    const voices = window.speechSynthesis.getVoices();
    const match = voices.find((voice) => voice.lang && voice.lang.toLowerCase().startsWith(utterance.lang.toLowerCase()));
    if (match) utterance.voice = match;
    window.speechSynthesis.speak(utterance);
  }

  function setupSpeakButtons(root) {
    (root || document).querySelectorAll("[data-speak]").forEach((button) => {
      if (button.dataset.bound) return;
      button.dataset.bound = "1";
      button.addEventListener("click", () => speak(button.getAttribute("data-speak")));
    });
  }

  /* ------------------------------------------------------------------ chat */
  const traceLabels = {
    language: "Language detection",
    intent: "Intent routing",
    profile: "Profile agent",
    discovery: "Discovery agent",
    eligibility: "Eligibility agent",
    documents: "Document agent",
    guidance: "Guidance agent",
    followup: "Follow-up agent",
    synthesize: "Response synthesis",
  };

  function setupChat() {
    const shell = document.querySelector("[data-chat-shell]");
    const form = document.querySelector("[data-chat-form]");
    const input = document.querySelector("[data-chat-input]");
    const log = document.querySelector("[data-chat-log]");
    const suggestions = document.querySelector("[data-chat-suggestions]");
    const language = document.querySelector("[data-chat-language]");
    if (!shell || !form || !input || !log) return;

    const send = form.querySelector("[data-chat-send]");
    let busy = false;
    let sessionId = shell.getAttribute("data-session-id") || "";

    if (language) {
      language.value = lang;
      language.addEventListener("change", () => {
        window.location.href = "/language/" + language.value;
      });
    }

    function scrollDown() {
      log.scrollTop = log.scrollHeight;
    }

    function userBubble(text) {
      const row = document.createElement("div");
      row.className = "msg-row user";
      row.innerHTML =
        '<span class="msg-avatar">' + escapeHtml((window.SS_USER || "S").charAt(0).toUpperCase()) + "</span>" +
        '<div class="msg-bubble">' + escapeHtml(text) + "</div>";
      log.appendChild(row);
      scrollDown();
    }

    function assistantBubble(data) {
      const row = document.createElement("div");
      row.className = "msg-row";
      const sources = (data.sources || [])
        .filter((source) => source && source.url)
        .map(
          (source) =>
            '<a href="' + escapeHtml(source.url) + '" target="_blank" rel="noopener noreferrer">' +
            escapeHtml(source.title || source.name || "Official source") + " ↗</a>"
        )
        .join("");
      const trace = (data.trace || [])
        .map(
          (step) =>
            '<div class="trace-step"><span class="dot-status ' +
            (step.status === "failed" ? "failed" : "") +
            '"></span><span><strong>' +
            escapeHtml(traceLabels[step.node] || step.agent || step.node) +
            "</strong> — " +
            escapeHtml(step.summary || "") +
            "</span></div>"
        )
        .join("");
      const meta = [
        '<span class="badge-soft ' + (data.provider === "offline" ? "blue" : "green") + '">' +
          (data.provider === "offline" ? "Offline reasoning" : "AI-enhanced") + "</span>",
        data.intent ? '<span class="chip">' + escapeHtml(data.intent) + "</span>" : "",
        data.language ? '<span class="chip text-uppercase">' + escapeHtml(data.language) + "</span>" : "",
        '<button class="btn btn-icon" style="width:30px;height:30px;border-radius:8px" type="button" data-speak="' +
          escapeHtml(data.answer) + '" title="Read aloud" aria-label="Read aloud"><i class="bi bi-volume-up"></i></button>',
      ].join("");

      row.innerHTML =
        '<span class="msg-avatar"><i class="bi bi-stars"></i></span>' +
        '<div class="msg-bubble"><div>' + renderMarkdown(data.answer || "") + "</div>" +
        (sources ? '<div class="msg-sources"><div class="fs-12 fw-800 text-muted-2 mb-1">Sources</div>' + sources + "</div>" : "") +
        (trace ? '<details class="agent-trace"><summary>Agent activity · ' + (data.trace || []).length + " steps</summary>" + trace + "</details>" : "") +
        '<div class="msg-meta">' + meta + "</div></div>";
      log.appendChild(row);
      setupSpeakButtons(row);
      scrollDown();
    }

    function typingBubble() {
      const row = document.createElement("div");
      row.className = "msg-row";
      row.setAttribute("data-typing", "1");
      row.innerHTML =
        '<span class="msg-avatar"><i class="bi bi-stars"></i></span>' +
        '<div class="msg-bubble"><span class="typing"><span></span><span></span><span></span></span> <span class="text-muted-2 fs-13">Thinking…</span></div>';
      log.appendChild(row);
      scrollDown();
      return row;
    }

    function renderSuggestions(items) {
      if (!suggestions) return;
      const list = (items && items.length ? items : []).slice(0, 4);
      if (!list.length) return;
      suggestions.innerHTML = list
        .map(
          (item) =>
            '<button class="suggestion-chip" type="button" data-suggestion="' +
            escapeHtml(item) + '">' + escapeHtml(item) + "</button>"
        )
        .join("");
      bindSuggestions();
    }

    async function submit(text) {
      const message = (text || "").trim();
      if (!message || busy) return;
      busy = true;
      if (send) send.disabled = true;
      userBubble(message);
      input.value = "";
      input.style.height = "auto";
      const typing = typingBubble();

      try {
        const response = await fetch(SS.urls.chat, {
          method: "POST",
          credentials: "same-origin",
          headers: {
            "Content-Type": "application/json",
            "X-CSRFToken": SS.csrfToken || "",
            Accept: "application/json",
          },
          body: JSON.stringify({
            message,
            language: (language && language.value) || lang,
            session_id: sessionId || null,
          }),
        });
        const data = await response.json().catch(() => ({}));
        typing.remove();
        if (!response.ok || data.ok === false) {
          assistantBubble({
            answer: data.error || "The assistant is temporarily unavailable. Please try again.",
            provider: "offline",
          });
          return;
        }
        sessionId = data.session_id || sessionId;
        shell.setAttribute("data-session-id", sessionId);
        if (sessionId && !new URL(window.location.href).searchParams.get("session")) {
          const url = new URL(window.location.href);
          url.searchParams.set("session", sessionId);
          window.history.replaceState({}, "", url);
        }
        assistantBubble(data);
        renderSuggestions(data.suggestions);
      } catch (error) {
        typing.remove();
        assistantBubble({
          answer: "I could not reach the assistant. Check your connection and try again.",
          provider: "offline",
        });
      } finally {
        busy = false;
        if (send) send.disabled = false;
        input.focus();
      }
    }

    function bindSuggestions() {
      if (!suggestions) return;
      suggestions.querySelectorAll("[data-suggestion]").forEach((chip) => {
        if (chip.dataset.bound) return;
        chip.dataset.bound = "1";
        chip.addEventListener("click", () => submit(chip.getAttribute("data-suggestion")));
      });
    }

    form.addEventListener("submit", (event) => {
      event.preventDefault();
      submit(input.value);
    });

    input.addEventListener("keydown", (event) => {
      if (event.key === "Enter" && !event.shiftKey) {
        event.preventDefault();
        submit(input.value);
      }
    });

    input.addEventListener("input", () => {
      input.style.height = "auto";
      input.style.height = Math.min(input.scrollHeight, 140) + "px";
    });

    bindSuggestions();
    setupSpeakButtons(log);

    // Voice hook used by voice.js
    window.SSChat = {
      submit,
      getLanguage: () => (language && language.value) || lang,
      setStatus: (text) => {
        const status = document.querySelector("[data-voice-status]");
        if (status) status.textContent = text || "";
      },
    };
  }

  /* ------------------------------------------------------------------ boot */
  document.addEventListener("DOMContentLoaded", () => {
    setupSidebar();
    setupDropzones();
    setupSemanticSearch();
    setupChat();
    setupSpeakButtons(document);
  });
})();
