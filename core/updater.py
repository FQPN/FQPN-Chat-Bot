"""Checks GitHub for a newer release, downloads its installer in the background, and runs it silently.
Your commands, timers and Twitch login live outside the program folder, so an update never touches them.
Uses only the standard library, so it also works inside the installed app."""

import asyncio
import hashlib
import json
import logging
import re
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

from . import notify
from . import version as _version

log = logging.getLogger("updater")

REPO = "FQPN/FQPN-Chat-Bot"
API_URL = f"https://api.github.com/repos/{REPO}/releases/latest"
ALLOWED_PREFIX = f"https://github.com/{REPO}/releases/download/"     # downloads must come from this project's releases
ASSET_RE = re.compile(r"^FQPN-Chat-Bot-Setup-.+\.exe$")
TAG_URL = f"https://api.github.com/repos/{REPO}/releases/tags/v"      # 1.22.4: is a version still published?
BACKUPS_KEEP = 5
BACK_TRIES = 2                       # 1.22.4: going back by itself is tried this often, then only offered (never a restart loop)
BACK_AFTER = 90                      # seconds after start before it goes back by itself (by then the app knows whether you are live)
BUILD_RE = re.compile(r"fqpn-build:([0-9a-f]{7,40})")
CHECK_EVERY = 15 * 60                # a new release shows up within 15 minutes (GitHub allows 60 checks an hour per PC;
                                     # a "nothing changed" answer (304) does not count, see fetch_latest)
NUDGE_GAP = 120                      # opening or restoring the window checks at once, but at most every 2 minutes
FIRST_CHECK_DELAY = 20               # seconds after start before the first look (so start-up stays quick)
UPDATES_DIR = Path("updates")        # the launcher points this at the user's data folder
HEADERS = {"User-Agent": "FQPNsChatBot-updater", "Accept": "application/vnd.github+json"}

STARTED = time.time()
U: dict = {}                          # the one shared update state (dashboard, main loop and launcher all read it)


def new_state() -> dict:
    return {"status": "idle", "current": current(), "latest": None, "notes": "", "progress": 0,
            "error": None, "path": None, "asset": None, "checked": None, "announced": None,
            "back": None}            # 1.22.4: "withdrawn" (this version was cancelled: go back) | "reissue" (the same number, published again)


def current() -> str:
    return str(_version.VERSION)


def build() -> str:
    """1.22.4: which build this is (the release's commit). A version that is cancelled and published again with the same
    number has another one. Empty when running from source or from a build before 1.22.4."""
    return str(getattr(_version, "BUILD", "") or "")


def is_dev(v: str | None = None) -> bool:
    return (v or current()).startswith("0.0.0")


def parse(v) -> tuple | None:
    m = re.match(r"v?(\d+)\.(\d+)\.(\d+)", str(v))
    return tuple(int(x) for x in m.groups()) if m else None


def newer(latest, cur) -> bool:
    a, b = parse(latest), parse(cur)
    return bool(a and b and a > b)


def pick_asset(release: dict):
    """The installer attached to a release, or None."""
    for a in release.get("assets") or []:
        name, url = str(a.get("name", "")), str(a.get("browser_download_url", ""))
        if ASSET_RE.match(name) and url.startswith(ALLOWED_PREFIX):
            digest = str(a.get("digest") or "")
            sha = digest.split(":", 1)[1].lower() if digest.lower().startswith("sha256:") else ""
            return {"name": name, "url": url, "size": int(a.get("size") or 0), "sha256": sha}
    return None


def _get_json(url: str) -> dict:
    with urllib.request.urlopen(urllib.request.Request(url, headers=HEADERS), timeout=20) as r:
        return json.load(r)


_CACHE: dict = {"etag": None, "info": None}     # the last answer, so GitHub can say "nothing changed" (304)


def fetch_latest() -> dict:
    headers = dict(HEADERS)
    if _CACHE["etag"] and _CACHE["info"] is not None:
        headers["If-None-Match"] = _CACHE["etag"]
    try:
        with urllib.request.urlopen(urllib.request.Request(API_URL, headers=headers), timeout=20) as r:
            rel = json.load(r)
            etag = r.headers.get("ETag")
    except urllib.error.HTTPError as e:
        if e.code == 304 and _CACHE["info"] is not None:
            return _CACHE["info"]          # the same release as last time
        raise
    info = {"version": str(rel.get("tag_name", "")).lstrip("v"), "notes": str(rel.get("body") or "")[:20000],
            "asset": pick_asset(rel), "build": (BUILD_RE.search(str(rel.get("body") or "")) or [None, ""])[1]}
    _CACHE.update(etag=etag, info=info)
    return info


def withdrawn(ver: str) -> bool:
    """1.22.4: True only when GitHub says clearly (404) that this version's release is gone. Anything else: no."""
    if not parse(ver):
        return False
    try:
        _get_json(TAG_URL + ver)
    except urllib.error.HTTPError as e:
        return e.code == 404
    except Exception:
        return False
    return False


