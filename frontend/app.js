import { marked } from "https://esm.sh/marked@11.2.0";
import DOMPurify from "https://esm.sh/dompurify@3.2.4";

marked.setOptions({ breaks: true, gfm: true });

const thread = document.getElementById("thread");
const form = document.getElementById("form");
const input = document.getElementById("input");
const sendBtn = document.getElementById("send");

/** Histórico enviado ao backend (formato da API) */
const messages = [];

function mdToSafeHtml(md) {
  const raw = marked.parse(md);
  return DOMPurify.sanitize(raw);
}

function appendUserBubble(text) {
  const div = document.createElement("div");
  div.className = "msg user";
  div.textContent = text;
  thread.appendChild(div);
  thread.scrollTop = thread.scrollHeight;
}

/** Mensagem estática do assistente (ex.: boas-vindas), sem Markdown */
function appendAssistantPlain(text, className = "") {
  const div = document.createElement("div");
  div.className = `msg assistant${className ? ` ${className}` : ""}`;
  div.textContent = text;
  thread.appendChild(div);
  thread.scrollTop = thread.scrollHeight;
}

function createAssistantStreamBubble() {
  const wrap = document.createElement("div");
  wrap.className = "msg assistant streaming";
  wrap.setAttribute("aria-busy", "true");

  let typingEl = document.createElement("div");
  typingEl.className = "typing-indicator";
  typingEl.setAttribute("aria-label", "A responder");
  typingEl.innerHTML = "<span></span><span></span><span></span>";

  const mdBody = document.createElement("div");
  mdBody.className = "md-body";
  mdBody.hidden = true;

  wrap.appendChild(typingEl);
  wrap.appendChild(mdBody);
  thread.appendChild(wrap);
  thread.scrollTop = thread.scrollHeight;

  let acc = "";

  function removeTyping() {
    if (typingEl) {
      typingEl.remove();
      typingEl = null;
    }
  }

  return {
    appendDelta(delta) {
      acc += delta;
      if (mdBody.hidden) {
        removeTyping();
        mdBody.hidden = false;
        wrap.setAttribute("aria-busy", "false");
      }
      mdBody.innerHTML = mdToSafeHtml(acc);
      thread.scrollTop = thread.scrollHeight;
    },
    finish() {
      wrap.classList.remove("streaming");
      removeTyping();
      mdBody.hidden = false;
      wrap.setAttribute("aria-busy", "false");
      return acc;
    },
    setError(msg) {
      wrap.className = "msg assistant error";
      wrap.removeAttribute("aria-busy");
      removeTyping();
      mdBody.remove();
      wrap.textContent = msg;
    },
  };
}

async function readNdjsonStream(response, onDelta, onDone, onError) {
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let completed = false;

  function complete() {
    if (completed) return;
    completed = true;
    onDone();
  }

  while (true) {
    const { done, value } = await reader.read();
    buffer += decoder.decode(value || new Uint8Array(), { stream: !done });
    const lines = buffer.split("\n");
    buffer = lines.pop() ?? "";

    for (const line of lines) {
      const trimmed = line.trim();
      if (!trimmed) continue;
      let obj;
      try {
        obj = JSON.parse(trimmed);
      } catch {
        onError(new Error("Resposta inválida do servidor."));
        return;
      }
      if (obj.error) {
        onError(new Error(obj.error));
        return;
      }
      if (obj.delta) onDelta(obj.delta);
      if (obj.done) {
        complete();
        return;
      }
    }

    if (done) {
      if (buffer.trim()) {
        try {
          const obj = JSON.parse(buffer.trim());
          if (obj.error) {
            onError(new Error(obj.error));
            return;
          }
          if (obj.done) {
            complete();
            return;
          }
        } catch {
          /* trailing incompleto */
        }
      }
      complete();
      return;
    }
  }
}

async function postChat() {
  const text = input.value.trim();
  if (!text) return;

  input.value = "";
  messages.push({ role: "user", content: text });
  appendUserBubble(text);
  sendBtn.disabled = true;

  const streamBubble = createAssistantStreamBubble();

  try {
    const res = await fetch("/api/chat/stream", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ messages }),
    });

    if (!res.ok) {
      const err = await res.text();
      throw new Error(err || res.statusText);
    }

    await readNdjsonStream(
      res,
      (delta) => streamBubble.appendDelta(delta),
      () => {},
      (err) => {
        throw err;
      }
    );

    const reply = streamBubble.finish();
    messages.push({ role: "assistant", content: reply });
  } catch (e) {
    streamBubble.setError(String(e.message || e));
  } finally {
    sendBtn.disabled = false;
    input.focus();
  }
}

form.addEventListener("submit", (e) => {
  e.preventDefault();
  postChat();
});

input.addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey) {
    e.preventDefault();
    postChat();
  }
});

fetch("/api/health")
  .then((r) => r.json())
  .then(() => {
    appendAssistantPlain(
      "Conectado ao backend. Com OPENAI_API_KEY no ambiente usa-se a API OpenAI; o prompt do sistema está em prompts/system.md. As respostas usam Markdown."
    );
  })
  .catch(() => {
    appendAssistantPlain("Não foi possível contatar /api/health.", "error");
  });
