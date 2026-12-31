import os
import signal
import sys
import threading
import time
import uuid

import anthropic
import numpy as np
import uvicorn
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.concurrency import run_in_threadpool

import tools
from jarvis import SYSTEM, ask

HOST, PORT = "127.0.0.1", 8765  # only reachable from this computer
# Set by "key" in extension/manifest.json, so it's the same wherever the extension is installed.
EXTENSION_ORIGIN = "chrome-extension://hknfeekfbnaadgmoeikieddfldhmjnim"
MAX_AUDIO = 4_000_000  # bytes in one request, about a minute of sound
PANEL_TIMEOUT = 6  # seconds without contact before another browser's panel may take over
SPOKEN = SYSTEM + (
    " Your replies are read aloud: use a sentence or two of plain speech, with no markdown, lists or links. "
    "Requests are transcribed from speech, so allow for misheard words."
)


def require_extension(request: Request):
    if request.headers.get("origin") != EXTENSION_ORIGIN:
        raise HTTPException(403, "Only the Jarvis extension can use this server.")


class Session:

    def __init__(self):
        self.lock = threading.Lock()
        self.messages = []  # what the model sees
        self.log = []  # what the panel shows
        self.working = False
        self.question = None  # waiting for a spoken answer
        self.answered = threading.Event()
        self.answer = False
        self.ears = None  # loaded when the panel first sends sound
        self.ears_lock = threading.Lock()
        self.heard = ""  # an answer to the open question that wasn't understood
        self.panel = None  # the one panel being listened to; sound from two would be mixed together
        self.panel_until = 0.0
        self.last_heard = None  # the panel the last sound came from

    def claim(self, panel):
        """Whether this panel is the one to listen to. The first keeps its place while it stays in touch."""
        with self.lock:
            now = time.monotonic()
            if panel != self.panel and now < self.panel_until:
                return False
            self.panel, self.panel_until = panel, now + PANEL_TIMEOUT
            return True

    def state(self):
        with self.lock:
            return {"log": list(self.log), "working": self.working,
                    "stopping": self.working and tools.stopping.is_set(), "question": self.question,
                    "mode": tools.get_mode(),
                    "heard": self.heard, "hearing": bool(self.ears and self.ears.detector.speaking)}

    def add(self, role, text):
        with self.lock:
            self.log.append({"role": role, "text": text})

    def start(self, client, text):
        with self.lock:
            if self.working:
                return False
            self.log.append({"role": "user", "text": text})
            switched = tools.switch_mode(text)
            if switched:
                self.log.append({"role": "jarvis", "text": switched})
                return True
            tools.stopping.clear()
            self.working = True
        threading.Thread(target=self._work, args=(client, text), daemon=True).start()
        return True

    def _work(self, client, text):
        start = len(self.messages)
        try:
            self.add("jarvis", ask(client, self.messages, text, SPOKEN) or "(No answer.)")
        except tools.Stopped:
            del self.messages[start:]
            self.add("jarvis", "Stopped.")
        except Exception as e:  # show it in the panel; a dead thread would look like endless thinking
            del self.messages[start:]
            print(f"Request failed: {type(e).__name__}: {e}")
            self.add("error", f"{type(e).__name__}: {e}")
        finally:
            with self.lock:
                self.working = False

    def stop(self):
        with self.lock:
            if not self.working:
                return
            tools.request_stop()
            self.question = None
            self.answer = False
            self.answered.set()  # wakes ask_user, which then stops

    def ask_user(self, text, yes, no):
        from voice import WAKE_WORD

        name = (WAKE_WORD or "jarvis").title()
        with self.lock:
            tools.check_stop()
            self.answered.clear()
            self.question = {"id": uuid.uuid4().hex, "text": text, "yes": yes, "no": no,
                             "how": f'Say "{name}, {yes.lower()}" or "{name}, {no.lower()}".'}
            self.heard = ""
        self.answered.wait()
        tools.check_stop()
        return self.answer

    def reply(self, question_id, yes):
        with self.lock:
            if not self.question or self.question["id"] != question_id:
                return False
            label = self.question["yes"] if yes else self.question["no"]
            self.log.append({"role": "question", "text": f"{self.question['text']}\n\nYou said: {label}"})
            self.question = None
            self.answer = yes
            self.answered.set()
            return True

    def hear(self, client, audio, panel=""):
        from voice import BLOCK, RATE, Ears, extract_answer  # slow to load, so only when needed

        with self.ears_lock:
            if not self.ears:
                self.ears = Ears()
            if panel != self.last_heard:
                self.ears.reset()
                self.last_heard = panel
            state = self.state()
            question = state["question"]
            if state["working"] and not question:
                self.ears.reset()
                return
            size = round(RATE * BLOCK)
            for i in range(0, len(audio), size):
                said = self.ears.hear(audio[i:i + size])
                if not said:
                    continue
                if question:
                    answer = extract_answer(said, question["yes"], question["no"])
                    if answer is None:
                        self.heard = said
                        continue
                    self.reply(question["id"], answer)
                    self.ears.reset()
                    return  # the rest was said before whatever comes next
                request = self.ears.request_in(said)
                if request:
                    self.start(client, request)
                    self.ears.reset()
                    return
                if request == "":
                    self.add("jarvis", "Yes?")
                    return


# No docs pages: nothing but the extension should be served.
app = FastAPI(dependencies=[Depends(require_extension)], docs_url=None, redoc_url=None, openapi_url=None)
session = Session()
tools.ask_user = session.ask_user


@app.post("/listen")
async def listen(request: Request, panel: str = ""):
    body = bytearray()
    async for chunk in request.stream():
        body += chunk
        if len(body) > MAX_AUDIO:
            raise HTTPException(413, "Too much sound at once.")
    if len(body) % 4:
        raise HTTPException(422, "That isn't 32-bit sound.")
    if not session.claim(panel):
        return session.state() | {"listening": False}
    audio = np.nan_to_num(np.frombuffer(bytes(body), dtype="<f4"), posinf=0, neginf=0).clip(-1, 1)
    try:
        await run_in_threadpool(session.hear, app.state.client, audio, panel)
    except Exception as e:  # a missing package or speech model
        print(f"Voice problem: {type(e).__name__}: {e}")
        raise HTTPException(503, f"Voice problem: {e}") from e
    return session.state() | {"listening": True}


@app.post("/state")  # POST because Chrome leaves the Origin header off some GETs
def state(panel: str = ""):
    return session.state() | ({"listening": session.claim(panel)} if panel else {})


@app.post("/stop")
def stop():
    session.stop()
    return session.state()


@app.post("/mode/{mode}")
def change_mode(mode: str):
    if mode not in tools.MODES:
        raise HTTPException(422, "The mode is auto or ask.")
    tools.set_mode(mode)
    return session.state()


def stop_with_chrome():
    while os.read(0, 4096):
        pass
    os.kill(os.getpid(), signal.SIGTERM)


def main():
    if not os.getenv("ANTHROPIC_API_KEY"):
        raise SystemExit("No API key found. Create .env and add ANTHROPIC_API_KEY=your-key.")
    app.state.client = anthropic.Anthropic()
    if "--from-chrome" in sys.argv[1:]:
        threading.Thread(target=stop_with_chrome, daemon=True).start()
    print("Jarvis is running. Click the Jarvis icon in Chrome. Press Ctrl+C here to stop.")
    uvicorn.run(app, host=HOST, port=PORT, log_level="warning", timeout_graceful_shutdown=2)


if __name__ == "__main__":
    main()
