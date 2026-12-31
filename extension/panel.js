const SERVER = "http://127.0.0.1:8765";
const LOOP_MS = 250;
const RATE = 16000; // samples per second, what the server expects
const MAX_WAITING = RATE * 20; // most sound to hold while the server is busy
const CHECK_IN_MS = 2000; // how often to tell the server this panel is still open
const PANEL = `?panel=${crypto.randomUUID()}`; // the server listens to one panel at a time
const ECHO_MS = 400; // wait after speaking, so Jarvis doesn't hear itself

const $ = (id) => document.getElementById(id);
const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
let shown = null; // JSON of the log on screen, to skip needless redraws
let spoken = null; // how many log entries have been dealt with; null until the first state arrives
let askedId = null; // the question already read out
let waiting = []; // samples not sent yet
let mic = null; // the live microphone track
let askedForMic = false;

async function call(path, body) {
  let response;
  try {
    response = await fetch(SERVER + path, {
      method: "POST",
      headers: { "Content-Type": "application/octet-stream" },
      body,
    });
  } catch {
    chrome.runtime.sendMessage("start-server").catch(() => {}); // no reply is expected
    throw new Error("Starting Jarvis… If this doesn't go away, see server.log in the Jarvis folder.");
  }
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(typeof data.detail === "string" ? data.detail : `Server error (${response.status})`);
  }
  return data;
}

// --- Microphone

async function openMic() {
  if (mic?.readyState === "live") return;
  mic = null;
  const permission = await navigator.permissions.query({ name: "microphone" });
  if (permission.state !== "granted") {
    if (permission.state === "prompt" && !askedForMic) {
      askedForMic = true;
      chrome.tabs.create({ url: "mic.html" });
    }
    throw new Error(
      permission.state === "denied"
        ? "The microphone is blocked. Allow it for Jarvis in Chrome's site settings."
        : "Allow the microphone in the tab that opened. To ask again, reopen this panel.",
    );
  }
  let stream;
  try {
    stream = await navigator.mediaDevices.getUserMedia({
      audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true },
    });
  } catch (error) {
    throw new Error(
      `Can't use the microphone (${error.message}). Check that Chrome is allowed in System Settings > ` +
        "Privacy & Security > Microphone.",
    );
  }
  mic = stream.getAudioTracks()[0];
  waiting = [];
  readMic(mic).catch((error) => {
    console.error("Microphone stopped:", error);
    mic?.stop(); // the next loop opens it again
  });
}

// Reads the track directly: an AudioContext would stay paused until someone clicked in the panel.
async function readMic(track) {
  const reader = new MediaStreamTrackProcessor({ track }).readable.getReader();
  let sum = 0;
  let count = 0;
  let phase = 0;
  for (;;) {
    const { value: audio, done } = await reader.read();
    if (done) return;
    const samples = new Float32Array(audio.numberOfFrames);
    audio.copyTo(samples, { planeIndex: 0, format: "f32-planar" });
    const step = RATE / audio.sampleRate;
    audio.close();
    for (const sample of samples) { // average neighbouring samples down to RATE
      sum += sample;
      count += 1;
      phase += step;
      if (phase >= 1) {
        waiting.push(sum / count);
        sum = count = 0;
        phase -= 1;
      }
    }
    if (waiting.length > MAX_WAITING) waiting = waiting.slice(-MAX_WAITING);
  }
}

function takeSound() {
  const size = waiting.length - (waiting.length % (RATE / 20)); // whole 50 ms blocks, as the server uses
  return new Float32Array(waiting.splice(0, size));
}

// --- Speech

// Off unless turned on with the button. Shared by every window's panel and kept between runs.
const speechOn = () => localStorage.getItem("speech") === "on";

function renderSpeech() {
  $("speech").textContent = speechOn() ? "Voice on" : "Voice off";
  $("speech").title = speechOn()
    ? "Jarvis reads replies out loud. Click to stop."
    : "Jarvis only writes replies. Click to have them read out loud.";
}

function speak(text) {
  const words = text.replace(/\b[a-z]+:\/\/\S+/gi, "the address shown here");
  return new Promise((resolve) => {
    // Some voices never report that they finished.
    const timer = setTimeout(() => {
      chrome.tts.stop();
      resolve();
    }, 5000 + words.length * 150);
    const finish = () => {
      clearTimeout(timer);
      resolve();
    };
    chrome.tts.speak(words, {
      onEvent: ({ type }) => {
        if (["end", "interrupted", "cancelled", "error"].includes(type)) finish();
      },
    }, () => {
      if (chrome.runtime.lastError) {
        console.error("Couldn't speak:", chrome.runtime.lastError.message);
        finish();
      }
    });
  });
}

