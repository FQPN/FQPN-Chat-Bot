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

# What only the app on a PC can do (it needs the microphone, the keyboard or the game window). The dashboard shows these
# pages with an "APP" tag and a "Download the app" card; their /api/ answer "app_only". (1.22.0: Overlays, the Arena
# and Channel points work on the server too: OBS opens them through the streamer's own private link, see ovlink.)
APP_ONLY = ("voice", "hotkeys", "radar")
_PATHS = ("/api/voice", "/api/sound/", "/api/radar", "/api/titlebar", "/api/show", "/api/update/", "/api/cloud")
PUBLIC_GW = (os.environ.get("FQPN_PUBLIC_GW") or "https://gw.fqpnbot.com").rstrip("/")


def _keyfile():
    return HOME / "data" / "ovkey.txt" if HOME else None


def ovkey(new: bool = False) -> str:
    """The secret part of the streamer's overlay link (OBS). Made once; "New link" makes another (the old one stops)."""
    import secrets
    f = _keyfile()
    if f is None:
        return ""
    if not new:
        try:
            k = f.read_text(encoding="utf-8").strip()
            if len(k) >= 20:
                return k
        except OSError:
            pass
    k = secrets.token_urlsafe(18)
    tmp = f.with_suffix(".tmp")
    tmp.write_text(k, encoding="utf-8")
    os.replace(tmp, f)
    return k


def ovlink() -> str:
    """https://gw.fqpnbot.com/ov/<secret>: + /overlay (the Arena, counters...) or /chat (the Chat box)."""
    return f"{PUBLIC_GW}/ov/{ovkey()}" if ON and HOME else ""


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
    import re
    v = os.environ.get("FQPN_VERSION") or ""
    if re.fullmatch(r"\d+\.\d+\.\d+", v):          # 1.22.0: the release the server runs (from server/supervisor.py), so the
        from . import version                          # dashboard knows its version and shows What's new after each release
        version.VERSION = v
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
