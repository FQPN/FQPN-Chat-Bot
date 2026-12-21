"""Server mode (1.22.0): keeps one bot running per streamer on the server.

    python server/supervisor.py            (FQPN_ROOT = the server's folder, /srv/fqpn by default)

<root>/users.json is the list (the website's sign-in will fill it, step 2):
    {"users": {"<twitch user id>": {"login": "fqpn_", "on": true, "port": 6001}}}

Each streamer gets their own copy of main.py in server mode (core/servermode.py): their own folder
<root>/users/<id>/ (data, login, server.log) and their own port on this server only. One streamer's crash or a broken
file never touches another's. A copy that stops is started again after 10 s, 30 s, 1, 2, then 5 minutes (back to 10 s
after 10 minutes of running). Turned off or removed from the list: it's stopped (its folder is kept, never deleted).
status.json says what runs, for the website. Nothing here talks to Twitch.

1.22.1: when the website is limited to its list, the website says (with the sign-ins) which channels it keeps out; their
bots are turned off ("blocked", folder kept) and turned back on if they're let in again.

1.22.1 (developers): a streamer with "code": "test" in users.json runs from the test copy of the app
(FQPN_TEST_APP, /opt/fqpn/test by default) instead of the real one, so a version can be tried on one channel before
it's released. Everyone else keeps the real one. No test copy there = the real one. server/testcode.py sets it up.

Step 2 (sign-in on the website): every 15 s the supervisor asks fqpnbot.com for new sign-ins (with FQPN_SERVER_KEY,
which exists only in Cloudflare and in this server's settings, never in the app or the project). Each one: the login is
saved in that streamer's own folder, they're added to users.json (or turned back on), and their bot (re)starts."""
import asyncio
import json
import logging
import os
import re
import signal
import sys
import time
from pathlib import Path

APP = Path(__file__).resolve().parent.parent
ROOT = Path(os.environ.get("FQPN_ROOT") or "/srv/fqpn")
PORT_FIRST, PORT_LAST = 6001, 6999
MAX_USERS = int(os.environ.get("FQPN_MAX_USERS") or 60)      # 12 GB / ~150 MB a copy, with room to spare
WAITS = (10, 30, 60, 120, 300)
HEALTHY = 600                  # running this long = the next stop starts from the first wait again
STOP_GRACE = 10
LOG_MAX = 5 * 1024 * 1024
TICK = 5
ID_RE = re.compile(r"^\d{1,20}$")
SITE = (os.environ.get("FQPN_SITE") or "https://fqpnbot.com").rstrip("/")
PICKUP_EVERY = 15
TEST_APP = Path(os.environ.get("FQPN_TEST_APP") or "/opt/fqpn/test")      # 1.22.1

log = logging.getLogger("fqpn.supervisor")


def _write_json(path: Path, data) -> None:
    """Written to a new file first, then swapped in: a crash mid-write never leaves half a file."""
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, path)


