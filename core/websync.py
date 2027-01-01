"""1.22.2 Sync between the app and the website version.

The app on the PC and the channel's bot on the server (the website version) both run this. Every minute (sooner after
a change) each side sends the parts it changed to fqpnbot.com (POST /api/sync) and gets the parts the other side
changed. One part at a time, so a change to the commands never touches the timers.

Rules:
  - The newest change wins. If both sides changed the same part before they synced, the website keeps the one made
    last (each side says how long ago its change was made, so no PC clock is trusted).
  - Nothing is lost: a side whose own unsynced change loses keeps it as a "kept copy" (data folder, sync-kept/, the last
    KEEP per part). Settings > App shows them, and Bring back puts one back (that's then the newest change).
  - Only channels that may use the website version sync. The others are told { off: true } and ask only rarely.
  - While the app is open the website bot is quiet (core/onebot.py): it then only takes the leaderboards from the app
    and never sends its own (it doesn't count what it doesn't answer).
  - Your Twitch login, bot accounts, donation keys and app settings are never synced (they aren't in GROUPS).
"""
import asyncio
import hashlib
import json
import logging
import time
from datetime import datetime

from . import auth, onebot, publiclist, servermode
from .store import DEFAULTS

log = logging.getLogger(__name__)

GROUPS = {                       # what the user picks in Settings (all on at first)
    "cmds": ["commands", "timers", "counters", "counter_meta"],
    "events": ["events", "greetings", "latest", "recap"],     # latest: the Latest events overlay's style
    "mod": ["moderation", "blocklist"],
    "boards": ["game_wins", "viewer_stats", "first_state", "hunt_points", "bomb_points"],     # (the last two: Points games)
}
BOARDS = set(GROUPS["boards"])
SECTION = "sync_state"           # kept on this side only (never synced, never in a backup)
EVERY = 60                       # a full check (also gets the other side's changes)
QUICK = 10                       # how often it looks for a change made here
OFF_EVERY = 1800                 # this channel doesn't use the website version
KEEP = 10                        # kept copies per part
LOG_KEEP = 20


def digest(data) -> str:
    text = json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:32]


def defaults() -> dict:
    return {"on": True, "groups": {g: True for g in GROUPS}, "parts": {}, "last": None, "error": "", "off": False, "log": []}


def config(store) -> dict:
    c = defaults()
    saved = store.get(SECTION) or {}
    if isinstance(saved, dict):
        c.update({k: v for k, v in saved.items() if k in c})
    if not isinstance(c["groups"], dict):
        c["groups"] = defaults()["groups"]
    c["groups"] = {g: bool(c["groups"].get(g, True)) for g in GROUPS}
    c["parts"] = c["parts"] if isinstance(c["parts"], dict) else {}
    c["log"] = c["log"] if isinstance(c["log"], list) else []
    return c


def parts_of(c: dict) -> list:
    return [p for g, ps in GROUPS.items() if c["groups"].get(g) for p in ps]


def kept_dir(store):
    return store.dir / "sync-kept"


def kept_list(store) -> list:
    """The kept copies, newest first: [{file, part, made, from}]."""
    out = []
    d = kept_dir(store)
    if not d.is_dir():
        return out
    for f in d.glob("*.json"):
        try:
            doc = json.loads(f.read_text(encoding="utf-8"))
            out.append({"file": f.name, "part": doc.get("part"), "made": doc.get("made"), "from": doc.get("from")})
        except (OSError, ValueError):
            continue
    out.sort(key=lambda x: x.get("made") or 0, reverse=True)
    return out


def kept_read(store, name: str):
    """A kept copy's data (None if it isn't a kept copy: the name is checked, never a path)."""
    name = str(name or "")
    if "/" in name or "\\" in name or ".." in name or not name.endswith(".json"):
        return None
    f = kept_dir(store) / name
    try:
        doc = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return doc if isinstance(doc, dict) and doc.get("part") in {p for ps in GROUPS.values() for p in ps} else None


def _keep(store, part: str, data, why: str) -> str:
    d = kept_dir(store)
    d.mkdir(parents=True, exist_ok=True)
    now = time.time()
    name = f"{part}-{datetime.fromtimestamp(now):%Y%m%d-%H%M%S}.json"
    (d / name).write_text(json.dumps({"part": part, "made": int(now), "from": why, "data": data}, ensure_ascii=False), encoding="utf-8")
    mine = sorted(d.glob(f"{part}-*.json"))
    for old in mine[:-KEEP]:
        try:
            old.unlink()
        except OSError:
            pass
    return name


