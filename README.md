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
6. Press F5.

## Files

- `jarvis.py`: the chat loop and personality
- `tools.py`: what Jarvis can do, and the sites its browser is blocked from

## Safety

- The browser agent writes and runs Python on your computer, under your user account. It is not
  sandboxed: the y/n prompt is the real check, and it approves the whole browser task.
- The blocked-site list and "stop before buying" instruction reduce accidents. They are not guarantees.
- Jarvis uses its own browser profile, so it only has logins you make in that window.
