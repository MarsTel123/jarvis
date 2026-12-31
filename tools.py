"""Everything Jarvis can do. To add a skill: write a function, then describe it in TOOLS."""
import os
from datetime import datetime
from pathlib import Path

os.environ.setdefault("ANONYMIZED_TELEMETRY", "false")  # read when browser_use loads

HERE = Path(__file__).parent
MEMORY = HERE / "memory.txt"
PROFILE = HERE / "browser_profile"  # used by JARVIS_BROWSER=separate; logins you make there stay there

CHROME_SETUP = """
Chrome needs a one-time setting before Jarvis can use it:
  1. In Chrome, go to the page that just opened, or open this address: chrome://inspect/#remote-debugging
  2. Tick "Allow remote debugging for this browser instance".
  3. Come back here and press Enter. If Chrome asks to allow the connection, click Allow."""

# Sites Jarvis's browser should stay off. Add your own.
BLOCKED = ["*.chase.com", "*.bankofamerica.com", "*.wellsfargo.com", "*.paypal.com"]


def get_time():
    return datetime.now().strftime("%A %d %B %Y, %H:%M")


def remember(fact):
    with MEMORY.open("a", encoding="utf-8") as f:
        f.write(fact.replace("\n", " ") + "\n")
    return "Saved."


def recall():
    return MEMORY.read_text(encoding="utf-8") if MEMORY.exists() else "Nothing saved yet."


def use_browser(task):
    separate = os.getenv("JARVIS_BROWSER", "chrome").strip().lower() == "separate"
    where = "its own separate browser" if separate else "your Chrome, with your logins"
    print(f"\nJarvis wants to use {where}:\n  {task}")
    if input("Allow? Type y or n, then press Enter: ").strip().lower() not in {"y", "yes"}:
        return "The user said no. Ask what they would like instead."

    result = _run_browser(task, separate)
    if any("remote-debugging-setup:" in error for error in result.errors()):
        print(CHROME_SETUP)
        input("Press Enter when that's done: ")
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
    return agent.run_sync(max_steps=40)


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
