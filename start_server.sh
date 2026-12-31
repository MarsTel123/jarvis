#!/bin/sh
# Chrome runs this to start Jarvis (see setup_autostart.py). Chrome talks to it over stdin and stdout:
# stdin closing means Chrome quit. stdout must stay open but silent, so it's parked on 3 and output is logged.
cd "$(dirname "$0")" || exit 1
umask 077
exec .venv/bin/python server.py --from-chrome 3>&1 >server.log 2>&1