def read_users(root: Path) -> dict:
    """{id: {"login", "on", "port"}}; a broken or missing file = no change (None)."""
    try:
        doc = json.loads((root / "users.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError):
        log.error("users.json can't be read: keeping the bots as they are")
        return None
    users = doc.get("users") if isinstance(doc, dict) else None
    if not isinstance(users, dict):
        log.error("users.json has no user list: keeping the bots as they are")
        return None
    out = {}
    for uid, u in users.items():
        if not ID_RE.match(str(uid)) or not isinstance(u, dict):
            log.warning("skipped a bad entry in users.json: %r", str(uid)[:30])
            continue
        p = u.get("port")
        out[str(uid)] = {"login": re.sub(r"[^a-z0-9_]", "", str(u.get("login") or "").lower())[:25],
                         "on": u.get("on", True) is True, "gen": u.get("gen") if isinstance(u.get("gen"), int) else 0,
                         "port": p if isinstance(p, int) and PORT_FIRST <= p <= PORT_LAST else None,
                         "code": "test" if u.get("code") == "test" else ""}
    return out


def give_ports(root: Path, users: dict) -> bool:
    """A streamer without a port (or with one already taken) gets the first free one; it's saved, so it never moves."""
    taken, changed = set(), False
    for uid in sorted(users):
        p = users[uid]["port"]
        if p in taken:
            users[uid]["port"] = None
        elif p:
            taken.add(p)
    for uid in sorted(users):
        if users[uid]["port"] is None:
            free = next((p for p in range(PORT_FIRST, PORT_LAST + 1) if p not in taken), None)
            if free is None:
                continue
            users[uid]["port"] = free
            taken.add(free)
            changed = True
    if changed:
        try:
            doc = json.loads((root / "users.json").read_text(encoding="utf-8"))
            for uid, u in users.items():
                if uid in doc.get("users", {}) and isinstance(doc["users"][uid], dict):
                    doc["users"][uid]["port"] = u["port"]
            _write_json(root / "users.json", doc)
        except (OSError, ValueError):
            log.exception("Could not save the new ports")
    return changed


class Bot:
    """One streamer's copy of the app."""

    def __init__(self, uid: str):
        self.uid = uid
        self.proc = None
        self.port = None
        self.started = 0.0
        self.fails = 0
        self.next_try = 0.0
        self.restarts = 0
        self.last_exit = None
        self.gen = 0
        self.code = ""

    def view(self) -> dict:
        return {"running": self.running(), "pid": getattr(self.proc, "pid", None), "port": self.port, "code": self.code,
                "started": int(self.started) if self.running() else None, "restarts": self.restarts,
                "last_exit": self.last_exit, "next_try": int(self.next_try) if not self.running() and self.next_try else None}

    def running(self) -> bool:
        return self.proc is not None and self.proc.returncode is None


def app_version() -> str:
    """The newest release (v1.2.3 tag) this copy of the app contains, as "1.2.3"; "" if it can't tell.
    The bots report it to their dashboard, so the website shows What's new once after each release, like the app."""
    import subprocess
    try:
        out = subprocess.run(["git", "-C", str(APP), "-c", "safe.directory=*", "describe", "--tags", "--abbrev=0", "--match", "v[0-9]*"],
                             capture_output=True, text=True, timeout=15).stdout.strip()
    except Exception:
        return ""
    m = re.fullmatch(r"v?(\d+\.\d+\.\d+)", out)
    return m.group(1) if m else ""


VERSION = app_version()


def app_of(code: str = "") -> Path:
    """1.22.1: which copy of the app a streamer runs: the test copy for "test" (if it's there), else the real one."""
    return TEST_APP if code == "test" and (TEST_APP / "main.py").is_file() else APP


async def spawn(uid: str, home: Path, port: int, code: str = ""):
    """Starts main.py for one streamer (server mode). Its output goes to <home>/server.log."""
    app = app_of(code)
    home.mkdir(parents=True, exist_ok=True)
    out = home / "server.log"
    if out.exists() and out.stat().st_size > LOG_MAX:
        os.replace(out, home / "server.log.1")
    env = dict(os.environ, FQPN_SERVER="1", FQPN_HOME=str(home), FQPN_PORT=str(port), PYTHONUNBUFFERED="1", FQPN_VERSION=VERSION)
    with open(out, "ab") as f:
        if app != APP:
            f.write(f"\n--- started from the test copy ({app}) ---\n".encode())
        return await asyncio.create_subprocess_exec(sys.executable, str(app / "main.py"), cwd=str(app), env=env,
                                                    stdin=asyncio.subprocess.DEVNULL, stdout=f, stderr=f,
                                                    start_new_session=True)


async def stop(proc, grace: float = STOP_GRACE) -> None:
    if proc is None or proc.returncode is not None:
        return
    try:
        proc.terminate()
        await asyncio.wait_for(proc.wait(), grace)
    except asyncio.TimeoutError:
        proc.kill()
        await proc.wait()
    except ProcessLookupError:
        pass


def _secret_write(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)      # only this server's user can read a login
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(data, f)
    os.replace(tmp, path)


def take_login(root: Path, item: dict) -> str:
    """One sign-in from the website: the streamer's login goes into their own folder, and they're on the list.
    Returns their id ("" = not usable). Their other files (commands, settings...) are never touched."""
    uid = str(item.get("user_id") or "")
    tok = item.get("token") if isinstance(item.get("token"), dict) else {}
    if not ID_RE.match(uid) or not tok.get("access_token") or str(tok.get("user_id") or uid) != uid:
        return ""
    login = re.sub(r"[^a-z0-9_]", "", str(item.get("login") or "").lower())[:25]
    home = root / "users" / uid
    _secret_write(home / "authentication" / "channels" / uid / "token.json",
                  {"access_token": str(tok["access_token"]), "refresh_token": str(tok.get("refresh_token") or ""),
                   "expires_at": float(tok.get("expires_at") or 0), "scopes": [str(x) for x in (tok.get("scopes") or [])][:60],
                   "login": login, "user_id": uid})
    reg_path = home / "data" / "accounts.json"
    reg = None
    try:
        reg = json.loads(reg_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        pass
    if not isinstance(reg, dict) or not isinstance(reg.get("channels"), list) or not reg["channels"]:
        reg = {"version": 1, "active": uid, "channels": [], "bots": []}
    if not any(str(c.get("id")) == uid for c in reg["channels"] if isinstance(c, dict)):
        reg["channels"].append({"id": uid, "login": login, "added": int(time.time()), "sender": "own"})
    reg_path.parent.mkdir(parents=True, exist_ok=True)
    _write_json(reg_path, reg)
    path = root / "users.json"
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        doc = {"users": {}}
    if not isinstance(doc, dict) or not isinstance(doc.get("users"), dict):
        raise ValueError("users.json is broken: not changed")          # never replace a broken list with a new one
    u = doc["users"].get(uid) if isinstance(doc["users"].get(uid), dict) else {}
    u.pop("blocked", None)
    u.update(login=login, on=True, gen=int(u.get("gen") or 0) + 1, signed_in=int(time.time()))
    doc["users"][uid] = u
    _write_json(path, doc)
    return uid


def fetch_logins(key: str, site: str = SITE, timeout: float = 15) -> list:
    """Asks the website for the new sign-ins (it deletes them as it hands them over)."""
    import urllib.request
    req = urllib.request.Request(site + "/api/server/pickup", data=b"{}", method="POST",
                                 headers={"X-Server-Key": key, "Content-Type": "application/json", "User-Agent": "fqpn-server"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        doc = json.loads(r.read().decode("utf-8"))
    out = Logins(x for x in (doc.get("logins") or []) if isinstance(x, dict))
    b = doc.get("blocked")
    out.blocked = {str(x) for x in b if ID_RE.match(str(x))} if isinstance(b, list) else None    # (an older website sends none)
    return out


class Logins(list):
    """The new sign-ins, and (1.22.1) .blocked: the channels the website's list keeps out (None = the website didn't say)."""
    blocked = None


def apply_blocked(root: Path, blocked) -> list:
    """1.22.1: a channel the website's list keeps out is turned off ("blocked": its bot stops, its folder is kept). One that
    was turned off only for that and is let in again is turned back on. Others turned off for any other reason stay off.
    Returns what changed, for the log."""
    path = root / "users.json"
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    users = doc.get("users") if isinstance(doc, dict) else None
    if not isinstance(users, dict):
        return []
    changed = []
    for uid, u in users.items():
        if not isinstance(u, dict):
            continue
        if uid in blocked and u.get("on", True) is not False:
            u["on"], u["blocked"] = False, True
            changed.append(f"stopped {u.get('login') or uid} (not on the website's list)")
        elif uid not in blocked and u.get("blocked"):
            u.pop("blocked", None)
            u["on"] = True
            changed.append(f"started {u.get('login') or uid} again (back on the website's list)")
    if changed:
        _write_json(path, doc)
    return changed


class Supervisor:
    def __init__(self, root: Path = ROOT, spawn=spawn, stop=stop, clock=time.time, max_users: int = MAX_USERS):
        self.root, self.spawn, self.stop, self.clock, self.max_users = Path(root), spawn, stop, clock, max_users
        self.bots: dict = {}
        self.users: dict = {}
        self.full: list = []
        self.key = os.environ.get("FQPN_SERVER_KEY") or ""
        self.fetch = fetch_logins
        self.last_pickup = 0.0

    async def pickup(self) -> None:
        if not self.key or self.clock() - self.last_pickup < PICKUP_EVERY:
            return
        self.last_pickup = self.clock()
        try:
            items = await asyncio.to_thread(self.fetch, self.key)
        except Exception as e:
            log.warning("Could not ask the website for new sign-ins: %s", type(e).__name__)
            return
        for item in items:
            try:
                uid = take_login(self.root, item)
                log.info("new sign-in: %s", uid or "(not usable)")
            except Exception:
                log.exception("Could not save a sign-in")
        blocked = getattr(items, "blocked", None)
        if blocked is not None:
            try:
                for line in apply_blocked(self.root, blocked):
                    log.info(line)
            except Exception:
                log.exception("Could not apply the website's list")

    async def tick(self) -> None:
        await self.pickup()
        users = read_users(self.root)
        if users is not None:
            give_ports(self.root, users)
            self.users = users
        want = [uid for uid in sorted(self.users) if self.users[uid]["on"] and self.users[uid]["port"]]
        self.full = want[self.max_users:]
        want = set(want[:self.max_users])
        for uid in list(self.bots):                       # turned off / removed / moved to another port: stop it
            b = self.bots[uid]
            if uid not in want or (b.running() and (b.port != self.users[uid]["port"] or b.gen != self.users[uid]["gen"]
                                                 or b.code != self.users[uid].get("code", ""))):
                await self.stop(b.proc)
                b.proc, b.fails, b.next_try = None, 0, 0.0      # a planned stop (new login / new port) isn't a crash
                if uid not in want:
                    del self.bots[uid]
                    log.info("stopped %s", uid)
        now = self.clock()
        for uid in sorted(want):
            b = self.bots.setdefault(uid, Bot(uid))
            if b.proc is not None and b.proc.returncode is not None:       # it stopped by itself
                b.last_exit = {"code": b.proc.returncode, "at": int(now)}
                up = now - b.started
                b.fails = 0 if up >= HEALTHY else b.fails + 1
                b.next_try = now + WAITS[min(max(b.fails - 1, 0), len(WAITS) - 1)] if b.fails else now
                b.proc = None
                log.warning("%s stopped (code %s) after %d s", uid, b.last_exit["code"], int(up))
            if b.proc is None and now >= b.next_try:
                b.port, b.gen, b.code = self.users[uid]["port"], self.users[uid]["gen"], self.users[uid].get("code", "")
                try:
                    if b.code:                                  # (tests swap spawn for one without "code")
                        b.proc = await self.spawn(uid, self.root / "users" / uid, b.port, code=b.code)
                    else:
                        b.proc = await self.spawn(uid, self.root / "users" / uid, b.port)
                except Exception:
                    log.exception("could not start %s", uid)
                    b.fails += 1
                    b.next_try = now + WAITS[min(b.fails - 1, len(WAITS) - 1)]
                    continue
                if b.started:
                    b.restarts += 1
                b.started = now
                log.info("started %s on port %d%s", uid, b.port, " (test copy)" if b.code else "")
        self.save_status()

    def save_status(self) -> None:
        doc = {"at": int(self.clock()), "bots": {uid: b.view() for uid, b in self.bots.items()}, "full": self.full}
        try:
            _write_json(self.root / "status.json", doc)
        except OSError:
            log.exception("Could not write status.json")

    async def stop_all(self) -> None:
        await asyncio.gather(*(self.stop(b.proc) for b in self.bots.values()), return_exceptions=True)


async def run(root: Path = ROOT) -> None:
    root.mkdir(parents=True, exist_ok=True)
    sup = Supervisor(root)
    done = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGTERM, signal.SIGINT):
        try:
            loop.add_signal_handler(sig, done.set)
        except (NotImplementedError, RuntimeError):
            pass
    log.info("Supervisor running in %s (at most %d bots)", root, sup.max_users)
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import gateway                                   # 1.22.0 step 3: the website's door to each streamer's own bot
    gw = await gateway.start(lambda: sup.users, sup.key, root=sup.root)
    try:
        while not done.is_set():
            try:
                await sup.tick()
            except Exception:
                log.exception("tick failed")
            try:
                await asyncio.wait_for(done.wait(), TICK)
            except asyncio.TimeoutError:
                pass
    finally:
        await sup.stop_all()
        await gw.cleanup()
        log.info("Supervisor stopped; every bot was stopped")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    asyncio.run(run(ROOT))
