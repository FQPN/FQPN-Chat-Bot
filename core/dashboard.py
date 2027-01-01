"""Local web dashboard (shown only inside the app window; it listens on this PC only, usually on port 5000).

It only edits the JSON files through Store. The bot re-reads those files
automatically, so changes apply without restarting anything."""

from . import servermode
import asyncio
import copy
import os
import json
import logging
import re
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

import aiohttp
from aiohttp import web

from . import onebot, pointsgames
from . import accounts, auth, botauth, cmdhistory, counters as counters_mod, desktop, editor, events, greetings, manage, minigames, moderation, notify, pinfirst, publiclist, support, updater, blocks
from .store import EmptySaveRefused, Store

log = logging.getLogger("twitchbot.dashboard")

ART_FILES = ("bow.png", "flower.png", "spark.png")   # 1.19.0: the only pictures the overlay serves


def _more_scopes(extra=("channel:manage:vips", "channel:manage:moderators", "moderator:read:chatters", "channel:manage:redemptions")) -> None:   # 1.21.0: + Channel points (make rewards, mark redemptions)
    """1.18.0 (Voice: VIP / mod): two more Twitch permissions asked at login (and "who is in the chat" for the Twitch panel's watch time). An account that logged in before keeps
    working; only VIP / mod by voice says to log in again until it does."""
    try:
        cur = auth.SCOPES
        if isinstance(cur, str):
            have = cur.split()
            auth.SCOPES = " ".join(have + [x for x in extra if x not in have])
        else:
            have = list(cur)
            new = have + [x for x in extra if x not in have]
            auth.SCOPES = type(cur)(new) if isinstance(cur, (list, tuple)) else new
    except Exception:
        log.exception("Couldn't add the VIP / moderator permissions")


_more_scopes()

HOST = "127.0.0.1"   # this PC only - never exposed to the network
PORT = 5000          # the first port tried. Another program (a Flask app, for example) may already use it: start() then takes
PORT_TRIES = 25      # the next free one, and PORT is updated to the one really in use.
PORT_FILE = None     # the launcher sets a file here; the port in use is written to it so a second launch can find this copy
ready = threading.Event()   # set once the server is listening (or has failed): the launcher waits for it
start_error = None


def origin_ok(origin: str, port: int) -> bool:
    """True if a request really comes from this dashboard's own page (the same port: another local website is not)."""
    return origin in (f"http://localhost:{port}", f"http://127.0.0.1:{port}")


async def bind_first_free(first: int, tries: int, bind) -> int:
    """Starts listening on the first free port from `first`. bind(port) is a coroutine that raises OSError when the
    port is busy. Returns the port that worked."""
    last = None
    for port in range(first, first + tries):
        try:
            await bind(port)
            return port
        except OSError as e:
            last = e
    raise OSError(f"No free port between {first} and {first + tries - 1}") from last
PAGE = Path(__file__).resolve().parent / "dashboard.html"
ICON = Path(__file__).resolve().parent.parent / "icon.ico"   # next to main.py (and inside the installed program folder)
PERMISSIONS = ("everyone", "subscriber", "vip", "moderator", "broadcaster")
SECTIONS = ("commands", "timers", "greetings", "events", "blocklist", "settings", "ui", "prefs", "stream", "moderation", "games", "game_wins",
            "voice_fixes", "chatbox", "public_banner", "arena", "points", "latest", "recap", "points_games", "hunt_points", "bomb_points")      # 1.22.2: + Latest events   # 1.21.0: + Channel points   # 1.18.0: Voice spelling fixes, the Chat box overlay
_LOGIN = re.compile(r"[a-z0-9_]{1,25}")


class ValidationError(Exception):
    pass


# ---------- Twitch connect / disconnect (used by the dashboard buttons) ----------

async def _login(state: dict, role: str = "streamer") -> None:
    bot_role = role == "bot"
    login = state["bot_login"] if bot_role else state["login"]
    login.update(status="waiting", code=None, uri=None, message="")

    def on_code(code, uri):
        login.update(code=code, uri=uri)
        print(f"\nGo to {uri} and enter code: {code}\n")

    try:
        if bot_role:    # never opens the browser by itself: it is usually logged in as YOU, not as the bot account
            await botauth.device_login(on_code=on_code)
            account = await botauth.get_account()
            state["bot_account"] = account["login"] if account else None
            state["bot_mod"] = None
            login.update(status="idle", code=None, uri=None, message="")
            store = state.get("store")
            if store is not None and store.get("settings").get("separate_bot"):
                restart_bot(state)   # the option is on: (re)start the bot so it talks from the new bot account
        else:
            await auth.device_login(on_code=on_code, open_browser=True)
            login.update(status="idle", code=None, uri=None, message="")
            state["wake"].set()          # tells main.py to start the bot
    except asyncio.CancelledError:
        login.update(status="idle", code=None, uri=None, message="")
        raise
    except auth.AuthError as e:
        login.update(status="error", code=None, uri=None, message=str(e))
    except Exception:
        log.exception("Twitch login failed")
        login.update(status="error", code=None, uri=None, message="Could not reach Twitch. Try again.")


async def fetch_avatar(account: dict) -> str | None:
    """The account's Twitch profile picture URL, or None if it can't be read."""
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=8)) as s:
            async with s.get(
                "https://api.twitch.tv/helix/users",
                params={"id": account["user_id"]},
                headers={"Authorization": f"Bearer {account['access_token']}", "Client-Id": auth.CLIENT_ID},
            ) as r:
                if r.status != 200:
                    return None
                data = await r.json()
        url = data["data"][0]["profile_image_url"]
        return url if isinstance(url, str) and url.startswith("https://") else None
    except Exception:
        log.exception("Could not load the Twitch profile picture")
        return None


async def load_avatar(state: dict, account: dict) -> None:
    state["avatar"] = await fetch_avatar(account)


async def _register_bot(state) -> None:
    """"Add bot account" (1.12.0): the bot's Twitch login, the browser opened on Twitch's activation page, then the bot
    account joins the shared list. Every step is in state["bot_add"] for the page: waiting (code) / connected / error."""
    import webbrowser
    state["bot_add"] = {"status": "waiting", "code": None, "uri": None, "login": "", "message": ""}
    opened = False
    while True:
        bl = state.get("bot_login") or {}
        if bl.get("code") and not opened:
            opened = True
            state["bot_add"].update(code=bl.get("code"), uri=bl.get("uri"))
            try:   # Twitch's page for the code (the page says to sign in as the BOT, not your main account)
                await asyncio.to_thread(webbrowser.open, bl.get("uri") or "https://www.twitch.tv/activate")
            except Exception:
                log.exception("Could not open the browser")
        task = state.get("bot_login_task")
        if task is not None and task.done() and bl.get("status") != "waiting":
            break
        await asyncio.sleep(0.4)
    bl = state.get("bot_login") or {}
    if bl.get("status") == "error":
        state["bot_add"] = {"status": "error", "message": bl.get("message") or "The Twitch login failed. Try again."}
        return
    acc = await botauth.get_account()
    if not acc:
        state["bot_add"] = {"status": "error", "message": "The Twitch login didn't finish (cancelled or the code expired). Try again."}
        return
    reg = accounts.load()
    cid = str(accounts.current_channel())
    if reg is None:
        state["bot_add"] = {"status": "error", "message": "This app runs a single channel."}
        return
    if str(acc["user_id"]) in [c["id"] for c in reg["channels"]]:
        # 1.15.0: no need to add it: a channel can already send for your other channels (Who sends the replies)
        state["bot_add"] = {"status": "error", "code": "is_channel", "login": acc["login"],
                            "message": f"{acc['login']} is one of your channels, so it doesn't need adding: choose it in \"Who sends the replies\" for your other channel. To add a different account, sign in with it (a private window helps)."}
        return
    bid = str(acc["user_id"])
    accounts.bot_token_file(bid).parent.mkdir(parents=True, exist_ok=True)
    accounts._copy_checked(botauth.token_file(), accounts.bot_token_file(bid))
    botauth.clear_token()              # 1.13.0: ONE copy of a login only (two copies renewing each other made Twitch refuse one)
    if bid not in [b["id"] for b in reg["bots"]]:
        reg["bots"].append({"id": bid, "login": acc["login"], "added": int(time.time())})
    accounts.save(reg)
    from . import botsender
    botsender.forget(bid)              # (a fresh login: the next send loads it)
    state["bot_add"] = {"status": "connected", "login": acc["login"], "id": bid}
    log.info("Added the bot account %s (choose it in Who sends this channel's replies)", acc["login"])


def start_login(state: dict, role: str = "streamer") -> None:
    key, task_key = ("bot_login", "bot_login_task") if role == "bot" else ("login", "login_task")
    login = state.setdefault(key, {"status": "idle"})
    if login.get("status") == "waiting":
        return
    state[task_key] = asyncio.create_task(_login(state, role))


def restart_bot(state: dict) -> None:
    """Starts the bot again at once, so a changed setting (separate bot account on/off, a new bot account) takes effect.
    main.py reads the settings each time it starts the bot."""
    state["restart"] = True
    wake = state.get("wake")
    if wake is not None:
        wake.set()
    bot = state.get("bot")
    if bot is not None:
        state["close_task"] = asyncio.create_task(bot.close())


STATUS_FN = None        # (set by start(): the page's status, for the editor link's copy of the app)


def channels_info(state):
    """The channels for the page (None when the app runs a single channel the old way, or in tests): who each one is,
    whether its bot runs, and WHO SENDS its replies (its own account, or which bot account)."""
    runtimes = state.get("runtimes") if hasattr(state, "get") else None
    if not runtimes or accounts.load() is None and "pending" not in runtimes:
        return None
    out = []
    for cid, rt in runtimes.items():
        st = rt.state
        bot = st.get("bot")
        reg = accounts.load()
        entry = next((c for c in (reg or {}).get("channels", []) if c.get("id") == str(cid)), None)
        if entry is not None:          # 1.12.0: who sends comes from the shared bot list
            sid = entry.get("sender") or "own"
            blogin = next((b.get("login", "") for b in reg.get("bots", []) if b.get("id") == sid), "") if sid != "own" else ""
            if sid.startswith("ch:"):          # 1.15.0: another of your channels sends
                ort = runtimes.get(sid[3:])
                blogin = (ort.state.get("account") if ort else "") or next((c.get("login", "") for c in reg["channels"] if c.get("id") == sid[3:]), "")
            sender, sender_ok = blogin, not (bot is not None and getattr(bot, "sender_problem", ""))
        else:
            separate = bool(rt.store.get("settings").get("separate_bot")) if cid != "pending" else False
            sender, sender_ok = ((st.get("bot_account") or "") if separate else ""), (bool(st.get("bot_account")) if separate else True)
        out.append({"id": str(cid), "login": st.get("account") or (entry or {}).get("login", ""), "avatar": st.get("avatar") or "",
                    "pending": cid == "pending", "running": bool(bot is not None and getattr(bot, "connected", False)),
                    "live": bool(bot is not None and getattr(bot, "is_live", False)),
                    "sender": sender,                     # "" = the channel's own account
                    "sender_ok": sender_ok, "note": (entry or {}).get("sender_note")})
    return {"active": str(accounts.ACTIVE["id"]), "list": out}


def bots_info(state):
    """1.12.0, the Bot accounts page: every bot account and the channels it sends for; every channel and its sender."""
    reg = accounts.load()
    if reg is None:
        return None
    runtimes = state.get("runtimes") or {}
    def login_of(c):
        rt = runtimes.get(c.get("id"))
        return (rt.state.get("account") if rt else "") or c.get("login", "")
    chans = [{"id": c["id"], "login": login_of(c), "sender": c.get("sender") or "own", "note": c.get("sender_note")} for c in reg["channels"]]
    bots = [{"id": b["id"], "login": b.get("login", ""), "channels": [c["id"] for c in chans if c["sender"] == b["id"]]} for b in reg.get("bots", [])]
    # 1.15.0: your channels used as the sender of your other channels (they're not bot accounts: no Remove, no sign-in)
    chsend = [{"id": "ch:" + c["id"], "login": c["login"], "channels": [x["id"] for x in chans if x["sender"] == "ch:" + c["id"]]} for c in chans]
    return {"active": str(accounts.ACTIVE["id"]), "channels": chans, "bots": bots, "chsend": [c for c in chsend if c["channels"]]}


def game_command_clash(games, commands, points_games=None):
    """A plain reason when a game command and one of your own commands have the same name, else None. The game would
    answer first and your command would silently stop working, so the save is refused instead."""
    used = manage.names_in_use(commands or {})
    for name in minigames.command_names(games or {}):
        if name in used:
            return f"{name} is both a mini game command and your command {used[name]}. Rename one of them."
    mini = minigames.command_names(games or {})
    for name in pointsgames.command_names(points_games):          # 1.22.2: «صيد؟», «قنبلة؟» (only the ones that are on)
        if name in used:
            return f"{name} is both a points game's word and your command {used[name]}. Rename your command first."
        if name in mini:
            return f"{name} is both a points game's word and a mini game's command. Rename the mini game's command first."
    return None


def keep_tour_flag(section: str, raw, store: Store):
    """A save of the appearance settings that does not mention the tour or the checklist keeps the stored values
    (so neither of them comes back by mistake)."""
    if section == "ui" and isinstance(raw, dict):
        stored, raw = store.get("ui"), dict(raw)
        for key in ("tourDone", "gsDone"):
            if key not in raw:
                raw[key] = bool(stored.get(key, False))
        if "wnSeen" not in raw:
            raw["wnSeen"] = str(stored.get("wnSeen", ""))          # the last version whose "What's new" was seen (1.8.0)
        if "newSeen" not in raw:
            raw["newSeen"] = list(stored.get("newSeen") or [])     # the "New" tags already looked at (1.13.0)
    return raw


def publist_info(state: dict) -> dict:
    """Where the public command list stands, for the page: off | nosite | login | waiting | saving | ok | offline | error."""
    p = state.get("publist") or {}
    return {"state": p.get("state", "off"), "url": p.get("url", ""), "error": p.get("error", ""), "at": p.get("at"),
            "site": publiclist.SITE}


def health_info(state: dict) -> dict:
    """What the watchdog says about the bot's connection, for the page (never anything private)."""
    h = state.get("health") or {}
    return {"state": h.get("state", "ok"), "detail": h.get("detail", ""), "warn": h.get("warn", ""),
            "since": h.get("since"), "restarts": h.get("restarts", 0)}


def donation_status(state: dict) -> dict:
    """Streamlabs / StreamElements connection status for the page. Never contains a token."""
    manager = state.get("donations")
    if manager is None:
        return {"streamlabs": {"state": "none", "detail": "", "account": ""},
                "streamelements": {"state": "none", "detail": "", "account": ""}, "encrypted": False}
    return manager.public()


def bot_account_info(state: dict, settings: dict) -> dict:
    """What the dashboard shows about the separate bot account."""
    bl = state.get("bot_login") or {"status": "idle"}
    login = state.get("bot_account")
    if bl.get("status") == "waiting":
        st = "connecting"
    elif login:
        st = "connected"
    else:
        st = "none"
    bot = state.get("bot")
    return {
        "enabled": bool(settings.get("separate_bot")),
        "state": st,
        "login": login,
        "is_mod": (state.get("bot_mod") or {}).get("is_mod"),
        "running": bool(bot and getattr(bot, "separate", False) and bot.connected),
        "code": bl.get("code"),
        "uri": bl.get("uri"),
        "error": bl.get("message") if bl.get("status") == "error" else None,
        "problem": botauth.last_problem,
    }


async def refresh_bot_mod(state: dict) -> None:
    """Asks Twitch whether the bot account is a moderator of your channel."""
    if state.get("mod_busy"):
        return
    owner = state.get("account_id")
    if not owner or not state.get("bot_account"):
        state["bot_mod"] = None
        return
    if accounts.load() is not None:
        # 1.13.0: several channels / shared bot accounts: the bot list's own sender checks this (Bot accounts page). Asking
        # with the channel's OLD copy of the bot login renewed that copy too, which made Twitch refuse the bot list's
        # renewal later ("login expired or is missing" every few hours).
        return
    state["mod_busy"] = True
    try:
        state["bot_mod"] = {"is_mod": await botauth.is_moderator(owner), "at": time.time()}
    except Exception:
        log.exception("Could not check whether the bot account is a moderator")
        state["bot_mod"] = {"is_mod": None, "at": time.time()}
    finally:
        state["mod_busy"] = False


# ---------- validation ----------