def save_copy(store, channel: str = "") -> Path:
    """1.22.4: a backup file of all settings (never logins) before an older version is installed."""
    from . import backup
    folder = UPDATES_DIR.parent / "backups"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"before-going-back-{time.strftime('%Y-%m-%d-%H%M%S')}-v{current()}.fqpn"
    path.write_text(backup.dumps(backup.make(store, current(), channel)), encoding="utf-8")
    for f in sorted(folder.glob("before-going-back-*.fqpn"))[:-BACKUPS_KEEP]:
        f.unlink(missing_ok=True)
    return path


def nudge(u: dict, store, wake) -> bool:
    """The window was opened or brought back: look for an update now, unless we looked less than NUDGE_GAP seconds ago."""
    if is_dev() or not store.get("prefs").get("auto_update", True) or u.get("status") in ("checking", "downloading", "ready"):
        return False
    if u.get("checked") and time.time() - u["checked"] < NUDGE_GAP:
        return False
    wake.set()
    return True


def _nice(e: Exception) -> str:
    text = str(e)
    if "404" in text:
        return "No release was found. The project must be public on GitHub."
    if "403" in text or "429" in text:
        return "GitHub is limiting requests right now. Try again later."
    return text[:200] or e.__class__.__name__


def _offer(u: dict, info: dict) -> bool:
    """A newer version, or (1.22.4) this version published again as another build."""
    again = bool(build() and info.get("build") and info["version"] == current() and info["build"] != build())
    if not info["asset"] or not (again or newer(info["version"], current())):
        return False
    u.update(status="available", latest=info["version"], notes=info["notes"], asset=info["asset"], back="reissue" if again else None)
    return True


async def _offer_back(u: dict, info: dict) -> bool:
    """1.22.4: the newest release is older than this version AND this version's own release is gone: the developer
    cancelled it, so the app goes back to the one before."""
    if not info["asset"] or not newer(current(), info["version"]) or not await asyncio.to_thread(withdrawn, current()):
        return False
    u.update(status="available", latest=info["version"], notes="", asset=info["asset"], back="withdrawn")
    return True


async def check_back(u: dict) -> None:
    """1.22.4: 'Check for updates automatically' is off: only looks whether this version was cancelled."""
    try:
        await _offer_back(u, await asyncio.to_thread(fetch_latest))
    except Exception as e:
        log.info("Could not look whether this version was cancelled: %s", e)


async def still_offered(u: dict) -> bool:
    """1.22.4: is the downloaded version still the newest release? (It may have been cancelled or replaced meanwhile.)"""
    try:
        info = await asyncio.to_thread(fetch_latest)
    except Exception:
        return True
    a, b = info["asset"] or {}, u.get("asset") or {}
    return info["version"] == u.get("latest") and a.get("sha256") == b.get("sha256")


