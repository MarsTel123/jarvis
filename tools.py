"""Everything Jarvis can do. To add a skill: write a function, then describe it in TOOLS."""
import asyncio
import os
import re
import threading
from datetime import datetime
from pathlib import Path

os.environ.setdefault("ANONYMIZED_TELEMETRY", "false")  # read when browser_use loads

HERE = Path(__file__).parent
MEMORY = HERE / "memory.txt"
MODE_FILE = HERE / "mode.txt"  # "auto" or "ask", kept between runs
PROFILE = HERE / "browser_profile"  # used by JARVIS_BROWSER=separate; logins you make there stay there

CHROME_SETUP = """Chrome needs a one-time setting before Jarvis can use it:
  1. In Chrome, go to the page that just opened, or open this address: chrome://inspect/#remote-debugging
  2. Tick "Allow remote debugging for this browser instance".
  3. Come back here and continue. If Chrome asks to allow the connection, click Allow."""

# Sites Jarvis's browser should stay off. Add your own.
BLOCKED = ["*.chase.com", "*.bankofamerica.com", "*.wellsfargo.com", "*.paypal.com"]


MODES = {
    "auto": "Auto mode: I'll use the browser without asking first.",
    "ask": "Ask mode: I'll ask before using the browser.",
}
MODE_PHRASES = {
    "auto mode": "auto", "auto mode on": "auto", "turn on auto mode": "auto",
    "ask mode": "ask", "ask mode on": "ask", "turn on ask mode": "ask",
    "auto mode off": "ask", "turn off auto mode": "ask",
}


def get_mode():
    if not MODE_FILE.exists():
        return "auto"
    # Anything unexpected in the file means ask, the careful choice.
    return "auto" if MODE_FILE.read_text(encoding="utf-8").strip() == "auto" else "ask"


def set_mode(mode):
    """Only the user changes this. Never add it to TOOLS, or a web page could talk Jarvis into it."""
    MODE_FILE.write_text(mode + "\n", encoding="utf-8")
    return MODES[mode]


def switch_mode(text):
    """If the request is just a mode command, switch and return what to say. Otherwise return None."""
    mode = MODE_PHRASES.get(" ".join(re.findall(r"\w+", text.lower())))
    return set_mode(mode) if mode else None


class Stopped(BaseException):
    """The user pressed Stop. Not an Exception, so it isn't reported to the model as a failed tool."""


stopping = threading.Event()  # set by request_stop, cleared when the next request starts
_browser_run = None  # (event loop, task) while the browser agent is working
_browser_lock = threading.Lock()


def request_stop():
    """Stop the current request, from any thread."""
    with _browser_lock:
        if stopping.is_set():
            return  # cancelling twice would interrupt the browser agent's cleanup
        stopping.set()
        if _browser_run:
            loop, task = _browser_run
            loop.call_soon_threadsafe(task.cancel)


def check_stop():
    if stopping.is_set():
        raise Stopped


def get_time():
    return datetime.now().strftime("%A %d %B %Y, %H:%M")


def remember(fact):
    with MEMORY.open("a", encoding="utf-8") as f:
        f.write(fact.replace("\n", " ") + "\n")
    return "Saved."


def recall():
    return MEMORY.read_text(encoding="utf-8") if MEMORY.exists() else "Nothing saved yet."


def ask_user(text, yes, no):
    print(f"\n{text}")
    return input(f"Type y ({yes}) or n ({no}), then press Enter: ").strip().lower() in {"y", "yes"}


def use_browser(task):
    separate = os.getenv("JARVIS_BROWSER", "chrome").strip().lower() == "separate"
    where = "its own separate browser" if separate else "your Chrome, with your logins"
    if get_mode() == "auto":
        print(f"\nUsing {where}:\n  {task}")
    elif not ask_user(f"Jarvis wants to use {where}:\n  {task}", yes="Allow", no="Deny"):
        return "The user said no. Ask what they would like instead."

    result = _run_browser(task, separate)
    if any("remote-debugging-setup:" in error for error in result.errors()):
        if get_mode() == "auto":
            return f"The browser task didn't run. Give the user these steps, then have them ask again.\n{CHROME_SETUP}"
        if not ask_user(CHROME_SETUP, yes="Done", no="Cancel"):
            return "The user cancelled setting up Chrome, so the browser task didn't run."
        result = _run_browser(task, separate)
    if result.has_errors():  # browser_use records what went wrong instead of raising it
        raise RuntimeError("; ".join(result.errors()))
    return result.final_result() or "The browser finished without a result."


def _run_browser(task, separate):
    from browser_use import Agent, Browser, ChatAnthropic  # slow to load, so only when needed

    if separate:
        browser = Browser("chromium", user_data_dir=PROFILE, headless=False,
                          prohibited_domains=BLOCKED)
    else:  # attach to the Chrome that's already open
        browser = Browser("chrome", prohibited_domains=BLOCKED)
    agent = Agent(
        task + "\n\nStop and report back before buying, sending, posting or deleting anything.",
        llm=ChatAnthropic(os.getenv("JARVIS_MODEL", "claude-sonnet-5-6")),
        browser=browser,
    )
    try:
        result = asyncio.run(_run_agent(agent))
    except (asyncio.CancelledError, Exception):
        check_stop()
        raise
    check_stop()
    return result


async def _run_agent(agent):
    global _browser_run
    with _browser_lock:
        check_stop()
        _browser_run = asyncio.get_running_loop(), asyncio.current_task()
    try:
        return await agent.run(max_steps=40)
    finally:
        with _browser_lock:
            _browser_run = None


FUNCS = {f.__name__: f for f in (get_time, remember, recall, use_browser)}


def _tool(name, description, **params):
    return {
        "name": name,
        "description": description,
        "input_schema": {
            "type": "object",
            "properties": {k: {"type": "string", "description": v} for k, v in params.items()},
            "required": list(params),
        },
    }


TOOLS = [
    _tool("get_time", "Get the current local date and time."),
    _tool("remember", "Save a lasting fact about the user.", fact="The fact, in one sentence"),
    _tool("recall", "Read every saved fact about the user."),
    _tool("use_browser",
          "Do a task in the user's Chrome browser: open sites, search, click, fill in forms, read pages.",
          task="One complete instruction, including any site, names and details needed"),
]
