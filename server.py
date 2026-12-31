"""Jarvis as a local server, for the Chrome extension in extension/. Run this file."""
import os
import signal
import sys
import threading
import uuid

import anthropic
import uvicorn
from fastapi import Depends, FastAPI, HTTPException, Request
from pydantic import BaseModel, Field

import tools
from jarvis import ask

HOST, PORT = "127.0.0.1", 8765  # only reachable from this computer
# Set by "key" in extension/manifest.json, so it's the same wherever the extension is installed.
EXTENSION_ORIGIN = "chrome-extension://hknfeekfbnaadgmoeikieddfldhmjnim"


def require_extension(request: Request):
    """Any website can send requests to this computer, so accept only our extension's."""
    if request.headers.get("origin") != EXTENSION_ORIGIN:
        raise HTTPException(403, "Only the Jarvis extension can use this server.")


class Session:
    """The one conversation this server holds. It outlives the panel being closed."""

    def __init__(self):
        self.lock = threading.Lock()
        self.messages = []  # what the model sees
        self.log = []  # what the panel shows
        self.working = False
        self.question = None  # waiting for a button press
        self.answered = threading.Event()
        self.answer = False

    def state(self):
        with self.lock:
            return {"log": list(self.log), "working": self.working, "question": self.question}

    def add(self, role, text):
        with self.lock:
            self.log.append({"role": role, "text": text})

    def start(self, client, text):
        """Begin working on a request. Return False if Jarvis is still busy with the last one."""
        with self.lock:
            if self.working:
                return False
            self.working = True
            self.log.append({"role": "user", "text": text})
        threading.Thread(target=self._work, args=(client, text), daemon=True).start()
        return True

    def _work(self, client, text):
        start = len(self.messages)
        try:
            self.add("jarvis", ask(client, self.messages, text) or "(No answer.)")
        except Exception as e:  # show it in the panel; a dead thread would look like endless thinking
            del self.messages[start:]
            print(f"Request failed: {type(e).__name__}: {e}")
            self.add("error", f"{type(e).__name__}: {e}")
        finally:
            with self.lock:
                self.working = False

    def ask_user(self, text, yes, no):
        """Show a question with two buttons in the panel and wait for one to be pressed."""
        with self.lock:
            self.answered.clear()
            self.question = {"id": uuid.uuid4().hex, "text": text, "yes": yes, "no": no}
        self.answered.wait()
        return self.answer

    def reply(self, question_id, yes):
        """Record a button press. Return False if that question is no longer open."""
        with self.lock:
            if not self.question or self.question["id"] != question_id:
                return False
            label = self.question["yes"] if yes else self.question["no"]
            self.log.append({"role": "question", "text": f"{self.question['text']}\n\nYou chose: {label}"})
            self.question = None
            self.answer = yes
            self.answered.set()
            return True


class ChatRequest(BaseModel):
    text: str = Field(max_length=20_000)


class AnswerRequest(BaseModel):
    id: str
    yes: bool


# No docs pages: nothing but the extension should be served.
app = FastAPI(dependencies=[Depends(require_extension)], docs_url=None, redoc_url=None, openapi_url=None)
session = Session()
tools.ask_user = session.ask_user


@app.post("/chat", status_code=202)
def chat(body: ChatRequest):
    """Start a request. It can take minutes, so the reply shows up in /state."""
    text = body.text.strip()
    if not text:
        raise HTTPException(422, "Type a message first.")
    if not session.start(app.state.client, text):
        raise HTTPException(409, "Jarvis is still working on the last request.")
    return session.state()


@app.post("/state")  # POST because Chrome leaves the Origin header off some GETs
def state():
    return session.state()


@app.post("/answer")
def answer(body: AnswerRequest):
    if not session.reply(body.id, body.yes):
        raise HTTPException(409, "That question was already answered.")
    return session.state()


def stop_with_chrome():
    """Stop this server when Chrome quits, which closes the pipe Chrome gave us as stdin."""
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