// Read out anything new, if speech is on. The microphone is ignored meanwhile.
async function speakNews({ log, question }) {
  if (spoken === null) spoken = log.length; // don't repeat an old conversation when the panel opens
  const news = log.slice(spoken).filter(({ role }) => role === "jarvis" || role === "error").map(({ text }) => text);
  spoken = log.length;
  if (question && question.id !== askedId) news.push(`${question.text}\n${question.how}`);
  askedId = question?.id ?? null;
  if (!news.length || !speechOn()) return;
  setStatus("Speaking…");
  for (const text of news) {
    if (speechOn()) await speak(text); // it can be turned off partway through
  }
  await sleep(ECHO_MS);
  waiting = [];
}

// --- Screen

function renderMode(mode) {
  const auto = mode === "auto";
  $("mode").hidden = false;
  $("mode").dataset.mode = mode;
  $("mode").textContent = auto ? "Auto mode" : "Ask mode";
  $("mode").title = auto
    ? "Jarvis uses the browser without asking. Click to make it ask first."
    : "Jarvis asks before using the browser. Click to stop it asking.";
}

function render({ log, working, stopping, question, heard, hearing, mode }) {
  renderMode(mode);
  $("stop").hidden = !working;
  $("stop").disabled = stopping;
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

  $("question").hidden = !question;
  if (question && $("question-text").textContent !== question.text) $("question-text").textContent = question.text;
  if (question) $("question-how").textContent = question.how;

  if (stopping) setStatus("Stopping…");
  else if (hearing) setStatus("Hearing you…");
  else if (question) setStatus(heard ? `I heard “${heard}”. ${question.how}` : "Waiting for your answer");
  else setStatus(working ? "Working…" : "Listening. Say “Jarvis” and your request.");
}

function setStatus(text, isError = false) {
  if ($("status").textContent !== text) $("status").textContent = text;
  $("status").classList.toggle("error", isError);
}

// --- Main loop

async function run() {
  let state = null;
  // Keeps this panel's place while it is speaking, when the loop below is paused.
  setInterval(() => call(`/state${PANEL}`).catch(() => {}), CHECK_IN_MS);
  for (;;) {
    try {
      state ??= await call(`/state${PANEL}`);
      if (state.listening === false) {
        mic?.stop();
        waiting = [];
        render(state);
        if (!state.working) setStatus("Jarvis is listening in another browser. Close its panel there to talk here.");
        spoken = state.log.length; // the other panel reads these out
        askedId = state.question?.id ?? null;
        await sleep(1000);
        state = null;
        continue;
      }
      await openMic();
      if (state.working && !state.question) {
        waiting = [];
        state = await call(`/state${PANEL}`);
      } else {
        state = await call(`/listen${PANEL}`, takeSound());
      }
      render(state);
      await speakNews(state);
      await sleep(LOOP_MS);
    } catch (error) {
      state = null;
      setStatus(error.message, true);
      await sleep(1000);
    }
  }
}

$("speech").addEventListener("click", () => {
  localStorage.setItem("speech", speechOn() ? "off" : "on");
  if (!speechOn()) chrome.tts.stop();
  renderSpeech();
});
addEventListener("storage", renderSpeech); // changed in another window's panel
renderSpeech();
$("mode").addEventListener("click", async () => {
  try {
    renderMode((await call(`/mode/${$("mode").dataset.mode === "auto" ? "ask" : "auto"}`)).mode);
  } catch (error) {
    setStatus(error.message, true);
  }
});
$("stop").addEventListener("click", async () => {
  $("stop").disabled = true;
  chrome.tts.stop(); // it may be reading out a question
  try {
    render(await call("/stop"));
  } catch (error) {
    $("stop").disabled = false;
    setStatus(error.message, true);
  }
});
addEventListener("pagehide", () => chrome.tts.stop());
setStatus("Connecting…");
// Every window has its own panel. Only one may listen and speak, and the next takes over when it closes.
navigator.locks.request("voice", { ifAvailable: true }, (lock) => {
  if (lock) return run();
  setStatus("Jarvis is listening in another window.");
  navigator.locks.request("voice", run);
});