class Sync:
    def __init__(self, store, state=None, send=None, side=None, clock=time.time):
        self.store, self.state = store, state if state is not None else {}
        self.send = send or publiclist.http_send
        self.side = side or ("web" if servermode.ON else "app")
        self.clock = clock
        self.wake = asyncio.Event()
        self.last_rev = None
        self.next_full = 0.0
        self.state["sync"] = self

    def _age(self, part: str, now: float) -> float:
        try:
            return max(0.0, now - self.store._path(part).stat().st_mtime)
        except (OSError, AttributeError):
            return 0.0

    def _save_cfg(self, c: dict) -> None:
        self.store.save(SECTION, c)

    def _take(self, c: dict, part: str, r: dict, now: float) -> None:
        """The other side's copy is newer: use it here (a change made here that wasn't synced yet is kept first)."""
        ps = c["parts"].get(part) or {}
        cur = self.store.get(part)
        here = digest(cur)
        kept = ""
        if here != r.get("hash"):
            if here != ps.get("h") and here != digest(DEFAULTS.get(part)):      # a change made here that never reached the other side
                kept = _keep(self.store, part, cur, self.side)
            other = "website" if self.side == "app" else "app"
            try:
                if part == "commands":
                    self.store.save(part, r.get("data"), by=other)
                else:
                    self.store.save(part, r.get("data"))
            except Exception as e:                  # (an empty list over many entries is refused: keep ours, send it)
                log.warning("Sync: didn't use the %s from the %s (%s)", part, other, e)
                c["parts"][part] = {"h": None, "at": r.get("at") or 0}
                return
            c["log"] = ([{"part": part, "from": r.get("from") or other, "at": int(now), "kept": kept}] + c["log"])[:LOG_KEEP]
            log.info("Sync: got the %s from the %s%s", part, other, " (yours was kept)" if kept else "")
        c["parts"][part] = {"h": digest(self.store.get(part)), "at": r.get("at") or 0}

    async def step(self, quick: bool = False):
        """One round. Returns the seconds until the next full round. quick = only if something changed here (no
        network call otherwise: returns None)."""
        c = config(self.store)
        if not c["on"]:
            return EVERY
        token = ((auth.load_token() or {}).get("access_token")) or ""
        if not token:
            return EVERY
        now = self.clock()
        parts = parts_of(c)
        push = []
        for part in parts:
            if self.side == "web" and onebot.QUIET and part in BOARDS:
                continue                            # the quiet website bot only takes the app's leaderboards
            data = self.store.get(part)
            h = digest(data)
            ps = c["parts"].get(part) or {}
            if part in BOARDS and part not in c["parts"] and h == digest(DEFAULTS.get(part)):
                continue                            # never synced and still empty (a new install): it takes the other side's
                                                    # numbers, and never replaces them with an empty list
            if h != ps.get("h"):
                push.append({"part": part, "data": data, "hash": h, "base": ps.get("at") or 0, "age": round(self._age(part, now), 1)})
        if quick and not push:
            self.last_rev = getattr(self.store, "rev", None)
            return None
        have = {p: (c["parts"].get(p) or {}).get("at") or 0 for p in parts}
        code, body, _ = await self.send("POST", token, {"side": self.side, "have": have, "push": push}, path="/api/sync")
        if code == 0 or code >= 500:
            c["error"] = "net"
            self._save_cfg(c)
            return EVERY
        if code != 200:
            c["error"] = str(body.get("error") or code)[:200]
            self._save_cfg(c)
            return EVERY * 5
        if body.get("off"):
            c.update(off=True, error="")
            self._save_cfg(c)
            return OFF_EVERY
        sent = {p["part"]: p["hash"] for p in push}
        big = []
        for part, r in (body.get("results") or {}).items():
            if part not in sent or not isinstance(r, dict):
                continue
            if r.get("ok"):
                c["parts"][part] = {"h": sent[part], "at": r.get("at") or 0}
            elif r.get("big"):
                big.append(part)
            elif "data" in r:
                self._take(c, part, r, now)
        for part, r in (body.get("pull") or {}).items():
            if part in parts and isinstance(r, dict) and "data" in r:
                self._take(c, part, r, now)
        for part, r in (body.get("kept") or {}).items():     # our change, replaced by one made at the same time over there
            if isinstance(r, dict) and "data" in r and digest(r["data"]) != digest(self.store.get(part)):
                name = _keep(self.store, part, r["data"], self.side)
                c["log"] = ([{"part": part, "from": "website" if self.side == "app" else "app", "at": int(now), "kept": name}] + c["log"])[:LOG_KEEP]
        c.update(off=False, last=int(now), error=("big:" + ",".join(big)) if big else "")
        self._save_cfg(c)
        self.last_rev = getattr(self.store, "rev", None)
        return EVERY

    async def run(self) -> None:
        await asyncio.sleep(20)                     # let the bot start first
        quick = False
        while True:
            try:
                wait = await self.step(quick)
            except asyncio.CancelledError:
                raise
            except Exception:
                log.exception("Sync: a round failed")
                wait = EVERY
            if wait is not None:                    # (a quick look that found nothing keeps the full round's time)
                self.next_full = self.clock() + wait
                self.full_wait = wait
            self.wake.clear()
            quick = False
            while True:
                left = self.next_full - self.clock()
                if left <= 0:
                    break
                try:
                    await asyncio.wait_for(self.wake.wait(), timeout=min(QUICK, left))
                    break                           # "Sync now": a full round
                except asyncio.TimeoutError:
                    pass
                if getattr(self, "full_wait", EVERY) != OFF_EVERY and getattr(self.store, "rev", None) != self.last_rev \
                        and config(self.store)["on"]:
                    quick = True                    # something was saved here: send it if it's a synced part
                    break


def status(store) -> dict:
    """For Settings > App."""
    c = config(store)
    return {"on": c["on"], "groups": c["groups"], "last": c["last"], "error": c["error"], "off": c["off"],
            "log": c["log"][:8], "kept": kept_list(store)[:30]}
