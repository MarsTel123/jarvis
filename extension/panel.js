const SERVER = "http://127.0.0.1:8765";
const POLL_MS = 700;

const $ = (id) => document.getElementById(id);
let questionId = null;
let shown = null; // JSON of the log on screen, to skip needless redraws
let latest = 0; // number of the newest request, so a slow old response can't overwrite it

async function call(path, body = {}) {
  const number = ++latest;
  let response;
  try {
    response = await fetch(SERVER + path, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
  } catch {
    chrome.runtime.sendMessage("start-server").catch(() => {}); // no reply is expected
    throw new Error("Starting Jarvis… If this doesn't go away, see server.log in the Jarvis folder.");
  }
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(typeof data.detail === "string" ? data.detail : `Server error (${response.status})`);
  }
  if (number === latest) render(data);
}

function render({ log, working, question }) {
  const json = JSON.stringify(log);
  if (json !== shown) {
    shown = json;
    // textContent, never innerHTML: replies can contain text from web pages.
    $("log").replaceChildren(
      ...log.map(({ role, text }) => {
        const message = document.createElement("div");
        message.className = `message ${role}`;
        message.textContent = text;
        return message;
      }),
    );
    $("log").scrollTop = $("log").scrollHeight;
  }

  if ((question?.id ?? null) !== questionId) {
    questionId = question?.id ?? null;
    $("question").hidden = !question;
    if (question) {
      $("question-text").textContent = question.text;
      $("yes").textContent = question.yes;
      $("no").textContent = question.no;
      $("yes").disabled = $("no").disabled = false;
    }
  }

  $("send").disabled = working;
  setStatus(question ? "Waiting for your answer" : working ? "Working…" : "");
}

function setStatus(text, isError = false) {
  if ($("status").textContent !== text) $("status").textContent = text;
  $("status").classList.toggle("error", isError);
}

async function send() {
  const text = $("input").value.trim();
  if (!text || $("send").disabled) return;
  $("send").disabled = true;
  try {
    await call("/chat", { text });
    $("input").value = "";
  } catch (error) {
    $("send").disabled = false;
    setStatus(error.message, true);
  }
}

async function answer(yes) {
  $("yes").disabled = $("no").disabled = true;
  try {
    await call("/answer", { id: questionId, yes });
  } catch (error) {
    $("yes").disabled = $("no").disabled = false;
    setStatus(error.message, true);
  }
}

async function poll() {
  try {
    await call("/state");
  } catch (error) {
    $("send").disabled = true;
    setStatus(error.message, true);
  }
  setTimeout(poll, POLL_MS);
}

$("form").addEventListener("submit", (event) => {
  event.preventDefault();
  send();
});
$("input").addEventListener("keydown", (event) => {
  if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
    event.preventDefault();
    send();
  }
});
$("yes").addEventListener("click", () => answer(true));
$("no").addEventListener("click", () => answer(false));
poll();
