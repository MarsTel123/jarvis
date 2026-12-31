# Jarvis

Needs Python 3.11 or newer, Google Chrome, and an Anthropic API key (console.anthropic.com).

1. In VS Code: File > Open Folder, and pick this folder.
2. Install the "Python" extension by Microsoft if VS Code doesn't have it.
3. Open Terminal > New Terminal and run:

   Windows:
   ```
   py -m venv .venv
   .venv\Scripts\python -m pip install -r requirements.txt
   copy .env.example .env
   ```
   Mac or Linux:
   ```
   python3 -m venv .venv
   .venv/bin/python -m pip install -r requirements.txt
   cp .env.example .env
   ```
4. Open `.env` and paste your key after `ANTHROPIC_API_KEY=`. Save it. Never share this file.
5. Press Ctrl+Shift+P (Cmd+Shift+P on Mac), choose "Python: Select Interpreter", and pick the one in `.venv`.
6. Press F5. The first start downloads a speech model (about 150 MB). On a Mac, allow microphone
   access when asked.

## Talking to Jarvis

- Say "Jarvis" with your request: "Jarvis, what time is it?" or "What time is it, Jarvis?"
- Or say just "Jarvis", wait for "Yes?", then speak.
- Say "Jarvis, quit" or press Ctrl+C to stop.
- To type instead, run `.venv/bin/python jarvis.py --text` (Windows: `.venv\Scripts\python`).

## Chrome extension

1. On a Mac, run `.venv/bin/python setup_autostart.py` once. Chrome then starts the server when it opens and
   stops it when it quits. Run it again if you move this folder. The folder can't be in
   Downloads, Desktop or Documents, because macOS blocks Chrome from starting programs there.
2. In Chrome, open `chrome://extensions`, turn on "Developer mode", click "Load unpacked" and pick the
   `extension` folder. You only do this once.
3. Click the Jarvis icon in the toolbar. If it's hidden, click the puzzle piece and pin it.

4. The first time, a tab opens to ask for the microphone. Click Allow. If macOS asks too, allow Chrome.

You talk to the panel: say "Jarvis" with your request, the same as in the terminal, and it answers in writing.
To have replies and questions read out loud too, click "Voice off" at the bottom so it says "Voice on".
It listens only while the panel is open; close the panel to stop. With panels open in several windows, one
of them listens. That also goes for panels in different browsers, such as Chrome and Dia. The conversation lasts until Chrome quits.

While Jarvis is working, a Stop button appears at the bottom of the panel. It ends the current request, including
a browser task. Anything already done in the browser stays done.

In ask mode, when Jarvis asks permission, say exactly "Jarvis, allow" or "Jarvis, deny".

If the panel won't connect, look in `server.log`. To run the server yourself instead (always needed on Windows),
use `.venv/bin/python server.py` (Windows: `.venv\Scripts\python server.py`) and leave it running.

## Auto mode and ask mode

- Auto mode (the default): Jarvis uses the browser without asking first.
- Ask mode: Jarvis asks you to approve each browser task.

To switch, say "Jarvis, auto mode" or "Jarvis, ask mode", type `auto mode` or `ask mode` in the terminal, or click
the mode button at the bottom of the Chrome panel. Jarvis remembers your choice in `mode.txt`. Switching doesn't
answer a question that is already open.

## Letting Jarvis use your Chrome

Jarvis works in the Chrome you already have open, so it sees your tabs and logins. Set it up once:

1. In Chrome, open `chrome://inspect/#remote-debugging`.
2. Tick "Allow remote debugging for this browser instance".
3. Ask Jarvis for something, and click Allow if Chrome asks. In ask mode, approve it first (type `y` in the
   terminal, or say "Jarvis, allow" in the panel).

Keep `"subProcess": false` in `.vscode/launch.json`: without it, VS Code's debugger breaks the Chrome
connection.

Optional settings in `.env`:

- `JARVIS_BROWSER=separate`: use a separate browser window without your logins instead of your Chrome.
- `JARVIS_WAKE_WORD`: a different wake word. Leave it blank (`JARVIS_WAKE_WORD=`) to respond to everything it hears.
- `JARVIS_SPEECH_MODEL`: `small.en` is more accurate and slower; `tiny.en` is faster. Default `base.en`.

## Files

- `jarvis.py`: the chat loop and personality
- `server.py`: runs Jarvis for the Chrome extension
- `extension/`: the Chrome extension, including its microphone and speech
- `setup_autostart.py`, `start_server.sh`: let Chrome start the server
- `voice.py`: the microphone, wake word and speech-to-text
- `tools.py`: what Jarvis can do, and the sites its browser is blocked from

## Safety

- Speech is turned into text on your computer. Only requests addressed to Jarvis are sent to Anthropic,
  as text. Jarvis ignores the microphone while it is working or speaking.
- In auto mode, nothing asks you before a browser task runs. Use ask mode if you want to check each one.
- In ask mode in the terminal, browser approval is typed. In the Chrome panel it is spoken: only the exact phrase
  "Jarvis, allow" approves, but anyone in earshot, or a recording, could say it.
- The server only accepts requests from the Jarvis extension, and only from this computer.
- The browser agent writes and runs Python on your computer, under your user account. It is not
  sandboxed. In ask mode your approval is the real check, and it approves the whole browser task. In auto mode
  there is no such check.
- The blocked-site list and "stop before buying" instruction reduce accidents. They are not guarantees.
- Jarvis uses your own Chrome, so a browser task can act in any account you're signed in to. Set
  `JARVIS_BROWSER=separate` to keep it away from those.
