"""Let Chrome start the Jarvis server when it opens. Run once, and again if you move this folder. Mac only."""
import json
import sys
from pathlib import Path

from server import EXTENSION_ORIGIN

NAME = "com.jarvis.server"
HERE = Path(__file__).resolve().parent
FOLDER = Path.home() / "Library/Application Support/Google/Chrome/NativeMessagingHosts"


def main():
    if sys.platform != "darwin":
        raise SystemExit("Autostart is only set up for Mac. Start server.py yourself instead.")
    for name in ("Downloads", "Desktop", "Documents"):
        if HERE.is_relative_to(Path.home() / name):
            raise SystemExit(f"macOS won't let Chrome start programs in {name}. Move this folder somewhere else, "
                             f"such as {Path.home() / HERE.name}, and run this again.")
    FOLDER.mkdir(parents=True, exist_ok=True)
    path = FOLDER / f"{NAME}.json"
    path.write_text(json.dumps({
        "name": NAME,
        "description": "Starts the Jarvis server",
        "path": str(HERE / "start_server.sh"),
        "type": "stdio",
        "allowed_origins": [f"{EXTENSION_ORIGIN}/"],  # no other extension can start it
    }, indent=2) + "\n", encoding="utf-8")
    print(f"Done. Chrome can now start Jarvis.\nTo undo, delete {path}")


if __name__ == "__main__":
    main()
