"""Everything Jarvis can do. To add a skill: write a function, then describe it in TOOLS."""
import os
from datetime import datetime
from pathlib import Path

os.environ.setdefault("ANONYMIZED_TELEMETRY", "false")  # read when browser_use loads

HERE = Path(__file__).parent
MEMORY = HERE / "memory.txt"
PROFILE = HERE / "browser_profile"  # Jarvis's own browser; logins you make there stay there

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
    print(f"\nJarvis wants to use the browser:\n  {task}")
    if input("Allow? (y/n) ").strip().lower() != "y":
        return "The user said no. Ask what they would like instead."

    from browser_use import Agent, Browser, ChatAnthropic  # slow to load, so only when needed

    agent = Agent(
        task + "\n\nStop and report back before buying, sending, posting or deleting anything.",
        llm=ChatAnthropic(os.getenv("JARVIS_MODEL", "claude-sonnet-5-6")),
        browser=Browser("chromium", user_data_dir=PROFILE, headless=False,
                        prohibited_domains=BLOCKED),
    )
    return agent.run_sync(max_steps=40).final_result() or "The browser finished without a result."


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
          "Do a task in a real web browser: open sites, search, click, fill in forms, read pages.",
          task="One complete instruction, including any site, names and details needed"),
]
