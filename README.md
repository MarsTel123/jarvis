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

## Letting Jarvis use your Chrome

Jarvis works in the Chrome you already have open, so it sees your tabs and logins. Set it up once:

1. In Chrome, open `chrome://inspect/#remote-debugging`.
2. Tick "Allow remote debugging for this browser instance".
3. Ask Jarvis for something, type `y` in the terminal, and click Allow if Chrome asks.

Keep `"subProcess": false` in `.vscode/launch.json`: without it, VS Code's debugger breaks the Chrome
connection.

Optional settings in `.env`:

- `JARVIS_BROWSER=separate`: use a separate browser window without your logins instead of your Chrome.
- `JARVIS_WAKE_WORD`: a different wake word. Leave it blank (`JARVIS_WAKE_WORD=`) to respond to everything it hears.
- `JARVIS_SPEECH_MODEL`: `small.en` is more accurate and slower; `tiny.en` is faster. Default `base.en`.

## Files

- `jarvis.py`: the chat loop and personality
- `voice.py`: the microphone, wake word and speech-to-text
- `tools.py`: what Jarvis can do, and the sites its browser is blocked from

## Safety

- Speech is turned into text on your computer. Only requests addressed to Jarvis are sent to Anthropic,
  as text. The microphone is off while Jarvis is working.
- The browser y/n prompt is always typed, so a misheard word can't approve it.
- The browser agent writes and runs Python on your computer, under your user account. It is not
  sandboxed: the y/n prompt is the real check, and it approves the whole browser task.
- The blocked-site list and "stop before buying" instruction reduce accidents. They are not guarantees.
- Jarvis uses your own Chrome, so an approved task can act in any account you're signed in to. Set
  `JARVIS_BROWSER=separate` to keep it away from those.
