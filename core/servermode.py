"""Server mode (1.22.0, step 1 of the web version): the bot runs on a server with no window and no PC.

The server runs one copy of main.py per streamer (server/supervisor.py starts them), each with its own folder and
port, so one streamer's data, login or crash can never touch another's. This file is what such a copy reads at start:

    FQPN_SERVER=1          this copy runs on the server
    FQPN_HOME=<folder>     the streamer's own folder: <folder>/data and <folder>/authentication
    FQPN_PORT=<port>       the dashboard's port (on the server only; the website reaches it, nobody else)

What changes on the server:
  - nothing that needs a PC: no Windows start-up entry, no app updates (the server is updated as a whole), no Voice
    and Hotkeys, no Game Radar, no Overlays / Chat box / Arena pictures for OBS, no Channel points;
  - pop-ups go to the log instead;
  - the dashboard keeps its one port (no "next free port": the website must find it where it was told).
Off the server (the normal app) none of this does anything."""
import logging
import os
from pathlib import Path

log = logging.getLogger("twitchbot.server")

ON = os.environ.get("FQPN_SERVER") == "1"
HOME = Path(os.environ["FQPN_HOME"]).resolve() if ON and os.environ.get("FQPN_HOME") else None

# What only the app on a PC can do. The dashboard hides these pages and their /api/ answer "app_only".
APP_ONLY = ("voice", "hotkeys", "radar", "overlays", "points")
_PATHS = ("/api/voice", "/api/sound/", "/api/radar", "/api/points", "/api/overlay", "/api/chatbox/", "/api/arena/",
          "/overlay", "/chat", "/art/", "/api/titlebar", "/api/show", "/api/update/", "/api/cloud")


def port():
    try:
        p = int(os.environ.get("FQPN_PORT") or 0)
    except ValueError:
        return None
    return p if 1024 <= p <= 65535 else None


def app_only_path(path: str) -> bool:
    """True = this page or /api/ call is for the app on a PC only (refused on the server)."""
    if not ON:
        return False
    p = str(path or "")
    return any(p == x.rstrip("/") or p.startswith(x if x.endswith("/") else x + "/") or p == x for x in _PATHS)


def allows(feature: str) -> bool:
    return not (ON and feature in APP_ONLY)


def apply() -> None:
    """Called first thing in main.py on the server: every file goes to the streamer's own folder."""
    if not ON:
        return
    if HOME is None:
        raise SystemExit("Server mode needs FQPN_HOME (the streamer's folder).")
    from . import store, dashboard, notify
    (HOME / "data").mkdir(parents=True, exist_ok=True)
    (HOME / "authentication").mkdir(parents=True, exist_ok=True)
    store.DATA_DIR = HOME / "data"
    try:
        from . import auth
        auth.AUTH_DIR = HOME / "authentication"
    except ImportError:
        pass
    p = port()
    if p is None:
        raise SystemExit("Server mode needs FQPN_PORT (1024-65535).")
    dashboard.PORT, dashboard.PORT_TRIES = p, 1

    def _log_only(prefs, title, message=""):
        log.info("notice: %s %s", title, message)
        return False
    notify.send = _log_only
    log.info("Server mode: %s, port %d", HOME, p)