def _tries() -> dict:
    try:
        d = json.loads((UPDATES_DIR / "back-tries.json").read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def go_back_now(u: dict, live, close) -> bool:
    """1.22.4: the cancelled version is replaced by itself, but never during a stream and at most BACK_TRIES times."""
    if u.get("back") != "withdrawn" or u.get("status") != "ready" or close is None or time.time() - STARTED < BACK_AFTER:
        return False
    if live is not None and live():
        return False
    me, d = f"{current()} {build()}".strip(), _tries()
    if int(d.get(me) or 0) >= BACK_TRIES:
        return False
    try:
        (UPDATES_DIR / "back-tries.json").write_text(json.dumps({me: int(d.get(me) or 0) + 1}), encoding="utf-8")
    except OSError:
        return False
    log.info("Version %s was cancelled: going back to %s", current(), u.get("latest"))
    if not install(u, relaunch=True):
        return False
    close()
    return True


async def check(u: dict) -> dict:
    """Asks GitHub whether a newer version exists."""
    if is_dev():
        u.update(status="dev")
        return u
    if u["status"] in ("downloading", "ready"):
        return u
    u.update(status="checking", error=None)
    try:
        info = await asyncio.to_thread(fetch_latest)
    except Exception as e:
        log.warning("Update check failed: %s", e)
        u.update(status="error", error=_nice(e))
        return u
    u["checked"] = time.time()
    if not _offer(u, info) and not await _offer_back(u, info):
        u.update(status="uptodate", latest=info["version"] or current(), asset=None, back=None)
    return u


def _download(u: dict) -> Path:
    asset = u["asset"]
    UPDATES_DIR.mkdir(parents=True, exist_ok=True)
    target = UPDATES_DIR / asset["name"]
    part = target.with_suffix(".part")
    sha, done = hashlib.sha256(), 0
    with urllib.request.urlopen(urllib.request.Request(asset["url"], headers=HEADERS), timeout=60) as r, open(part, "wb") as f:
        total = int(r.headers.get("Content-Length") or asset["size"] or 0)
        while True:
            chunk = r.read(1 << 16)
            if not chunk:
                break
            f.write(chunk)
            sha.update(chunk)
            done += len(chunk)
            if total:
                u["progress"] = min(99, int(done * 100 / total))
    if asset["size"] and done != asset["size"]:
        part.unlink(missing_ok=True)
        raise ValueError("The download was incomplete. Try again.")
    if asset["sha256"] and sha.hexdigest() != asset["sha256"]:
        part.unlink(missing_ok=True)
        raise ValueError("The download didn't match its checksum, so it was thrown away.")
    part.replace(target)
    return target


async def download(u: dict, store=None) -> dict:
    """Downloads the installer found by check() (or by check_back)."""
    if u["status"] not in ("available", "error") or not u.get("asset"):
        return u
    u.update(status="downloading", progress=0, error=None)
    try:
        if u.get("back") == "withdrawn" and store is not None:
            await asyncio.to_thread(save_copy, store)
        path = await asyncio.to_thread(_download, u)
    except Exception as e:
        log.warning("Update download failed: %s", e)
        u.update(status="error", error=_nice(e))
        return u
    u.update(status="ready", progress=100, path=str(path))
    return u


def installer_command(path, relaunch: bool) -> list:
    cmd = [str(path), "/SILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/CLOSEAPPLICATIONS"]
    if relaunch:
        cmd.append("/RELAUNCH=1")     # the installer starts the app again when it is done
    return cmd


def launch_installer(path, relaunch: bool) -> None:
    flags = 0
    if sys.platform == "win32":
        flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW
    subprocess.Popen(installer_command(path, relaunch), close_fds=True, creationflags=flags)


def ready_installer(u: dict):
    """The downloaded installer, if there is one waiting and it is where we put it."""
    p = u.get("path")
    if u.get("status") == "ready" and p:
        path = Path(p)
        if path.is_file() and path.parent.resolve() == UPDATES_DIR.resolve():
            return path
    return None


def install(u: dict, relaunch: bool = True) -> bool:
    """Starts the downloaded installer. The caller then closes the app so the installer can replace its files."""
    path = ready_installer(u)
    if not path:
        return False
    launch_installer(path, relaunch)
    u["status"] = "installing"        # so it is never started twice (for example again when the app closes)
    return True


def cleanup() -> None:
    """Removes half-finished downloads and installers of versions we already have."""
    try:
        for f in UPDATES_DIR.glob("*"):
            ver = re.search(r"(\d+\.\d+\.\d+)", f.name)
            if f.suffix == ".part" or (ver and not newer(ver.group(1), current())):
                f.unlink(missing_ok=True)
    except OSError:
        pass


def announce(u: dict, store) -> None:
    """A desktop pop-up (if notifications are on) the first time a new version is found, so it is noticed even while the
    app window is hidden in the tray. Once per version."""
    latest = u.get("latest")
    if u.get("back") == "withdrawn" and latest and u.get("status") in ("available", "ready") and u.get("announced") != latest:
        u["announced"] = latest
        notify.send(store.get("prefs"), "Going back one version", f"Version {current()} was cancelled. The app goes back to {latest} by itself (after your stream if you're live).")
        return
    if latest and u.get("status") in ("available", "ready") and u.get("announced") != latest:
        u["announced"] = latest
        notify.send(store.get("prefs"), "Update available", f"Version {latest} is ready. Open FQPN's Chat Bot to update.")


async def loop(u: dict, store, wake: asyncio.Event, live=None, close=None) -> None:
    """Background task: look for updates now and then, and download them quietly when 'Check for updates automatically' is on.
    1.22.4: a cancelled version goes back by itself (live() = someone is streaming now: it waits; close() closes the app)."""
    await asyncio.sleep(FIRST_CHECK_DELAY)
    while True:
        try:
            if not is_dev() and u["status"] == "ready" and not await still_offered(u):
                log.info("The downloaded version %s isn't offered any more", u.get("latest"))
                Path(u["path"]).unlink(missing_ok=True)
                u.update(new_state())
            if not is_dev() and u["status"] not in ("checking", "downloading", "ready", "installing"):
                auto = store.get("prefs").get("auto_update", True)
                await (check(u) if auto else check_back(u))
                if u["status"] == "available" and (auto or u.get("back") == "withdrawn"):
                    await download(u, store)
            announce(u, store)
            go_back_now(u, live, close)
        except Exception:
            log.exception("Update loop failed")
        wake.clear()
        try:      # woken early: the setting was switched on, or the window was opened
            await asyncio.wait_for(wake.wait(), 60 if u.get("back") == "withdrawn" and u["status"] == "ready" else CHECK_EVERY)
        except asyncio.TimeoutError:
            pass


U.update(new_state())