def _is_num(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _text(v, what: str, max_len: int = 500, required: bool = True) -> str:      # 500 = Twitch's limit for a chat message (1.12.0, was 450)
    if not isinstance(v, str):
        raise ValidationError(f"{what} must be text.")
    v = v.strip()
    if required and not v:
        raise ValidationError(f"{what} can't be empty.")
    if len(v) > max_len:
        raise ValidationError(f"{what} is too long (max {max_len} characters).")
    return v


def _number(v, what: str, lo: float, hi: float = 100000):
    if not _is_num(v) or not lo <= v <= hi:
        raise ValidationError(f"{what} must be a number between {lo} and {hi}.")
    return v


def _bool(v, what: str) -> bool:
    if not isinstance(v, bool):
        raise ValidationError(f"{what} must be on or off.")
    return v



BOT_PARTS = ("commands", "games", "timers", "events", "greetings", "stream", "giveaways", "warnings")   # (core/bot.py)


def _bot_sends(v):
    """1.15.0 (owner): the kinds of messages the bot account sends; missing = all of them (as before)."""
    if v is None:
        return list(BOT_PARTS)
    if not isinstance(v, list) or any(x not in BOT_PARTS for x in v):
        raise ValidationError("Choose what the bot account sends from the list.")
    return [p for p in BOT_PARTS if p in v]


TIMER_MIN_LINES = (0, 2, 5, 10, 20, 50)        # 1.14.0: a timer waits for this many new chat messages (0 = never waits)


def _min_lines(v, name):
    if isinstance(v, bool) or v not in TIMER_MIN_LINES:
        raise ValidationError(f"Choose how many chat messages '{name}' waits for, from the list.")
    return int(v)


def _window(v):
    """1.14.0: Pin first message: only in the first N minutes of the stream (0 = any time)."""
    if isinstance(v, bool) or v not in pinfirst.WINDOW_CHOICES:
        raise ValidationError("Choose how many minutes from the list.")
    return int(v)


def _pin_command(name: str, c: dict) -> dict:
    """A Pin first message command (1.13.0), checked: trigger words, how long the pin stays, the three switches, the reply."""
    raw = c.get("words")
    if not isinstance(raw, list):
        raise ValidationError(f"The trigger words of '{name}' must be a list.")
    for w in raw:
        if not isinstance(w, str) or len(w.strip()) > pinfirst.WORD_MAX:
            raise ValidationError(f"A trigger word can be at most {pinfirst.WORD_MAX} characters.")
    words = pinfirst.clean_words(raw)
    if not words:
        raise ValidationError(f"'{name}' needs at least one trigger word.")
    if len([w for w in raw if str(w).strip()]) > pinfirst.MAX_WORDS:
        raise ValidationError(f"'{name}' can have at most {pinfirst.MAX_WORDS} trigger words.")
    secs = c.get("pin_secs", 0)
    if isinstance(secs, bool) or secs not in pinfirst.PIN_CHOICES:
        raise ValidationError(f"How long '{name}' pins the message isn't one of the choices.")
    reply = _text(c.get("response") or pinfirst.DEFAULT_REPLY, f"Reply for '{name}'", manage.ACTION_MAX["pinfirst"])
    return {"response": reply, "permission": "everyone", "cooldown": 0, "enabled": _bool(c.get("enabled", True), f"Enabled for '{name}'"),
            "aliases": [], "action": pinfirst.ACTION, "words": words, "pin_secs": int(secs),
            "block_bad": _bool(c.get("block_bad", True), "Block bad words"), "once": _bool(c.get("once", True), "Only once per stream"),
            "pin": _bool(c.get("pin", True), "Pin the message"), "window_min": _window(c.get("window_min", pinfirst.WINDOW_MIN)),
            "reply_on": _bool(c.get("reply_on", False), "Reply when pinned")}


def _voice_brief():
    try:
        from .voice import VOICE
        v = VOICE.view()
        return {"engine": v["engine"], "pending": v["pending"]}
    except Exception:
        return None


def _voice_prefs(data: dict) -> dict:
    """1.17.0 (beta): Settings > Voice. Anything unknown falls back to the default (off)."""
    from . import voice
    d = voice.DEFAULTS
    key = str(data.get("voice_key", d["voice_key"]) or d["voice_key"])
    acts = data.get("voice_acts", d["voice_acts"])
    return {
        "voice": _bool(data.get("voice", False), "Voice commands"),
        "voice_key": key if key in voice.VK else d["voice_key"],
        "voice_mic": _text(data.get("voice_mic", ""), "Microphone", 200, required=False),
        "voice_lang": data.get("voice_lang") if data.get("voice_lang") in ("both", "ar", "en") else "both",
        "voice_acts": [a for a in voice.ACTIONS if isinstance(acts, list) and a in acts],
        "voice_ask_all": _bool(data.get("voice_ask_all", False), "Ask before safe actions too"),
        "voice_beep": _bool(data.get("voice_beep", True), "Sound when it heard you"),
        "voice_overlay": _bool(data.get("voice_overlay", True), "Show a mic on screen"),
        "voice_corner": data.get("voice_corner") if data.get("voice_corner") in ("tl", "tr", "bl", "br") else "tr",
        "voice_model": data.get("voice_model") if data.get("voice_model") in ("small", "turbo", "best") else "small",
        "voice_gpu": _bool(data.get("voice_gpu", False), "Use the graphics card"),
        "voice_style": data.get("voice_style") if data.get("voice_style") in ("capsule", "orb", "wave", "card") else "orb",
        "labs_radar": _bool(data.get("labs_radar", False), "Labs: Game Radar"),   # 1.20.0 (beta): off until switched on
        "labs_voice": _bool(data.get("labs_voice", bool(data.get("voice", False))), "Labs: Voice commands"),   # (had Voice on: kept)
        "hotkeys_on": _bool(data.get("hotkeys_on", False), "Hotkeys"),
        "hotkeys": _hotkeys(data.get("hotkeys")),
        "hotkeys_sound": _bool(data.get("hotkeys_sound", True), "Hotkeys: sound"),
    }


def _hotkeys(raw) -> list:
    """1.17.0 (owner): Voice > Hotkeys. Keys that can't be watched, unknown actions and repeats are left out."""
    from . import voice
    out, seen = [], set()
    for h in raw if isinstance(raw, list) else []:
        if not isinstance(h, dict) or len(out) >= voice.HOT_MAX:
            continue
        key, act = str(h.get("key") or "")[:40], h.get("act")
        if voice.hot_combo(key) is None or act not in voice.HOT_ACTS or key in seen:
            continue
        seen.add(key)
        out.append({"key": key, "act": act, "arg": str(h.get("arg") or "").replace("\r", " ").replace("\n", " ")[:450]})
    return out


def validate(section: str, data, prefix: str = "!"):
    if section == "commands":
        if not isinstance(data, dict):
            raise ValidationError("Commands must be a list.")
        out = {}
        for name, c in data.items():
            _text(name, "Command name", 60)
            try:
                name = manage.clean_name(name)
            except manage.CommandError as e:
                raise ValidationError(str(e))
            if not isinstance(c, dict):
                raise ValidationError(f"Command '{name}' is invalid.")
            raw_aliases = c.get("aliases", [])
            if not isinstance(raw_aliases, list):
                raise ValidationError(f"Aliases for '{name}' must be a list.")
            aliases = []
            for a in raw_aliases:
                a = _text(a, f"Alias for '{name}'", 60, required=False)
                if not a:
                    continue
                try:
                    a = manage.clean_name(a)
                except manage.CommandError as e:
                    raise ValidationError(str(e))
                if a not in aliases:
                    aliases.append(a)
            if c.get("permission") not in PERMISSIONS:
                raise ValidationError(f"Command '{name}' has an unknown permission.")
            action = c.get("action", "text")
            if action not in manage.ACTIONS:
                raise ValidationError(f"Command '{name}' has an unknown reply type.")
            if action in ("game", "title") and len(str(c.get("response") or "").strip()) > manage.ACTION_MAX[action]:
                raise ValidationError(f"The {'game name' if action == 'game' else 'title'} of '{name}' can be at most {manage.ACTION_MAX[action]} characters.")
            if action == pinfirst.ACTION:      # 1.13.0: Pin first message
                out[name] = _pin_command(name, c)
                continue
            out[name] = {
                "response": _text(c.get("response"), f"Response for '{name}'"),
                "permission": c["permission"],
                "cooldown": _number(c.get("cooldown"), f"Cooldown for '{name}'", 0, 86400),
                "enabled": _bool(c.get("enabled"), f"Enabled for '{name}'"),
                "aliases": aliases,
            }
            if action != "text":
                out[name]["action"] = action      # only shortcuts carry it, so plain commands stay exactly as before
            elif _bool(c.get("reply", False), f"Reply to the sender for '{name}'"):
                out[name]["reply"] = True         # 1.13.0: answer as a reply to the viewer's message (off = a normal message)
        used = {}
        for n, c in out.items():
            for key in [n, *c["aliases"]]:
                if manage.is_reserved(key):
                    raise ValidationError(f"'{key}' is a built-in command and can't be used as a name.")
                if key in used:
                    raise ValidationError(f"'{key}' is used by more than one command.")
                used[key] = n
        return out

    if section == "timers":
        if not isinstance(data, list):
            raise ValidationError("Timers must be a list.")
        out, seen = [], set()
        for t in data:
            name = _text(t.get("name"), "Timer name", 40)
            if name.lower() in seen:
                raise ValidationError(f"Two timers are named '{name}'.")
            seen.add(name.lower())
            out.append({
                "name": name,
                "message": _text(t.get("message"), f"Message for '{name}'"),
                "interval_minutes": _number(t.get("interval_minutes"), f"Interval for '{name}'", 1, 1440),
                "enabled": _bool(t.get("enabled"), f"Enabled for '{name}'"),
                "min_lines": _min_lines(t.get("min_lines", 0), name),     # 1.14.0: wait for chat
            })
        return out

    if section == "events":
        if not isinstance(data, dict):
            raise ValidationError("Events are invalid.")
        out = {}
        for key in events.EVENT_KEYS:
            ev = data.get(key)
            if ev is None:
                continue
            if not isinstance(ev, dict):
                raise ValidationError(f"The {key.replace('_', ' ')} settings are invalid.")
            raw = ev.get("tiers")
            if raw is None and "response" in ev:    # the old single-reply format
                raw = [{"min": ev.get("min_streak", 1), "response": ev["response"]}]
            if not isinstance(raw, list) or not raw:
                raise ValidationError(f"Add at least one reply for {key.replace('_', ' ')}.")
            if len(raw) > 12:
                raise ValidationError("Too many replies for one event (the most is 12).")
            if key in events.SINGLE:        # a follow has one reply; extra ones are ignored
                raw = raw[:1]
            tiers, seen = [], set()
            for t in raw:
                if not isinstance(t, dict):
                    raise ValidationError("A reply is invalid.")
                low = _number(t.get("min", 0), "The 'from' number", 0, 1000000)
                low = round(float(low), 2) if key in events.DECIMAL else int(low)      # a donation can have cents
                if key in events.SINGLE:
                    low = 0
                if low in seen:
                    raise ValidationError(f"Two replies start from {low}. Each one needs a different number.")
                seen.add(low)
                tiers.append({"min": low, "response": _text(t.get("response"), "Reply", 500)})
            tiers.sort(key=lambda t: t["min"])
            out[key] = {"enabled": _bool(ev.get("enabled", True), f"{key.replace('_', ' ')} reply"), "tiers": tiers}
        return out

    if section == "greetings":
        if not isinstance(data, dict):
            raise ValidationError("Greetings are invalid.")
        raw_users = data.get("users", [])
        if not isinstance(raw_users, list):
            raise ValidationError("Greetings must be a list.")
        if len(raw_users) > 200:
            raise ValidationError("Too many people (the most is 200).")
        users, seen = [], set()
        for g in raw_users:
            if not isinstance(g, dict):
                raise ValidationError("A greeting is invalid.")
            user = _text(g.get("user"), "Username", 40).lstrip("@").strip().lower()
            if not _LOGIN.fullmatch(user):
                raise ValidationError(f"'{user}' isn't a Twitch username (letters, numbers and underscores only).")
            if user in seen:
                raise ValidationError(f"{user} already has a greeting. Add more messages to it instead.")
            seen.add(user)
            raw_msgs = g.get("messages")
            if not isinstance(raw_msgs, list):
                raise ValidationError(f"Messages for '{user}' must be a list.")
            msgs = []
            for m in raw_msgs:
                m = _text(m, f"Message for '{user}'", 500, required=False)
                if m and m not in msgs:
                    msgs.append(m)
            if not msgs:
                raise ValidationError(f"Add at least one message for '{user}'.")
            if len(msgs) > 30:
                raise ValidationError(f"Too many messages for '{user}' (the most is 30).")
            users.append({"user": user, "messages": msgs, "enabled": _bool(g.get("enabled", True), f"Enabled for '{user}'")})
        out = {"enabled": _bool(data.get("enabled", True), "Greetings"), "users": users}
        if "welcome" in data:          # 1.18.0: First-time chatters
            from . import greetings as greet_mod
            w = data.get("welcome")
            if not isinstance(w, dict):
                raise ValidationError("First-time chatters settings are invalid.")
            raw = w.get("replies", [])
            if not isinstance(raw, list):
                raise ValidationError("First-time chatters replies must be a list.")
            replies = []
            for r in raw:
                r = _text(r, "First-time chatters reply", 500, required=False)
                if r and r not in replies:
                    replies.append(r)
            if len(replies) > 30:
                raise ValidationError("Too many first-time chatters replies (the most is 30).")
            lists = {}
            for key, label in (("salam_replies", "السلام عليكم"), ("follow_replies", "Just followed"), ("salam_follow_replies", "السلام عليكم + just followed")):
                raw_s = w.get(key)
                if raw_s is None:
                    lists[key] = None            # not sent: the ready one in the app's language
                    continue
                if not isinstance(raw_s, list):
                    raise ValidationError(f"The {label} replies must be a list.")
                out_s = []
                for r in raw_s:
                    r = _text(r, f"{label} reply", 500, required=False)
                    if r and r not in out_s:
                        out_s.append(r)
                if len(out_s) > 30:
                    raise ValidationError(f"Too many {label} replies (the most is 30).")
                lists[key] = out_s
            on = _bool(w.get("enabled", True), "First-time chatters")
            if on and not replies:
                raise ValidationError("Add at least one reply for first-time chatters, or switch it off.")
            try:
                delay = int(w.get("delay", 3))
            except (TypeError, ValueError):
                raise ValidationError("The wait before the welcome is invalid.")
            if delay not in greet_mod.WELCOME_DELAYS:
                raise ValidationError("The wait before the welcome must be 0, 3, 5 or 10 seconds.")
            out["welcome"] = {"enabled": on, "replies": replies, **lists, "delay": delay,
                              "skip_commands": _bool(w.get("skip_commands", True), "Skip commands"),
                              "reply_bots": _bool(w.get("reply_bots", False), "Reply to bots")}
        return out

    if section == "blocklist":
        if not isinstance(data, dict):
            raise ValidationError("Blocklist is invalid.")
        out = {}
        for key in ("users", "words"):
            items = data.get(key, [])
            if not isinstance(items, list):
                raise ValidationError(f"Blocked {key} must be a list.")
            clean = []
            for x in items:
                x = _text(x, f"Blocked {key[:-1]}", 100, required=False)
                if x and x.lower() not in (c.lower() for c in clean):
                    clean.append(x)
            out[key] = clean
        # 1.15.0: timed blocks {user, from, until}; ended ones are dropped; a name is never both permanent and timed
        timed = data.get("timed", [])
        if not isinstance(timed, list) or len(timed) > 1000:
            raise ValidationError("Blocked users must be a list.")
        now, seen, keep = time.time(), {u.lower() for u in out["users"]}, []
        for t in timed:
            if not isinstance(t, dict):
                raise ValidationError("A timed block is invalid.")
            user = _text(t.get("user", ""), "Blocked user", 100, required=False)
            until = float(_number(t.get("until", 0), "Block end", 0, 10 ** 11))
            start = float(_number(t.get("from", until), "Block start", 0, 10 ** 11))
            if user and until > now and user.lower() not in seen and until - min(start, until) <= blocks.MAX_AMOUNT * 3600 + 60:
                keep.append({"user": user, "from": min(start, until), "until": until})
                seen.add(user.lower())
        out["timed"] = keep
        return out

    if section == "settings":
        if not isinstance(data, dict):
            raise ValidationError("Settings are invalid.")
        url = _text(data.get("commands_url", ""), "Commands page link", 300, required=False)
        if url and not url.lower().startswith(("http://", "https://")):
            raise ValidationError("The commands page link must start with http:// or https://")
        hidden = data.get("public_hidden", [])
        if not isinstance(hidden, list) or len(hidden) > 1000:
            raise ValidationError("The commands left off the public list must be a list.")
        hidden_clean = []
        for x in hidden:
            x = _text(x, "Command name", 60, required=False)
            if x and x not in hidden_clean:
                hidden_clean.append(x)
        try:
            page = publiclist.clean_page(data.get("public_page"))        # 1.22.4
        except ValueError as e:
            raise ValidationError(str(e))
        off = data.get("disabled_builtins", [])
        if not isinstance(off, list) or any(x not in manage.BUILTIN_KEYS for x in off):
            raise ValidationError("Choose built-in commands from the list.")
        return {
            "only_when_live": _bool(data.get("only_when_live"), "Only when live"),
            "paused": _bool(data.get("paused", False), "Paused"),
            "start_active": _bool(data.get("start_active", True), "Start the bot when the app opens"),
            "live_check_seconds": int(_number(data.get("live_check_seconds"), "Live check interval", 15, 3600)),
            "commands_url": url,
            "disabled_builtins": sorted(set(off)),
            "nightbot_names": _bool(data.get("nightbot_names") or False, "Nightbot names"),       # 1.22.4
            "separate_bot": _bool(data.get("separate_bot", False), "Use a separate bot account"),
            "bot_as_viewer": _bool(data.get("bot_as_viewer", False), "Treat the bot account like a viewer"),   # 1.20.0
            "bot_sends": _bot_sends(data.get("bot_sends")),       # 1.15.0 (owner): what the bot account sends
            "public_list": _bool(data.get("public_list", False), "Public command list"),
            "public_leaderboard": _bool(data.get("public_leaderboard", True), "Games leaderboard on the public page"),
            "public_examples": _bool(data.get("public_examples", True), "Show what each command says on the public page"),
            "public_hidden": hidden_clean,
            "public_page": page,
            "chat_reset": _bool(data.get("chat_reset", True), "Mods can reset counters from chat"),     # 1.16.0 (owner)
            "chat_reset_who": "broadcaster" if data.get("chat_reset_who") == "broadcaster" else "moderator",
        }

    if section == "stream":
        if not isinstance(data, dict):
            raise ValidationError("The stream messages are invalid.")
        out = {"enabled": _bool(data.get("enabled", True), "The stream messages switch")}   # older files have no master switch: on
        for kind in ("start", "followers", "resume", "end"):
            c = data.get(kind)
            if not isinstance(c, dict):
                raise ValidationError(f"The '{kind}' stream message is invalid.")
            out[kind] = {"enabled": _bool(c.get("enabled", False), f"The '{kind}' stream message switch"),
                         "text": _text(c.get("text", ""), f"The text of the '{kind}' stream message", 500, required=False)}
        out["end_after_minutes"] = int(_number(data.get("end_after_minutes", 2), "Minutes offline before the stream counts as ended", 1, 30))
        out["resume_within_minutes"] = int(_number(data.get("resume_within_minutes", 15), "Minutes to come back and continue the stream", 1, 120))
        return out

    if section == "games":
        if not isinstance(data, dict) or not all(isinstance(data.get(k, {}), dict) for k in minigames.GAME_KEYS):
            raise ValidationError("The mini games settings are invalid.")
        if "shared" in data and not isinstance(data["shared"], dict):
            raise ValidationError("The mini games settings are invalid.")
        data = copy.deepcopy(data)
        minigames.upgrade_games(data)            # a save in the pre-1.9.0 shape (one name per command) still works
        c, sc, sh = data.get("letters", {}), data.get("scramble", {}), data.get("shared", {})
        if not isinstance(sh, dict):
            raise ValidationError("The mini games settings are invalid.")
        dflt = minigames.defaults()
        found = {part: {} for part in minigames.GAME_CMDS}
        seen = {}
        for part, fields in minigames.GAME_CMDS.items():
            src = {"letters": c, "scramble": sc, "shared": sh}.get(part) or (data.get(part) if isinstance(data.get(part), dict) else {})
            for k in fields:
                raw = src.get(k, dflt[part][k])
                if isinstance(raw, str):
                    raw = [raw]
                if not isinstance(raw, list):
                    raise ValidationError("A game command's names couldn't be read.")
                names = []
                for v in raw:
                    v = _text(v, "Command name", 30).strip()
                    if " " in v:
                        raise ValidationError("A game command name is one word, like !حروف.")
                    v = minigames.cmd_key(v)
                    if manage.is_reserved(v):
                        raise ValidationError(f"{v} is a built-in command and can't be a game command.")
                    if v in seen or v in names:          # every game command name must be different, across the games too
                        raise ValidationError(f"Two game commands are both called {v}.")
                    names.append(v)
                if not names:
                    raise ValidationError("Every game command needs at least one name.")
                if len(names) > minigames.MAX_ALIASES:
                    raise ValidationError(f"A game command can have at most {minigames.MAX_ALIASES} names.")
                for v in names:
                    seen[v] = True
                found[part][k] = names
        cmds, scmds = found["letters"], found["scramble"]
        if c.get("who_starts", "everyone") not in minigames.WHO:
            raise ValidationError("Choose who can start a round.")
        cats = [x for x in (c.get("categories") or []) if x in minigames.CATEGORIES]
        if not cats:
            raise ValidationError("Choose at least one category.")
        letters = "".join(dict.fromkeys(ch for ch in str(c.get("letters", "")) if "\u0621" <= ch <= "\u064a"))
        if not letters:
            raise ValidationError("Choose at least one Arabic letter.")
        words = {}
        for cat in minigames.CATEGORIES:
            raw = (c.get("words") or {}).get(cat, [])
            if not isinstance(raw, list) or len(raw) > 2000:
                raise ValidationError("A word list is invalid.")
            words[cat] = list(dict.fromkeys(w for w in (_text(x, "Word", 40, required=False).strip() for x in raw) if w))
        if sc.get("who_starts", "everyone") not in minigames.WHO:
            raise ValidationError("Choose who can start a round.")
        raw = sc.get("words", [])
        if not isinstance(raw, list) or len(raw) > 2000:
            raise ValidationError("A word list is invalid.")
        swords = list(dict.fromkeys(w for w in (_text(x, "Word", 40, required=False).strip() for x in raw) if w))
        bad = next((w for w in swords if not minigames.scramble_ok(w)), None)
        if bad is not None:
            raise ValidationError(f"«{bad}»: a word for «رتب» is one Arabic word of 3 to 7 letters.")
        # 1.10.0: categories. Your own words may have one; categories can be turned off (not played).
        raw_cats = sc.get("word_cats", {}) or {}
        if not isinstance(raw_cats, dict):
            raise ValidationError("The word categories couldn't be read.")
        word_cats = {}
        for w, cat in raw_cats.items():
            w = str(w).strip()
            cat = " ".join(_text(cat, "Category", 60, required=False).split())
            if w in swords and cat:                   # (a removed word takes its category with it)
                if len(cat) > minigames.MAX_CATEGORY:
                    raise ValidationError(f"«{cat}»: a category name can be at most {minigames.MAX_CATEGORY} characters.")
                word_cats[w] = cat
        off = sc.get("categories_off", []) or []
        if not isinstance(off, list) or len(off) > 200:
            raise ValidationError("The categories in play couldn't be read.")
        known_cats = minigames.scramble_categories({"word_cats": word_cats})
        off = [c for c in dict.fromkeys(str(x).strip() for x in off) if c in known_cats]
        if not minigames.scramble_entries({"words": swords, "word_cats": word_cats, "categories_off": off}):
            raise ValidationError("Keep at least one category in play, or the game has no words.")
        # 1.14.0: «ايموجي», «عكس», «احسب»
        quick = {}
        for g in minigames.QUICK_GAMES:
            q, d = data.get(g, {}) or {}, dflt[g]
            if q.get("who_starts", d["who_starts"]) not in minigames.WHO:
                raise ValidationError("Choose who can start a round.")
            out = dict(found[g], enabled=_bool(q.get("enabled", False), "Game switch"), who_starts=q.get("who_starts", d["who_starts"]),
                       round_seconds=int(_number(q.get("round_seconds", d["round_seconds"]), "Round time", 10, 600)),
                       auto_minutes=int(_number(q.get("auto_minutes", 0), "Automatic rounds", 0, 240)),
                       announce=_bool(q.get("announce", True), "Announcements"))
            if "hint" in d:
                out["hint"] = _bool(q.get("hint", True), "Hint")
            if g == "ladder":                    # 1.14.0 «سلم»: how many words
                if q.get("words", 3) not in minigames.LADDER_WORDS or isinstance(q.get("words", 3), bool):
                    raise ValidationError("Choose how many words from the list.")
                out["words"] = int(q.get("words", 3))
            if g == "math":
                if q.get("level", "normal") not in minigames.MATH_LEVELS:
                    raise ValidationError("Choose how hard the sums are.")
                out["level"] = q.get("level", "normal")
            if g == "oddone":                    # 1.15.0 «الدخيل»: clearly different groups / close ones
                if q.get("level", "easy") not in minigames.ODDONE_LEVELS:
                    raise ValidationError("Choose how hard the rounds are.")
                out["level"] = q.get("level", "easy")
            if g == "capitals":                  # 1.21.0 «عواصم»: how hard, and which way
                if q.get("level", "easy") not in minigames.CAPITAL_LEVELS:
                    raise ValidationError("Choose how hard the capitals are.")
                if q.get("way", "mixed") not in minigames.CAPITAL_WAYS:
                    raise ValidationError("Choose which way the question goes.")
                out["level"], out["way"] = q.get("level", "easy"), q.get("way", "mixed")
            if g == "opposite":                  # 1.15.0 «ضد»: everyday / harder words
                if q.get("level", "easy") not in minigames.OPPOSITE_LEVELS:
                    raise ValidationError("Choose how hard the words are.")
                out["level"] = q.get("level", "easy")
            if g == "translate":                 # 1.15.0 «ترجم»: everyday / less common words, and which way
                if q.get("level", "easy") not in minigames.TRANSLATE_LEVELS:
                    raise ValidationError("Choose how hard the words are.")
                if q.get("way", "mixed") not in minigames.TRANSLATE_WAYS:
                    raise ValidationError("Choose which way to translate.")
                out["level"], out["way"] = q.get("level", "easy"), q.get("way", "mixed")
            if g == "trivia":                    # 1.14.0 «سؤال»: easy = the choices are shown, hard = only the question
                if q.get("level", "hard") not in minigames.TRIVIA_LEVELS:
                    raise ValidationError("Choose how hard the questions are.")
                out["level"] = q.get("level", "hard")
                if q.get("questions", "easy") not in minigames.TRIVIA_TIERS:      # 1.15.0 (owner): how hard the questions are
                    raise ValidationError("Choose how hard the questions are.")
                out["questions"] = q.get("questions", "easy")
            if g == "emoji":
                raw = q.get("puzzles", []) or []
                if not isinstance(raw, list) or len(raw) > 1000:
                    raise ValidationError("The emoji puzzles couldn't be read.")
                puzzles = []
                for item in raw:
                    if not isinstance(item, dict):
                        raise ValidationError("The emoji puzzles couldn't be read.")
                    e = _text(item.get("e"), "Emojis", 40).strip()
                    ans = item.get("a") or []
                    if isinstance(ans, str):
                        ans = [ans]
                    if not isinstance(ans, list):
                        raise ValidationError("The emoji puzzles couldn't be read.")
                    ans = list(dict.fromkeys(a for a in (_text(x, "Answer", 30, required=False).strip() for x in ans) if a))[:5]
                    if not ans:
                        raise ValidationError(f"«{e}»: give at least one answer.")
                    puzzles.append({"e": e, "a": ans})
                out["puzzles"] = puzzles
            quick[g] = out
        return {**quick, "letters": dict(cmds, enabled=_bool(c.get("enabled", False), "Game switch"), who_starts=c.get("who_starts", "everyone"),
                                round_seconds=int(_number(c.get("round_seconds", 60), "Round time", 15, 600)),
                                auto_minutes=int(_number(c.get("auto_minutes", 0), "Automatic rounds", 0, 240)),
                                categories=cats, letters=letters, words=words,
                                announce=_bool(c.get("announce", True), "Announcements")),
                "scramble": dict(scmds, enabled=_bool(sc.get("enabled", False), "Game switch"), who_starts=sc.get("who_starts", "everyone"),
                                 round_seconds=int(_number(sc.get("round_seconds", 45), "Round time", 15, 600)),
                                 hint=_bool(sc.get("hint", True), "Hint"),
                                 auto_minutes=int(_number(sc.get("auto_minutes", 0), "Automatic rounds", 0, 240)),
                                 announce=_bool(sc.get("announce", True), "Announcements"), words=swords,
                                 show_category=_bool(sc.get("show_category", True), "Show the category"),
                                 word_cats=word_cats, categories_off=off,
                                 max_letters=int(_number(sc.get("max_letters", 5), "Word length", 3, 7))),
                "shared": dict(found["shared"],
                               rounds_per_stream=int(_number(sh.get("rounds_per_stream", 0), "Rounds per stream", 0, minigames.MAX_ROUNDS)),
                               cooldown_seconds=int(_number(sh.get("cooldown_seconds", 0), "Cooldown between rounds", 0, minigames.MAX_COOLDOWN)),
                               enabled=_bool(sh.get("enabled", True), "All mini games"),
                               auto_random_minutes=int(_number(sh.get("auto_random_minutes", 0), "Random game every", 0, 240)),
                               series_gap=int(_number(sh.get("series_gap", 3), "Wait between rounds in a row", 0, minigames.SERIES_GAP_MAX)))}

    if section == "public_banner":         # 1.18.0: the public page's banner (a picture made small by the page first)
        try:
            return publiclist.banner_check(data)
        except ValueError as e:
            raise ValidationError(str(e))

    if section == "game_radar":            # 1.20.0: Game Radar's list (core/gameradar.py)
        from . import gameradar
        try:
            return gameradar.clean(data)
        except ValueError as e:
            raise ValidationError(str(e))

    if section == "points":                # 1.21.0: Channel points (core/points.py checks every key)
        from . import points
        try:
            return points.validate(data)
        except points.PointsError as e:
            raise ValidationError(str(e))

    if section == "arena":                 # 1.19.0: Overlays > Arena (core/arena.py checks every key)
        from . import arena
        try:
            return arena.validate(data)
        except arena.ArenaError as e:
            raise ValidationError(str(e))

    if section == "recap":                 # 1.22.4: Overlays > Stream recap (core/recap.py checks every key)
        from . import recap
        return recap.validate(data)

    if section == "latest":                # 1.22.2: Overlays > Latest events (core/latest.py checks every key)
        from . import latest
        try:
            return latest.validate(data)
        except latest.LatestError as e:
            raise ValidationError(str(e))

    if section == "chatbox":               # 1.18.0: the Chat box overlay's settings (core/chatbox.py checks every key)
        from . import chatbox
        if not isinstance(data, dict):
            raise ValidationError("The Chat box settings are invalid.")
        return chatbox.validate(data)

    if section == "voice_fixes":           # 1.18.0: {"items": [{heard, to, kind: "word" | "name", auto, n, at}]}
        items = data.get("items") if isinstance(data, dict) else None
        if not isinstance(items, list):
            raise ValidationError("The spelling fixes are invalid.")
        out, seen = [], set()
        for f in items[:300]:
            if not isinstance(f, dict):
                continue
            heard = _text(f.get("heard", ""), "Heard", 80, required=False)
            to = _text(f.get("to", ""), "Should be", 80, required=False)
            if not heard or not to:
                raise ValidationError("Write both: what it hears, and what it should be.")
            key = " ".join(heard.casefold().split())
            if key in seen:
                raise ValidationError(f"«{heard}» is in the list twice.")
            seen.add(key)
            try:
                n, at = int(f.get("n") or 0), int(f.get("at") or 0)
            except (TypeError, ValueError):
                n, at = 0, 0
            out.append({"heard": heard, "to": to, "kind": "name" if f.get("kind") == "name" else "word",
                        "auto": f.get("auto") is True, "n": max(0, n), "at": max(0, at)})
        return {"items": out}

    if section in ("points_games", "hunt_points", "bomb_points"):        # 1.22.2: Points games (core/pointsgames.py checks every key)
        try:
            return pointsgames.clean(data) if section == "points_games" else pointsgames.clean_points(data)
        except pointsgames.PointsGamesError as e:
            raise ValidationError(str(e))

    if section == "game_wins":
        if not isinstance(data, dict) or len(data) > 100000:
            raise ValidationError("The wins list is invalid.")
        out = {}
        for uid, e in data.items():
            if not isinstance(e, dict):
                raise ValidationError("The wins list is invalid.")
            g = e.get("games", {})
            if not isinstance(g, dict):
                raise ValidationError("The wins list is invalid.")
            out[str(uid)[:30]] = {"name": _text(e.get("name", "?"), "Name", 40, required=False) or "?", "wins": int(_number(e.get("wins", 0), "Wins", 0, 10 ** 9)),
                                  "games": {k: int(_number(g[k], "Wins", 0, 10 ** 9)) for k in minigames.GAME_KEYS if k in g}}
            for p in minigames.PERIODS:      # 1.15.0: this week / this month are kept when the page saves the list
                sub = e.get(p)
                if isinstance(sub, dict) and isinstance(sub.get("games"), dict):
                    out[str(uid)[:30]][p] = {"id": _text(sub.get("id", ""), "Period", 10, required=False), "wins": int(_number(sub.get("wins", 0), "Wins", 0, 10 ** 9)),
                                             "games": {k: int(_number(sub["games"][k], "Wins", 0, 10 ** 9)) for k in minigames.GAME_KEYS if k in sub["games"]}}
        return out

    if section == "moderation":
        if not isinstance(data, dict):
            raise ValidationError("The moderation settings are invalid.")
        base = moderation.defaults()
        out = {"shared_chat": _bool(data.get("shared_chat", False), "Shared chat")}

        def listed(raw, label, limit=500):
            if not isinstance(raw, list) or len(raw) > limit:
                raise ValidationError(f"{label} must be a list of at most {limit}.")
            return raw
        for f in moderation.FILTERS:
            c = data.get(f, base[f])
            if not isinstance(c, dict):
                raise ValidationError(f"The '{f}' filter is invalid.")
            steps = c.get("steps", [0, 60, 600])
            if not isinstance(steps, list) or not 1 <= len(steps) <= 6 or any(isinstance(x, bool) or not isinstance(x, int) or not 0 <= x <= 1209600 for x in steps):
                raise ValidationError("Each punishment step is 0 (a warning) or a timeout of up to 14 days, in seconds (1 to 6 steps).")
            action = c.get("action", "steps")
            if action not in moderation.ACTIONS:
                raise ValidationError("Choose what the filter does.")
            o = {"enabled": _bool(c.get("enabled", False), "Filter switch"), "exempt_vip": _bool(c.get("exempt_vip", True), "Skip VIPs"),
                 "exempt_sub": _bool(c.get("exempt_sub", False), "Skip subscribers"), "action": action, "steps": steps,
                 "warn_text": _text(c.get("warn_text", ""), "Warning message", 300, required=False)}
            if f == "badwords":
                ws, seen = [], set()
                for e in listed(c.get("words", []), "Bad words", 1000):
                    w = _text(e.get("w", "") if isinstance(e, dict) else e, "Bad word", 60, required=False)
                    if w and w.lower() not in seen:
                        seen.add(w.lower())
                        ws.append({"w": w, "anywhere": _bool(e.get("anywhere", False) if isinstance(e, dict) else False, "Anywhere")})
                o["words"] = ws
                o["allowed"] = list(dict.fromkeys(a for a in (_text(x, "Allowed word", 60, required=False) for x in listed(c.get("allowed", []), "Allowed words")) if a))
            elif f == "links":
                tr = []
                for x in listed(c.get("trusted", []), "Trusted sites"):
                    d = _text(x, "Trusted site", 100, required=False).lower().strip().removeprefix("https://").removeprefix("http://").removeprefix("www.").split("/")[0]
                    if d and not re.fullmatch(r"[a-z0-9.-]+\.[a-z]{2,24}", d):
                        raise ValidationError(f"'{d}' doesn't look like a website address (like example.com).")
                    if d and d not in tr:
                        tr.append(d)
                o["trusted"] = tr
            elif f in ("caps", "symbols"):
                o["percent"] = int(_number(c.get("percent", base[f]["percent"]), "Percent", 10, 100))
                o["min_length"] = int(_number(c.get("min_length", base[f]["min_length"]), "Minimum length", 1, 500))
            elif f == "emotes":
                o["max"] = int(_number(c.get("max", 7), "Most emotes", 1, 100))
            elif f == "repeats":
                o["word_repeats"] = int(_number(c.get("word_repeats", 6), "Repeated words", 2, 100))
                o["same_message"] = int(_number(c.get("same_message", 3), "Same message", 2, 20))
            out[f] = o
        return out

    if section == "prefs":
        if not isinstance(data, dict):
            raise ValidationError("Settings are invalid.")
        on_close = data.get("on_close", "quit")
        if on_close not in ("quit", "tray"):
            raise ValidationError("Choose what happens when the window closes.")
        days = data.get("log_days", 30)
        if isinstance(days, bool) or days not in (0, 7, 30, 90):
            raise ValidationError("Choose how long to keep the logs.")
        return {
            "boot_anim": _bool(data.get("boot_anim", True), "Start-up animation"),      # 1.19.0
            "boot_sound": _bool(data.get("boot_sound", True), "Start-up sound"),
            "startup": _bool(data.get("startup", False), "Run on startup"),
            "start_minimized": _bool(data.get("start_minimized", False), "Start minimized"),
            "on_close": on_close,
            "auto_reconnect": _bool(data.get("auto_reconnect", True), "Reconnect to Twitch automatically"),
            "auto_update": _bool(data.get("auto_update", True), "Check for updates automatically"),
            "notify": _bool(data.get("notify", True), "Desktop notifications"),
            "notify_sound": _bool(data.get("notify_sound", False), "Play a sound"),
            "log_days": days,
            "log_chat": _bool(data.get("log_chat", False), "Log chat messages"),
            **_voice_prefs(data),                       # 1.17.0 (beta): Settings > Voice
        }

    if section == "ui":
        if not isinstance(data, dict):
            raise ValidationError("Appearance settings are invalid.")
        size = data.get("fontSize", "medium")
        if size not in ("small", "medium", "large", "xlarge"):
            raise ValidationError("Choose a font size: small, medium, large or extra large.")
        language = data.get("language", "en")
        if language not in ("en", "ar"):
            raise ValidationError("The language must be English or Arabic.")
        accent = str(data.get("accent", "#9a1118")).strip().lower()
        if not re.fullmatch(r"#[0-9a-f]{6}", accent):
            raise ValidationError("The accent color must look like #9a1118.")
        return {
            "dark": _bool(data.get("dark", True), "Dark mode"),
            "language": language,
            "fontSize": size,
            "accent": accent,
            "compact": _bool(data.get("compact", False), "Compact layout"),
            "reduceMotion": _bool(data.get("reduceMotion", False), "Reduce motion"),
            "tourDone": _bool(data.get("tourDone", False), "Tutorial"),
            "gsDone": _bool(data.get("gsDone", False), "Getting started"),
            "wnSeen": str(data.get("wnSeen", ""))[:20] if re.fullmatch(r"[0-9a-z.\-]{0,20}", str(data.get("wnSeen", ""))) else "",
            # 1.13.0: the "New" tags already looked at (a variable like "$(accountage)", or "pinfirst"); anything else is dropped
            "newSeen": [x for x in dict.fromkeys(data.get("newSeen") or []) if isinstance(x, str) and re.fullmatch(r"(\$\([a-z. ]{1,30}\)|[a-z]{1,20})", x)][:50]
                       if isinstance(data.get("newSeen"), list) else [],
        }

    raise ValidationError("Unknown section.")


# ---------- web app ----------

def create_app(store: Store, state: dict, port: int | None = None) -> web.Application:
    state.setdefault("store", store)     # the login code needs the settings too

    @web.middleware
    async def guard(request: web.Request, handler):
        # Blocks other websites (and DNS-rebinding tricks) from driving the
        # dashboard through the user's browser.
        if request.headers.get("Host", "").rsplit(":", 1)[0] not in ("localhost", "127.0.0.1"):
            raise web.HTTPForbidden(text="Forbidden")
        if servermode.app_only_path(request.path):      # 1.22.0: on the server, what needs a PC isn't there
            return web.json_response({"error": "app_only"}, status=404, headers={"Cache-Control": "no-store"})
        if request.method not in ("GET", "HEAD"):
            origin = request.headers.get("Origin")
            if origin and not origin_ok(origin, port or PORT):      # PORT is the port really in use
                raise web.HTTPForbidden(text="Forbidden")
            if request.content_type != "application/json":
                raise web.HTTPUnsupportedMediaType(text="Expected JSON")
        # 1.12.0: the page says which channel it was opened for. If the app switched channel since, refuse (the page
        # reloads): a save can never land in the wrong channel.
        want = request.headers.get("X-Channel")
        if want and request.path.startswith("/api/") and channels_info(state) is not None and want != str(accounts.ACTIVE["id"]):
            return web.json_response({"error": "switched"}, status=409, headers={"Cache-Control": "no-store"})
        try:
            resp = await handler(request)
        except EmptySaveRefused as e:        # (never an empty list over real data: the page shows why)
            return web.json_response({"error": str(e)}, status=409, headers={"Cache-Control": "no-store"})
        resp.headers["Cache-Control"] = "no-store"
        return resp

    async def index(request):
        return web.Response(text=PAGE.read_text(encoding="utf-8"), content_type="text/html")

    async def icon(request):
        if not ICON.is_file():
            raise web.HTTPNotFound()
        return web.Response(body=ICON.read_bytes(), content_type="image/x-icon")

    async def status(request):
        info = bot_account_info(state, store.get("settings"))
        mod = state.get("bot_mod") or {}
        if (info["enabled"] and info["login"] and state.get("account_id") and not state.get("mod_busy") and accounts.load() is None
                and time.time() - mod.get("at", 0) > 120):      # keep the "is it a moderator?" answer fresh
            state["mod_task"] = asyncio.create_task(refresh_bot_mod(state))
        bot = state.get("bot")
        account = state.get("account")
        uptime = None
        if bot and bot.live_since:
            uptime = int((datetime.now(timezone.utc) - bot.live_since).total_seconds())
        login = state.get("login", {"status": "idle"})
        return web.json_response({
            "account": account,
            "server": servermode.ON,             # 1.22.0: running on the server (the pages that need a PC say "APP")
            "ovlink": servermode.ovlink(),       # 1.22.0: on the server, the overlay's private link for OBS
            "connected": bool(bot and bot.connected),
            "live": bool(bot and bot.is_live),
            "uptime_seconds": uptime,
            "login": {k: login.get(k) for k in ("status", "code", "uri", "message")},
            "problem": auth.last_problem,
            "event_problems": dict(getattr(bot, "event_problems", {}) or {}) if bot else {},
            "counters": counters_mod.view(store),        # 1.15.0 (owner): Counters (Dashboard card, Commands > Custom > Counters)
            "overlay_first": counters_mod.first_on(store),   # 1.17.0: First in chat on the overlay
            "overlay_first_look": counters_mod.first_look(store),   # 1.19.0: its look + your own two texts
            "overlay_order": counters_mod.order(store),       # 1.17.0: the order they were switched on (new ones at the bottom)
            "overlay_has_first": any(isinstance(c, dict) and c.get("action") == "pinfirst" and c.get("enabled", True) is not False
                                     for c in (store.get("commands") or {}).values()),
            "first_now": bot.first_winners() if bot and hasattr(bot, "first_winners") else {},   # 1.22.2: who is first this stream (Give another chance)
            "voice": _voice_brief(),                      # 1.17.0 (beta): a voice question waiting for yes / no
            "radar": _radar_brief(),                      # 1.20.0: Game Radar: the game open now, a question waiting
            "avatar": state.get("avatar") if account else None,
            "lost": bool(state.get("lost")),
            "quiet": bool(servermode.ON and onebot.QUIET),   # 1.22.0: the website bot is quiet because the app is open on the PC
            "health": health_info(state),
            "bot_account": bot_account_info(state, store.get("settings")),
            "donations": donation_status(state),
            "publist": publist_info(state),
            "mod_problem": getattr(state.get("bot"), "mod_problem", None),
            "last_reconnect": state.get("last_reconnect"),
            "safety": _safety_view(bot),                                            # 1.21.0: Chat safety (core/sendgate.py)
            "two_copies": bool(state.get("two_copies")),                            # the bot reconnected by itself (why, when)
            "banned": bool(state.get("banned")),                                       # the developer turned the app off here
            "game": bot.game_view() if bot and hasattr(bot, "game_view") else None,
            "game_limits": bot.game_limits() if bot and hasattr(bot, "game_limits") else None,
            "channels": channels_info(state),          # 1.12.0: every channel, which one is shown, who sends its replies
            "bot_add": state.get("bot_add"),            # 1.12.0: "Add bot account": waiting (code) / connected / error
            "editor": editor.state_of(store),            # 1.13.0: the editor link (url, when it ends, edits applied)
            # what changed since the page last looked: it reloads the settings / the logs only when these move (1.9.0)
            "rev": f"{getattr(store, 'boot', 0)}:{getattr(store, 'rev', 0)}",
            "logrev": f"{getattr(store, 'boot', 0)}:{getattr(store.activity, 'rev', 0)}",   # All games: rounds used, cooldown left      # the Mini games round in progress (the card's live box)
            "dev": str(state.get("account_id") or "") in greetings.DEVELOPERS,           # shows the Users page (the website checks again)   # Twitch refused a delete/timeout ("scopes" = reconnect)
            "caps": dict(desktop.caps, updates=bool(desktop.FROZEN and not updater.is_dev())),
            "update": {k: updater.U.get(k) for k in ("status", "current", "latest", "notes", "progress", "error", "back")},
        })

    async def logs(request):
        tab = request.query.get("tab", "activity")
        if tab == "all":       # the Logs page: all three tabs at once, with how many entries each got today
            return web.json_response({t: store.activity.recent(300, t) for t in ("activity", "moderation", "bot")} | {"counts": store.activity.counts()})
        if tab not in ("activity", "moderation", "bot"):
            tab = "activity"
        return web.json_response(store.activity.recent(200, tab))      # newest first, saved on disk

    async def bots_get(request):
        info = bots_info(state)
        if info is None:
            return web.json_response({"error": "This app runs a single channel."}, status=400)
        if request.query.get("status"):        # ask Twitch: can each bot send in each of its channels? (slower)
            from . import botsender
            for b in info["bots"]:
                s = botsender.get(b["id"], b["login"])
                if request.query.get("fresh"):    # "Check again": ask Twitch afresh (not the 2-minute memory)
                    s._mods.clear()
                    s.problem = ""
                b["status"] = {cid: await s.status(cid) for cid in b["channels"]}
            for b in info.get("chsend") or []:      # 1.15.0: a channel sending for another
                s = botsender.get_channel(b["id"][3:], b["login"])
                if request.query.get("fresh"):
                    s._mods.clear()
                    s.problem = ""
                b["status"] = {cid: await s.status(cid) for cid in b["channels"]}
        return web.json_response(info)

    async def bots_action(request):
        """sender (who sends THIS channel's replies) | add (sign in a bot account) | remove | ack (dismiss a warning)."""
        from . import botsender
        try:
            data = await request.json()
        except (ValueError, UnicodeDecodeError):
            data = {}
        data = data if isinstance(data, dict) else {}
        reg = accounts.load()
        if reg is None:
            return web.json_response({"error": "This app runs a single channel."}, status=400)
        cid, action = str(accounts.ACTIVE["id"]), request.match_info["action"]
        runtimes = state.get("runtimes") or {}
        entry = next((c for c in reg["channels"] if c["id"] == cid), None)
        if action == "sender":
            sid = str(data.get("sender") or "own")
            others = ["ch:" + c["id"] for c in reg["channels"] if c["id"] != cid]      # 1.15.0: another of your channels
            if sid != "own" and sid not in [b["id"] for b in reg["bots"]] and sid not in others:
                return web.json_response({"error": "Unknown bot account."}, status=400)
            entry["sender"] = sid
            entry.pop("sender_note", None)
            accounts.save(reg)
            restart_bot(state)
        elif action == "add":
            old = state.get("bot_add_task")
            if old is not None and not old.done():
                old.cancel()
            start_login(state, role="bot")
            state["bot_add_task"] = asyncio.create_task(_register_bot(state))
        elif action == "remove":
            bid = str(data.get("id") or "")
            bot = next((b for b in reg["bots"] if b["id"] == bid), None)
            if bot is None:
                return web.json_response({"error": "Unknown bot account."}, status=400)
            reg["bots"] = [b for b in reg["bots"] if b["id"] != bid]
            moved = []
            for c in reg["channels"]:
                if c.get("sender") == bid:   # never silently stop: these channels reply with their own account, and are warned
                    c["sender"] = "own"
                    c["sender_note"] = {"what": "removed", "login": bot.get("login", ""), "at": int(time.time())}
                    moved.append(c["id"])
            accounts.save(reg)
            botsender.forget(bid)
            accounts.bot_token_file(bid).unlink(missing_ok=True)
            for m in moved:
                if m in runtimes:
                    restart_bot(runtimes[m].state)
            return web.json_response({"ok": True, "moved": moved, "bots": bots_info(state)})
        elif action == "ack":
            if entry is not None:
                entry.pop("sender_note", None)
                accounts.save(reg)
        else:
            raise web.HTTPNotFound()
        return web.json_response({"ok": True, "bots": bots_info(state)})

    async def _status_json():
        """The status the page gets, for the editor link's copy of the app (1.13.0). Runs for the channel of the calling task."""
        resp = await status(None)
        return json.loads(resp.body)

    global STATUS_FN
    STATUS_FN = _status_json

    async def editor_action(request):
        """1.13.0: make a new editor link (a new password, shown once) or cancel it."""
        try:
            if request.match_info["action"] == "create":
                try:
                    hours = int((await request.json()).get("hours", 0))
                except Exception:
                    hours = 0
                return web.json_response(await editor.create(store, state.get("account") or "", hours=hours))
            if request.match_info["action"] == "cancel":
                await editor.cancel(store)
                return web.json_response({"ok": True})
        except editor.EditorError as e:
            return web.json_response({"error": str(e)}, status=400)
        raise web.HTTPNotFound()

    async def test_view(request):
        """1.13.0 Test chat: what the pretend chat shows (the page asks every second)."""
        from . import testchat
        return web.json_response(testchat.get(state, store).view())

    async def test_action(request):
        """1.13.0 Test chat: say something as a pretend viewer, pretend an event, try a reply text, clear, pretend live."""
        from . import testchat
        sim = testchat.get(state, store)
        action = request.match_info["action"]
        try:
            body = await request.json()
        except Exception:
            body = {}
        if not isinstance(body, dict):
            body = {}
        name, role = str(body.get("name") or ""), str(body.get("role") or "viewer")
        try:
            if action == "say":
                temp = body.get("temp")
                if temp is not None:     # a command tried without saving it (the editor's Test button, a recipe): checked like a save
                    if not isinstance(temp, dict) or len(temp) != 1:
                        return web.json_response({"error": "Only one command can be tried at a time."}, status=400)
                    temp = validate("commands", temp)
                await sim.say(name, role, str(body.get("text") or ""), temp, first=body.get("first") is True)
            elif action == "event":
                await sim.fake_event(str(body.get("key") or ""), body.get("value", 1), name, str(body.get("currency") or "USD"))
            elif action == "try":
                return web.json_response({"result": await sim.try_text(str(body.get("text") or ""), name, role, str(body.get("query") or ""))})
            elif action == "clear":
                sim.clear()
            elif action == "live":
                sim.set_live(bool(body.get("on")))
            else:
                raise web.HTTPNotFound()
        except ValidationError as e:
            return web.json_response({"error": str(e)}, status=400)
        except ValueError as e:
            return web.json_response({"error": str(e)}, status=400)
        return web.json_response(sim.view())

    def _giveaway_target(practice: bool):
        """(store, bot) for a giveaway: the real ones, or the Test chat's pretend ones (practice)."""
        if practice:
            from . import testchat
            sim = testchat.get(state, store)
            return sim.store, sim
        return store, state.get("bot")

    async def titlebar_set(request):
        """1.13.0: the page's colors, for the window's top bar (only in the app window; nothing happens in a browser)."""
        try:
            body = await request.json()
        except Exception:
            body = {}
        bg, fg = str((body or {}).get("bg") or "").lower(), str((body or {}).get("fg") or "").lower()
        if not (re.fullmatch(r"#[0-9a-f]{6}", bg) and re.fullmatch(r"#[0-9a-f]{6}", fg)):
            return web.json_response({"error": "Colors must look like #1a2b3c."}, status=400)
        if desktop.set_titlebar is not None:
            desktop.set_titlebar(bg, fg, bool((body or {}).get("dark")))
        return web.json_response({"ok": True, "window": desktop.set_titlebar is not None})

    async def commands_usage(request):
        from . import chatstats
        bot = state.get("bot")
        st = getattr(bot, "stats", None)
        return web.json_response({"usage": chatstats.commands_usage(st.data if st is not None else store.get("chat_stats"))})

    async def stream_stats(request):
        """1.14.0: Dashboard > Stream stats: ?r=stream (this or the last stream) | 7 | 30 (days)."""
        from . import chatstats
        rng = request.query.get("r", "stream")
        rng = rng if rng in ("stream", "7", "30") else "stream"
        bot = state.get("bot")
        st = getattr(bot, "stats", None)
        data = st.data if st is not None else store.get("chat_stats")
        return web.json_response(chatstats.view(data, rng, live=bool(getattr(bot, "is_live", False))))

    def _backup_now():
        from . import backup, version
        return backup.make(store, version.VERSION, str(state.get("account") or ""))

    async def commands_export(request):
        """1.21.0: Share > "Export commands": Windows' "Save as" window in the app; elsewhere the page downloads it."""
        from . import cmdfile, version
        name = cmdfile.file_name(str(state.get("account") or ""))
        text = cmdfile.make(store, str(state.get("account") or ""), version.VERSION)
        n = len(store.get("commands") or {})
        hook = getattr(desktop, "save_dialog", None)
        if hook is None:
            return web.json_response({"download": text, "name": name, "n": n})
        try:
            path = await asyncio.get_running_loop().run_in_executor(None, lambda: hook(name, "json"))
        except TypeError:                      # an older launcher: its window only offers backups
            return web.json_response({"download": text, "name": name, "n": n})
        except Exception:
            log.exception("Export commands: the Save as window failed")
            return web.json_response({"download": text, "name": name, "n": n})
        if not path:
            return web.json_response({"cancelled": True})
        try:
            from pathlib import Path
            Path(path).write_text(text, encoding="utf-8")
        except OSError as e:
            return web.json_response({"error": "write", "detail": str(e)[:150]}, status=500)
        return web.json_response({"saved": Path(path).name, "n": n})

    async def backup_save(request):
        """1.14.0: "Save a backup": Windows' "Save as" window in the app; elsewhere (a browser) the page downloads it."""
        from . import backup
        b = _backup_now()
        name, text = backup.file_name(), backup.dumps(b)
        hook = getattr(desktop, "save_dialog", None)
        if hook is None:
            return web.json_response({"download": text, "name": name, "summary": backup.summary(b)})
        try:
            path = await asyncio.get_running_loop().run_in_executor(None, hook, name)
        except Exception:
            log.exception("Backup: the Save as window failed")
            return web.json_response({"download": text, "name": name, "summary": backup.summary(b)})   # the page downloads it instead
        if not path:
            return web.json_response({"cancelled": True})
        try:
            from pathlib import Path
            Path(path).write_text(text, encoding="utf-8")
        except OSError as e:
            return web.json_response({"error": "write", "detail": str(e)[:150]}, status=500)
        log.info("Backup saved to %s", path)
        return web.json_response({"saved": Path(path).name, "summary": backup.summary(b)})

    async def _backup_read(request):
        from . import backup
        raw = await request.read()
        return backup.read(raw)

    async def backup_check(request):
        """1.14.0: what's inside a backup file, before restoring it (nothing changes)."""
        from . import backup
        try:
            b = await _backup_read(request)
            return web.json_response({"summary": backup.summary(b), "changes": backup.diff(store.get, b.get("parts") or {})})   # 1.22.2: + what would change
        except backup.BackupError as e:
            return web.json_response({"error": str(e)}, status=400)

    async def backup_restore(request):
        """1.14.0: save the current setup aside first (in the data folder), then restore every part that passes the checks."""
        from . import backup
        try:
            b = await _backup_read(request)
        except backup.BackupError as e:
            return web.json_response({"error": str(e)}, status=400)
        return _restore_parsed(b)

    def _restore_parsed(b):
        """1.14.0 (1.20.0: also used by Cloud backup): save the current setup aside, then restore the parts that pass."""
        from . import backup
        safety = backup.file_name("FQPN-Chat-Bot-before-restore", minutes=True)
        try:
            (store.dir / safety).write_text(backup.dumps(_backup_now()), encoding="utf-8")
        except OSError as e:
            log.exception("Backup: could not save the current setup first")
            return web.json_response({"error": "safety", "detail": str(e)[:150]}, status=500)   # never restore without the undo copy

        def side_effects(name, old, new):          # the same follow-ups as saving that page
            if name == "prefs":
                try:
                    desktop.apply_prefs(new)
                except Exception:
                    log.exception("Backup: could not change the start-up setting")
                store.activity.prune()
            if name in ("commands", "settings", "public_banner") and state.get("publist_wake") is not None:
                state["publist_wake"].set()
            if name == "settings" and bool((old or {}).get("separate_bot")) != bool((new or {}).get("separate_bot")):
                restart_bot(state)
            if name == "viewer_stats":         # 1.18.0: the running bot counts on from the restored numbers
                b = state.get("bot")
                vs = getattr(b, "vstats", None) if b is not None else None
                if vs is not None:
                    vs.data = {"users": dict(new.get("users") or {}), "wizebot": dict(new.get("wizebot") or {})}
                    vs.dirty = False

        changes = backup.diff(store.get, b.get("parts") or {})       # 1.22.2: "What changed" after restoring
        res = backup.restore(store, b, lambda n, d: validate(n, keep_tour_flag(n, d, store)), side_effects)
        res["changes"] = changes
        log.info("Backup restored (%d parts; skipped: %s); the setup before is %s", len(res["restored"]), res["skipped"], safety)
        return web.json_response(dict(res, safety=safety, summary=backup.summary(b)))

    # ---------- 1.22.0: Move your setup between the app and the website version (Settings > App) ----------
    # One side sends its whole setup (the backup: no logins in it) to fqpnbot.com for the other side; the other side
    # uses it with "Use it" (a copy of what was there is saved first, like restoring a backup).

    def _move_sides():
        return ("web", "app") if servermode.ON else ("app", "web")          # (this side, the other side)

    async def _move_call(method, payload=None, query=""):
        token = (auth.load_token() or {}).get("access_token") or ""
        if not token:
            return 401, {"error": "login"}
        code, body, _ = await publiclist.http_send(method, token, payload, path="/api/move" + query)
        return code, body if isinstance(body, dict) else {}

    async def overlay_newlink(request):
        """1.22.0: on the server, make a new private overlay link (the old one stops working: OBS needs the new one)."""
        if not servermode.ON:
            return web.json_response({"error": "Not available."}, status=404)
        servermode.ovkey(new=True)
        log.info("Overlay: a new private link was made")
        return web.json_response({"ovlink": servermode.ovlink()})

    async def move_status(request):
        me, other = _move_sides()
        code, body = await _move_call("GET", None, "?for=" + me + "&peek=1")
        if code == 0:
            return web.json_response({"side": me, "error": "net"})
        if code != 200:
            return web.json_response({"side": me, "error": "login" if code in (401, 403) else "net"})
        return web.json_response({"side": me, "waiting": None if body.get("none") else {"at": body.get("at"), "summary": body.get("summary") or {}}})

    async def move_send(request):
        from . import backup
        me, other = _move_sides()
        b = _backup_now()
        code, body = await _move_call("PUT", {"to": other, "backup": b, "summary": backup.summary(b)})
        if code == 200:
            log.info("Move: the setup was sent to the %s", other)
            return web.json_response({"ok": True, "to": other})
        err = "big" if code == 413 else "login" if code in (401, 403) else "net"
        return web.json_response({"error": err}, status=400 if err == "big" else 503)

    async def move_get(request):
        from . import backup
        me, other = _move_sides()
        code, body = await _move_call("GET", None, "?for=" + me)
        if code != 200:
            return web.json_response({"error": "login" if code in (401, 403) else "net"}, status=503)
        if body.get("none") or not isinstance(body.get("backup"), dict):
            return web.json_response({"error": "none"}, status=404)
        try:
            b = backup.read(json.dumps(body["backup"], ensure_ascii=False))
        except backup.BackupError as e:
            return web.json_response({"error": str(e)}, status=400)
        res = _restore_parsed(b)
        if res.status == 200:
            await _move_call("DELETE", None, "?for=" + me)            # used: the website forgets it
            log.info("Move: the setup from the %s is here now", other)
        return res

    # ---------- 1.20.0: Cloud backup (Settings > App) ----------

    def _cloud_view(extra=None):
        from . import cloudbackup as C
        s = C.settings(store)
        bot = state.get("bot")
        out = {"target": s["target"], "mode": s["mode"], "folder": s["folder"], "email": s["email"], "asked": bool(s["asked"]),
               "last": s["last"], "error": s["error"], "error_detail": s.get("error_detail") or "", "connected": s["target"] == "drive" and bool(C.load_refresh()),
               "live": bool(getattr(bot, "is_live", False)), "folder_picker": desktop.folder_dialog is not None,
               "signing_in": bool(C.PENDING.get("state")), "keep": C.KEEP}
        out.update(extra or {})
        return web.json_response(out)

    async def _cloud_found():
        """After connecting: a backup of this channel that this PC never made (a new PC) is offered right away."""
        from . import cloudbackup as C
        if (C.settings(store).get("last") or None) is not None:
            return None
        try:
            got = await C.history(store, str(state.get("account") or ""))
        except C.CloudError:
            return None
        return got[0] if got else None

    async def cloud_view(request):
        return _cloud_view()

    async def cloud_action(request):
        from . import cloudbackup as C, backup
        action = request.match_info["action"]
        try:
            body = await request.json()
        except Exception:
            body = {}
        login = str(state.get("account") or "")
        try:
            if action == "asked":
                C.save_settings(store, asked=True)
            elif action == "mode":
                C.save_settings(store, mode="manual" if body.get("mode") == "manual" else "auto")
            elif action == "drive_connect":
                import webbrowser
                if body.get("mode") in ("auto", "manual"):
                    C.save_settings(store, mode=body["mode"])
                link = C.start_signin()
                await asyncio.to_thread(webbrowser.open, link)
                return _cloud_view({"link": link})
            elif action == "drive_check":
                done = await C.check_signin()
                if done is None:
                    return web.json_response({"waiting": True})
                email = await C.drive_email()
                C.save_settings(store, target="drive", email=email, asked=True, error="", drive_folder="", last=None)
                return _cloud_view({"found": await _cloud_found()})
            elif action == "drive_cancel":
                C.PENDING.clear()
            elif action == "folder":
                folder = ""
                if desktop.folder_dialog is not None:
                    folder = await asyncio.get_running_loop().run_in_executor(None, desktop.folder_dialog) or ""
                elif isinstance(body.get("folder"), str):          # (running in a browser, from source)
                    folder = body["folder"].strip()
                if not folder:
                    return _cloud_view({"cancelled": True})
                from pathlib import Path
                if not Path(folder).is_dir():
                    raise C.CloudError("missing", folder)
                if body.get("mode") in ("auto", "manual"):
                    C.save_settings(store, mode=body["mode"])
                old = C.settings(store)
                if old["target"] == "drive":
                    await C.disconnect()
                C.save_settings(store, target="folder", folder=folder[:400], email="", asked=True, error="", last=None)
                return _cloud_view({"found": await _cloud_found()})
            elif action == "disconnect":
                if C.settings(store)["target"] == "drive":
                    await C.disconnect()
                C.save_settings(store, target="", email="", error="", drive_folder="", last=None)
            elif action == "now":
                await C.back_up(store, _backup_now(), login, "now")
            elif action == "history":
                return _cloud_view({"history": await C.history(store, login)})
            elif action == "peek":                     # 1.22.2: Backup preview: what's in it and what restoring would change
                text = await C.fetch(store, str(body.get("id") or ""))
                try:
                    b = backup.read(text)
                except backup.BackupError as e:
                    return web.json_response({"error": str(e)}, status=400)
                return web.json_response({"summary": backup.summary(b), "changes": backup.diff(store.get, b.get("parts") or {})})
            elif action == "restore":
                text = await C.fetch(store, str(body.get("id") or ""))
                try:
                    b = backup.read(text)
                except backup.BackupError as e:
                    return web.json_response({"error": str(e)}, status=400)
                try:                                  # the setup before goes to the cloud too (a restore can be undone from any PC)
                    await C.back_up(store, _backup_now(), login, "before")
                except C.CloudError:
                    pass
                return _restore_parsed(b)
            else:
                raise web.HTTPNotFound()
        except C.CloudError as e:
            return web.json_response({"error": e.code, "detail": e.detail}, status=400)
        return _cloud_view()

    async def cloud_loop(app_):
        """1.20.0: the automatic Cloud backup (every minute: back up once nothing changed for 5 minutes; never while live)."""
        from . import cloudbackup as C
        await asyncio.sleep(30)
        while True:
            try:
                bot = state.get("bot")
                await C.AUTO.tick(store, _backup_now, str(state.get("account") or ""), bool(getattr(bot, "is_live", False)))
            except asyncio.CancelledError:
                raise
            except Exception:
                log.exception("Cloud backup tick failed")
            await asyncio.sleep(C.TICK)

    async def cloud_start(app_):
        app_["cloud_task"] = asyncio.create_task(cloud_loop(app_))

    async def cloud_stop(app_):
        t = app_.get("cloud_task")
        if t:
            t.cancel()

    async def test_commands(request):
        """1.14.0: every command the Test chat can try (as the test sees them: your real ones plus any test-only change)."""
        from . import testchat
        sim = testchat.get(state, store)
        s = sim.store
        lang = "ar" if (s.get("ui") or {}).get("language") == "ar" else "en"
        return web.json_response({"commands": publiclist.all_commands(s.get("commands"), s.get("settings"), s.get("games"), lang,
                                                                   str(state.get("account") or ""))})

    async def public_groups(request):
        """1.22.4 Customize your page: the group each of your commands is in by itself."""
        return web.json_response({"groups": list(publiclist.GROUPS), "auto": {n: publiclist.auto_group(c) for n, c in store.get("commands").items()
                                                                              if isinstance(c, dict) and c.get("action") != "pinfirst"}})

    async def giveaway_view(request):
        """1.13.0 Giveaways: the current giveaway (the page asks every 2 seconds while it's open)."""
        from . import giveaway as G
        st, bot = _giveaway_target(request.query.get("practice") == "1")
        await G.tick(st, bot)
        return web.json_response(G.view(st, G.load(st), bot, request.query.get("secret") == "1"))

    async def counter_action(request):
        """1.15.0 (owner): the Counters buttons: create (and its commands), set, add (+1 / -1), reset, resetall, rename, delete."""
        try:
            body = await request.json()
        except Exception:
            body = {}
        body = body if isinstance(body, dict) else {}
        def check_commands(cmds):
            return validate("commands", cmds)
        def clash(cmds):
            return game_command_clash(store.get("games"), cmds, pointsgames.cfg_of(store))
        try:
            made = counters_mod.act(store, request.match_info["action"], body, check_commands, clash)
        except (counters_mod.CounterError, ValidationError, manage.CommandError) as e:
            return web.json_response({"error": str(e)}, status=400)
        return web.json_response({"counters": counters_mod.view(store), "made": made or []})

    async def first_again(request):
        """1.22.2: Pin first message > Give another chance: the first one cheated."""
        try:
            body = await request.json()
            name = str(body.get("name") or "")
        except Exception:
            return web.json_response({"error": "That data couldn't be read."}, status=400)
        bot = state.get("bot")
        who = await bot.first_again(name, str(body.get("user") or "")) if bot and hasattr(bot, "first_again") else None
        return web.json_response({"user": who, "first_now": bot.first_winners() if bot and hasattr(bot, "first_winners") else {}})

    async def sound_file(request):
        from . import sounds
        kind = request.match_info["kind"].removesuffix(".wav")
        if kind not in sounds.SOUNDS:
            return web.json_response({"error": "Not found."}, status=404)
        return web.Response(body=sounds.wav(kind), content_type="audio/wav", headers={"Cache-Control": "max-age=3600"})

    async def game_wins_set(request):
        """1.17.0 (owner): Mini games > Leaderboard: change a viewer's wins, or add one (by their Twitch name), by hand."""
        try:
            body = await request.json()
        except Exception:
            body = {}
        body = body if isinstance(body, dict) else {}
        games = body.get("games")
        if not isinstance(games, dict):
            return web.json_response({"error": "The wins are invalid."}, status=400)
        try:
            games = {k: int(_number(games[k], "Wins", 0, 10 ** 6)) for k in minigames.GAME_KEYS if k in games}
        except ValidationError as e:
            return web.json_response({"error": str(e)}, status=400)
        wins = store.get("game_wins") or {}
        uid, name = str(body.get("uid") or "")[:30], ""
        if uid and uid not in wins:
            return web.json_response({"error": "That viewer isn't on the leaderboard anymore."}, status=400)
        if not uid:
            login = str(body.get("login") or "").strip().lstrip("@").lower()[:25]
            if not re.fullmatch(r"[a-z0-9_]{2,25}", login):
                return web.json_response({"error": "Type their Twitch name (letters, numbers and _)."}, status=400)
            same = next((k for k, e in wins.items() if isinstance(e, dict) and str(e.get("name", "")).lower() == login), None)
            if same:
                uid = same
            else:
                bot = state.get("bot")
                if bot is None:
                    return web.json_response({"error": "Connect the bot first, so it can find that Twitch account."}, status=400)
                try:
                    users = await bot.fetch_users(logins=[login])
                except Exception:
                    users = []
                if not users:
                    return web.json_response({"error": f"No Twitch account is called {login}."}, status=400)
                uid, name = str(users[0].id), str(getattr(users[0], "display_name", "") or users[0].name or login)
        wins = minigames.set_wins(dict(wins), uid, name, games)
        store.save("game_wins", wins)
        return web.json_response({"game_wins": wins, "uid": uid})

    async def overlay_page(request):
        """1.17.0: the overlay for OBS (a Browser Source: http://127.0.0.1:<port>/overlay): counters + First in chat."""
        from . import overlays
        return web.Response(text=overlays.OVERLAY_HTML, content_type="text/html", headers={"Cache-Control": "no-store"})

    async def arena_3d(request):
        """1.22.4: the Arena's 3D style: its models and their drawing (the overlay asks for it only when that style is on)."""
        from . import arena_3d as a3
        return web.Response(text=a3.ENGINE, content_type="application/javascript", headers={"Cache-Control": "public, max-age=86400"})

    async def recap_page(request):
        """1.22.4: the stream recap, for the ending scene (its own Browser Source)."""
        from . import recap_page as page
        return web.Response(text=page.PAGE, content_type="text/html", headers={"Cache-Control": "no-store"})

    async def recap_data(request):
        """1.22.4: what the recap shows. ?edit=1 (the preview in the app): made-up names; with &real=1 this (or the last) stream's."""
        from . import arena, pinfirst, recap, recap_page as page
        cfg = recap.cfg_of(store)
        lang = "ar" if (store.get("ui") or {}).get("language") == "ar" else "en"
        out = {"cfg": dict(cfg, kind=arena.cfg_of(store)["kind"] if cfg["kind"] == "arena" else cfg["kind"]), "lang": lang, "v": page.VERSION,
               "play": recap.REPLAY["n"]}
        if request.query.get("edit") and not request.query.get("real"):
            return web.json_response(dict(out, data=recap.sample(cfg, lang)))
        bot = state.get("bot")
        sid = secs = first = stream = None
        skip = [state.get("account")]
        if bot is not None:
            sid = bot._stats_stream()[0]
            if sid:
                secs = recap.session_seconds(getattr(bot.session, "s", None))
            stream = bot.stats.data.get("stream") or {} if getattr(bot, "stats", None) is not None else None
            skip.append((getattr(bot, "account", None) or {}).get("login"))
            if not (store.get("settings") or {}).get("bot_as_viewer"):
                skip.append((getattr(bot, "bot_account", None) or {}).get("login"))
        for name, _ in pinfirst.pin_commands(store.get("commands") or {})[:1]:
            f = (store.get("first_state") or {}).get(name) or {}
            now_sid = bot._first_sid() if bot is not None and sid else f.get("stream")       # offline: whoever was first in the last stream
            if f.get("winner") and now_sid and f.get("stream") == now_sid:
                first = (f["winner"], f.get("user"), f.get("streak"))
        return web.json_response(dict(out, data=recap.view(store, cfg, lang, sid, first, skip, secs, stream)))

    async def recap_play(request):
        """1.22.4: «Play it on stream»: the page open in OBS starts again from the beginning."""
        from . import recap
        recap.REPLAY["n"] += 1
        return web.json_response({"ok": True, "on": recap.cfg_of(store)["on"]})

    async def art_file(request):
        """1.19.0: the overlay's pictures (the ribbon, the bow, the blossom). Only these, only from core/art."""
        name = str(request.match_info.get("name", ""))
        if name == "latest.json":            # 1.22.2: the drawings of Latest events (inside the program, so they are always there)
            from . import latest_art
            return web.Response(text=latest_art.ART, content_type="application/json", headers={"Cache-Control": "public, max-age=86400"})
        if name not in ART_FILES:
            raise web.HTTPNotFound()
        path = Path(__file__).resolve().parent / "art" / name
        if not path.is_file():
            raise web.HTTPNotFound()
        return web.FileResponse(path, headers={"Cache-Control": "public, max-age=86400"})

    async def overlay_data(request):
        """1.17.0: what the overlay shows (it asks about once a second)."""
        from . import overlays, pinfirst
        rows = counters_mod.overlay(store, request.query.get("only", "")[:300])
        lang = "ar" if (store.get("ui") or {}).get("language") == "ar" else "en"
        first = None
        cmds = pinfirst.pin_commands(store.get("commands") or {})
        if counters_mod.first_on(store) and cmds:
            name, cmd = cmds[0]
            words = [w for w in (cmd.get("words") or [])][:3]
            st = (store.get("first_state") or {}).get(name) or {}
            bot = state.get("bot")
            sid = (bot._first_sid() if hasattr(bot, "_first_sid") else bot._stream_id()) if bot is not None else None
            first = {"words": words, "won": False}
            if sid and st.get("stream") == sid and st.get("winner"):
                pic = ""
                try:
                    pic = await bot.avatar_of(st["winner"])
                except Exception:
                    pass
                first = {"words": words, "won": True, "user": st.get("user") or st["winner"], "login": st["winner"],
                         "streak": int(st.get("streak") or 0), "avatar": pic,
                         "sid": "%s|%s" % (sid, st["winner"])}       # 1.22.1: the overlay plays the big entrance once per stream
            elif sid:     # 1.18.0: the first minutes are over and nobody was first: «Who's first today?» leaves the stream
                window = int(cmd.get("window_min", pinfirst.WINDOW_MIN) or 0)
                since = getattr(bot, "live_since", None)
                late = pinfirst.late(st, sid, window, (datetime.now(timezone.utc) - since).total_seconds() if since else 0, time.time())
                if late or (st.get("stream") == sid and not st.get("retry")):       # 1.22.2: another chance: «Who's first today?» is back
                    first["over"] = True
        pos = counters_mod.positions(store)
        if first:
            first["pos"] = pos.get("first")
            first.update(counters_mod.first_look(store))    # 1.19.0: which look, and your own two texts
        chat = None
        if request.query.get("chat") or request.query.get("cb"):    # 1.18.0: the Chat box: its own link (/chat) and its preview
            from . import chatbox
            cb = chatbox.cfg_of(store)
            if cb is not None:
                bot = state.get("bot")
                owner = str(((getattr(bot, "account", None) or {}).get("login")) or "") if bot is not None else ""
                writer = str(((getattr(bot, "bot_account", None) or {}).get("login")) or "") if bot is not None and getattr(bot, "separate", False) else ""
                if (store.get("settings") or {}).get("bot_as_viewer"):
                    writer = ""          # 1.20.0: a person on the bot account shows like any viewer (the app's own messages are still marked as the bot's)
                try:
                    items = chatbox.view(store, cb, bot, owner, writer)
                except Exception:
                    log.exception("Chat box: couldn't draw the chat")
                    items = []
                chat = {"cfg": cb, "box": chatbox.box_of(store), "items": items, "now": time.time(), "ver": chatbox.BUF.ver,
                        "samples": chatbox.samples(lang) if request.query.get("edit") else None,
                        "burls": chatbox.badge_samples() if request.query.get("edit") else None}
        lat = None                           # 1.22.2: Latest events (not on the Chat box's own link)
        if not (request.query.get("chat") or request.query.get("cb") or request.query.get("only")):
            from . import latest
            own = bool(request.query.get("lat"))           # its own preview: also while it's switched off
            lat = latest.view(store, lang, samples=own or bool(request.query.get("edit")))
            lat = dict(lat, pos=pos.get("latest")) if lat["on"] or own else None
        from . import arena                  # 1.19.0: the Arena: its settings + what happened since the overlay last asked
        acfg = arena.cfg_of(store)
        try:
            after = int(request.query.get("ar", "0") or 0)
        except ValueError:
            after = 0
        if not (request.query.get("edit") or request.query.get("chat") or request.query.get("cb") or request.query.get("only")):
            if request.query.get("oi"):            # 1.22.4: the knockouts since it last asked, for the stream recap
                bot, info = state.get("bot"), request.query
                if bot is not None and hasattr(bot, "_recap"):
                    from . import recap
                    bot._recap(recap.knockouts, info.get("oi"), info.get("ko", ""), arena.ARENA.inplay)
            arena.ARENA.polled = time.time()       # 1.21.0: the real overlay (OBS) is open: Channel points rewards will be seen
        if acfg["on"]:
            arena.ARENA.sweep(acfg)                 # 1.19.0: soldiers of viewers who have gone quiet walk off
        ar = dict(arena.ARENA.view(after), cfg={k: acfg[k] for k in ("on", "kind", "style", "speed", "max", "grow", "crown", "size", "names", "blood", "bloody", "ground", "left", "right")})   # 1.20.0: + kind (soldiers or bears)
        return web.json_response({"counters": [dict(r, icon=overlays.icon_for(r["name"]), pos=pos.get("c:" + r["name"])) for r in rows],
                                  "chat": chat, "arena": ar, "latest": lat,
                                  "first": first, "lang": lang, "has_first_cmd": bool(cmds), "order": counters_mod.order(store),
                                  "accent": str((store.get("ui") or {}).get("accent") or "#9a1118"),
                                  "v": overlays.VERSION})

    async def latest_events(request):
        """1.22.2: Overlays > Latest events: the last names (GET); POST {"test": kind} plays a made-up one, {"set": kind, name, text} writes one by hand."""
        from . import latest
        if request.method == "POST":
            try:
                body = await request.json()
                if not isinstance(body, dict):
                    raise ValueError
            except ValueError:
                return web.json_response({"error": "That data couldn't be read."}, status=400)
            if "test" in body:
                return web.json_response({"k": latest.test(str(body.get("test") or ""))})
            try:
                latest.set_by_hand(store, body.get("set"), body.get("name"), body.get("text"))
            except latest.LatestError as e:
                return web.json_response({"error": str(e)}, status=400)
        lang = "ar" if (store.get("ui") or {}).get("language") == "ar" else "en"
        return web.json_response({k: {"name": e["name"], "text": latest.amount_text(k, e, lang), "at": e.get("at", 0)}
                                  for k, e in latest.clean_events(store.get(latest.DATA)).items()})

    async def arena_test(request):
        """1.19.0: Overlays > Arena: «Drop 5 test soldiers» / «Clear the field» (made-up viewers, nothing in your Twitch chat)."""
        from . import arena
        try:
            body = await request.json()
        except Exception:
            body = {}
        if isinstance(body, dict) and body.get("what") == "clear":
            arena.ARENA.clear()
        else:
            arena.ARENA.test(5)
        return web.json_response({"ok": True})

    async def points_status(request):
        """1.21.0: Channel points: is everything on Twitch, and why not."""
        from . import points
        bot = state.get("bot")
        out = points.status(store)
        out["bot"] = bool(bot is not None and getattr(bot, "connected", False))
        tok = auth.load_token() or {}
        if out["problem"] == "" and not points.has_scope(tok):
            out["problem"] = "scopes"
        return web.json_response(out)

    async def points_try(request):
        """1.21.0: «Try it»: Something falls / Nuke in the Arena now, from a made-up viewer (no points, nothing on Twitch)."""
        from . import points
        try:
            body = await request.json()
        except Exception:
            body = {}
        kind = str((body or {}).get("kind") or "")
        if kind not in points.ARENA_KINDS:
            return web.json_response({"error": "That reward can't be tried here."}, status=400)
        lang = "ar" if (store.get("ui") or {}).get("language") == "ar" else "en"
        why = points.arena_reward(store, kind, "test:try", "فقبن" if lang == "ar" else "FQPN", test=True)
        if why:
            return web.json_response({"error": why}, status=409)
        return web.json_response({"ok": True})

    async def chatbox_test(request):
        """1.18.0: «Send test messages»: made-up lines in the Chat box only (never in your Twitch chat)."""
        from . import chatbox
        chatbox.BUF.test("ar" if (store.get("ui") or {}).get("language") == "ar" else "en")
        return web.json_response({"ok": True})

    # ---- 1.18.0: the Twitch panel (Commands > Share > Twitch panel)

    def _vstats():
        b = state.get("bot")
        vs = getattr(b, "vstats", None) if b is not None else None
        if vs is None:
            from . import viewerstats
            vs = viewerstats.ViewerStats(store)
        return vs

    async def points_games_status(request):
        """1.22.2: Mini games > Points games: can the bot see who only watches (ok | scopes | another problem)."""
        scopes = (auth.load_token() or {}).get("scopes") or []
        return web.json_response({"watch": "scopes" if scopes and "moderator:read:chatters" not in scopes
                                  else (getattr(state.get("bot"), "watch_problem", None) or "ok"),
                                  "mods": "scopes" if scopes and "channel:manage:moderators" not in scopes else "ok"})

    async def panel_view(request):
        data = auth.load_token() or {}
        scopes = data.get("scopes") or []
        b = state.get("bot")
        vs = _vstats()
        users = vs.data.get("users") or {}
        top_t = vs.top("t", None, 1)
        return web.json_response({
            "on": bool((store.get("panel") or {}).get("on")), "status": dict(state.get("panel_status") or {}),
            "login": state.get("account") or "", "site": publiclist.SITE,
            "watch": "scopes" if scopes and "moderator:read:chatters" not in scopes else (getattr(b, "watch_problem", None) or "ok"),
            "viewers": sum(1 for e in users.values() if isinstance(e, dict) and (e.get("m") or e.get("t"))),
            "top_watch": [top_t[0][2], top_t[0][3]] if top_t else None,
            "wizebot": dict(vs.data.get("wizebot") or {}), "pending": bool(state.get("wz_pending"))})

    async def panel_action(request):
        action = request.match_info["action"]
        try:
            body = await request.json()
        except Exception:
            body = {}
        body = body if isinstance(body, dict) else {}
        if action == "set":
            store.save("panel", dict(store.get("panel") or {}, on=bool(body.get("on"))))
            if state.get("panel_wake") is not None:
                state["panel_wake"].set()
            return web.json_response({"ok": True})
        if action == "wizebot":
            # The WizeBot key is used for these 6 requests only: never saved, never written to the log.
            key = str(body.get("key") or "").strip()
            if not re.match(r"^[A-Za-z0-9_\-]{8,200}$", key):
                return web.json_response({"error": "key"}, status=400)
            lists, problem = {}, ""
            try:
                async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=15)) as s:
                    for kind, wtype in (("t", "uptime"), ("m", "message")):
                        for period, wsub in ((None, "global"), ("week", "week"), ("month", "month")):
                            async with s.get(f"https://wapi.wizebot.tv/api/ranking/{key}/top/{wtype}/{wsub}/100") as r:
                                try:
                                    j = await r.json(content_type=None)
                                except Exception:
                                    j = {}
                                if r.status in (401, 403) or (isinstance(j, dict) and j.get("success") is False):
                                    problem = "key"
                                    break
                                if r.status != 200 or not isinstance(j, dict) or not isinstance(j.get("list"), list):
                                    problem = problem or f"wizebot {r.status}"
                                    continue
                                lists[(kind, period)] = [x for x in j["list"][:100] if isinstance(x, dict)]
                        if problem == "key":
                            break
            except (aiohttp.ClientError, asyncio.TimeoutError, OSError):
                problem = "offline"
            del key
            if problem == "key" or not lists:
                return web.json_response({"error": problem or "empty"}, status=400)
            state["wz_pending"] = {"lists": lists, "at": time.time()}
            def sample(kind):
                rows = lists.get((kind, None)) or []
                return [[str(x.get("user_name") or "")[:40], str(x.get("value") or "")[:20]] for x in rows[:3]]
            return web.json_response({"ok": True, "watch": sample("t"), "msgs": sample("m"),
                                      "count": len({str(x.get("user_name") or "").lower() for rows in lists.values() for x in rows}),
                                      "partial": problem or ""})
        if action == "import":
            pend = state.pop("wz_pending", None)
            if not pend or time.time() - pend["at"] > 1800:
                return web.json_response({"error": "expired"}, status=400)
            unit = 60 if body.get("unit") == 60 else 1
            n = _vstats().import_wizebot(pend["lists"], unit)
            if state.get("panel_wake") is not None:
                state["panel_wake"].set()
            log.info("Twitch panel: %d viewers imported from WizeBot", n)
            return web.json_response({"ok": True, "count": n})
        if action == "cancel":
            state.pop("wz_pending", None)
            return web.json_response({"ok": True})
        return web.json_response({"error": "unknown"}, status=404)

    async def history_view(request):
        """1.16.0 (owner): Command history: every change to a command, newest first (?name= for one command)."""
        return web.json_response({"history": cmdhistory.view(store, request.query.get("name", ""))})

    async def history_undo(request):
        """1.16.0 (owner): undo one change from the history (id), or the newest change of a command (name: the page's
        Undo button right after a save or a delete)."""
        try:
            body = await request.json()
        except Exception:
            body = {}
        body = body if isinstance(body, dict) else {}
        if body.get("batch"):          # 1.17.0: "Undo the whole import"
            try:
                n = cmdhistory.undo_batch(store, body.get("id"), lambda c: validate("commands", c),
                                          lambda c: game_command_clash(store.get("games"), c, pointsgames.cfg_of(store)))
            except (cmdhistory.UndoError, ValidationError, manage.CommandError, EmptySaveRefused) as e:
                return web.json_response({"error": str(e)}, status=400)
            return web.json_response({"ok": True, "name": "", "count": n, "commands": store.get("commands")})
        eid = body.get("id")
        if eid is None and body.get("name"):
            e = cmdhistory.last_for(store, str(body.get("name")))
            eid = e.get("id") if e else None
        try:
            name = cmdhistory.undo(store, eid, lambda c: validate("commands", c),
                                   lambda c: game_command_clash(store.get("games"), c, pointsgames.cfg_of(store)))
        except (cmdhistory.UndoError, ValidationError, manage.CommandError) as e:
            return web.json_response({"error": str(e)}, status=400)
        except EmptySaveRefused as e:
            return web.json_response({"error": str(e)}, status=400)
        if state.get("publist_wake") is not None:
            state["publist_wake"].set()
        return web.json_response({"ok": True, "name": name, "commands": store.get("commands")})

    async def nightbot_action(request):
        """1.17.0 (owner): Commands > Import from Nightbot. read: the preview rows; import: add the ticked ones."""
        from . import nightbot
        try:
            body = await request.json()
        except Exception:
            body = {}
        body = body if isinstance(body, dict) else {}
        action = request.match_info["action"]
        if action == "read":
            try:
                got = await nightbot.fetch(str(body.get("channel") or ""))
            except nightbot.NightbotError as e:
                return web.json_response({"error": str(e)}, status=400)
            return web.json_response({"channel": got["channel"], "login": got["login"],
                                      "rows": nightbot.preview(got, store.get("commands") or {}), "timers": None})
        if action == "read_se_key":           # StreamElements with the streamer's own key: commands (all) + timers
            from . import streamelements
            try:
                got = await streamelements.fetch_with_key(str(body.get("key") or ""))
            except nightbot.NightbotError as e:
                return web.json_response({"error": str(e)}, status=400)
            return web.json_response({"channel": got["channel"], "login": got["login"], "source": "se",
                                      "rows": streamelements.preview(got, store.get("commands") or {}),
                                      "timers": streamelements.preview_timers(got, store.get("timers") or [])})
        if action == "read_se":               # StreamElements' public commands page (same Import window)
            from . import streamelements
            try:
                got = await streamelements.fetch(str(body.get("channel") or ""))
            except nightbot.NightbotError as e:
                return web.json_response({"error": str(e)}, status=400)
            return web.json_response({"channel": got["channel"], "login": got["login"], "source": "se",
                                      "rows": streamelements.preview(got, store.get("commands") or {}), "timers": None})
        if action == "read_file":             # 1.21.0: a file made by Share > Export commands
            from . import cmdfile
            try:
                got = cmdfile.read(body.get("text"), store.get("commands") or {}, validate)
            except cmdfile.FileError as e:
                return web.json_response({"error": "file_" + str(e)}, status=400)
            return web.json_response({"channel": got["channel"], "source": "file", "rows": got["rows"], "timers": None})
        if action == "connect":               # "Sign in with Nightbot": open fqpnbot.com/nightbot/start in the browser
            import webbrowser
            link = nightbot.start_signin()
            if servermode.ON:
                # 1.22.1: on the server there's no screen to open it on (the page waited 10 minutes for nothing):
                # the page opens the link in a new tab of the person's own browser
                return web.json_response({"ok": True, "link": link, "open": True})
            await asyncio.to_thread(webbrowser.open, link)
            return web.json_response({"ok": True, "link": link})
        if action == "check":
            try:
                got = await nightbot.check_signin()
            except nightbot.NightbotError as e:
                return web.json_response({"error": str(e)}, status=400)
            if got is None:
                return web.json_response({"waiting": True})
            return web.json_response({"channel": got["channel"], "login": got["login"],
                                      "rows": nightbot.preview(got, store.get("commands") or {}),
                                      "timers": nightbot.preview_timers(got, store.get("timers") or [])})
        if action == "cancel":
            nightbot.PENDING.clear()
            return web.json_response({"ok": True})
        if action == "import":
            rows = [r for r in (body.get("rows") or []) if isinstance(r, dict)][:500]
            cmds, done = nightbot.apply(store.get("commands") or {}, rows)
            try:
                cmds = validate("commands", cmds)
            except ValidationError as e:
                return web.json_response({"error": str(e)}, status=400)
            clash = game_command_clash(store.get("games"), cmds, pointsgames.cfg_of(store))
            if clash:
                return web.json_response({"error": clash}, status=400)
            trows = [r for r in (body.get("timers") or []) if isinstance(r, dict)][:200]
            timers = None
            if trows:
                tl, done["timers"] = nightbot.apply_timers(store.get("timers") or [], trows)
                try:
                    timers = validate("timers", tl)
                except ValidationError as e:
                    return web.json_response({"error": str(e)}, status=400)
            store.save("commands", cmds, allow_empty=True, by={"se": "StreamElements import", "file": "File import"}.get(body.get("source"), "Nightbot import"))
            if timers is not None:
                store.save("timers", timers)
            counts = {f"cmd:{r.get('name')}": int(r.get("count") or 0) for r in rows if int(r.get("count") or 0) > 0
                      and r.get("name") in cmds and (r.get("choice") or "new") in ("new", "replace")}
            if counts:                         # Nightbot's $(count) numbers come along
                ctr = dict(store.get("counters") or {})
                ctr.update(counts)
                store.save("counters", ctr)
            if state.get("publist_wake") is not None:
                state["publist_wake"].set()
            return web.json_response({"done": done, "commands": store.get("commands"), "timers": store.get("timers")})
        raise web.HTTPNotFound()

    def _safety_view(bot):
        from . import sendgate
        if bot is None or not getattr(bot, "owner_id", None):
            return None
        try:
            acc = bot._gate_who(True)[0]
        except Exception:
            acc = None
        v = sendgate.GATE.view(str(bot.owner_id), acc)
        v.pop("last", None) if not v.get("last") else None
        return v

    def _radar_on():
        return bool((store.get("prefs") or {}).get("labs_radar"))

    def _radar_brief():
        from .gameradar import RADAR
        if not _radar_on():
            return None
        try:
            return RADAR.view(full=False)
        except Exception:
            log.exception("Game Radar view failed")
            return None

    async def radar_view(request):
        """1.20.0: the Game Radar page: the game open now, the switch, the list of games."""
        from .gameradar import RADAR
        RADAR.store = store
        if _radar_on():
            RADAR.start()                  # (switched on just now: no need to wait for the next tick)
        return web.json_response(dict(RADAR.view(), on=_radar_on()))

    async def radar_action(request):
        from . import gameradar
        R = gameradar.RADAR
        R.store = store
        try:
            body = await request.json()
        except Exception:
            body = {}
        body = body if isinstance(body, dict) else {}
        action = request.match_info["action"]
        exe = str(body.get("exe") or "")[:120]
        if action == "switch":
            if body.get("mode") not in gameradar.SWITCH_MODES:
                return web.json_response({"error": "bad mode"}, status=400)
            R.set_switch(body["mode"])
        elif action == "edit":
            fields = {k: str(body[k]) for k in ("name", "cat", "en", "ar") if isinstance(body.get(k), str)}
            if not R.edit(exe, fields):
                return web.json_response({"error": "no program"}, status=400)
            if isinstance(body.get("desc"), str):      # one description: the other language is translated from it
                await asyncio.get_running_loop().run_in_executor(None, R.describe, exe.strip().lower(), body["desc"])
        elif action == "notgame":
            R.not_a_game(exe)
        elif action == "unignore":
            R.unignore(exe)
        elif action == "later":
            R.later()
        elif action == "demo":                     # a demo: use Twitch's "Games + Demos" (yes) or keep the game's own
            R.answer_demo(bool(body.get("yes")))
        elif action == "programs":
            loop = asyncio.get_running_loop()
            return web.json_response({"programs": await loop.run_in_executor(None, R.programs)})
        elif action in ("answer", "now"):          # "Switch?" answered, or the page's "Switch to X" button
            g = R.answer_prompt(bool(body.get("yes"))) if action == "answer" else R.current()
            bot = state.get("bot")
            if g:
                if not (bot and getattr(bot, "connected", False)):
                    return web.json_response({"error": "offline"}, status=409)
                await gameradar.switch(bot, g)
        else:
            raise web.HTTPNotFound()
        return web.json_response(R.view())

    async def radar_loop(app_):
        """Game Radar (Labs, beta): scanning runs on its own thread while it's switched on; this follows it with the Twitch
        category every few seconds. Switched off, nothing is scanned and $(gameinfo) says nothing is open."""
        from . import gameradar
        R = gameradar.RADAR
        R.store = store
        while True:
            try:
                R.store = store
                if _radar_on():
                    R.start()
                    await gameradar.tick(state.get("bot"))
                elif R.running():
                    R.stop()
            except asyncio.CancelledError:
                raise
            except Exception:
                log.exception("Game Radar tick failed")
            await asyncio.sleep(5)

    async def radar_start(app_):
        app_["radar_task"] = asyncio.create_task(radar_loop(app_))

    async def radar_stop(app_):
        t = app_.get("radar_task")
        if t:
            t.cancel()

    async def voice_view(request):
        """1.17.0 (beta): Settings > Voice: the download, the speech engine, the last thing heard, a waiting question."""
        from .voice import VOICE
        out = VOICE.view()
        if request.query.get("mics") == "1":
            out["mics"] = await asyncio.get_running_loop().run_in_executor(None, VOICE.mics)
        return web.json_response(out)

    async def voice_action(request):
        from .voice import VOICE
        try:
            body = await request.json()
        except Exception:
            body = {}
        body = body if isinstance(body, dict) else {}
        action = request.match_info["action"]
        loop = asyncio.get_running_loop()
        if action == "download":
            VOICE.download()
        elif action == "cancel":
            VOICE.cancel()
        elif action == "remove":
            await loop.run_in_executor(None, VOICE.remove)
        elif action == "test":
            return web.json_response(await loop.run_in_executor(None, VOICE.test))
        elif action == "preview":
            VOICE.preview()
        elif action == "answer":
            res = VOICE.answer(str(body.get("id") or ""), {"act": "no"} if body.get("no") else {"act": "yes", "login": body.get("login")})
            if res.get("error"):
                return web.json_response(res, status=400)
        else:
            raise web.HTTPNotFound()
        return web.json_response(VOICE.view())

    async def giveaway_action(request):
        """1.13.0 Giveaways: settings, start, close, draw (and reroll), remove an entry, clear."""
        from . import giveaway as G
        try:
            body = await request.json()
        except Exception:
            body = {}
        if not isinstance(body, dict):
            body = {}
        practice = bool(body.get("practice"))
        st, bot = _giveaway_target(practice)
        action = request.match_info["action"]
        try:
            if action == "settings":
                G.update_settings(st, body.get("settings"))
            elif action == "start":
                await G.start(st, bot, str(body.get("type") or ""))
            elif action == "close":
                await G.close(st, bot)
            elif action == "draw":
                follows = None if (practice or bot is None) else getattr(bot, "giveaway_follows", None)
                await G.draw(st, bot, follows)
            elif action == "remove":
                G.remove(st, str(body.get("login") or ""))
            elif action == "clear":
                G.clear(st)
            else:
                raise web.HTTPNotFound()
        except G.GiveawayError as e:
            return web.json_response({"error": str(e), "code": e.code}, status=400)
        return web.json_response(G.view(st, G.load(st), bot, bool(body.get("secret"))))

    async def channel_action(request):
        """1.12.0: switch / add / remove a channel (main.py does the work; the page reloads afterwards)."""
        app_fns = state.get("app") or {}
        try:
            data = await request.json()
        except (ValueError, UnicodeDecodeError):
            data = {}
        action = request.match_info["action"]
        try:
            if action == "active":
                app_fns["switch_channel"](str((data or {}).get("id", "")))
            elif action == "add":
                app_fns["add_channel"]()
            elif action == "remove":
                await app_fns["remove_channel"](str((data or {}).get("id", "")), bool((data or {}).get("disconnect")))
            else:
                raise web.HTTPNotFound()
        except (KeyError, TypeError):
            return web.json_response({"error": "This app runs a single channel."}, status=400)
        except ValueError as e:
            return web.json_response({"error": str(e)}, status=400)
        return web.json_response({"ok": True, "channels": channels_info(state)})

    async def support_send(request):
        """The Support page's Send (1.11.0): checked here, then sent through the website to the developers' Discord."""
        try:
            data = await request.json()
        except (ValueError, UnicodeDecodeError):
            data = None
        try:
            prep = support.prepare(data)
            token = (auth.load_token() or {}).get("access_token")
            if not token or not state.get("account"):
                raise support.SupportError("login", "Connect Twitch first.")
            return web.json_response(await support.send(prep, token))
        except support.SupportError as e:
            return web.json_response({"error": e.code, "detail": e.detail}, status=400 if e.code not in ("offline", "failed") else 502)

    async def connect(request):
        if state.get("account"):
            return web.json_response({"ok": True})
        start_login(state)
        return web.json_response({"ok": True})

    async def disconnect(request):
        state["user_logout"] = True          # (so the app doesn't say "your login expired" afterwards)
        task = state.get("login_task")
        if task and not task.done():
            task.cancel()
        auth.disconnect()
        bot = state.get("bot")
        state["account"] = None
        state["avatar"] = None
        state["bot"] = None
        if bot:
            state["close_task"] = asyncio.create_task(bot.close())   # main.py then waits for a new login
        return web.json_response({"ok": True})

    async def read(request):
        section = request.match_info["section"]
        if section not in SECTIONS:
            raise web.HTTPNotFound()
        if section == "points":            # 1.21.0: every setting filled in
            from . import points
            return web.json_response(points.cfg_of(store))
        if section == "arena":             # 1.19.0: every setting filled in
            from . import arena
            return web.json_response(arena.cfg_of(store))
        if section == "points_games":      # 1.22.2: every setting filled in
            return web.json_response(pointsgames.cfg_of(store))
        if section == "recap":             # 1.22.4: every setting filled in
            from . import recap
            return web.json_response(recap.cfg_of(store))
        if section == "latest":            # 1.22.2: every setting filled in
            from . import latest
            return web.json_response(latest.cfg_of(store))
        if section == "chatbox":           # 1.18.0: every setting filled in (a new install has none saved yet)
            from . import chatbox
            return web.json_response(chatbox.cfg_of(store))
        return web.json_response(store.get(section))

    async def write(request):
        section = request.match_info["section"]
        if section not in SECTIONS:
            raise web.HTTPNotFound()
        try:
            data = validate(section, keep_tour_flag(section, await request.json(), store))
        except ValidationError as e:
            return web.json_response({"error": str(e)}, status=400)
        except (ValueError, AttributeError):
            return web.json_response({"error": "That data couldn't be read."}, status=400)
        clash = game_command_clash(data if section == "games" else store.get("games"),
                                   data if section == "commands" else store.get("commands"),
                                   data if section == "points_games" else pointsgames.cfg_of(store)) if section in ("games", "commands", "points_games") else None
        if clash:
            return web.json_response({"error": clash}, status=400)
        if section == "prefs":
            try:
                desktop.apply_prefs(data)      # the Windows start-up entry
            except Exception as e:
                log.exception("Could not change the start-up setting")
                return web.json_response({"error": "Couldn't change the Windows start-up setting: " + str(e)[:150]}, status=500)
        previous = store.get("settings") if section == "settings" else None
        store.save(section, data)
        if section in ("points", "arena", "ui"):
            bot = state.get("bot")              # 1.21.0: Twitch's rewards follow the page (and the Arena on/off, the language) now
            wake = getattr(bot, "points_wake", None) if bot is not None else None
            if wake is not None:
                wake.set()
        if section in ("commands", "settings", "public_banner") and state.get("publist_wake") is not None:
            state["publist_wake"].set()         # the public command list follows the change in a few seconds
        if section == "settings" and previous is not None and bool(previous.get("separate_bot")) != bool(data.get("separate_bot")):
            restart_bot(state)          # the bot talks from another account now (or from yours again)
        if section == "prefs":
            store.activity.prune()              # apply a new "Keep logs for"
            wake = state.get("update_wake")
            if wake is not None and data.get("auto_update"):
                wake.set()                      # look for updates now that automatic updates are on
        return web.json_response(data)

    async def publist_sync(request):
        syncer = state.get("publist_syncer")
        if syncer is not None:
            syncer.sync_now()
        return web.json_response({"ok": True})

    async def dev_users(request):
        """Developers only: the list of channels that use the app, from the website (which checks the user ID itself)."""
        if str(state.get("account_id") or "") not in greetings.DEVELOPERS:
            return web.json_response({"error": "Not available."}, status=403)
        token = (auth.load_token() or {}).get("access_token") or ""
        code, body, _ = await publiclist.http_send("GET", token, None, path="/api/dev/users")
        if code == 0:
            return web.json_response({"error": "The website can't be reached right now."}, status=503)
        if code == 200 and isinstance(body, dict):
            body["site"] = publiclist.SITE.rstrip("/")          # 1.14.0: for the users' public list links
        return web.json_response(body, status=code if code in (200, 401, 403) else 502)

    async def dev_greet(request):
        """1.21.0 (developers only): your greeting in users' channels on or off; saved on the website, every app learns it
        with its daily report."""
        if str(state.get("account_id") or "") not in greetings.DEVELOPERS:
            return web.json_response({"error": "Not available."}, status=403)
        try:
            on = (await request.json())["on"]
            if not isinstance(on, bool):
                raise ValueError
        except Exception:
            return web.json_response({"error": "The request couldn't be read."}, status=400)
        token = (auth.load_token() or {}).get("access_token") or ""
        code, body, _ = await publiclist.http_send("PUT", token, {"on": on}, path="/api/dev/greet")
        if code == 0:
            return web.json_response({"error": "The website can't be reached right now."}, status=503)
        return web.json_response(body, status=code if code in (200, 400, 401, 403) else 502)

    async def dev_webaccess(request):
        """1.22.1 (developers only): who may sign in to the website version. GET = the list; POST {action: add | remove | limit}
        changes it. The website does the real work (it checks the user ID itself and asks Twitch for the IDs of the names)."""
        if str(state.get("account_id") or "") not in greetings.DEVELOPERS:
            return web.json_response({"error": "Not available."}, status=403)
        token = (auth.load_token() or {}).get("access_token") or ""
        if request.method == "GET":
            code, body, _ = await publiclist.http_send("GET", token, None, path="/api/dev/webaccess")
        else:
            try:
                data = await request.json()
                action = data["action"]
                if action == "add":
                    names = [str(x)[:80] for x in data["logins"] if isinstance(x, str)][:60]
                    payload = {"action": "add", "logins": names}
                elif action == "remove":
                    payload = {"action": "remove", "user_id": str(data["user_id"])}
                elif action == "limit" and isinstance(data["limited"], bool):
                    payload = {"action": "limit", "limited": data["limited"]}
                else:
                    raise ValueError
            except Exception:
                return web.json_response({"error": "The request couldn't be read."}, status=400)
            code, body, _ = await publiclist.http_send("POST", token, payload, path="/api/dev/webaccess")
        if code == 0:
            return web.json_response({"error": "The website can't be reached right now."}, status=503)
        if code in (404, 405):
            return web.json_response({"error": "The website doesn't have this yet: put the new worker.js on it first."}, status=501)
        return web.json_response(body, status=code if code in (200, 400, 401, 403, 503) else 502)

    async def dev_ban(request):
        if str(state.get("account_id") or "") not in greetings.DEVELOPERS:
            return web.json_response({"error": "Not available."}, status=403)
        try:
            data = await request.json()
            uid, ban = str(data["user_id"]), bool(data["banned"])
        except Exception:
            return web.json_response({"error": "The request couldn't be read."}, status=400)
        token = (auth.load_token() or {}).get("access_token") or ""
        code, body, _ = await publiclist.http_send("PUT", token, {"user_id": uid, "banned": ban}, path="/api/dev/ban")
        if code == 0:
            return web.json_response({"error": "The website can't be reached right now."}, status=503)
        return web.json_response(body, status=code if code in (200, 400, 401, 403) else 502)

    async def update_check(request):
        await updater.check(updater.U)
        if updater.U["status"] == "available" and store.get("prefs").get("auto_update", True):
            state["update_task"] = asyncio.create_task(updater.download(updater.U, store))
        return web.json_response({"ok": True})

    async def update_nudge(request):
        """The page tells us the window was opened or brought back to the front."""
        wake = state.get("update_wake")
        started = updater.nudge(updater.U, store, wake) if wake is not None else False
        return web.json_response({"ok": True, "checking": started})

    async def update_download(request):
        if updater.U["status"] in ("available", "error") and updater.U.get("asset"):
            state["update_task"] = asyncio.create_task(updater.download(updater.U, store))
        return web.json_response({"ok": True})

    async def update_install(request):
        if not updater.install(updater.U, relaunch=True):
            return web.json_response({"error": "There is no downloaded update to install."}, status=400)
        def close_app():
            if desktop.quit_app:
                desktop.quit_app()
            else:
                os._exit(0)
        asyncio.get_running_loop().call_later(1.0, close_app)     # let this answer reach the page first
        return web.json_response({"ok": True})

    async def show_window(request):
        """A second copy of the app was started: it asks this one to bring its window to the front instead of running twice."""
        fn = desktop.show_window
        if fn is None:
            return web.json_response({"ok": True, "shown": False})      # no app window yet: this copy is still starting
        try:
            fn()
        except Exception:
            log.exception("Could not show the app window")
        return web.json_response({"ok": True, "shown": True})

    async def donation_connect(request):
        manager = state.get("donations")
        if manager is None:
            return web.json_response({"error": "Donations aren't available yet. Try again in a moment."}, status=503)
        try:
            body = await request.json()
        except Exception:
            return web.json_response({"error": "That request wasn't understood."}, status=400)
        try:
            manager.connect(request.match_info["service"], body.get("token") if isinstance(body, dict) else None)
        except ValueError as e:
            return web.json_response({"error": str(e)}, status=400)
        except OSError as e:
            log.error("Could not save a donation token: %s", e)          # the token itself is never logged
            return web.json_response({"error": "Couldn't save the token on this PC: " + str(e)[:120]}, status=500)
        return web.json_response({"ok": True})

    async def donation_disconnect(request):
        manager = state.get("donations")
        if manager is None:
            return web.json_response({"error": "Donations aren't available yet."}, status=503)
        try:
            manager.disconnect(request.match_info["service"])
        except ValueError as e:
            return web.json_response({"error": str(e)}, status=400)
        return web.json_response({"ok": True})

    async def bot_connect(request):
        start_login(state, "bot")
        return web.json_response({"ok": True})

    async def bot_cancel(request):
        task = state.get("bot_login_task")
        if task and not task.done():
            task.cancel()
        state["bot_login"] = {"status": "idle"}
        return web.json_response({"ok": True})

    async def bot_disconnect(request):
        task = state.get("bot_login_task")
        if task and not task.done():
            task.cancel()
        botauth.disconnect()
        state["bot_account"] = None
        state["bot_mod"] = None
        state["bot_login"] = {"status": "idle"}
        if store.get("settings").get("separate_bot"):
            restart_bot(state)          # the bot then waits until a bot account is connected again
        return web.json_response({"ok": True})

    async def bot_check(request):
        await refresh_bot_mod(state)
        return web.json_response({"ok": True, "is_mod": (state.get("bot_mod") or {}).get("is_mod")})

    async def bot_test(request):
        bot = state.get("bot")
        if not (bot and getattr(bot, "separate", False) and bot.connected):
            return web.json_response({"error": "The bot isn't running with the bot account yet."}, status=400)
        try:
            name = await bot.send_test()
        except Exception as e:
            log.exception("The test message could not be sent")
            return web.json_response({"error": "Twitch refused the message: " + str(e)[:150]}, status=502)
        return web.json_response({"ok": True, "name": name})

    async def restart(request):
        restart_bot(state)               # the "Restart bot" button: a fresh connection to Twitch, right now
        return web.json_response({"ok": True})

    async def reconnect(request):
        state["lost"] = False
        wake = state.get("wake")
        if wake is not None:
            wake.set()
        return web.json_response({"ok": True})

    async def tray(request):
        """1.22.2: the tray icon's menu (launcher.py): GET = is the bot paused, which language; POST {"pause": bool}
        uses the dashboard's own Pause switch, so the page and the tray always agree."""
        if request.method == "POST":
            try:
                body = await request.json()
            except Exception:
                body = {}
            if "pause" in body:
                st = dict(store.get("settings") or {})
                st["paused"] = bool(body.get("pause"))
                store.save("settings", st)
                log.info("Bot %s from the tray icon", "paused" if st["paused"] else "resumed")
        ui = store.get("ui") or {}
        return web.json_response({"paused": bool((store.get("settings") or {}).get("paused")),
                                  "lang": "ar" if ui.get("language") == "ar" else "en"})

    # ---------- 1.22.2: Sync with the website version (Settings > App) ----------

    async def sync_get(request):
        from . import websync
        return web.json_response(websync.status(store))

    async def sync_set(request):
        from . import websync
        body = await request.json()
        c = websync.config(store)
        if "on" in body:
            c["on"] = bool(body["on"])
        if isinstance(body.get("groups"), dict):
            for g in websync.GROUPS:
                if g in body["groups"]:
                    c["groups"][g] = bool(body["groups"][g])
        store.save(websync.SECTION, c)
        sy = state.get("sync")
        if sy is not None and (body.get("now") or body.get("on")):
            sy.wake.set()
        return web.json_response(websync.status(store))

    async def sync_kept(request):
        """A kept copy: peek = what bringing it back would change; restore = bring it back (what's here now is kept
        too, so that can be undone the same way). It then syncs out as the newest change."""
        from . import backup, websync
        body = await request.json()
        doc = websync.kept_read(store, body.get("file"))
        if doc is None:
            return web.json_response({"error": "gone"}, status=404)
        part, data = doc["part"], doc.get("data")
        if body.get("action") == "restore":
            changes = backup.diff(store.get, {part: data})
            try:
                checked = validate(part, data) if part in ("commands", "timers", "events", "greetings", "blocklist", "moderation") else data
            except ValueError as e:
                return web.json_response({"error": str(e)}, status=400)
            websync._keep(store, part, store.get(part), "before")
            if part == "commands":
                store.save(part, checked, allow_empty=True, by="you")
            else:
                store.save(part, checked, allow_empty=True)
            if part == "commands" and state.get("publist_wake") is not None:
                state["publist_wake"].set()
            sy = state.get("sync")
            if sy is not None:
                sy.wake.set()
            log.info("Sync: brought back a kept copy of %s (%s)", part, body.get("file"))
            return web.json_response({"ok": True, "part": part, "changes": changes, "sync": websync.status(store)})
        return web.json_response({"part": part, "made": doc.get("made"), "from": doc.get("from"),
                                  "changes": backup.diff(store.get, {part: data})})

    async def notify_test(request):
        shown = notify.send(dict(store.get("prefs"), notify=True), "FQPN's Chat Bot", "This is a test notification.")
        return web.json_response({"ok": bool(shown)})

    app = web.Application(middlewares=[guard], client_max_size=16 * 1024 * 1024)    # (Support: up to 4 pictures)
    app.router.add_get("/", index)
    app.router.add_get("/icon.ico", icon)
    app.router.add_get("/api/status", status)
    app.router.add_get("/api/logs", logs)
    app.router.add_post("/api/connect", connect)
    app.router.add_post("/api/support", support_send)
    app.router.add_get("/api/test", test_view)              # 1.13.0: Test chat
    app.router.add_get("/api/public_groups", public_groups)      # 1.22.4
    app.router.add_get("/api/test/commands", test_commands)  # 1.14.0: the Commands tab and the "!" pop-up
    app.router.add_get("/api/stats", stream_stats)            # 1.14.0: Dashboard > Stream stats
    app.router.add_get("/api/stats/commands", commands_usage)  # 1.14.0: Commands page: uses and last use
    app.router.add_post("/api/backup/save", backup_save)      # 1.14.0: Backup & restore (Settings > App)
    app.router.add_post("/api/backup/check", backup_check)
    app.router.add_post("/api/backup/restore", backup_restore)
    app.router.add_post("/api/overlay/newlink", overlay_newlink)   # 1.22.0: on the server, a new private overlay link
    app.router.add_get("/overlay/arena3d.js", arena_3d)               # 1.22.4: the Arena's 3D style
    app.router.add_get("/overlay/recap", recap_page)                  # 1.22.4: the stream recap (under /overlay/: the website's gateway lets it through)
    app.router.add_get("/overlay/recap/data", recap_data)
    app.router.add_post("/api/recap/play", recap_play)
    app.router.add_get("/overlay/art/{name}", art_file)                # (the pictures, also from /overlay/... pages)
    app.router.add_get("/api/move/status", move_status)          # 1.22.0: Move your setup
    app.router.add_post("/api/move/send", move_send)
    app.router.add_post("/api/move/get", move_get)
    app.router.add_get("/api/cloud", cloud_view)                       # 1.20.0: Cloud backup
    app.router.add_post("/api/cloud/{action}", cloud_action)
    app.on_startup.append(cloud_start)
    app.on_cleanup.append(cloud_stop)
    app.router.add_post("/api/test/{action}", test_action)
    app.router.add_get("/api/giveaway", giveaway_view)      # 1.13.0: Giveaways
    app.router.add_post("/api/titlebar", titlebar_set)      # 1.13.0: the window's top bar in the app's colors
    app.router.add_post("/api/giveaway/{action}", giveaway_action)
    app.router.add_get("/api/points_games/status", points_games_status)      # 1.22.2
    app.router.add_post("/api/game_wins/set", game_wins_set)      # 1.17.0 (owner)
    app.router.add_post("/api/first/again", first_again)               # 1.22.2
    app.router.add_post("/api/counters/{action}", counter_action)      # 1.15.0 (owner)
    app.router.add_get("/api/latest/events", latest_events)            # 1.22.2: Latest events
    app.router.add_post("/api/latest/events", latest_events)
    app.router.add_get("/overlay", overlay_page)                       # 1.17.0: on stream (OBS Browser Source)
    app.router.add_get("/chat", overlay_page)                          # 1.18.0: the Chat box, its own Browser Source (any scene, any size)
    app.router.add_get("/overlay/counters", overlay_page)              #   (the first name it had while testing)
    app.router.add_get("/api/overlay", overlay_data)
    app.router.add_get("/art/{name}", art_file)                        # 1.19.0: the overlay's pictures
    app.router.add_post("/api/chatbox/test", chatbox_test)             # 1.18.0
    app.router.add_post("/api/arena/test", arena_test)                 # 1.19.0
    app.router.add_get("/api/points/status", points_status)            # 1.21.0
    app.router.add_post("/api/commands/export", commands_export)       # 1.21.0: Share > Export commands
    app.router.add_post("/api/points/try", points_try)                 # 1.21.0
    app.router.add_get("/api/panel", panel_view)                       # 1.18.0: the Twitch panel
    app.router.add_post("/api/panel/{action}", panel_action)
    app.router.add_get("/api/history", history_view)                   # 1.16.0 (owner): Command history and undo
    app.router.add_post("/api/history/undo", history_undo)
    app.router.add_post("/api/nightbot/{action}", nightbot_action)     # 1.17.0 (owner): Import from Nightbot
    app.router.add_get("/api/voice", voice_view)
    app.router.add_get("/api/sound/{kind}", sound_file)                # 1.17.0: the voice / hotkey sounds, to hear them in the app                       # 1.17.0 (beta): Voice commands
    app.router.add_post("/api/voice/{action}", voice_action)
    app.router.add_post("/api/channels/{action}", channel_action)
    app.router.add_post("/api/editor/{action}", editor_action)
    app.router.add_get("/api/bots", bots_get)
    app.router.add_post("/api/bots/{action}", bots_action)
    app.router.add_post("/api/disconnect", disconnect)
    app.router.add_post("/api/reconnect", reconnect)
    app.router.add_post("/api/restart", restart)
    app.router.add_get("/api/sync", sync_get)      # 1.22.2: Sync with the website version
    app.router.add_post("/api/sync", sync_set)
    app.router.add_post("/api/sync/kept", sync_kept)
    app.router.add_get("/api/tray", tray)          # 1.22.2: the tray icon's Pause / Restart
    app.router.add_post("/api/tray", tray)
    app.router.add_post("/api/botaccount/connect", bot_connect)
    app.router.add_post("/api/donations/{service}/connect", donation_connect)
    app.router.add_post("/api/donations/{service}/disconnect", donation_disconnect)
    app.router.add_post("/api/botaccount/cancel", bot_cancel)
    app.router.add_post("/api/botaccount/disconnect", bot_disconnect)
    app.router.add_post("/api/botaccount/check", bot_check)
    app.router.add_post("/api/botaccount/test", bot_test)
    app.router.add_post("/api/show", show_window)
    app.router.add_post("/api/update/check", update_check)
    app.router.add_post("/api/update/download", update_download)
    app.router.add_post("/api/update/nudge", update_nudge)
    app.router.add_get("/api/dev/users", dev_users)
    app.router.add_post("/api/dev/ban", dev_ban)
    app.router.add_get("/api/dev/webaccess", dev_webaccess)            # 1.22.1
    app.router.add_post("/api/dev/webaccess", dev_webaccess)
    app.router.add_post("/api/dev/greet", dev_greet)                   # 1.21.0
    app.router.add_post("/api/update/install", update_install)
    app.router.add_post("/api/notify/test", notify_test)
    app.router.add_post("/api/publist/sync", publist_sync)
    app.router.add_get("/api/radar", radar_view)                       # 1.20.0: Game Radar
    app.router.add_post("/api/radar/{action}", radar_action)
    app.on_startup.append(radar_start)
    app.on_cleanup.append(radar_stop)
    app.router.add_get("/api/{section}", read)
    app.router.add_put("/api/{section}", write)
    return app


async def start(store: Store, state: dict, port: int | None = None) -> web.AppRunner:
    global PORT, start_error
    runner = web.AppRunner(create_app(store, state), access_log=None)
    await runner.setup()

    async def bind(p: int) -> None:
        await web.TCPSite(runner, HOST, p).start()

    try:
        chosen = await bind_first_free(port or PORT, PORT_TRIES, bind)
    except OSError as e:
        start_error = str(e)
        ready.set()
        raise
    PORT = chosen
    if PORT_FILE is not None:
        try:
            Path(PORT_FILE).write_text(str(chosen), encoding="utf-8")
        except OSError:
            log.warning("Could not write the dashboard port file", exc_info=True)
    ready.set()
    log.info("Dashboard running at http://%s:%d", HOST, chosen)
    return runner
