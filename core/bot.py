"""The bot core: commands, aliases, variables, timers, blocklist,
permissions, announcements, title/game, stream detection.
Everything is driven by the JSON files in data/."""

import asyncio
import copy
import logging
import re
import random
import sys
import time
import types
from collections import deque
from datetime import datetime, timezone

import aiohttp
import twitchio
from twitchio import eventsub
from twitchio.ext import commands

from . import followdates
from . import viewerstats
from . import chatbox
from . import onebot
from . import arena, latest, pointsgames, recap
from . import gameradar
from . import points, servermode, streamgames, sendgate
from . import tokenrenew
tokenrenew.install()          # 1.20.0: one renewal per Twitch renewal key, app-wide (TwitchIO's and the app's own)
from . import auth, botauth, botsay, counters as counters_mod, chatstats, gamesearch, events, giveaway, greetings, logsafe, manage, minigames, moderation, notify, pinfirst, publiclist, blocks
from .manage import CommandError
from .store import Store
from .stream import StreamSession

# 1.12.0: someone asks which app the bot is (the whole message): «app?» / «برنامج؟» (either question mark, any capitals)
APP_ASK = re.compile(r"^\s*(app|برنامج)\s*[?؟？]\s*$", re.IGNORECASE)


def clean_chat(text: str) -> str:
    """The message without invisible characters (1.12.0). Chat tools add some: 7TV / Chatterino put U+E0000 after a message
    you send twice in a row (so Twitch accepts the duplicate: an unassigned character), and many keyboards put a right-to-left mark (U+200F) before
    Arabic. Left in, «برنامج؟» or a command typed twice didn't match. Moderation still sees the original message."""
    import unicodedata
    return "".join(ch for ch in str(text or "") if unicodedata.category(ch) not in ("Cf", "Cn") and ch not in "\u034f\u2800").strip()
from .variables import Context, expand, uses_variable

log = logging.getLogger("twitchbot")

PERMISSION_LEVELS = {"everyone": 0, "subscriber": 1, "vip": 2, "moderator": 3, "broadcaster": 4}
ANNOUNCE = re.compile(r"^/announce(blue|green|orange|purple)?\s+(.+)$", re.IGNORECASE | re.DOTALL)
URLFETCH = re.compile(r"\$\(\s*urlfetch", re.IGNORECASE)
MANAGE_ACTIONS = {"add": "add", "edit": "edit", "options": "options",
                  "delete": "delete", "remove": "delete", "del": "delete"}
SHORTCUTS = {"addcom": "add", "editcom": "edit", "delcom": "delete"}


def user_level(chatter) -> int:
    if chatter.broadcaster:
        return 4
    if chatter.moderator:
        return 3
    if chatter.vip:
        return 2
    if chatter.subscriber:
        return 1
    return 0


SEARCH_URL = "https://api.twitch.tv/helix/search/categories"
TOP_GAMES_URL = "https://api.twitch.tv/helix/games/top"         # 1.14.0: what's popular now (for !game)


def _plain(name: str) -> str:
    """A game name without capitals, spaces or punctuation, to compare "pubg battlegrounds" with "PUBG: BATTLEGROUNDS"."""
    return re.sub(r"[\W_]+", "", str(name).casefold())


def _tier_label(tier, prime: bool = False) -> str:
    if prime:
        return "Prime"
    return {"1000": "Tier 1", "2000": "Tier 2", "3000": "Tier 3"}.get(str(tier), str(tier) or "Tier 1")


def _twitchio_version() -> tuple:
    m = re.match(r"(\d+)\.(\d+)(?:\.(\d+))?", str(getattr(twitchio, "__version__", "")))
    return tuple(int(x or 0) for x in m.groups()) if m else ()


def format_duration(seconds: float) -> str:
    seconds = int(seconds)
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    if h:
        return f"{h}h {m}m"
    if m:
        return f"{m}m {s}s"
    return f"{s}s"



BOT_PARTS = ("commands", "games", "timers", "events", "greetings", "stream", "giveaways", "warnings")   # 1.15.0 (owner)
_PART_OF = {"cmd": "commands", "game": "games", "timer": "timers", "event": "events", "greeting": "greetings",
            "stream": "stream", "giveaway": "giveaways", "warn": "warnings"}


def part_of(why) -> str:
    """1.15.0: which kind of message this is (the Logs page's `why`), for "What the bot account sends"."""
    return _PART_OF.get(str(why or "").split(":", 1)[0], "commands")


TIMER_GAP = 60          # 1.15.0 (owner): seconds; two timer messages are never sent closer together than this
TIMER_WINDOW = 300      # 1.15.0 (owner): like Nightbot, "chat lines" are counted over the last 5 minutes

def is_echoed_command(template: str, text: str) -> bool:
    """1.18.0: a reply that only became a command because of what the viewer typed ($(query) and friends): «قول !ban x»
    → "!ban x", «قول /timeout» → "/timeout". A reply you wrote starting with ! yourself still goes out."""
    out = str(text or "").lstrip()
    if not out or out[0] not in "!/.\\":
        return False
    tpl = str(template or "").lstrip()
    return not tpl.startswith(out[0])


class TwitchBot(commands.Bot):
    def __init__(self, account: dict, store: Store | None = None, bot_account: dict | None = None, sender=None):
        self._fqpn_init(account, store, bot_account, sender)
        super().__init__(
            client_id=auth.CLIENT_ID,
            client_secret=None,  # Public client: no secret
            bot_id=self.bot_account["user_id"],     # who writes in chat
            owner_id=account["user_id"],            # whose channel it is
            prefix=manage.BUILTIN_PREFIX,   # only used for the built-in commands
        )

    def _fqpn_init(self, account: dict, store=None, bot_account: dict | None = None, sender=None) -> None:
        """Everything the bot keeps, without connecting (1.13.0: the Test chat's pretend bot uses this alone).
        NOT "_setup": TwitchIO's own Bot has a _setup() it calls while logging in (a method of ours with that name broke
        the start-up). New methods here use names TwitchIO can't have."""
        # account = your channel account. bot_account = a separate account that writes the replies ("Use a separate bot
        # account" in Settings > Bot); without it the bot talks as your own account, exactly as before.
        self.account = account
        self._chat_lines = 0                        # 1.14.0: chat messages seen (Timers > Wait for chat)
        self._chat_times: deque = deque()           # 1.15.0: when each recent chat message came (last 5 minutes)
        try:                                        # 1.14.0: Dashboard > Stream stats (not for the Test chat's pretend bot)
            self.stats = chatstats.Stats(store) if getattr(self, "count_stats", True) and store is not None else None
        except Exception:
            log.exception("Stream stats could not start")
            self.stats = None
        try:                                        # 1.18.0: each viewer's messages and watch time (the Twitch panel)
            self.vstats = viewerstats.ViewerStats(store) if getattr(self, "count_stats", True) and store is not None else None
        except Exception:
            log.exception("Viewer stats could not start")
            self.vstats = None
        self.watch_problem = None                   # 1.18.0: "scopes" when the login can't see who's in the chat yet
        self.bot_account = bot_account or account
        self.separate = bot_account is not None and str(bot_account["user_id"]) != str(account["user_id"])
        # 1.12.0: a shared bot account sends this channel's replies (core/botsender.py). This bot then reads its own chat
        # with the channel's login, and hands every reply / announcement / moderation action to that sender.
        self.sender = sender
        self.sender_problem = ""          # why the bot account couldn't send (then the channel's own account did): shown in the app
        self._sender_warned = 0.0
        # the account whose messages and moderation are the bot's OWN (never answered as commands, never logged twice)
        self.writer_id = str(sender.bot_id) if sender is not None else str(self.bot_account["user_id"])
        self.store = store or Store()
        self.connected = False
        self.live_fail = 0          # live checks that failed in a row (the watchdog warns when timers may be waiting because of it)
        self.cert_fail = 0          # 1.14.0: ...of them refused because of a certificate (antivirus / VPN / filter on the PC)
        self.last_chat = 0.0        # when a chat message was last heard
        self._live_wake = asyncio.Event()      # Twitch saying "online" or "offline" makes the live check run right now
        self.points_wake = asyncio.Event()     # 1.21.0: the Channel points page changed: Twitch's rewards follow it
        self.points_tw = points.Twitch(auth.load_token, auth.CLIENT_ID, account["user_id"])   # 1.21.0: only the channel's own login manages its rewards
        self.session = StreamSession(          # the messages for when the stream starts, comes back and ends (Events > Stream)
            self.store, send=lambda text: self._send(text, why="stream"), followers=lambda: self._follower_total(), channel=account["login"],
            paused=lambda: bool(self.store.get("settings").get("paused")),
            log_event=lambda kind: self._log_activity("event", "stream " + kind))
        self.is_live = False
        self.viewers = 0            # how many people are watching right now ($(viewers)), from the live check
        self.live_since: datetime | None = None
        self._cooldowns: dict[str, float] = {}
        self._sent_ids: set[str] = set()
        self._recent_sent: deque[tuple[str, float]] = deque(maxlen=20)
        self._tasks: list[asyncio.Task] = []
        self._chan = None
        self._chan_ts = 0.0
        self._follow_cache: dict[str, tuple[float, object]] = {}
        self.activity = self.store.activity.items   # recent activity (also saved to disk by the store)
        self._dash_closed = False
        self._greet_tasks: set[asyncio.Task] = set()
        self.moderator = moderation.Moderator()          # the Moderation page's filters (strikes and recent messages live here)
        self.mod_problem = None                           # why Twitch refused the last delete/timeout (shown on the page)
        self.request_restart = None                       # set by main.py: reconnect the bot (re-reads the saved login)
        self._throttle = logsafe.Throttle()               # repeated errors once a minute in bot.log
        self._login_heal_at = 0.0
        self._chat_at = 0.0                               # last chat message heard (the quiet-chat check)
        self._chat_seen = 0
        self._quiet_restarts: list = []
        self.round = None                                 # the Mini games round in progress (minigames.Round)
        self._round_task = None
        self._last_round_end = time.time()
        self._filtered: deque = deque(maxlen=50)          # (time, name) of people a filter just acted on, so Twitch's echo isn't logged twice
        self._seen_events: deque = deque(maxlen=50)   # so a repeated delivery of the same notice is answered once
        self.event_problems: dict[str, str] = {}      # events Twitch refused to send (usually a missing permission)
        self._hype_level = 0
        self._chatters: dict[str, tuple[float, str]] = {}   # 1.13.0: login -> (when, name) of people who wrote lately ($(random.chatter), giveaways)
        self._chat_info: dict[str, tuple] = {}               # login -> (user level, subscriber, user id): giveaways' who-can-enter
        self._acct_cache: dict[str, tuple[float, object]] = {}   # $(accountage): when accounts were made
        self._followers_cache: tuple[float, object] = (0.0, None)  # $(followers)

    # ---------- lifecycle ----------

    async def setup_hook(self) -> None:
        # Hand the token(s) to TwitchIO so it keeps them refreshed.
        await self.add_token(self.account["access_token"], self.account["refresh_token"])
        if self.separate:
            await self.add_token(self.bot_account["access_token"], self.bot_account["refresh_token"])

        await self.subscribe_websocket(
            payload=eventsub.ChatMessageSubscription(
                broadcaster_user_id=self.owner_id, user_id=self.bot_id
            )
        )
        try:   # Watch Streaks arrive as chat notifications
            await self.subscribe_websocket(
                payload=eventsub.ChatNotificationSubscription(
                    broadcaster_user_id=self.owner_id, user_id=self.bot_id
                )
            )
        except Exception:
            log.exception("Could not subscribe to chat notifications; Watch Streaks won't be detected")
        ver = _twitchio_version()
        if ver and ver < (3, 3, 0):
            log.warning("Watch Streak detection needs TwitchIO 3.3 or newer (you have %s). Run: pip install -U twitchio",
                        ".".join(map(str, ver)))
        await self._subscribe_optional()
        for make in (getattr(eventsub, "ChatMessageDeleteSubscription", None), getattr(eventsub, "ChatClearUserMessagesSubscription", None),
                     getattr(eventsub, "ChatClearSubscription", None)):
            if make is None:
                continue
            try:      # 1.18.0: the Chat box overlay takes away deleted messages (and those of someone timed out or banned)
                await self.subscribe_websocket(payload=make(broadcaster_user_id=self.owner_id, user_id=self.bot_id))
            except Exception as e:
                log.warning("Chat box: can't listen for deleted messages (%s)", e.__class__.__name__)
        if self._dash_closed:       # 1.13.0: closed (a restart) while it was still starting: no timers left running
            return
        self._tasks.append(asyncio.create_task(self._live_loop()))
        self._tasks.append(asyncio.create_task(self._timer_loop()))
        self._tasks.append(asyncio.create_task(self._cb_emotes_loop()))
        self._tasks.append(asyncio.create_task(self._watch_loop()))
        if servermode.allows("points"):      # 1.22.0: Channel points are app only
            self._tasks.append(asyncio.create_task(self._points_loop()))     # 1.21.0

    async def event_ready(self) -> None:
        self.connected = True
        if self.separate:
            log.info("Bot ready: %s writes in the chat of %s", self.bot_account["login"], self.account["login"])
        else:
            log.info("Bot ready, connected as %s", self.account["login"])
        if not (self.store.get("latest_events") or {}).get("follow"):
            self._side(self._first_latest())
        self._side(self._bits_pictures())

    async def _bits_pictures(self) -> None:
        """1.22.2: Latest events can show Twitch's own Bits picture (Twitch gives it to apps to show, like emotes)."""
        try:
            tiers = []
            for c in await self.fetch_cheermotes():
                if str(c.prefix).lower() == "cheer":
                    for t in c.tiers:
                        d = t.images.get("dark") or {}
                        tiers.append((t.min_bits, (d.get("animated") or {}).get("4") or "", (d.get("static") or {}).get("4") or ""))
            latest.set_cheer(tiers)
        except Exception:
            log.info("Latest events: couldn't read Twitch's Bits pictures (the style's own gem shows)")

    async def _first_latest(self) -> None:
        """1.22.2: Latest events has no last follower yet (a new install): Twitch knows who it is, so it isn't empty until the next one.
        (Twitch doesn't tell who subbed, cheered or donated last: those come with the next one.)"""
        try:
            result = await self.create_partialuser(self.owner_id).fetch_followers(token_for=self.owner_id, first=1)
            async for f in result.followers:
                user, login = self._names(getattr(f, "user", None))
                blocked = blocks.blocked_logins(self.store.get("blocklist"))
                if user and login not in blocked and not (self.store.get("latest_events") or {}).get("follow"):
                    latest.set_by_hand(self.store, "follow", user, "")
                break
        except Exception:
            log.info("Latest events: couldn't read the last follower (the next one will show)")

    async def event_token_refreshed(self, payload) -> None:
        # Keep our saved token in sync with what TwitchIO refreshed (each account has its own file).
        uid = str(payload.user_id)
        if self.separate and uid == str(self.bot_id):
            botauth.save_token(
                {
                    "access_token": payload.token,
                    "refresh_token": payload.refresh_token,
                    "expires_at": time.time() + int(payload.expires_in),
                    "scopes": list(payload.scopes) if payload.scopes else botauth.SCOPES,
                }
            )
        elif uid == str(self.owner_id):
            auth.save_token(
                {
                    "access_token": payload.token,
                    "refresh_token": payload.refresh_token,
                    "expires_at": time.time() + int(payload.expires_in),
                    "scopes": list(payload.scopes) if payload.scopes else auth.SCOPES,
                }
            )

    async def close(self, *args, **kwargs) -> None:
        if self._dash_closed:   # the dashboard's Disconnect and main.py may both call close()
            return
        self._dash_closed = True
        try:
            if getattr(self, "stats", None) is not None:
                self.stats.flush(force=True)           # 1.14.0: nothing counted is lost
            if getattr(self, "vstats", None) is not None:
                self.vstats.flush(force=True)          # 1.18.0: the same for messages and watch time
        except Exception:
            log.exception("Could not save the stream stats")
        self.connected = False
        for t in [*self._tasks, *self._greet_tasks, *getattr(self, "_side_tasks", set())]:
            t.cancel()
        await super().close(*args, **kwargs)

    def _log_activity(self, kind: str, name: str, user: str = "") -> None:
        self.store.activity.add(kind, name, user)    # kind: command | timer | manage | greeting | event | chat
        if kind == "command" and getattr(self, "stats", None) is not None:
            self.stats.command(name, *self._stats_stream())

    def _bt(self, text: str) -> str:
        """1.14.0: a built-in command's answer in the app's language (core/botsay.py)."""
        try:
            return botsay.tr(text, "ar" if (self.store.get("ui") or {}).get("language") == "ar" else "en")
        except Exception:
            return text

    def _stats_stream(self):
        """(stream id, when it started) while live, for "This stream"; (None, None) offline."""
        if not getattr(self, "is_live", False) or not getattr(self, "live_since", None):
            return None, None
        return self._stream_id() or self.live_since.isoformat(), self.live_since.timestamp()

    def _recap(self, what, *args) -> None:
        """1.22.4: writes something down for the stream recap (only while live; a problem there never stops anything else)."""
        try:
            what(self.store, self._stats_stream()[0], *args)
        except Exception:
            log.exception("Stream recap: couldn't keep this one")

    def _stream_messages(self, who: str | None = None) -> int:
        """1.22.3 $(streammessages): everyone's chat messages this stream (the same number as Dashboard > Stream stats);
        offline, the last stream's. 1.22.4: who (a login or the name shown in chat) = only that person's."""
        st = getattr(self, "stats", None)
        b = ((st.data if st is not None else self.store.get("chat_stats")) or {}).get("stream") or {}
        sid, _ = self._stats_stream()
        if st is not None and sid and b.get("id") != sid:
            return 0                                    # a new stream nobody has written in yet
        if who:
            who, people = str(who).strip().lower(), b.get("chatters") or {}
            c = people.get(who) or next((v for v in list(people.values()) if str(v[0]).lower() == who), None)
            return int(c[1]) if c else 0
        return int(b.get("msgs") or 0)

    def _count_chat(self, payload) -> bool:
        """1.14.0: one chat message for the stats: who, and which Twitch emotes (id, name, animated).
        Returns True when it is the person's first message ever."""
        if getattr(self, "stats", None) is None:
            return False
        try:
            ch = payload.chatter
            emotes = []
            for f in getattr(payload, "fragments", None) or []:
                if str(getattr(f, "type", "")) == "emote":
                    e = getattr(f, "emote", None)
                    eid = getattr(e, "id", None) if e is not None else None
                    if eid:
                        fmt = getattr(e, "format", None) or getattr(e, "formats", None) or []
                        emotes.append((str(eid), str(getattr(f, "text", "") or ""), "animated" in [str(x) for x in fmt]))
            return bool(self.stats.chat(getattr(ch, "name", ""), getattr(ch, "display_name", None) or getattr(ch, "name", ""), emotes, *self._stats_stream()))
        except Exception:
            log.exception("Could not count a chat message")
            return False

    def _bot_viewer(self) -> bool:
        """1.20.0 (Bot account page): what a person types on the bot account counts like any viewer's message. The app's
        own messages from that account (replies, timers, greetings) are recognised as its own and never count."""
        return bool((self.store.get("settings") or {}).get("bot_as_viewer"))

    def _not_counted(self, uid: str, login: str) -> bool:
        """1.18.0: the channel itself, the bot that writes here and known bots never get messages or watch time."""
        me = str(getattr(self, "writer_id", "") or "")
        return (not uid or uid == str(self.owner_id or "") or (uid == me and not self._bot_viewer())
                or login in greetings.KNOWN_BOTS)

    def _count_viewer(self, payload) -> None:
        if getattr(self, "vstats", None) is None:
            return
        try:
            ch = payload.chatter
            uid, login = str(getattr(ch, "id", "") or ""), str(getattr(ch, "name", "") or "").lower()
            if getattr(payload, "source_broadcaster", None) is not None or self._not_counted(uid, login):
                return                                  # (a message from a shared chat's other channel isn't ours)
            self.vstats.message(uid, login, getattr(ch, "display_name", None) or login)
        except Exception:
            log.exception("Could not count a message for the leaderboard")

    WATCH_EVERY = 300          # 1.18.0: seconds between looks at who is in the chat (only while live)

    async def _in_chat_now(self):
        """1.20.0: renamed from _chatters, which the list of recent chatters (self._chatters, a dict) hid: watch time
        failed every 5 minutes with "'dict' object is not callable" and never counted. Everyone in the chat right now [(uid, login, name)], or None (with self.watch_problem set). Needs the channel
        login's "moderator:read:chatters" permission (an older login: log out and in once)."""
        data = auth.load_token() or {}
        if data.get("scopes") and "moderator:read:chatters" not in (data.get("scopes") or []):
            self.watch_problem = "scopes"
            return None
        token = data.get("access_token") or self.account.get("access_token")
        headers = {"Authorization": f"Bearer {token}", "Client-Id": auth.CLIENT_ID}
        out, after = [], None
        try:
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=15)) as s:
                for _ in range(20):                 # up to 20,000 people (1,000 a page)
                    q = {"broadcaster_id": str(self.owner_id), "moderator_id": str(self.owner_id), "first": "1000"}
                    if after:
                        q["after"] = after
                    async with s.get("https://api.twitch.tv/helix/chat/chatters", params=q, headers=headers) as r:
                        if r.status in (401, 403):
                            self.watch_problem = "scopes"
                            return None
                        if r.status != 200:
                            self.watch_problem = f"twitch {r.status}"
                            return None
                        body = await r.json()
                    for c in body.get("data") or []:
                        out.append((str(c.get("user_id") or ""), str(c.get("user_login") or "").lower(), str(c.get("user_name") or "")))
                    after = (body.get("pagination") or {}).get("cursor")
                    if not after:
                        break
        except (aiohttp.ClientError, asyncio.TimeoutError, OSError):
            self.watch_problem = "offline"
            return None
        self.watch_problem = None
        return out

    async def _watch_loop(self) -> None:
        """1.18.0 (Twitch panel): watch time. While live, every WATCH_EVERY seconds: who is in the chat gets the minutes."""
        last = 0.0
        while True:
            await asyncio.sleep(30)
            try:
                vs = getattr(self, "vstats", None)
                if vs is None:
                    continue
                if not self.is_live:
                    vs.offline()
                    last = 0.0
                    continue
                if time.time() - last < self.WATCH_EVERY:
                    continue
                last = time.time()
                people = await self._in_chat_now()
                if people is None:
                    vs.offline()                    # (a missed look isn't counted as watch time later)
                    continue
                vs.watch([p for p in people if not self._not_counted(p[0], p[1])])
            except asyncio.CancelledError:
                raise
            except Exception:
                log.exception("Watch time failed")

    def _log_chat(self, payload) -> None:
        """'Log chat messages' in Settings: keeps what viewers wrote next to the bot's own actions."""
        try:
            if not self.store.get("prefs").get("log_chat", False):
                return
            text = (payload.text or "").strip()
            chatter = payload.chatter
            if text:
                self.store.activity.add("chat", text, chatter.display_name or chatter.name)
        except Exception:
            log.exception("Could not log a chat message")

    # ---------- sending ----------

    def _remember(self, text: str, sent) -> None:
        self._recent_sent.append((text, time.time()))
        sid = getattr(sent, "id", None)
        if sid:
            self._sent_ids.add(sid)
            if len(self._sent_ids) > 200:
                self._sent_ids.clear()

    def _log_bot(self, text: str, payload, why, user) -> None:
        """The Logs page's Bot tab: what the bot said, and why ("cmd:!discord", "timer:name", "event:follow", ...)."""
        try:
            if why is None and payload is not None and getattr(payload, "text", None):
                why = "cmd:" + str(payload.text).split(" ", 1)[0][:60]
            if user is None and payload is not None and getattr(payload, "chatter", None) is not None:
                user = payload.chatter.display_name or payload.chatter.name
            self.store.activity.add("bot", text[:300], user or "", why=why or "")
        except Exception:
            log.exception("Could not log a bot message")
        try:          # 1.18.0: the Chat box shows this answer under the message that asked for it
            if self._cb_on and payload is not None and getattr(payload, "id", None):
                chatbox.BUF.attach(payload.id, text)
        except Exception:
            log.exception("Chat box: couldn't attach an answer")

    async def _send(self, text: str, payload=None, why: str | None = None, user: str | None = None, reply: bool = False) -> None:
        """Sends to chat. Text starting with /announce, /announceblue,
        /announcegreen, /announceorange or /announcepurple becomes an announcement.
        `why` and `user` only label the message in the Logs page's Bot tab.
        1.13.0: `reply` (a command's "Reply to the sender") answers as a reply to the viewer's message; otherwise it is a
        normal message, whichever account sends it (the shared bot account used to always reply)."""
        text = text.strip()
        if not text or onebot.QUIET:        # 1.22.0: the app is open on the PC, so this (website) bot sends nothing
            return
        owner = self.create_partialuser(self.owner_id)

        m = ANNOUNCE.match(text)
        use_bot = self._bot_sends(why)      # 1.15.0 (owner): only the kinds of messages chosen on the Bot accounts page
        acc, elevated = self._gate_who(use_bot)
        held = await sendgate.GATE.admit(acc, self.owner_id, m.group(2) if m else text,     # 1.21.0: Chat safety (core/sendgate.py)
                                         why or ("cmd" if payload is not None else None), elevated)
        if held:
            self._held(text, payload, why, user, held)
            return
        if self.sender is not None and use_bot:
            if await self._send_as_bot(text, m, payload, why, user, reply):
                return
            text = (m.group(2).strip() if m else text)[:500]      # the bot account couldn't: the channel's own account sends it
            m = None
        # with a separate bot account, a kind of message the bot account doesn't send comes from your own account
        writer = self.owner_id if (self.separate and not use_bot) else self.bot_id
        if m:
            color = (m.group(1) or "primary").lower()
            body = m.group(2).strip()[:500]
            try:
                await owner.send_announcement(moderator=writer, message=body, color=color)
                self._log_bot(body, payload, why, user)
                return
            except Exception as e:
                st = getattr(e, "status", None)
                if st == 429 or "Too many announcements" in str(e):      # 1.20.0: Twitch's limit, not a missing permission
                    log.warning("Twitch allows only a few announcements in a row: this one is sent as a normal message")
                elif st in (401, 403):
                    log.warning("Announcement refused (reconnect Twitch to grant the permission): sent as a normal message")
                else:
                    log.exception("Announcement failed; sending as a normal message")
            text = body

        text = text[:500]
        try:
            parent = getattr(payload, "id", None) if (reply and payload is not None) else None
            try:
                if parent:      # 1.13.0: "Reply to the sender" is on: a reply to the viewer's message
                    sent = await owner.send_message(text, sender=writer, reply_to_message_id=str(parent))
                elif payload is not None and not self.separate:
                    sent = await payload.respond(text)
                else:   # a separate bot account (or a message with no trigger): say who sends it
                    sent = await owner.send_message(text, sender=writer)
            except Exception as e:
                if getattr(e, "status", None) == 429:
                    raise
                if writer == self.bot_id:
                    raise
                log.exception("Your own account couldn't send this message: the bot account sends it instead")
                sent = await owner.send_message(text, sender=self.bot_id, reply_to_message_id=str(parent) if parent else None)
        except Exception as e:
            if getattr(e, "status", None) == 429:
                self._twitch_refused(acc, "429")
            self._login_trouble(e)          # a rejected login heals itself (reconnect with the saved login)
            raise
        if sent is not None and getattr(sent, "sent", True) is False:     # 1.21.0: Twitch didn't post it: find out why
            code = str(getattr(sent, "dropped_code", "") or getattr(sent, "dropped_message", "") or "")
            log.info("Twitch did not post the bot's message (%s)", code or "no reason given")
            self._twitch_refused(acc, code)
        self._remember(text, sent)
        self._log_bot(text, payload, why, user)

    def _gate_who(self, use_bot: bool) -> tuple:
        """1.21.0: which Twitch account this message goes out from, and whether it is the broadcaster / a moderator here
        (Twitch's higher limit). Unknown counts as not (the safe side)."""
        if self.sender is not None and use_bot:
            acc = str(self.sender.bot_id)
            mod = (getattr(self.sender, "_mods", {}) or {}).get(str(self.owner_id), (False, 0))[0]
            return acc, bool(mod) or acc == str(self.owner_id)
        writer = self.owner_id if (self.separate and not use_bot) else self.bot_id
        return str(writer), str(writer) == str(self.owner_id)

    def _held(self, text: str, payload, why, user, reason: str) -> None:
        """1.21.0: Chat safety held a message back: it shows in Logs > Bot (and the Dashboard counts it)."""
        log.info("Chat safety held a message back (%s, %s): %s", reason, why or "reply", text[:80])
        try:
            if user is None and payload is not None and getattr(payload, "chatter", None) is not None:
                user = payload.chatter.display_name or payload.chatter.name
            self.store.activity.add("bot", text[:300], user or "", why=f"held:{reason}")
        except Exception:
            log.exception("Could not log a held message")

    SLOW_TEXT = {"en": ("Chat safety", "Twitch said the bot was sending too fast. It is sending slower for a few minutes."),
                 "ar": ("أمان الشات", "تويتش قال إن البوت يرسل بسرعة. بيرسل أبطأ لدقايق.")}

    def _twitch_refused(self, account, code) -> None:
        """1.21.0: Twitch refused a message as too fast: the gate slows down, and the streamer hears it (at most every 30 min)."""
        try:
            if sendgate.GATE.twitch_said(account, self.owner_id, code) and time.time() - getattr(self, "_slow_told", 0) > 1800:
                self._slow_told = time.time()
                lang = "ar" if (self.store.get("ui") or {}).get("language") == "ar" else "en"
                log.warning("Twitch said the bot was sending too fast (%s): slowing down", code)
                notify.send(self.store.get("prefs") or {}, *self.SLOW_TEXT[lang])
        except Exception:
            log.exception("Chat safety: slowing down failed")

    def _bot_sends(self, why) -> bool:
        """1.15.0 (owner): does the bot account send this kind of message? (Settings: bot_sends; missing = everything.)
        The test message always comes from the bot account."""
        if why == "test":
            return True
        parts = (self.store.get("settings") or {}).get("bot_sends")
        return not isinstance(parts, list) or part_of(why) in parts

    async def _send_as_bot(self, text: str, m, payload, why, user, reply: bool = False) -> bool:
        """Sends through the shared bot account. False = it couldn't (the caller then sends with the channel's own account:
        replies never just stop). Twitch refusing one message (a chat mode, ...) is not retried."""
        from . import botsender
        try:
            if m:
                body = m.group(2).strip()[:500]
                try:
                    await self.sender.announce(self.owner_id, body, (m.group(1) or "primary").lower())
                    self.sender_problem = ""
                    self._log_bot(body, payload, why, user)
                    return True
                except botsender.SendError as e:
                    if e.code not in ("notmod", "scopes"):
                        raise
                    log.warning("The bot account can't post announcements here (%s): sending a normal message", e.code)
                    text = body
            text = text[:500]
            mid = await self.sender.send(self.owner_id, text, reply_to=getattr(payload, "id", None) if (reply and payload is not None) else None)
            self.sender_problem = ""
            self._remember(text, types.SimpleNamespace(id=mid))
            self._log_bot(text, payload, why, user)
            return True
        except botsender.SendError as e:
            if e.code == "dropped":
                log.info("Twitch did not post the bot account's message: %s", e.detail)
                self._twitch_refused(self.sender.bot_id, e.detail)
                return True
            if e.code == "limit":
                self._twitch_refused(self.sender.bot_id, "429")
            if e.code == "unsure":      # 1.13.0: it went out but Twitch didn't answer: sending it again would post it TWICE
                log.info("Twitch didn't confirm the bot account's message in time (it was probably posted); not sent again")
                return True
            self.sender_problem = e.code
            if time.time() - self._sender_warned > 600:
                self._sender_warned = time.time()
                log.warning("The bot account %s couldn't send (%s): the channel's own account sends instead", self.sender.login, e.code)
                notify.error(self.store.get("prefs"), f"The bot account {self.sender.login} can't send in your chat ({e.code}). "
                                                       "Your own account sends the replies until it is fixed (Bot accounts page).")
            return False

    async def send_test(self) -> str:
        """The dashboard's "Send test message": says hello from the account the replies come from."""
        name = self.sender.login if self.sender is not None else self.bot_account["login"]
        await self._send(f"Hello from {name}!", why="test")
        self._log_activity("manage", "test message", name)
        return name

    def is_command(self, text: str) -> bool:
        """1.17.0 (voice «قول»): would this message run one of the bot's commands if you typed it?"""
        text = clean_chat(text)
        if manage.builtin_of(text, self.store.get("settings"), self.store.get("commands")):
            return True
        if manage.match_command(self.store.get("commands"), text):
            return True
        key = minigames.cmd_key(text.partition(" ")[0])                  # a mini game's command: «!حروف», «حروف؟», «!فوز»
        for g, fields in minigames.GAME_CMDS.items():
            cfg = self._game_cfg(g)
            if any(key in minigames.aliases(cfg.get(f)) for f in fields):
                return True
        return False

    async def say_as_you(self, text: str) -> None:
        """1.17.0 (voice «قول !when»): sends from your own account and, unlike the bot's replies, isn't remembered as the
        bot's own message, so it comes back like something you typed and the command runs (the reply itself is still
        the bot's own, so nothing loops)."""
        text = text.strip()[:500]
        if not text:
            return
        held = await sendgate.GATE.admit(self.owner_id, self.owner_id, text, "voice", True)     # 1.21.0: Chat safety
        if held:
            self._held(text, None, "voice", "", held)
            return
        owner = self.create_partialuser(self.owner_id)
        try:
            await owner.send_message(text, sender=self.owner_id)
        except Exception as e:
            self._login_trouble(e)
            raise
        self._log_bot(text, None, "voice", "")

    def _is_own_echo(self, payload) -> bool:
        if payload.id in self._sent_ids:
            return True
        now = time.time()
        return any(t == payload.text and now - ts < 15 for t, ts in self._recent_sent)

    # ---------- checks ----------

    def _is_blocked(self, payload) -> bool:
        login = (payload.chatter.name or "").lower()
        return login in blocks.blocked_logins(self.store.get("blocklist"))     # 1.15.0: + timed blocks still running

    # ---------- moderation (the Moderation page) ----------

    WARN = {
        "en": {"badwords": "@$(user), please keep the chat friendly.", "links": "@$(user), only links to trusted sites are allowed here.",
               "caps": "@$(user), please don't write in all capitals.", "emotes": "@$(user), that's too many emotes in one message.",
               "symbols": "@$(user), that's too many symbols in one message.", "repeats": "@$(user), please don't repeat yourself."},
        "ar": {"badwords": "‏@$(user) رجاءً حافظ على أسلوب لطيف في الدردشة.", "links": "‏@$(user) يُسمح فقط بروابط المواقع الموثوقة هنا.",
               "caps": "‏@$(user) رجاءً لا تكتب بالأحرف الكبيرة فقط.", "emotes": "‏@$(user) عدد الإيموجيات كثير في رسالة واحدة.",
               "symbols": "‏@$(user) عدد الرموز كثير في رسالة واحدة.", "repeats": "‏@$(user) رجاءً لا تكرر الكلام."},
    }
    LABEL = {"badwords": "Bad words", "links": "Links", "caps": "Excess caps", "emotes": "Excess emotes", "symbols": "Excess symbols", "repeats": "Repetitions"}

    async def _moderate(self, payload) -> bool:
        """Runs the filters. True when the message broke one: it is then deleted (and the person warned or timed out), so
        nothing else answers it. Never touches the channel owner, the bot itself, mods or (by default) VIPs."""
        if self.store.get("settings").get("paused"):
            return False
        settings = self.store.get("moderation") or {}
        if not any((settings.get(f) or {}).get("enabled") for f in moderation.FILTERS):
            return False
        chatter = payload.chatter
        uid = str(getattr(chatter, "id", "") or "")
        if not uid or uid in (str(self.owner_id), self.writer_id):
            return False
        roles = {k: bool(getattr(chatter, k, False)) for k in ("broadcaster", "moderator", "vip", "subscriber")}
        frags = getattr(payload, "fragments", None) or []
        emote_words = [str(getattr(f, "text", "")) for f in frags if str(getattr(f, "type", "")) == "emote"]
        hit = self.moderator.check(settings, payload.text or "", uid, roles, len(emote_words), emote_words)
        if not hit:
            return False
        filt, _detail = hit
        cfg = settings.get(filt) or {}
        step = self.moderator.punishment(cfg, filt, uid)
        user = chatter.display_name or chatter.name
        self._filtered.append((time.time(), str(chatter.display_name or chatter.name).lower()))
        await self._mod_api("DELETE", "moderation/chat", {"message_id": str(payload.id)})
        did = "delete:0"
        if step:
            await self._mod_api("POST", "moderation/bans", {}, {"data": {"user_id": uid, "duration": int(step), "reason": f"{self.LABEL[filt]} filter"}})
            did = f"timeout:{int(step)}"
        elif step == 0:
            lang = "ar" if (self.store.get("ui") or {}).get("language") == "ar" else "en"
            text = (cfg.get("warn_text") or "").strip() or self.WARN[lang][filt]
            await self._send(text.replace("$(user)", str(user)), payload, why="warn:" + filt, user=str(user))
            did = "warn:0"
        self.store.activity.add("moderation", f"{filt}:{did}", user, text=(payload.text or "")[:300], by="", shared=payload.source_broadcaster is not None)   # the page turns the name into words
        return True

    async def _mod_api(self, method: str, path: str, params: dict, body=None) -> bool:
        """A Twitch moderation call made by whoever moderates: the separate bot account, or the channel account."""
        if self.sender is not None:       # 1.12.0: the shared bot account moderates (it must be a moderator here)
            ok = await self.sender.moderate(method, path, self.owner_id, params, body)
            self.mod_problem = None if ok else "scopes"
            return ok
        if self.separate:
            data = botauth.load_token() or {}
            token = data.get("access_token") or self.bot_account.get("access_token")
        else:
            data = auth.load_token() or {}
            token = data.get("access_token") or self.account.get("access_token")
        q = dict(params, broadcaster_id=str(self.owner_id), moderator_id=str(self.bot_account["user_id"]))
        headers = {"Authorization": f"Bearer {token}", "Client-Id": auth.CLIENT_ID}
        try:
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=10)) as s:
                async with s.request(method, "https://api.twitch.tv/helix/" + path, params=q, headers=headers, json=body) as r:
                    if r.status in (200, 204):
                        self.mod_problem = None
                        return True
                    self.mod_problem = "scopes" if r.status in (401, 403) else f"twitch {r.status}"
                    log.warning("Moderation %s %s answered %s", method, path, r.status)
        except (aiohttp.ClientError, asyncio.TimeoutError, OSError):
            log.warning("Moderation %s %s could not reach Twitch", method, path)
        return False

    async def _set_role(self, act: str, uid: str):
        """1.18.0 (Voice): VIP / unVIP / mod / unmod. Twitch only lets the channel's own login do these (never a moderator
        or the bot account), with the "Manage VIPs" and "Manage moderators" permissions. Returns (ok, problem):
        problem is "scopes", "already", "is_mod", "is_vip", "full", "banned", "rate" or "twitch <status>"."""
        path = "channels/vips" if act in ("vip", "unvip") else "moderation/moderators"
        method = "POST" if act in ("vip", "mod") else "DELETE"
        data = auth.load_token() or {}
        token = data.get("access_token") or self.account.get("access_token")
        headers = {"Authorization": f"Bearer {token}", "Client-Id": auth.CLIENT_ID}
        q = {"broadcaster_id": str(self.owner_id), "user_id": str(uid)}
        try:
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=10)) as s:
                async with s.request(method, "https://api.twitch.tv/helix/" + path, params=q, headers=headers) as r:
                    if r.status in (200, 204):
                        return True, ""
                    try:
                        msg = str((await r.json()).get("message") or "").lower()
                    except Exception:
                        msg = ""
                    log.warning("Role %s answered %s: %s", act, r.status, msg[:200])
                    if r.status in (401, 403) or "scope" in msg or "permission" in msg:
                        return False, "scopes"
                    if r.status == 429:
                        return False, "rate"
                    if r.status == 409 or "slot" in msg:
                        return False, "full"
                    if "banned" in msg or "blocked" in msg:
                        return False, "banned"
                    if act == "vip" and "moderator" in msg:
                        return False, "is_mod"
                    if act == "mod" and "vip" in msg:
                        return False, "is_vip"
                    if "already" in msg or "isn't" in msg or "is not" in msg or "not a" in msg or r.status == 422:
                        return False, "already"
                    return False, f"twitch {r.status}"
        except (aiohttp.ClientError, asyncio.TimeoutError, OSError):
            log.warning("Role %s could not reach Twitch", act)
            return False, "net"

    def _on_cooldown(self, key: str, seconds: float) -> bool:
        now = time.time()
        if now - self._cooldowns.get(key, 0) < seconds:
            return True
        self._cooldowns[key] = now
        if len(self._cooldowns) > 2000:      # 1.18.0: per-person ones (!wins) would pile up over a long session: old ones go
            self._cooldowns = {k: v for k, v in self._cooldowns.items() if now - v < 86400}
        return False

    # ---------- variables ----------

    def _named_count(self, name: str, bump: bool) -> int:
        """1.14.0: $(count deaths) adds 1 to the counter "deaths" and gives the new number; $(getcount deaths) only reads it.
        Kept with the other counters (in backups too), as "name:deaths"; names: letters, digits and _ (any capitals)."""
        n = re.sub(r"[^\w]", "", str(name or "").strip().casefold())[:30]
        if not n:
            return 0
        if bump:
            v = self._bump("name:" + n)
            try:
                counters_mod.note(self.store, n, "+1", "chat")     # 1.15.0: "+1 by chat · 3 min ago" on the Counters page
            except Exception:
                log.exception("Could not note a counter change")
            return v
        return int((self.store.get("counters") or {}).get("name:" + n, 0))

    def _bump(self, key: str) -> int:
        counters = self.store.get("counters")
        counters[key] = int(counters.get(key, 0)) + 1
        self.store.save("counters", counters)
        return counters[key]

    async def _channel_info(self):
        if self._chan is None or time.time() - self._chan_ts > 20:
            infos = await self.fetch_channels([self.owner_id], token_for=self.owner_id)
            self._chan, self._chan_ts = infos[0], time.time()
        return self._chan

    async def _game(self) -> str:
        try:
            return (await self._channel_info()).game_name or "(no game set)"
        except Exception:
            log.exception("Could not read the current game")
            return "(unknown)"

    async def _title(self) -> str:
        try:
            return (await self._channel_info()).title or "(no title set)"
        except Exception:
            log.exception("Could not read the current title")
            return "(unknown)"

    async def _followed_at(self, chatter_id: str):
        """When this user followed the channel, or None. Cached so chat spam doesn't hammer Twitch."""
        hit = self._follow_cache.get(chatter_id)
        if hit and time.time() < hit[0]:
            return hit[1]
        owner = self.create_partialuser(self.owner_id)
        result = await owner.fetch_followers(user=chatter_id, token_for=self.owner_id)
        when = None
        async for f in result.followers:
            when = f.followed_at
            break
        try:                                       # 1.18.0: the first follow date kept on this PC, if earlier
            when = followdates.first_date(self.store, str(chatter_id), when)
        except Exception:
            log.exception("Follow date memory failed")
        # Followers are cached for 10 minutes; "not following" only for 1 minute.
        self._follow_cache[chatter_id] = (time.time() + (600 if when else 60), when)
        if len(self._follow_cache) > 500:
            self._follow_cache.clear()
        return when

    def _ctx(self, user: str, query: str = "", counter_key: str | None = None, chatter=None) -> Context:
        up_s = (datetime.now(timezone.utc) - self.live_since).total_seconds() if self.live_since else None
        uptime = format_duration(up_s) if up_s is not None else "offline"
        return Context(
            user=user,
            login=(getattr(chatter, "name", None) or user) if chatter is not None else user,
            query=query,
            channel=self.account["login"],
            uptime=uptime,
            uptime_seconds=up_s,
            viewers=self.viewers,
            count=(lambda: self._bump(counter_key)) if counter_key else (lambda: 0),
            named_count=self._named_count,
            game=self._game,
            title=self._title,
            followed_at=(lambda: self._followed_at(str(chatter.id))) if chatter is not None else None,
            is_owner=bool(chatter is not None and chatter.broadcaster),
            lang="ar" if (self.store.get("ui") or {}).get("language") == "ar" else "en",
            account_created=lambda login=None: self._account_created(login, chatter),
            random_chatter=self._random_chatter,
            followers=self._followers_cached, clip=self._make_clip,
            first_streak=lambda: pinfirst.streak_of(self.store.get("first_state"), str(getattr(chatter, "name", "") or user).lower()),
            first_peak=lambda: pinfirst.peak_of(self.store.get("first_state"), str(getattr(chatter, "name", "") or user).lower()),
            followed_of=self._followed_of,
            first_of=lambda login, peak: (pinfirst.peak_of if peak else pinfirst.streak_of)(self.store.get("first_state"), login),
            viewer_stat=lambda login, kind: self._viewer_stat(login, kind, chatter, user),
            playing=gameradar.RADAR.current,
            last_game=lambda every=False, lang="en": streamgames.text(self.store, self.is_live, lang, every),
            chatters=lambda: sum(1 for v in list(self._chatters.values()) if time.time() - v[0] <= 600),   # 1.22.2
            nobody=str(counter_key or "").startswith("timer:"),                                           # 1.22.4
            stream_messages=self._stream_messages,                                                       # 1.22.3
            category_time=lambda: streamgames.category_seconds(self.store, self.is_live),                 # 1.22.2
        )

    # ---------- 1.13.0 variables ----------

    def _saw_chatter(self, chatter) -> None:
        """Remembers who wrote lately (never the bot itself): $(random.chatter) picks one of the last 30 minutes."""
        login = str(getattr(chatter, "name", "") or "").lower()
        if not login or (str(getattr(chatter, "id", "")) == self.writer_id and not self._bot_viewer()):
            return
        now = time.time()
        self._chatters[login] = (now, str(getattr(chatter, "display_name", None) or login))
        self._chat_info[login] = (user_level(chatter), bool(getattr(chatter, "subscriber", False)), str(getattr(chatter, "id", "") or ""))
        if len(self._chatters) > 3000:      # kept for an hour (a giveaway can draw from the last 60 minutes)
            for k in [k for k, v in self._chatters.items() if now - v[0] > 3600] or list(self._chatters)[:500]:
                self._chatters.pop(k, None)
                self._chat_info.pop(k, None)

    def _random_chatter(self) -> str:
        import random
        now = time.time()
        names = [v[1] for v in self._chatters.values() if now - v[0] <= 1800]
        return random.choice(names) if names else ""

    async def _followed_of(self, login: str):
        """1.14.0 $(followage name): (the account exists, when it followed or None). The account is found by its name
        (cached 1 hour), then the follow date (cached like the viewer's own)."""
        key = "uid:" + login.lower()
        hit = self._acct_cache.get(key)
        if hit and time.time() < hit[0]:
            uid = hit[1]
        else:
            users = await self.fetch_users(logins=[login.lower()])
            uid = str(users[0].id) if users else ""
            if len(self._acct_cache) > 500:
                self._acct_cache.clear()
            self._acct_cache[key] = (time.time() + 3600, uid)
        if not uid:
            return False, None
        return True, await self._followed_at(uid)

    async def _account_created(self, login, chatter):
        """When a Twitch account was made: the named one, or the viewer's own. None = no such account. Cached 1 hour."""
        if login:
            key, ask = "l:" + login.lower(), {"logins": [login.lower()]}
        elif chatter is not None and getattr(chatter, "id", None):
            key, ask = "i:" + str(chatter.id), {"ids": [str(chatter.id)]}
        else:
            return None
        hit = self._acct_cache.get(key)
        if hit and time.time() < hit[0]:
            return hit[1]
        users = await self.fetch_users(**ask)
        when = getattr(users[0], "created_at", None) if users else None
        if len(self._acct_cache) > 500:
            self._acct_cache.clear()
        self._acct_cache[key] = (time.time() + 3600, when)
        return when

    async def giveaway_follows(self, user_id: str):
        """Giveaways' followers-only: True / False, or None when Twitch can't tell (then they count)."""
        try:
            return (await self._followed_at(str(user_id))) is not None
        except Exception:
            return None

    async def _followers_cached(self):
        at, n = self._followers_cache
        if n is not None and time.time() - at < 60:
            return n
        n = await self._follower_total()
        if n is not None:
            self._followers_cache = (time.time(), n)
        return n

    # ---------- 1.13.0: Pin first message ----------

    async def _pin_first(self, payload, text: str, user: str) -> bool:
        """The first viewer this stream to start a message with a trigger word: their message is pinned (and maybe
        answered). True when this message won (then nothing else answers it). Only while you're live."""
        if not self.is_live:
            return False
        sid = self._first_sid()
        if not sid:
            return False
        chatter = payload.chatter
        login = str(getattr(chatter, "name", "") or "").lower()
        if not login or (str(getattr(chatter, "id", "")) == self.writer_id and not self._bot_viewer()):
            return False
        is_owner = str(getattr(chatter, "id", "")) == str(self.owner_id or "") or bool(getattr(chatter, "broadcaster", False))
        commands = self.store.get("commands") or {}
        own = [n for n, c in commands.items() if isinstance(c, dict) and c.get("action") != pinfirst.ACTION]
        own += [a for c in commands.values() if isinstance(c, dict) and c.get("action") != pinfirst.ACTION for a in (c.get("aliases") or [])]
        elapsed = (datetime.now(timezone.utc) - self.live_since).total_seconds() if self.live_since else 0
        for name, cmd in pinfirst.pin_commands(commands):
            window = int(cmd.get("window_min", pinfirst.WINDOW_MIN) or 0)
            if getattr(self, "pin_window_applies", True) and pinfirst.late((self.store.get("first_state") or {}).get(name), sid, window, elapsed, time.time()):   # 1.14.0: too late (not in Test chat)
                states = dict(self.store.get("first_state") or {})
                st = states.get(name) or {}
                if st.get("stream") != sid:
                    states[name] = pinfirst.missed(st, sid)
                    self.store.save("first_state", states)
                continue
            if is_owner:                                 # 1.14.0: the channel owner is never first on their own stream
                continue
            if not pinfirst.matches(text, cmd.get("words"), own):
                continue
            if cmd.get("block_bad", True):
                bw = (self.store.get("moderation") or {}).get("badwords") or {}
                if moderation.bad_word(payload.text or "", bw.get("words") or [], bw.get("allowed") or []):
                    continue                # not pinned; the next viewer can still win
            states = dict(self.store.get("first_state") or {})
            won = pinfirst.claim(states.get(name), sid, login, user, once=cmd.get("once", True), now=time.time())
            if won is None:
                continue
            states[name], streak = won
            if cmd.get("pin", True) and "mid" not in states[name] and states[name]["winner"] == login:
                states[name]["mid"] = str(payload.id)      # 1.22.2: the pinned message, to unpin it if their win is taken back
            self.store.save("first_state", states)
            self._log_activity("command", name, user)
            if cmd.get("pin", True):                     # 1.14.0: or only count the streak
                await self._pin(str(payload.id), int(cmd.get("pin_secs") or 0))
            if cmd.get("reply_on"):
                ctx = self._ctx(user, "", chatter=chatter)
                ctx.first_streak = lambda: streak
                ctx.first_peak = lambda: pinfirst.peak_of(states, login)
                await self._send(await expand(cmd.get("response") or pinfirst.DEFAULT_REPLY, ctx), payload, why="cmd:" + name)
            return True
        return False

    def first_winners(self) -> dict:
        """1.22.2: {command: who is first now} of this stream, for the page's "Give another chance"."""
        sid = self._first_sid() if self.is_live else None
        states = self.store.get("first_state") or {}
        return {n: str(st.get("user") or st["winner"]) for n, _ in pinfirst.pin_commands(self.store.get("commands"))
                for st in [states.get(n) or {}] if sid and st.get("stream") == sid and st.get("winner")}

    async def first_again(self, name: str, user: str = "") -> str | None:
        """1.22.2: the first one cheated: take their win back, unpin their message, and tell chat it's open again.
        Returns who lost it, or None when nobody is first now."""
        cmd = dict(pinfirst.pin_commands(self.store.get("commands"))).get(name)
        sid = self._first_sid() if self.is_live else None
        states = dict(self.store.get("first_state") or {})
        old = states.get(name) or {}
        new = pinfirst.retry(old, sid, time.time()) if cmd else None
        if new is None or (user and user != str(old.get("user") or old["winner"])):      # (someone else is first since the page was drawn)
            return None
        states[name] = new
        self.store.save("first_state", states)
        if old.get("mid"):
            await self._unpin(str(old["mid"]))
        word = str((cmd.get("words") or ["first"])[0])
        ar = (self.store.get("ui") or {}).get("language") == "ar"
        try:
            await self._send(f"المركز الأول مفتوح من جديد! اكتب «{word}» وخذه" if ar else f"It's open again! Type «{word}» to be first.", why="cmd:" + name)
        except Exception:
            log.exception("Couldn't tell chat that First is open again")
        return str(old.get("user") or old["winner"])

    async def _first_again_cmd(self, payload, user: str) -> None:
        """!firstagain from a moderator. Two mods typing it together: the second one never takes the next, fair win."""
        ar = (self.store.get("ui") or {}).get("language") == "ar"
        pins = pinfirst.pin_commands(self.store.get("commands"))
        states = self.store.get("first_state") or {}
        won = self.first_winners()
        if not self.is_live:
            text = "هذا الأمر يشتغل وأنت لايف بس." if ar else "That only works while the stream is live."
        elif not pins:
            text = "ما فيه أمر «تثبيت أول رسالة» شغال." if ar else "There's no Pin first message command switched on."
        elif any(time.time() - float((states.get(n) or {}).get("retry") or 0) < 15 for n, _ in pins):
            text = "توه انفتح من جديد." if ar else "It was opened again just now."
        elif not won:
            text = "ما فيه أحد أول الحين." if ar else "Nobody is first right now."
        else:
            name = next(iter(won))
            gone = await self.first_again(name, won[name])
            if gone:
                self._log_activity("manage", f"First taken back: {gone}", user)
            return
        if not self._on_cooldown("builtin:firstagain", 3):
            await self._send(text, payload, why="cmd:!firstagain")

    FIRST_SAME_STREAM = 1800      # 1.18.0: live again within 30 minutes = the same stream for First in chat

    def _first_sid(self):
        """1.18.0: the stream as First in chat sees it. The stream messages already keep one stream across a short drop
        (up to Events > Stream's "came back within" minutes); First in chat goes further: live again within 30 minutes of
        the last time it saw the stream live is still the same stream (no second «first» round, no broken streak)."""
        raw = self._stream_id()
        if not raw:
            return raw
        fa = dict(self.store.get("first_alias") or {})
        now = time.time()
        if fa.get("sid") != raw:
            near = fa.get("sid") and now - float(fa.get("seen") or 0) <= self.FIRST_SAME_STREAM
            fa = {"sid": raw, "root": (fa.get("root") or fa.get("sid")) if near else raw, "seen": now}
            self.store.save("first_alias", fa)
        elif self.is_live and now - float(fa.get("seen") or 0) > 60:
            fa["seen"] = now
            self.store.save("first_alias", fa)
        return fa.get("root") or raw

    def _first_window_check(self) -> None:
        """1.14.0: Pin first message's first minutes passed with nobody first: mark the stream, so the streak is broken
        (also when nobody chats at all after that)."""
        sid = self._first_sid()
        if not sid or not self.live_since:
            return
        elapsed = (datetime.now(timezone.utc) - self.live_since).total_seconds()
        states = dict(self.store.get("first_state") or {})
        changed = False
        for name, cmd in pinfirst.pin_commands(self.store.get("commands")):
            window = int(cmd.get("window_min", pinfirst.WINDOW_MIN) or 0)
            if (states.get(name) or {}).get("stream") != sid and pinfirst.late(states.get(name), sid, window, elapsed, time.time()):
                states[name] = pinfirst.missed(states.get(name), sid)
                changed = True
        if changed:
            self.store.save("first_state", states)

    async def _pin(self, message_id: str, seconds: int) -> bool:
        """Twitch's Pin Chat Message (PUT /helix/chat/pins) as whoever moderates. 0 seconds = until the stream ends."""
        params = {"message_id": message_id}
        if seconds:
            params["duration_seconds"] = str(seconds)
        try:
            status = await self._pins_call("PUT", params)
        except Exception as e:
            log.warning("Could not pin the first message: %r", e)
            return False
        if status not in (200, 204):
            log.warning("Twitch did not pin the first message (answered %s; the bot account must be a moderator)", status)
            return False
        return True

    async def _unpin(self, message_id: str) -> bool:
        """1.22.2: Twitch's Unpin Chat Message (DELETE). Already gone (404) is fine: another pin replaced it, or its time was up."""
        try:
            status = await self._pins_call("DELETE", {"message_id": message_id})
        except Exception as e:
            log.warning("Could not unpin the first message: %r", e)
            return False
        if status not in (200, 204, 404):
            log.warning("Twitch did not unpin the first message (answered %s; the bot account must be a moderator)", status)
            return False
        return True

    async def _pins_call(self, method: str, params: dict) -> int:
        if self.sender is not None:
            status, _ = await self.sender.helix(method, "chat/pins", dict(params, broadcaster_id=str(self.owner_id), moderator_id=self.sender.bot_id))
        else:
            if self.separate:
                token = (botauth.load_token() or {}).get("access_token") or self.bot_account.get("access_token")
            else:
                token = (auth.load_token() or {}).get("access_token") or self.account.get("access_token")
            q = dict(params, broadcaster_id=str(self.owner_id), moderator_id=str(self.bot_account["user_id"]))
            headers = {"Authorization": f"Bearer {token}", "Client-Id": auth.CLIENT_ID}
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=10)) as s:
                async with s.request(method, "https://api.twitch.tv/helix/chat/pins", params=q, headers=headers) as r:
                    status = r.status
        return status

    # ---------- Twitch events ----------

    async def _subscribe_optional(self) -> None:
        """Follows and Hype Trains need extra Twitch permissions. If Twitch refuses, the rest of the bot keeps working."""
        async def attempt(name, *makers):
            try:
                for make in makers:
                    if self.separate:   # these belong to the channel: they use your channel account's login, not the bot's
                        await self.subscribe_websocket(payload=make(), token_for=self.owner_id)
                    else:
                        await self.subscribe_websocket(payload=make())
                self.event_problems.pop(name, None)
            except Exception as e:
                self.event_problems[name] = str(e)[:160] or e.__class__.__name__
                log.warning("Can't listen for %s events (%s). They need an extra Twitch permission: add it to auth.py and reconnect.",
                            name, e.__class__.__name__)
        owner = self.owner_id
        # online / offline only wake the live check up early; the check itself is what decides, so if this is refused nothing is lost
        await attempt("stream",
                      lambda: eventsub.StreamOnlineSubscription(broadcaster_user_id=owner),
                      lambda: eventsub.StreamOfflineSubscription(broadcaster_user_id=owner))
        # you are always allowed to see your own followers, so with a separate bot account you are the "moderator" here
        await attempt("follow", lambda: eventsub.ChannelFollowSubscription(broadcaster_user_id=owner, moderator_user_id=owner))
        await attempt("hype_train",
                      lambda: eventsub.HypeTrainBeginSubscription(broadcaster_user_id=owner),
                      lambda: eventsub.HypeTrainProgressSubscription(broadcaster_user_id=owner),
                      lambda: eventsub.HypeTrainEndSubscription(broadcaster_user_id=owner))
        # what your human mods do (bans, timeouts, deletes, warnings, chat modes...) for the Logs page's Moderation tab
        rmaker = getattr(eventsub, "ChannelPointsRedeemAddSubscription", None)    # 1.21.0: Channel points (needs channel:manage:redemptions)
        if rmaker is not None:
            await attempt("points", lambda: rmaker(broadcaster_user_id=owner))
        maker = getattr(eventsub, "ChannelModerateSubscription", None)
        if maker is None:
            self.event_problems["modlog"] = "This TwitchIO version can't listen for moderation actions."
        else:
            await attempt("modlog", lambda: maker(broadcaster_user_id=owner, moderator_user_id=owner))

    @staticmethod
    def _names(user):
        """(display name, login) of a TwitchIO user, tolerant of missing attributes."""
        login = (getattr(user, "name", None) or "").lower()
        return (getattr(user, "display_name", None) or getattr(user, "name", None) or login or ""), login

    async def _fire_event(self, key, value, user, login="", extra=None, dedupe=None) -> None:
        """Answers one Twitch event with the best matching reply from the Events page."""
        blocked = blocks.blocked_logins(self.store.get("blocklist"))
        if login and login.lower() in blocked:
            return
        if dedupe is not None:
            if dedupe in self._seen_events:
                return
            self._seen_events.append(dedupe)
        if getattr(self, "stats", None) is not None:      # 1.14.0: Stream stats (also without a reply for this event)
            self.stats.event(key, value, *self._stats_stream())
        try:                                              # 1.22.2: Overlays > Latest events (also while paused or without a reply)
            latest.note(self.store, key, value, user, extra)
        except Exception:
            log.exception("Latest events: couldn't keep this one")
        self._recap(recap.event, key, value, user, login)   # 1.22.4: Overlays > Stream recap
        self._notify_event(key, user, value, extra)
        if self.store.get("settings").get("paused") or (extra or {}).get("_no_reply"):
            return
        template = events.pick_reply(self.store.get("events"), key, value)
        if template is None:
            return
        if key == "follow" and self._merge("follow", user):
            return              # 1.21.0: a flood of follows (a follow-bot attack): one combined thank-you instead
        ctx = self._ctx(user, "", counter_key=f"event:{key}")
        ctx.login = login or user
        ctx.extra = dict(extra or {})
        if key in ("watch_streak", "falkorie_streak"):
            ctx.streak = value
            template = events.arabic_streams(template, value)
        label = key.replace("_", " ")
        if key == "donation":
            self._log_activity("event", f"donation {ctx.extra.get('amount', value)} {ctx.extra.get('currency', '')}".strip(), user)
        else:
            self._log_activity("event", f"{label} {value}" if value else label, user)
        template = events.at_user(template, user, login)          # 1.17.1: {user} tags the viewer (@name)
        if key == "follow":     # 1.22.1: remember that the Follow reply thanked them: their first-time welcome then doesn't thank for the follow a second time
            thanked = getattr(self, "_follow_thanked", None)
            if thanked is None:
                thanked = self._follow_thanked = {}
            thanked[str(login or user).lower()] = time.time()
            if len(thanked) > 500:
                self._follow_thanked = {k: v for k, v in thanked.items() if time.time() - v < greetings.JUST_FOLLOWED}
        await self._send(await expand(template, ctx), why="event:" + key, user=user)

    def _notify_event(self, key, user, value, extra) -> None:
        try:   # a desktop pop-up, whether or not a chat reply is set up for this event
            notify.event(self.store.get("prefs"), key, user, value, extra)
        except Exception:
            log.exception("Notification failed")

    def _add_total(self, kind: str, login: str, amount, currency: str = "") -> str:
        """1.13.0 {total}: everything this person gave so far (gift subs, Bits, donations per currency), counted by the app.
        Kept in the store section "event_totals" {kind: {login[|CUR]: amount}}; returned as text (12, 12.5)."""
        key = str(login or "").lower() + ("|" + currency.upper() if currency else "")
        if not key or key.startswith("|"):
            n = float(amount)
        else:
            totals = dict(self.store.get("event_totals") or {})
            sec = dict(totals.get(kind) or {})
            n = round(float(sec.get(key, 0) or 0) + float(amount), 2)
            sec[key] = n
            totals[kind] = sec
            self.store.save("event_totals", totals)
        return str(int(n)) if n == int(n) else f"{n:.2f}"

    async def on_donation(self, d: dict) -> None:
        """A donation arrived from Streamlabs or StreamElements (see donations.py): thank the donor in chat."""
        amount = d["amount"]
        shown = f"{int(amount)}" if amount == int(amount) else f"{amount:.2f}"
        block = self.store.get("blocklist")
        text = f"{d['user']} {d['message']}".lower()
        muted = any(w.lower() in text for w in block.get("words", []) if w)    # a blocked word in the name or note: no public reply
        extra = {"amount": shown, "currency": d["currency"], "message": d["message"]}
        if muted:
            extra["_no_reply"] = True
            extra["_hide"] = True             # 1.22.2: never on stream either (Latest events)
        if d.get("test"):
            extra["_test"] = True             # 1.22.2: a test tip doesn't replace your real last donation
        login = d["user"].lower().replace(" ", "_")
        if not d.get("test"):
            extra["total"] = self._add_total("donation", login, amount, d["currency"])
        else:
            extra["total"] = shown
        await self._fire_event("donation", amount, d["user"], login, extra=extra,
                               dedupe=f"{d['service']}:{d['id']}" if d.get("id") else None)

    async def event_chat_notification(self, payload) -> None:
        """Subs, gifts, raids and watch streaks arrive here (needs no extra permission)."""
        try:
            await self._on_notification(payload)
        except Exception:
            log.exception("Chat notification handling failed")

    async def _on_notification(self, payload) -> None:
        if getattr(payload, "source_broadcaster", None) is not None:
            return                                          # a viewer from another channel in a shared chat
        nid = str(getattr(payload, "id", None) or "")
        chatter = getattr(payload, "chatter", None)
        user, login = self._names(chatter)
        anonymous = bool(getattr(payload, "chatter_is_anonymous", False)) or chatter is None

        ws = getattr(payload, "watch_streak", None)
        if ws is not None:
            streak = int(getattr(ws, "streak", 0) or 0)
            if streak > 0:
                await self._fire_event("watch_streak", streak, user or "viewer", login, dedupe=nid or f"streak:{login}:{streak}")
            return

        sub = getattr(payload, "sub", None) or getattr(payload, "resub", None)
        if sub is not None:
            try:
                months = int(getattr(sub, "cumulative_months", None) or getattr(sub, "months", None) or 1)
            except (TypeError, ValueError):
                months = 1
            months = max(1, months)
            await self._fire_event(
                "subscription", months, user or "viewer", login,
                {"tier": _tier_label(getattr(sub, "tier", ""), getattr(sub, "prime", False)), "months": months, "total": months,
                 "message": str(getattr(payload, "text", "") or "")},
                dedupe=nid or f"sub:{login}:{months}")
            return

        group = getattr(payload, "community_sub_gift", None)
        single = getattr(payload, "sub_gift", None)
        # One gift bomb arrives as a group notice plus one notice per gift: only the group is answered.
        if group is not None or (single is not None and not getattr(single, "community_gift_id", None)):
            count = max(1, int(getattr(group, "total", 1) or 1)) if group is not None else 1
            source = group if group is not None else single
            counted = self._add_total("gift_sub", "" if anonymous else login, count)     # (anonymous: just this gift)
            try:     # Twitch's own count of everything this person gifted here (not shared for anonymous gifts)
                twitch_total = int(getattr(source, "cumulative_total", None) or 0)
            except (TypeError, ValueError):
                twitch_total = 0
            await self._fire_event(
                "gift_sub", count, "Anonymous" if anonymous else (user or "Someone"), "" if anonymous else login,
                {"gifts": count, "tier": _tier_label(getattr(source, "tier", "")), "total": str(twitch_total or counted)},
                dedupe=nid or f"gift:{login}:{count}")
            return

        raid = getattr(payload, "raid", None)
        if raid is not None:
            raider, raider_login = self._names(getattr(raid, "user", None))
            viewers = int(getattr(raid, "viewer_count", 0) or 0)
            await self._fire_event(
                "raid", viewers, raider or "someone", raider_login,
                {"raider": raider or "someone", "viewers": viewers},
                dedupe=nid or f"raid:{raider_login}:{viewers}")

    async def event_mod_action(self, payload) -> None:
        """Twitch "channel.moderate": a moderator (or you) did something in chat. Written to Logs > Moderation.
        The bot's own filter actions are already there with more detail, so its own account's actions are skipped."""
        try:
            mid = str(getattr(getattr(payload, "moderator", None), "id", "") or "")
            if mid and mid == self.writer_id and (self.separate or self.sender is not None):
                return
            e = moderation.describe_action(payload)
            if e is None:
                return
            if mid == self.writer_id and e["name"].split(":")[0] in ("delete", "timeout") and self._recently_filtered(e["user"]):
                return      # a filter just did this (as the moderating account): already logged with the filter's details
            self.store.activity.add("modaction", e["name"], e["user"], by=e["by"], text=e["text"], shared=e["shared"])
        except Exception:
            log.exception("Could not log a moderation action")

    def _recently_filtered(self, user: str) -> bool:
        now, who = time.time(), str(user).lower()
        return any(u == who and now - at < 30 for at, u in list(self._filtered))

    async def event_follow(self, payload) -> None:
        try:
            user, login = self._names(getattr(payload, "user", None))
            try:                                   # 1.18.0: keep the first follow date (a re-follow keeps the old one)
                uid = str(getattr(getattr(payload, "user", None), "id", "") or "")
                if uid and getattr(payload, "followed_at", None):
                    followdates.first_date(self.store, uid, payload.followed_at, login)
                    self._follow_cache.pop(uid, None)
            except Exception:
                log.exception("Follow date memory failed")
            await self._on_follow(user or "viewer", login)
        except Exception:
            log.exception("Follow handling failed")

    async def event_hype_train(self, payload) -> None:        # a Hype Train begins
        self._hype_level = 0
        await self._hype(payload)

    async def event_hype_train_progress(self, payload) -> None:
        await self._hype(payload)

    async def event_hype_train_end(self, payload) -> None:
        self._hype_level = 0

    async def _hype(self, payload) -> None:
        """Answers once per level, not on every contribution."""
        try:
            level = int(getattr(payload, "level", 0) or 0)
            if level <= self._hype_level:
                return
            self._hype_level = level
            await self._fire_event("hype_train", level, self.account["login"], "", {"level": level})
        except Exception:
            log.exception("Hype train handling failed")

    async def _on_cheer(self, payload) -> None:
        """Bits arrive inside the chat message itself (needs no extra permission)."""
        cheer = getattr(payload, "cheer", None)
        bits = int(getattr(cheer, "bits", 0) or 0) if cheer is not None else 0
        if bits <= 0:
            return
        user, login = self._names(getattr(payload, "chatter", None))
        await self._fire_event(
            "bits", bits, user or "viewer", login,
            {"bits": bits, "message": str(getattr(payload, "text", "") or ""), "total": self._add_total("bits", login, bits)},
            dedupe=str(getattr(payload, "id", "") or f"bits:{login}:{bits}"))
        if servermode.allows("points"):
            try:
                await points.cheer(self, bits, login, user or login, str(getattr(payload, "text", "") or ""))   # 1.22.1: a Timeout paid with Bits
            except Exception:
                log.exception("Channel points: a Bits timeout failed")

    # ---------- greetings ----------

    def _greet_sid(self) -> str:
        """1.22.1: which stream the greetings, welcomes, follow anniversaries and Falkorie streaks remember people for.
        It used to be Twitch's start time, which changes when the stream drops and comes back (even for a few seconds),
        so everyone was greeted again. Now it is the stream messages' stream: a stream that comes back within Events >
        Stream's "came back within" minutes is the same stream, also after the bot restarts."""
        sid = self._stream_id()
        if sid:
            return "s:" + str(sid)
        return self.live_since.isoformat() if self.live_since else ""

    def _maybe_greet(self, payload) -> None:
        """A person on the greetings list writes in chat while live: greet them once per stream, a few seconds later."""
        if not self.is_live or self.live_since is None:
            return
        chatter = payload.chatter
        login = (getattr(chatter, "name", None) or "").lower()
        if not login or self.store.get("settings").get("paused"):
            return
        g = self.store.get("greetings")
        messages = (greetings.messages_for(g, login)
                    or greetings.developer_messages(g, login, getattr(chatter, "id", None), self.owner_id,
                                                    (self.store.get("dev_greet") or {}).get("off") or ()))
        if not messages:
            return
        state, text = greetings.claim(self.store.get("greeted"), self._greet_sid(), login, messages)
        if text is None:
            return
        self.store.save("greeted", state)   # kept on disk, so restarting the bot can't greet twice in one stream
        task = asyncio.create_task(self._greet_later(login, chatter, text))
        self._greet_tasks.add(task)
        task.add_done_callback(self._greet_tasks.discard)

    REGULAR_BADGES = {"subscriber", "founder", "vip", "moderator", "lead_moderator", "artist-badge"}

    async def _really_new(self, payload) -> bool:
        """1.18.0: the app has never seen them write here, but are they really new? The app only remembers chatters since
        it started counting them, so a regular who hasn't written since then looks new. Not new: a sub, VIP or mod here,
        or someone who followed before this stream started (more than an hour before). Then no welcome: a normal greeting."""
        try:
            for b in getattr(payload, "badges", None) or []:
                if str(getattr(b, "set_id", "") or "") in self.REGULAR_BADGES:
                    return False
            if not self.is_live or self.live_since is None:
                return True
            when = await self._followed_at(str(getattr(payload.chatter, "id", "")))
            if when and when.timestamp() < min(self.live_since.timestamp(), time.time() - greetings.JUST_FOLLOWED):
                return False
        except Exception:
            log.exception("First-time chatter check failed")
        return True

    def _maybe_welcome(self, payload) -> bool:
        """1.18.0: someone wrote in this chat for the first time ever: a welcome a few seconds later (Greetings > First-time
        chatters, a tab on the Events page). Only while live, like greetings. True when a welcome is on its way (then no greeting this stream)."""
        if not self.is_live or self.live_since is None:
            return False
        chatter = payload.chatter
        login = (getattr(chatter, "name", None) or "").lower()
        g = self.store.get("greetings") or {}
        cfg = greetings.welcome_cfg(g, (self.store.get("ui") or {}).get("language", "en"))
        if not login or not cfg["enabled"] or not cfg["replies"]:
            return False
        if str(getattr(chatter, "id", "")) == str(self.owner_id or "") or login == str((self.account or {}).get("login") or "").lower():
            return False                                   # the streamer
        if not cfg["reply_bots"] and greetings.is_bot(login, getattr(chatter, "badges", None) or getattr(payload, "badges", None) or ()):
            return False
        if cfg["skip_commands"] and clean_chat(payload.text).startswith("!"):
            return False
        salam = greetings.says_salam(clean_chat(payload.text))
        state, _ = greetings.claim(self.store.get("greeted"), self._greet_sid(), login, ["(welcome)"])
        self.store.save("greeted", state)                  # no Greetings-list greeting for them this stream
        task = asyncio.create_task(self._welcome_later(login, chatter, cfg, salam))
        self._greet_tasks.add(task)
        task.add_done_callback(self._greet_tasks.discard)
        self._welcomes = getattr(self, "_welcomes", 0) + 1
        if not hasattr(self, "_welcomed"):
            self._welcomed = {}
        self._welcomed[login] = time.time()                 # (a Follow reply waiting for them isn't sent: see _on_follow)
        if len(self._welcomed) > 500:
            self._welcomed = {k: v for k, v in self._welcomed.items() if time.time() - v < 600}
        return True

    def _streak_first(self, login: str) -> bool:
        """1.18.0: the first Falkorie streak of this person this stream? Kept on this PC with the stream's start time
        (Twitch's), so closing and opening the app mid-stream remembers it; a new stream starts a new list. While you
        aren't live, a day counts as one stream. Only counted when the Falkorie streak reply is on."""
        ev = (self.store.get("events") or {}).get("falkorie_streak") or {}
        if not ev.get("enabled", True):
            return True
        session = self._greet_sid() if (self.is_live and self.live_since) else "day:" + datetime.now().date().isoformat()
        data = self.store.get("falkorie_streak_seen") or {}
        users = list(data.get("users") or []) if data.get("session") == session else []
        if login in users:
            return False
        users.append(login)
        self.store.save("falkorie_streak_seen", {"session": session, "users": users[-5000:]})
        return True

    FOLLOW_HOLD = 20          # seconds a follow reply waits while a First-time chatters welcome could thank them instead

    async def _on_follow(self, user: str, login: str) -> bool:
        """1.18.0: the Follow reply. While live with First-time chatters on (and a «just followed» reply in it), it waits a
        few seconds: if that person's first message comes in the meantime, their welcome already thanks them for the
        follow, so the Follow reply isn't sent too (still counted, and the pop-up still shows)."""
        cfg = greetings.welcome_cfg(self.store.get("greetings") or {}, (self.store.get("ui") or {}).get("language", "en"))
        hold = self.is_live and cfg["enabled"] and (cfg.get("follow_replies") or cfg.get("salam_follow_replies"))
        if not hold:
            await self._fire_event("follow", 0, user, login, dedupe=f"follow:{login}")
            return False

        async def later():
            try:
                await asyncio.sleep(self.FOLLOW_HOLD)
                w = getattr(self, "_welcomed", {}).get(str(login).lower(), 0)
                extra = {"_no_reply": True} if time.time() - w < self.FOLLOW_HOLD + 120 else None
                await self._fire_event("follow", 0, user, login, extra, dedupe=f"follow:{login}")
            except asyncio.CancelledError:
                raise
            except Exception:
                log.exception("Follow reply failed")
        self._side(later())
        return True

    MERGE = {"follow": (3, 20.0, 8.0), "welcome": (3, 30.0, 8.0)}     # (how many in a row get their own, within s, collect s)

    def _merge(self, kind: str, name: str) -> bool:
        """1.21.0 Chat safety: True = it's a flood, so this one goes into a combined message sent a few seconds later."""
        if not hasattr(self, "_mergers"):
            self._mergers = {}
        mg = self._mergers.get(kind)
        if mg is None:
            mg = self._mergers[kind] = sendgate.Merger(*self.MERGE[kind])
        if not mg.offer(name):
            return False
        if mg.start():
            self._side(self._merge_send(kind, mg))
        return True

    async def _merge_send(self, kind: str, mg) -> None:
        try:
            await asyncio.sleep(mg.hold)
            names = mg.take()
            lang = "ar" if (self.store.get("ui") or {}).get("language") == "ar" else "en"
            text = sendgate.combined(kind, names, lang)
            if not text:
                return
            sendgate.GATE.merged(self.owner_id, len(names))
            log.info("Chat safety: %d %s replies combined into one message", len(names), kind)
            await self._send(text, why="event:follow" if kind == "follow" else "greeting", user="")
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("Combined message failed")

    def _side(self, coro) -> None:
        """1.18.0: a small job for later (follow anniversary, a follow reply that waits), stopped when the bot closes."""
        if not hasattr(self, "_side_tasks"):
            self._side_tasks = set()
        task = asyncio.create_task(coro)
        self._side_tasks.add(task)
        task.add_done_callback(self._side_tasks.discard)

    def _maybe_anniversary(self, payload) -> None:
        """1.18.0: a follower's first message this stream, on their follow anniversary (or up to 6 days after it): the
        Follow anniversary event, once a year. One follow lookup per person per stream."""
        if not self.is_live or self.live_since is None:
            return
        ev = (self.store.get("events") or {}).get("follow_anniversary") or {}
        if not ev.get("enabled"):
            return
        chatter = payload.chatter
        uid, login = str(getattr(chatter, "id", "") or ""), (getattr(chatter, "name", None) or "").lower()
        if not uid or uid == str(self.owner_id or "") or getattr(chatter, "broadcaster", False) or greetings.is_bot(login):
            return
        stream = self._greet_sid()
        seen = getattr(self, "_anniv_checked", None)
        if seen is None or seen[0] != stream:
            seen = self._anniv_checked = (stream, set())
        if uid in seen[1]:
            return
        seen[1].add(uid)
        self._side(self._anniversary(chatter))

    async def _anniversary(self, chatter) -> None:
        try:
            uid = str(chatter.id)
            when = await self._followed_at(uid)
            now = datetime.now()
            years = followdates.anniversary(when, now.date())
            if years < 1 or followdates.celebrated(self.store, uid, now.year):
                return
            followdates.mark_celebrated(self.store, uid, now.year)
            await asyncio.sleep(2)
            await self._fire_event("follow_anniversary", years, chatter.display_name or chatter.name, chatter.name.lower(),
                                   {"years": years}, dedupe=f"anniv:{uid}:{now.year}")
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("Follow anniversary failed")

    async def _just_followed(self, chatter) -> bool:
        """1.18.0: did they follow during this stream (or in the last hour)? Asks Twitch; unknown = no."""
        try:
            when = await self._followed_at(str(getattr(chatter, "id", "")))
        except Exception:
            return False
        if not when:
            return False
        start = min(self.live_since.timestamp() if self.live_since else time.time(), time.time() - greetings.JUST_FOLLOWED)
        return when.timestamp() >= start

    async def _welcome_later(self, login, chatter, cfg, salam) -> None:
        """The welcome after the wait: the follow check happens then, so a follow in those seconds still counts."""
        try:
            await asyncio.sleep(cfg["delay"])
            followed = await self._just_followed(chatter)
            if followed and time.time() - getattr(self, "_follow_thanked", {}).get(login, 0) < greetings.JUST_FOLLOWED:
                followed = False        # 1.22.1: the Follow reply already thanked them: only the hello now, no second "thanks for the follow"
            text = greetings.pick_welcome(cfg, getattr(self, "_last_welcome", ""), salam=salam, followed=followed)
            self._last_welcome = text
            if text:
                await self._greet_later(login, chatter, text, delay=0, why="welcome")
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("Welcome failed")

    async def _greet_later(self, login, chatter, template, delay=None, why="greeting") -> None:
        try:
            await asyncio.sleep(greetings.GREETING_DELAY if delay is None else delay)
            g = self.store.get("greetings") or {}
            on = greetings.welcome_cfg(g).get("enabled") if why == "welcome" else g.get("enabled", True)
            if self.store.get("settings").get("paused") or not self.is_live or not on:
                self.store.save("greeted", greetings.release(self.store.get("greeted"), login))   # try again on their next message
                return
            user = chatter.display_name or chatter.name
            self._log_activity("greeting", login, user)
            ctx = self._ctx(user, "", counter_key=f"greet:{login}", chatter=chatter)
            if why == "welcome":
                if self._merge("welcome", user):
                    return              # 1.21.0: many first-time chatters at once (a raid): one combined welcome
                template = events.at_user(template, user, login)   # {user} tags them, like Events replies
            await self._send(await expand(template, ctx), why="greeting", user=user)
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("Greeting failed")

    # ---------- chat ----------

    # ---------- staying alive: a rejected login heals itself, and a chat that went silent reconnects ----------

    @staticmethod
    def _is_login_failure(exc) -> bool:
        """True when Twitch rejected the login (the chain of errors mentions an invalid token / refresh token / a 401)."""
        seen = 0
        while exc is not None and seen < 6:
            t = str(exc)
            if "scope" in t.lower():      # "Missing scope ...": a permission Twitch wants, not a dead login (a reconnect can't fix it)
                return False
            if "Invalid refresh token" in t or "Invalid OAuth token" in t or "status 401" in t:
                return True
            exc, seen = exc.__cause__ or exc.__context__, seen + 1
        return False

    def _login_trouble(self, exc) -> None:
        """The login the bot holds was rejected (usually: it was renewed elsewhere and this copy is now stale). Reconnect: the
        restart re-reads the saved login, which is the newest one; if that's dead too, the app asks to connect Twitch again."""
        if not self._is_login_failure(exc) or self.request_restart is None or time.time() - self._login_heal_at < 120:
            return
        self._login_heal_at = time.time()
        log.warning("Twitch rejected the bot's login: reconnecting with the saved login")
        self.request_restart("login")

    def _quiet_check(self) -> None:
        """Live, chat was active, and then nothing at all for 15 minutes: the chat connection probably died silently."""
        now = time.time()
        seen, last, hook = getattr(self, "_chat_seen", 0), getattr(self, "_chat_at", 0.0), getattr(self, "request_restart", None)
        if not getattr(self, "is_live", False) or seen < 5 or not last or now - last < 900 or hook is None:
            return
        self._quiet_restarts = [t for t in self._quiet_restarts if now - t < 3600]
        if len(self._quiet_restarts) >= 3:
            return
        verified = getattr(self, "chat_verified", None)
        if verified is not None and verified():
            self._chat_at = now              # Twitch confirmed the chat connection a moment ago: the chat is just quiet
            log.info("No chat messages for 15 minutes, but Twitch confirms the chat connection: no reconnect")
            return
        self._quiet_restarts.append(now)
        self._chat_at = now
        log.warning("No chat messages for 15 minutes while live: reconnecting the bot to be safe")
        self.request_restart("quiet")

    async def event_message(self, payload) -> None:
        self.last_chat = time.time()      # proof that chat is arriving (the watchdog quotes it when it has to reconnect)
        if not self._is_own_echo(payload):
            self._chat_at = self.last_chat; self._chat_seen += 1   # the quiet-chat check
        # Note: we do NOT ignore the streamer's own messages (the bot IS the
        # streamer's account), only the bot's own replies.
        if self._is_own_echo(payload):
            self._cb_add(payload, bot=True)            # 1.18.0: the Chat box (core/chatbox.py)
            return
        if onebot.QUIET:        # 1.22.0: the app on the PC answers this chat; the website bot only listens (no games, no counts twice)
            return
        try:            # 1.21.0: what the streamer (or someone on the bot account) types counts toward Twitch's limits too
            cid = str(getattr(payload.chatter, "id", "") or "")
            if cid and payload.source_broadcaster is None and cid in (str(self.owner_id), str(self.writer_id)):
                sendgate.GATE.note(cid, self.owner_id, payload.text or "")
        except Exception:
            log.exception("Chat safety: counting a typed message failed")
        if payload.source_broadcaster is not None:     # a message from a channel sharing this chat (Shared Chat)
            self._cb_add(payload, shared=True)
            if (self.store.get("moderation") or {}).get("shared_chat"):
                try:
                    await self._moderate(payload)
                except Exception:
                    log.exception("Moderation failed")
            return
        if (self.separate or self.sender is not None) and str(getattr(payload.chatter, "id", "")) == self.writer_id \
                and not self._bot_viewer():
            self._cb_add(payload, bot=True)
            return      # whatever the bot account writes is never treated as a command (1.20.0: unless "like a normal viewer" is on;
                        # its own replies were already caught above as the app's echo)
        try:            # 1.17.1: the Falkorie bot says someone reached a level or shows their streak: an Events reply
            f = events.falkorie(getattr(payload.chatter, "name", ""), clean_chat(payload.text))
            if f:
                key, who, n = f
                if key == "falkorie_streak" and not self._streak_first(who.lstrip("@").lower()):
                    return      # 1.18.0: one streak reply per person per stream (also after a restart)
                await self._fire_event(key, n, who.lstrip("@"), who.lstrip("@").lower(),
                                       {"level": n} if key == "falkorie_level" else {"streak": n}, dedupe=f"{key}:{who.lower()}:{n}")
        except Exception:
            log.exception("Falkorie reply failed")
        try:
            if await self._moderate(payload):
                return      # removed by a Moderation filter: nothing else answers it
        except Exception:
            log.exception("Moderation failed")
        if self._is_blocked(payload):
            self._cb_add(payload)                      # (the Chat box hides them unless you say otherwise)
            return
        self._log_chat(payload)
        first = self._count_chat(payload)              # 1.14.0: Stream stats (1.18.0: True = their first message here ever)
        self._count_viewer(payload)                    # 1.18.0: the Twitch panel's Messages
        first = first or str(getattr(payload, "message_type", "") or "") == "user_intro" or bool(getattr(payload, "_first", False))
        self._cb_add(payload, first=first)
        self._chat_lines += 1                          # 1.14.0: timers that wait for chat
        self._chat_times.append(time.time())           # 1.15.0: Nightbot-style chat lines (last 5 minutes)
        self._lines_last_5min(time.time())            # 1.18.0: old ones go now (offline or paused, the timers never trimmed it)
        if self.store.get("settings").get("paused"):   # paused from the dashboard: stay silent
            return
        try:
            if not first:
                self._maybe_anniversary(payload)               # 1.18.0: Follow anniversary
        except Exception:
            log.exception("Follow anniversary check failed")
        welcomed = False
        try:
            welcomed = bool(first and await self._really_new(payload) and self._maybe_welcome(payload))
            if not welcomed:                                   # 1.18.0: a first-time chatter's welcome replaces the greeting
                self._maybe_greet(payload)
        except Exception:
            log.exception("Greeting check failed")
        try:
            await self._on_cheer(payload)
        except Exception:
            log.exception("Bits handling failed")
        try:      # 1.22.2: Points games («صيد», «قنبلة»): before the mini games, so a wire's colour is never a mini game answer
            if await pointsgames.games_of(self).message(payload, clean_chat(payload.text), user_level(payload.chatter)):
                return
        except Exception:
            log.exception("Points game failed")
        try:
            if await self._game_message(payload):
                return          # a game command, or the winning answer: nothing else answers it
        except Exception:
            log.exception("Mini game failed")

        text = clean_chat(payload.text)
        chatter = payload.chatter
        user = chatter.display_name or chatter.name
        level = user_level(chatter)
        try:
            self._saw_chatter(chatter)
            if await self._pin_first(payload, text, user):
                return          # 1.13.0: this viewer was first: pinned
            if await giveaway.on_message(self.store, self, chatter.name, user, str(chatter.id), level, bool(chatter.subscriber), text):
                return          # 1.13.0: the winning guess of a random number giveaway
        except Exception:
            log.exception("Pin first message failed")

        try:      # 1.19.0: the Arena (Overlays > Arena): !spawn / !attack / !protect. The bot says nothing in chat for them (1.20.0: except !arena, the list of commands).
            acfg = arena.cfg_of(self.store)
            if acfg["on"]:
                arena.ARENA.seen(chatter.name)      # 1.19.0: writing anything keeps their soldier on the field
                col = getattr(chatter, "color", None)
                shade = chatbox.own_color(self.store, str(chatter.id)) or (str(getattr(col, "html", "") or "") if col is not None else "")
                said = arena.ARENA.command(acfg, text, chatter.name, user, shade, level)
                if said == "help":      # 1.20.0: !arena: the bot lists every Arena command in chat
                    lang = "ar" if (self.store.get("ui") or {}).get("language") == "ar" else "en"
                    await self._send(arena.Arena.help_text(acfg, lang), payload, why="arena:help")
                    return
                if said:
                    return
        except Exception:
            log.exception("Arena failed")

        # Built-in commands always start with "!"
        if text.startswith(manage.BUILTIN_PREFIX):
            settings = self.store.get("settings")
            hit = manage.builtin_of(text, settings, self.store.get("commands"))     # what was typed (!cmadd, or !addcom with Nightbot's names) -> addcom
            if hit:
                if hit[0] in (settings.get("disabled_builtins") or []):
                    return          # switched off in the dashboard (Commands > Built-in): stay silent
                await self._builtin(payload, hit[0], hit[1], user, level, manage.BUILTIN_PREFIX)
                return

        # Custom commands: the creator chose the exact name (any symbol or none, spaces allowed)
        found = manage.match_command(self.store.get("commands"), text)
        if found:
            if welcomed and not text.startswith("!"):
                return          # 1.18.0: «السلام عليكم» from a first-time chatter: the welcome answers it, not your own command too
            await self._custom(payload, found[0], found[1], user, level)
            return
        try:
            if await self._chat_color(payload, text, user, level):
                return          # 1.18.0: !color #hex (your own command with that name wins)
        except Exception:
            log.exception("!color failed")
        # 1.12.0: «app?» / «برنامج؟» -> the app's website (a built-in; your own command with that name wins)
        ask = APP_ASK.match(text)
        if ask and "app" not in (self.store.get("settings").get("disabled_builtins") or []) and not self._on_cooldown("builtin:app", 60):
            await self._send(self._bt(f"Chatbot app: {publiclist.SITE}"), payload, why="cmd:" + text)

    COLOR_RE = re.compile(r"^!colou?r(?:\s+(.*))?$", re.IGNORECASE)
    COLOR_TEXT = {
        "en": {"how": "@{u} type !color and a hex color code, like !color #00e5ff, to change your name color in the chat box 🎨",
               "done": "@{u} done! Your name color in the chat box is now {c} 🎨", "reset": "@{u} your chat box color is back to your Twitch color",
               "bad": "@{u} that's not a hex color code. Try one like !color #ff4d6d", "who_subs": "@{u} only subscribers, VIPs and mods can change their chat box color",
               "who_vips": "@{u} only VIPs and mods can change their chat box color",
               "done_o": "@{u} done! {n}'s name color in the chat box is now {c} 🎨", "reset_o": "@{u} {n}'s chat box color is back to their Twitch color",
               "mod_only": "@{u} only mods can change someone else's color", "no_user": "@{u} I can't find {n} on Twitch",
               "how_o": "@{u} type !color @name #00e5ff, or !color @name reset"},
        "ar": {"how": "@{u} اكتب !color وبعدها كود لون hex مثل !color #00e5ff عشان تغيّر لون اسمك في الشات بوكس 🎨",
               "done": "@{u} تم! لون اسمك في الشات بوكس صار {c} 🎨", "reset": "@{u} رجع لونك في الشات بوكس للون تويتش حقك",
               "bad": "@{u} هذا مو كود لون hex. جرّب مثل !color #ff4d6d", "who_subs": "@{u} تغيير اللون في الشات بوكس للمشتركين والـVIP والمشرفين بس",
               "who_vips": "@{u} تغيير اللون في الشات بوكس للـVIP والمشرفين بس",
               "done_o": "@{u} تم! لون {n} في الشات بوكس صار {c} 🎨", "reset_o": "@{u} رجع لون {n} في الشات بوكس للون تويتش حقه",
               "mod_only": "@{u} تغيير لون غيرك للمشرفين بس", "no_user": "@{u} ما لقيت {n} في تويتش",
               "how_o": "@{u} اكتب !color @fqpn_ #00e5ff أو !color @fqpn_ reset"}}
    RESET_WORDS = {"reset", "off", "remove", "default", "حذف", "مسح", "شيل", "رجع"}

    async def _chat_color(self, payload, text: str, user: str, level: int) -> bool:
        """1.18.0: «!color #00e5ff»: the viewer's name color in the Chat box overlay (Overlays > Chat box). «!color» alone
        says how; «!color reset» goes back to the Twitch color. Only while the Chat box's "Viewers' own colors" is on."""
        m = self.COLOR_RE.match(text or "")
        if not m:
            return False
        cfg = chatbox.cfg_of(self.store)
        if not cfg.get("own_colors"):
            return False
        chatter = payload.chatter
        uid, login = str(getattr(chatter, "id", "") or ""), str(getattr(chatter, "name", "") or "").lower()
        if not uid or self._on_cooldown(f"color:{uid}", 5):
            return True
        T = self.COLOR_TEXT["ar" if (self.store.get("ui") or {}).get("language") == "ar" else "en"]
        arg = (m.group(1) or "").strip()
        need = chatbox.COLOR_LEVEL.get(cfg.get("own_colors_who"), 0)
        first = arg.split()[0] if arg else ""
        if first.startswith("@") and len(first) > 1:
            msg = await self._color_other(first[1:], arg.split()[1:], level, T)
        elif level < need:
            msg = T["who_vips" if need >= 2 else "who_subs"]
        elif not arg:
            msg = T["how"]
        elif arg.split()[0].casefold() in self.RESET_WORDS:
            chatbox.set_color(self.store, uid, login, "")
            msg = T["reset"]
        else:
            c = chatbox.parse_hex(arg.split()[0])
            if c:
                chatbox.set_color(self.store, uid, login, c)
                msg = T["done"].replace("{c}", c)
            else:
                msg = T["bad"]
        await self._send(msg.replace("{u}", str(user)), payload, why="cmd:!color", user=str(user))
        return True

    async def _color_other(self, name: str, rest: list, level: int, T: dict) -> str:
        """1.18.0: a mod sets or resets someone else's chat box color: «!color @name #00e5ff» / «!color @name reset»."""
        login = name.strip().lower().lstrip("@")
        if level < 3:
            return T["mod_only"]
        if not re.fullmatch(r"[a-z0-9_]{1,25}", login):
            return T["no_user"].replace("{n}", name[:25])
        word = rest[0] if rest else ""
        if not word:
            return T["how_o"]
        reset = word.casefold() in self.RESET_WORDS
        c = "" if reset else chatbox.parse_hex(word)
        if not reset and not c:
            return T["bad"]
        uid, shown = await self._uid_of(login)
        if reset:
            chatbox.forget_login(self.store, login)          # (also when Twitch can't be asked right now)
            if uid:
                chatbox.set_color(self.store, uid, login, "")
            return T["reset_o"].replace("{n}", shown or login)
        if not uid:
            return T["no_user"].replace("{n}", login)
        chatbox.set_color(self.store, uid, login, c)
        return T["done_o"].replace("{n}", shown or login).replace("{c}", c)

    def _viewer_stat(self, login, kind: str, chatter=None, user: str = "") -> int:
        """1.18.0 $(watchtime) / $(messages): all-time seconds watched or messages (the viewer, or someone by name)."""
        vs = getattr(self, "vstats", None)
        if vs is None:
            return 0
        users = vs.data.get("users") or {}
        if login is None:
            e = users.get(str(getattr(chatter, "id", "") or ""))
            login = str(getattr(chatter, "name", "") or user or "").lower()
            if isinstance(e, dict):
                return int(e.get(kind) or 0)
        login = str(login or "").lower()
        for e in users.values():
            if isinstance(e, dict) and e.get("l") == login:
                return int(e.get(kind) or 0)
        return 0

    async def _uid_of(self, login: str):
        """(Twitch user ID, name) of a login: from the chat seen lately, the counted viewers, then Twitch (cached 1 hour)."""
        for it in reversed(list(chatbox.BUF.items)):
            if it.get("login") == login and it.get("uid"):
                return it["uid"], it.get("name") or login
        vs = getattr(self, "vstats", None)
        for k, e in ((vs.data.get("users") or {}).items() if vs is not None else []):
            if isinstance(e, dict) and e.get("l") == login and k.isdigit():
                return k, e.get("n") or login
        key = "uid:" + login
        hit = self._acct_cache.get(key)
        if hit and time.time() < hit[0]:
            return hit[1], (hit[2] if len(hit) > 2 else login)
        try:
            users = await self.fetch_users(logins=[login])
        except Exception:
            return "", login
        uid = str(users[0].id) if users else ""
        if len(self._acct_cache) > 500:
            self._acct_cache.clear()
        shown = (getattr(users[0], "display_name", None) or login) if users else login
        self._acct_cache[key] = (time.time() + 3600, uid, shown)
        return uid, shown

    async def _wins_hit(self, wins: dict, other: str):
        """1.22.1: the saved wins of the person typed after «!wins @» (the wins are saved by Twitch ID, with the DISPLAY name):
        found by the display name (an Arabic one too) or, if there is none, by the Twitch name: «!wins @shouq» for «شوق»."""
        key = other.casefold()
        hit = next(((k, v) for k, v in wins.items() if isinstance(v, dict) and str(v.get("name", "")).casefold() == key), None)
        if hit or not re.fullmatch(r"[A-Za-z0-9_]{1,25}", other):
            return hit
        uid, _ = await self._uid_of(other.lower())
        v = wins.get(uid) if uid else None
        return (uid, v) if isinstance(v, dict) else None

    @staticmethod
    def _who(user: str, level: int) -> str:
        """1.16.0: how a chat change is signed on the page: "sami (mod)", "fqpn_ (streamer)"."""
        return f"{user} ({'streamer' if level >= 4 else 'mod' if level >= 3 else 'chat'})"

    async def _chat_reset(self, payload, owner, cmd, rest, user, level) -> bool:
        # 1.22.1: a viewer who isn't allowed to reset gets nothing ("!deaths reset" used to count one more death)
        """1.16.0 (owner): "!deaths reset" from a mod puts the command's counters back to 0. False = not a reset (the
        command answers as usual: a viewer typing it, the switch off, or a command with no counter)."""
        if str(rest or "").strip().casefold() != "reset":
            return False
        st = self.store.get("settings") or {}
        if st.get("chat_reset", True) is False:
            return False
        need = 4 if st.get("chat_reset_who") == "broadcaster" else 3
        if level < need:
            return counters_mod.has_counter(cmd)
        names = counters_mod.reset_from_chat(self.store, owner, cmd, self._who(user, level))
        if not names:
            return False
        shown = [n if n != "#" else owner for n in names]
        self._log_activity("manage", f"Counter reset: {', '.join(shown)} ({owner} reset)", user)
        await self._send(self._bt(f"{', '.join(shown)} {'is' if len(shown) == 1 else 'are'} back to 0"), payload)
        return True

    async def _custom(self, payload, owner, rest, user, level) -> None:
        cmd = self.store.get("commands").get(owner)
        if not cmd or not cmd.get("enabled", True):
            return
        try:
            if await self._chat_reset(payload, owner, cmd, rest, user, level):
                return      # (before the cooldown and the command's own user level: a mod's reset always works)
        except Exception:
            log.exception("Counter reset from chat failed")
        if level < PERMISSION_LEVELS.get(manage.effective_permission(cmd), 0):
            return          # (a shortcut always needs a moderator or the broadcaster)
        if self._on_cooldown(f"cmd:{owner}", cmd.get("cooldown", 0)):
            return
        action = cmd.get("action", "text")
        if action == pinfirst.ACTION:
            return          # answered by its trigger words (Pin first message), never as a command
        if action in ("game", "title"):
            self._log_activity("command", owner, user)
            value = cmd["response"]
            if "$(" in value:      # e.g. !g with "$(query)": "!g Valorant" changes the game to what was typed
                value = (await expand(value, self._ctx(user, rest, chatter=payload.chatter))).strip()
            if not value:          # "!g" with nothing after it: say the current game / title instead
                await self._send(f"Game: {await self._game()}" if action == "game" else f"Title: {await self._title()}", payload)
                return
            await (self._set_game if action == "game" else self._set_title)(value, payload)
            return
        reply = bool(cmd.get("reply"))       # 1.13.0: "Reply to the sender"
        if uses_variable(cmd["response"], "uptime") and not self.live_since:
            await self._send(f"{self.account['login']} is offline right now.", payload, reply=reply)
            return
        self._log_activity("command", owner, user)
        ctx = self._ctx(user, rest, counter_key=f"cmd:{owner}", chatter=payload.chatter)
        text = await expand(cmd["response"], ctx)
        if is_echoed_command(cmd["response"], text):
            log.info("%s: not sent, what the viewer typed would be a command (%s)", owner, text[:40])
            return      # 1.18.0: «قول !ban x» with $(query): the bot never says a command for someone (other bots, Twitch's /)
        await self._send(text, payload, reply=reply)

    # ---------- built-in commands ----------

    async def _builtin(self, payload, name, rest, user, level, prefix) -> None:
        is_mod = level >= 3

        if name in SHORTCUTS:
            if is_mod:
                await self._manage(payload, SHORTCUTS[name], rest, user, level, prefix)
            return

        if name == "commands":
            sub, _, args = rest.partition(" ")
            action = MANAGE_ACTIONS.get(sub.lower())
            if action:
                if is_mod:
                    await self._manage(payload, action, args, user, level, prefix)
                return
            if self._on_cooldown("builtin:commands", 10):
                return
            st = self.store.get("settings")
            login = str((getattr(self, "account", None) or {}).get("login") or "").lower()
            if st.get("public_list") and publiclist.SITE and login:      # 1.14.0: the public command list's link
                await self._send(self._bt(f"Commands: {publiclist.SITE.rstrip('/')}/{login}"), payload)
                return
            url = (st.get("commands_url") or "").strip()
            if url:
                await self._send(self._bt(f"Commands: {url}"), payload)
                return
            visible = [
                n for n, c in self.store.get("commands").items()
                if c.get("enabled", True) and level >= PERMISSION_LEVELS.get(manage.effective_permission(c), 0)
            ]
            await self._send(self._bt("Commands: " + (", ".join(visible) if visible else "none yet")), payload)
            return

        if name == "title":
            if rest and is_mod:
                await self._set_title(rest, payload)
            elif not rest and not self._on_cooldown("builtin:title", 5):
                await self._send(self._bt(f"Title: {await self._title()}"), payload)
            return

        if name == "game":
            if rest and is_mod:
                await self._set_game(rest, payload)
            elif not rest and not self._on_cooldown("builtin:game", 5):
                await self._send(self._bt(f"Game: {await self._game()}"), payload)
            return

        if name == "firstagain":           # 1.22.2: Pin first message: the first one cheated (the same as the page's "Give another chance")
            if is_mod:
                await self._first_again_cmd(payload, user)
            return

    # ---------- changing the game and title (the built-ins and the shortcut commands) ----------

    async def _set_title(self, text: str, payload) -> None:
        text = " ".join(text.split())[:140]
        try:
            await self.create_partialuser(self.owner_id).modify_channel(title=text)
            self._chan_ts = 0
            await self._send(self._bt(f"Title updated to: {text}"), payload)
        except Exception:
            log.exception("Title change failed")
            await self._send(self._bt("Couldn't change the title. Reconnect Twitch to grant the new permission."), payload)

    async def _set_game(self, query: str, payload) -> None:
        query = " ".join(query.split())[:100]
        try:
            game = await self._find_game(query)
            if game is None:
                await self._send(self._bt(f"Couldn't find a game called '{query}' on Twitch."), payload)
                return
            await self.create_partialuser(self.owner_id).modify_channel(game_id=game[0])
            self._chan_ts = 0
            await self._send(self._bt(f"Game updated to: {game[1]}"), payload)
        except Exception:
            log.exception("Game change failed")
            await self._send(self._bt("Couldn't change the game. Reconnect Twitch to grant the new permission."), payload)

    async def radar_category(self, name: str) -> dict:
        """1.20.0 Game Radar: the Twitch category becomes this game. Says nothing in chat.
        {"ok": True, "name": Twitch's name} or {"ok": False, "why": "notfound" | "reconnect"}."""
        game = await self._find_game(" ".join(str(name or "").split())[:100])
        if game is None:
            return {"ok": False, "why": "notfound"}
        try:
            await self.create_partialuser(self.owner_id).modify_channel(game_id=game[0])
        except Exception:
            log.exception("Game Radar: category change failed")
            return {"ok": False, "why": "reconnect"}
        self._chan_ts = 0
        log.info("Game Radar: Twitch category is now %s", game[1])
        return {"ok": True, "name": game[1]}

    async def _find_game(self, query: str):
        """(id, name) of the game people mean, or None. The exact name first (any capitals); otherwise Twitch's own search,
        preferring a name that only differs in spaces and punctuation, then Twitch's best match: "pubg" -> PUBG: BATTLEGROUNDS."""
        q = gamesearch.query_for(query)                # 1.14.0: gta, جاتا, valo, ماين, سوالف… -> the full name
        games = await self.fetch_games(names=[q], token_for=self.owner_id)
        if games:
            return str(games[0].id), games[0].name
        top = await self._top_games()
        found = await self._search_games(q)
        if not found:                                     # Twitch refused or can't be reached: "not found", never a guess
            return None
        g = gamesearch.best(q, found, top)                # the closest name, preferring what's popular on Twitch now
        return (g["id"], g["name"]) if g else None

    async def _top_games(self) -> list:
        """Twitch's 100 most watched games right now (kept 15 minutes). [] if Twitch can't be reached."""
        cache = getattr(self, "_top_cache", None)
        if cache and time.monotonic() - cache[0] < 900:
            return cache[1]
        token = (auth.load_token() or {}).get("access_token") or self.account.get("access_token")
        headers = {"Authorization": f"Bearer {token}", "Client-Id": auth.CLIENT_ID}
        out = []
        try:
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=10)) as s:
                async with s.get(TOP_GAMES_URL, params={"first": "100"}, headers=headers) as r:
                    if r.status == 200:
                        out = [{"id": str(g.get("id")), "name": str(g.get("name"))} for g in ((await r.json()) or {}).get("data", []) if g.get("id")]
        except (aiohttp.ClientError, asyncio.TimeoutError, OSError):
            log.warning("Top games could not be read")
        self._top_cache = (time.monotonic(), out)
        return out

    async def _search_games(self, query: str) -> list:
        """Twitch's Search Categories, asked directly (like the watchdog does). [] if it can't be reached."""
        token = (auth.load_token() or {}).get("access_token") or self.account.get("access_token")
        headers = {"Authorization": f"Bearer {token}", "Client-Id": auth.CLIENT_ID}
        try:
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=10)) as s:
                async with s.get(SEARCH_URL, params={"query": query, "first": "25"}, headers=headers) as r:
                    if r.status != 200:
                        log.warning("Game search answered %s", r.status)
                        return []
                    data = await r.json()
        except (aiohttp.ClientError, asyncio.TimeoutError, OSError):
            log.warning("Game search could not reach Twitch")
            return []
        return [{"id": str(g.get("id")), "name": str(g.get("name"))} for g in (data or {}).get("data", []) if g.get("id") and g.get("name")]

    # ---------- Mini games: «اسم، جماد، نبات، حيوان، بلاد» (letters) and «رتب» (scramble). One round at a time. ----------

    def _level_of(self, chatter) -> int:
        return 4 if chatter.broadcaster else 3 if chatter.moderator else 2 if chatter.vip else 1 if chatter.subscriber else 0

    def _game_cfg(self, key: str) -> dict:
        """A game's settings ("letters", "scramble", or "shared" = All games), with the defaults for anything missing."""
        games = self.store.get("games") or {}
        cfg = dict(minigames.defaults()[key], **(games.get(key) or {}))
        if key != "shared" and (games.get("shared") or {}).get("enabled", True) is False:
            cfg["enabled"] = False        # 1.14.0: All games switched off: none can start (each keeps its own setting)
        return cfg

    # ---------- 1.18.0: the Chat box overlay (core/chatbox.py) ----------

    _cb_on = True       # the Test chat's pretend bot switches it off (its messages never reach your stream)

    def _cb_add(self, payload, first: bool = False, bot: bool = False, shared: bool = False) -> None:
        """One chat message into the Chat box's list (what is shown is decided by its settings, when it is drawn)."""
        if not self._cb_on:
            return
        try:
            ch = payload.chatter
            login = str(getattr(ch, "name", "") or "").lower()
            col = getattr(payload, "colour", None)
            color = str(getattr(col, "html", "") or "") if col is not None else ""
            badges, tb = [], []
            for b in getattr(payload, "badges", None) or []:
                sid = str(getattr(b, "set_id", "") or "")
                k = chatbox.BADGE_OF.get(sid)
                if k and k not in badges:
                    badges.append(k)
                if sid:
                    tb.append(f"{sid}/{getattr(b, 'id', '') or '1'}")         # the real Twitch badge picture
            reply_to, parts = "", chatbox.parts_of(payload)
            rep = getattr(payload, "reply", None)
            if rep is not None:
                pu = getattr(rep, "parent_user", None)
                reply_to = str(getattr(pu, "display_name", None) or getattr(pu, "name", "") or "")
                if parts and parts[0][0] == "m":          # Twitch puts «@name» in front of a reply: the reply line says it
                    parts = parts[1:]
                    if parts and parts[0][0] == "t":
                        parts[0] = ["t", parts[0][1].lstrip()]
            text = str(getattr(payload, "text", "") or "")
            own = str((self.account or {}).get("login") or "").lower()
            mention = bool(own) and login != own and re.search(r"(?<![\w])@?" + re.escape(own) + r"(?![\w])", text.lower()) is not None
            chatbox.BUF.add(mid=getattr(payload, "id", ""), login=login, name=getattr(ch, "display_name", None) or login,
                            uid=str(getattr(ch, "id", "") or ""), color=color, badges=badges, parts=parts, text=text,
                            first=first, shared=shared, reply_to=reply_to, bot=bot, mention=mention, tb=tb)
            if not bot and login and login not in chatbox.BUF.avatars and chatbox.cfg_of(self.store).get("pics"):
                chatbox.BUF.avatars[login] = ""                # asked for once
                self._side(self._cb_avatar(login))
        except Exception:
            log.exception("Chat box: couldn't add a message")

    async def _cb_badges(self) -> None:
        """The pictures of Twitch's badges (the global ones, then your channel's own sub and bits badges over them)."""
        out = {}
        for got in (await self.fetch_badges(), await self.create_partialuser(self.owner_id).fetch_badges()):
            for b in got or []:
                for v in getattr(b, "versions", None) or []:
                    url = str(getattr(v, "image_url_4x", "") or getattr(v, "image_url_2x", "") or getattr(v, "image_url_1x", "") or "")
                    if url.startswith("https://"):
                        out[f"{b.set_id}/{v.id}"] = url
        if out:
            chatbox.BADGES.clear()
            chatbox.BADGES.update(out)
            chatbox.BUF._touch()

    async def _cb_avatar(self, login: str) -> None:
        chatbox.BUF.set_avatar(login, await self.avatar_of(login))

    async def _cb_emotes_loop(self) -> None:
        """The channel's 7TV, BTTV and FFZ emotes for the Chat box: now, then every hour."""
        while True:
            try:
                await self._cb_badges()
            except asyncio.CancelledError:
                raise
            except Exception:
                log.exception("Chat box: badges")
            try:
                await chatbox.load_emotes(str(self.owner_id))
            except asyncio.CancelledError:
                raise
            except Exception:
                log.exception("Chat box: emotes")
            await asyncio.sleep(3600)

    async def event_message_delete(self, payload) -> None:
        chatbox.BUF.delete(getattr(payload, "message_id", ""))

    async def event_chat_clear_user(self, payload) -> None:
        chatbox.BUF.clear_user(getattr(getattr(payload, "user", None), "name", ""))

    async def event_chat_clear(self, payload) -> None:
        chatbox.BUF.clear_all()

    async def avatar_of(self, login: str) -> str:
        """1.17.0 (the First in chat overlay): a viewer's Twitch profile picture URL ("" if none). Cached 1 hour."""
        key = "av:" + str(login or "").lower()
        hit = self._acct_cache.get(key)
        if hit and time.time() < hit[0]:
            return hit[1]
        url = ""
        try:
            users = await self.fetch_users(logins=[key[3:]])
            pic = getattr(users[0], "profile_image", None) if users else None
            url = str(getattr(pic, "url", pic) or "") if pic else ""
        except Exception:
            log.exception("Overlay: the profile picture of %s", login)
        url = url if url.startswith("https://") else ""
        if len(self._acct_cache) > 500:
            self._acct_cache.clear()
        self._acct_cache[key] = (time.time() + 3600, url)
        return url

    def _stream_id(self):
        """Which stream this is (the stream messages' session: a short drop or an app restart is still the same stream)."""
        session = getattr(self, "session", None)
        return (getattr(session, "s", None) or {}).get("stream_id")

    def _rounds_used(self) -> int:
        st = self.store.get("game_rounds") or {}
        return int(st.get("rounds") or 0) if st.get("stream") == self._stream_id() else 0      # a new stream: refilled

    def _count_round(self) -> None:
        sid = self._stream_id()
        st = dict(self.store.get("game_rounds") or {})
        n = int(st.get("rounds") or 0) + 1 if st.get("stream") == sid else 1
        self.store.save("game_rounds", dict(st, stream=sid, rounds=n))

    def _round_ended(self) -> None:
        """A round just ended (won or time's up): the cooldown counts from now. Saved, so a reconnect keeps it."""
        self._last_round_end = time.time()
        self.store.save("game_rounds", dict(self.store.get("game_rounds") or {}, ended_at=self._last_round_end))

    def _round_block(self, shared=None):
        """Why a new round can't start now: ("limit", rounds) | ("cooldown", seconds left) | None. Settings: All games."""
        sh = shared if shared is not None else self._game_cfg("shared")
        limit, cool = int(sh.get("rounds_per_stream") or 0), int(sh.get("cooldown_seconds") or 0)
        if limit and self._rounds_used() >= limit:
            return "limit", limit
        ended = float((self.store.get("game_rounds") or {}).get("ended_at") or 0)
        left = cool - (time.time() - ended) if ended else 0
        if cool and left > 0:
            return "cooldown", left
        return None

    @staticmethod
    def _wait_text(seconds: float) -> str:
        s = max(1, int(seconds + 0.999))
        return f"{s} ثانية" if s < 60 else f"{s // 60}:{s % 60:02d} دقيقة"

    def game_limits(self) -> dict:
        """For the page (All games): rounds used this stream, the limit, and the cooldown still to wait."""
        sh = self._game_cfg("shared")
        block = self._round_block(sh)
        return {"used": self._rounds_used(), "limit": int(sh.get("rounds_per_stream") or 0),
                "wait": round(block[1]) if block and block[0] == "cooldown" else 0}

    async def _game_message(self, payload) -> bool:
        cfgs = {k: self._game_cfg(k) for k in minigames.GAME_KEYS}
        if not any(c.get("enabled") for c in cfgs.values()):
            return False
        lc, sh = cfgs["letters"], self._game_cfg("shared")      # !فوز and !الأوائل: All games (any of their names)
        text = (payload.text or "").strip()
        first, _, arg = text.partition(" ")
        key = minigames.cmd_key(first)
        ch = payload.chatter
        user, uid, level = ch.display_name or ch.name, str(ch.id), self._level_of(ch)
        picked = None
        if key in minigames.aliases(sh.get("list_cmd")):        # 1.15.0 «العاب؟»: the commands of the games that are on
            if not self._on_cooldown("game:list", 15):
                names = [minigames.aliases(c.get("start_cmd"))[0] for g, c in cfgs.items() if c.get("enabled") and minigames.aliases(c.get("start_cmd"))]
                await self._send("🎮 الألعاب: " + " | ".join(names), payload, why="game")
            return True
        if key in minigames.aliases(sh.get("stop_cmd") or ["وقف", "!وقف", "!stop"]):    # 1.22.2: stop rounds in a row
            sr = getattr(self, "_series", None)
            if sr and (level >= 2 or uid == sr.get("by")):     # mods, the broadcaster, or who started them
                await self._series_finish(stopped=user)
                return True
            return False
        is_random = key in minigames.aliases(sh.get("random_cmd"))
        if is_random:     # 1.14.0 «لعبه؟»: a random game among those this viewer may start
            can = [g for g, c in cfgs.items() if c.get("enabled") and level >= PERMISSION_LEVELS.get(c.get("who_starts", "everyone"), 3)]
            if not can:
                return True
            picked = random.choice(can)
        for game, cfg in cfgs.items():
            if (game == picked) or (picked is None and cfg.get("enabled") and key in minigames.aliases(cfg.get("start_cmd"))):
                if level >= PERMISSION_LEVELS.get(cfg.get("who_starts", "everyone"), 3):
                    block = None if level >= 4 else self._round_block(sh)     # the broadcaster can always start one
                    if (self.round and not self.round.over) or getattr(self, "_series", None):
                        if not self._on_cooldown("game:busy", 10):
                            await self._send("في جولة شغالة الحين! ⏳", payload, why="game")
                    elif block and block[0] == "limit":
                        if not self._on_cooldown("game:limit", 30):
                            await self._send(f"🚫 خلصت جولات هالبث ({block[1]}/{block[1]}). ترجع الجولات مع البث الجاي!", payload, why="game")
                    elif block:
                        if not self._on_cooldown("game:cool", 10):
                            await self._send(f"⏳ الجولة الجاية بعد {self._wait_text(block[1])}", payload, why="game")
                    else:
                        n = minigames.series_count(arg)        # 1.22.2: «حروف؟ 10» = 10 rounds in a row
                        if n > 1:
                            self._series = {"total": n, "done": 0, "game": None if is_random else game, "level": level,
                                            "by": uid, "by_name": user, "wins": {}, "task": None}
                            await self._series_round()
                        else:
                            await self._game_start(game, cfg)
                return True
        if key in minigames.aliases(sh.get("wins_cmd")):
            if not self._on_cooldown(f"game:wins:{uid}", 5):
                wins = self.store.get("game_wins") or {}
                other = arg.strip().split()[0].lstrip("@").strip() if arg.strip() else ""
                if other and other.casefold() != str(user).casefold():     # 1.14.0: !wins @name: someone else's wins
                    hit = await self._wins_hit(wins, other)       # 1.22.1: by display name or by Twitch name
                    if not hit or not minigames.wins_of(hit[1]):
                        await self._send(f"‏{other} ما عنده فوز بعد.", payload, why="game")
                    else:
                        n = minigames.wins_of(hit[1])      # 1.18.0: just the total (no week / month / per game)
                        await self._send(f"🏆 ‏{hit[1].get('name')} عنده {minigames.ar_wins(n)}", payload, why="game")
                    return True
                e = wins.get(uid) or {}
                n = minigames.wins_of(e)                   # 1.18.0: just the total (no week / month / per game)
                await self._send((f"‏@{user} عندك {minigames.ar_wins(n)} 🏆")
                                 if n else f"‏@{user} ما عندك فوز بعد، جرّب في الجولة الجاية!", payload, why="game")
            return True
        if key in minigames.aliases(sh.get("top_cmd")):
            words = arg.split()            # 1.15.0: «!الأوائل أسبوع» / «شهر» (and a game: «!الأوائل رتب شهر»)
            period = next((minigames.period_named(w) for w in words if minigames.period_named(w)), None)
            rest = " ".join(w for w in words if not minigames.period_named(w))
            game = minigames.game_named(rest) if rest.strip() else None
            st = self.store.get("settings") or {}
            login = str((self.account or {}).get("login") or "").lower()
            if st.get("public_list") and st.get("public_leaderboard", True) is not False and publiclist.SITE and login:
                if not self._on_cooldown("game:top:link", 10):     # 1.14.0: the leaderboard page (every game, the top 10 of each)
                    await self._send(f"🏆 لوحة الأوائل: {publiclist.SITE.rstrip('/')}/{login}/leaderboard" + (f"?p={period}" if period else ""), payload, why="game")
                return True
            if not self._on_cooldown(f"game:top:{game or 'all'}:{period or 'all'}", 10):
                best = minigames.top(self.store.get("game_wins") or {}, 5, game, period)
                when = {"week": " هالأسبوع", "month": " هالشهر"}.get(period, "")
                head = f"🏆 الأوائل{when} في {minigames.GAME_NAMES[game]}: " if game else f"🏆 الأوائل{when}: "
                await self._send(head + " | ".join(f"{i}. {n} ({w})" for i, (n, w) in enumerate(best, 1)) if best else "ما في فائزين بعد.", payload, why="game")
            return True
        r = self.round
        ladder_on = bool(r and getattr(r, "key", "") == "ladder" and not r.over)
        if key in minigames.aliases(lc.get("approve_cmd")) and (lc.get("enabled") or ladder_on):
            if level >= 3 and ladder_on:             # 1.22.0 «سلم»: a mod says the words are real after all
                who = arg.strip().lstrip("@").lower()
                pick = next((p for p in reversed(r.pending) if not who or p[1].lower() == who), None)
                if pick is None:
                    await self._send("ما في كلمات تنتظر الموافقة.", payload, why="game")
                else:
                    await self._game_win(pick[0], pick[1], "، ".join(x for x in pick[2].split() if x)[:80])
                return True
            if level >= 3 and r and getattr(r, "key", "letters") == "letters" and not r.over:
                who = arg.strip().lstrip("@").lower()
                pick = next((p for p in reversed(r.pending) if not who or p[1].lower() == who), None)
                if pick is None:
                    await self._send("ما في كلمة تنتظر الموافقة.", payload, why="game")
                else:
                    games = self.store.get("games")
                    words = games["letters"].setdefault("words", {}).setdefault(r.cat, [])
                    if minigames.norm(pick[2]) not in {minigames.norm(w) for w in words}:
                        words.append(pick[2])
                        self.store.save("games", games)       # the approved word joins the list for next time
                    await self._game_win(pick[0], pick[1], pick[2])
            return True
        if r is None or r.over or text.startswith("!") or not cfgs.get(getattr(r, "key", "letters"), {}).get("enabled"):
            return False
        if self._cb_on and len(text.split()) <= 6:        # 1.18.0: the Chat box folds the round's answers into one line
            chatbox.BUF.guess(getattr(payload, "id", ""), id(r), minigames.GAME_NAMES.get(getattr(r, "key", "letters"), ""))
        if getattr(r, "key", "letters") == "scramble":
            if r.check(text) == "win":
                await self._game_win(uid, user, r.word)
                return True
            return False
        if getattr(r, "key", "letters") in minigames.QUICK_GAMES:       # 1.14.0
            if r.check(text, uid) == "win":
                await self._game_win(uid, user, getattr(r, "win_text", "") or r.answer)
                return True
            if getattr(r, "near", None):              # 1.22.0 «سلم»: words the list doesn't know; a mod can !صح it
                r.pending = (r.pending + [(uid, user, text)])[-20:]
            return False
        verdict = r.check(text, (lc.get("words") or {}).get(r.cat, []))
        if verdict == "win":
            await self._game_win(uid, user, text)
            return True
        if verdict == "unknown":
            r.pending = [p for p in r.pending if p[0] != uid][-9:] + [(uid, user, text)]
        return False

    # ---------- 1.22.2: rounds in a row («حروف؟ 10», «لعبه؟ 5») ----------

    async def _series_round(self) -> None:
        """Starts the next round of the rounds in a row (a random game each time for «لعبه؟»)."""
        sr = getattr(self, "_series", None)
        if not sr:
            return
        sh = self._game_cfg("shared")
        limit = int(sh.get("rounds_per_stream") or 0)
        if limit and self._rounds_used() >= limit and sr["level"] < 4:
            await self._series_finish(limit=limit)
            return
        game = sr["game"]
        if game is None:
            can = [g for g in minigames.GAME_KEYS if self._game_cfg(g).get("enabled") and sr["level"] >= PERMISSION_LEVELS.get(self._game_cfg(g).get("who_starts", "everyone"), 3)]
            if not can:
                await self._series_finish()
                return
            last = sr.get("last")
            game = random.choice([g for g in can if g != last] or can)      # not the same game twice in a row
        cfg = self._game_cfg(game)
        if not cfg.get("enabled"):
            await self._series_finish()
            return
        sr["done"] += 1
        sr["last"] = game
        await self._game_start(game, cfg, prefix=f"[{sr['done']}/{sr['total']}] ")

    def _series_after_round(self, winner=None) -> None:
        """A round of the rounds in a row ended (won or time's up): the next one in series_gap seconds, or the summary."""
        sr = getattr(self, "_series", None)
        if not sr:
            return
        if winner:
            uid, name = winner
            w = sr["wins"].setdefault(uid, [name, 0])
            w[1] += 1
        gap = int(self._game_cfg("shared").get("series_gap", 3) or 0)

        async def go():
            await asyncio.sleep(gap + 0.4)          # (after the round's own "won" / "time's up" line)
            if getattr(self, "_series", None) is not sr:
                return
            if sr["done"] >= sr["total"]:
                await self._series_finish()
            else:
                await self._series_round()
        sr["task"] = asyncio.create_task(go())

    async def _series_finish(self, stopped=None, limit=0) -> None:
        """The end of the rounds in a row: the summary (who won the most), also when stopped early with «وقف»."""
        sr = getattr(self, "_series", None)
        if not sr:
            return
        self._series = None
        t = sr.get("task")
        if t and not t.done() and t is not asyncio.current_task():
            t.cancel()
        r = self.round
        if stopped and r is not None and not r.done:            # «وقف» also ends the round in progress
            r.done = True
            self._round_ended()
            if self._round_task:
                self._round_task.cancel()
        played = sr["done"]
        top = sorted(sr["wins"].values(), key=lambda x: -x[1])[:3]
        who = "، ".join(f"‏@{n} ({c})" for n, c in top)
        if stopped:
            head = f"⏹️ ‏@{stopped} وقف الجولات بعد {played} من {sr['total']}."
        elif limit:
            head = f"🚫 خلصت جولات هالبث ({limit}/{limit}) بعد {played} من {sr['total']}."
        else:
            head = f"🏁 خلصت الـ{sr['total']} جولات!"
        tail = f" الأكثر فوزاً: {who}" if who else " ما أحد فاز بأي جولة."
        await self._send(self._game_ann(self._game_cfg("shared")) + head + tail, why="game")
        self._log_activity("game", f"series:{played}/{sr['total']}")

    async def _game_start(self, game="letters", cfg=None, prefix="") -> None:
        if isinstance(game, dict):          # older callers passed only the letters game's settings
            game, cfg = "letters", game
        cfg = cfg if cfg is not None else self._game_cfg(game)
        if game in minigames.QUICK_GAMES:              # 1.14.0: «ايموجي», «عكس», «احسب»
            recent = getattr(self, "_recent_quick", None)
            if recent is None:
                recent = self._recent_quick = deque(maxlen=40)
            if game == "capitals":                     # 1.21.0 «عواصم»: no country again until all of them were asked
                recent = getattr(self, "_recent_caps", None)
                if recent is None:
                    recent = self._recent_caps = deque(maxlen=200)
            self.round = r = minigames.new_quick(game, cfg, recent)
            recent.append(r.pair if game == "capitals" else getattr(r, "why", "") if game == "oddone" else r.prompt if game in ("emoji", "trivia", "riddle", "translate", "opposite") else r.answer)
            secs = int(r.ends - time.time() + 0.5)
            text = {"emoji": f"🧩 ايموجي: {r.prompt} — وش الكلمة؟ أول واحد يكتبها يفوز! ({secs} ثانية)",
                    "reverse": f"🔁 بالعكس: «{r.prompt}» — اكتبها صح! أول واحد يكتبها يفوز! ({secs} ثانية)",
                    "math": f"🧮 احسب: {r.prompt} — أول جواب صحيح يفوز! ({secs} ثانية)",
                    "ladder": f"🪜 تحدي السلم | أسرع واحد يكتب {getattr(r, 'count', 3)} كلمات تبدأ بحرف «{getattr(r, 'letter', '')}»! ({secs} ثانية)",
                    "trivia": f"❓ سؤال: {r.prompt} " + (f"| {' • '.join(getattr(r, 'choices', []))} " if getattr(r, "show_choices", True) else "") + f"— اكتب الجواب! ({secs} ثانية)",
                    "riddle": f"🧠 لغز: {r.prompt} — اكتب الجواب! ({secs} ثانية)",          # 1.15.0
                    "translate": f"🔤 ترجم {'للعربي' if getattr(r, 'to', 'ar') == 'ar' else 'للإنجليزي'}: «{r.prompt}» — أول واحد يكتبها يفوز! ({secs} ثانية)",
                    "opposite": f"🔄 ضد: «{r.prompt}» — أول واحد يكتب الضد يفوز! ({secs} ثانية)",
                    "capitals": (f"🏛️ عواصم: وش عاصمة «{r.prompt}»؟" if getattr(r, "to", "capital") == "capital" else f"🏛️ عواصم: «{r.prompt}» عاصمة أي دولة؟") + f" أول واحد يكتبها يفوز! ({secs} ثانية)",   # 1.21.0
                    "oddone": f"🕵️ الدخيل: {r.prompt} — وش الكلمة اللي ما تنتمي للباقي؟ أول واحد يكتبها يفوز! ({secs} ثانية)"}[game]
            await self._send(self._game_ann(cfg) + prefix + text, why="game")
            self._log_activity("game", f"start:{minigames.GAME_NAMES[game]}:{r.prompt}")
        elif game == "scramble":
            recent = getattr(self, "_recent_words", None)
            if recent is None:
                recent = self._recent_words = deque(maxlen=40)       # no word comes back until 40 others were played
            self.round = r = minigames.new_scramble(cfg, recent)
            recent.append(r.word)
            cat = f" — الفئة: {r.category}" if r.category and cfg.get("show_category", True) else ""      # 1.10.0: makes it easier
            await self._send(self._game_ann(cfg) + prefix + f"🔀 رتب الحروف: {minigames.tiles_text(r.tiles)}{cat} — أول واحد يكتب الكلمة يفوز! ({int(r.ends - time.time() + 0.5)} ثانية)", why="game")
            self._log_activity("game", f"start:رتب:{''.join(r.tiles)}")
        else:
            self.round = r = minigames.new_round(cfg)
            await self._send(self._game_ann(cfg) + prefix + f"🎲 الفئة: {r.cat} — بحرف: {r.letter}. أول واحد يكتب الإجابة الصحيحة يفوز! ({int(r.ends - time.time() + 0.5)} ثانية)", why="game")
            self._log_activity("game", f"start:{r.cat}:{r.letter}")
        self._auto_started()[game] = time.time()       # an automatic round of this game waits its full time again
        self._count_round()                             # counts toward "rounds per stream" (All games)
        self._round_task = asyncio.create_task(self._game_timeout(r))

    async def _game_timeout(self, r) -> None:
        game = getattr(r, "key", "letters")
        if game in minigames.QUICK_GAMES:              # 1.14.0
            if r.hint and self._game_cfg(game).get("hint", True):
                await asyncio.sleep(max(0.0, r.hint_at - time.time()))
                if self.round is r and not r.over and not r.hinted:
                    r.hinted = True
                    await self._send(r.hint, why="game")
            await asyncio.sleep(max(0.0, r.ends - time.time()))
            if self.round is r and not r.done:
                r.done = True
                self._round_ended()
                end = (f"⏰ انتهى الوقت! ما أحد كتب {getattr(r, 'count', 3)} كلمات بحرف «{getattr(r, 'letter', '')}»." if game == "ladder"
                       else f"⏰ انتهى الوقت! الجواب كان «{r.answer}»" + (f" (الباقي: {r.why})" if getattr(r, "why", "") else ""))
                await self._send(self._game_ann(self._game_cfg(game)) + end, why="game")
                self._series_after_round()           # 1.22.2
            return
        if game == "scramble" and self._game_cfg("scramble").get("hint", True):
            await asyncio.sleep(max(0.0, r.hint_at - time.time()))
            if self.round is r and not r.over and not r.hinted:      # halfway: the first letter
                r.hinted = True
                await self._send(f"💡 تلميح: الكلمة تبدأ بحرف «{r.word[0]}»", why="game")
        await asyncio.sleep(max(0.0, r.ends - time.time()))
        if self.round is r and not r.done:
            r.done = True
            self._round_ended()
            cfg = self._game_cfg(game)
            if game == "scramble":
                await self._send(self._game_ann(cfg) + f"⏰ انتهى الوقت! الكلمة كانت «{r.word}»", why="game")
                self._series_after_round()           # 1.22.2
                return
            ex = minigames.examples(r.cat, r.letter, (cfg.get("words") or {}).get(r.cat, []))
            await self._send(self._game_ann(cfg) + "⏰ انتهى الوقت! ما أحد فاز." + (f" أمثلة: {'، '.join(ex)}" if ex else ""), why="game")
            self._series_after_round()               # 1.22.2

    async def _game_win(self, uid, user, word) -> None:
        r = self.round
        if r is None or r.done:
            return
        r.done = True
        if self._cb_on:
            chatbox.BUF.won(id(r), user)                  # 1.18.0: the Chat box's folded line says who won
        self._round_ended()
        if self._round_task:
            self._round_task.cancel()
        game = getattr(r, "key", "letters")
        wins = self.store.get("game_wins") or {}
        n = minigames.add_win(wins, uid, user, game)
        self.store.save("game_wins", wins)
        self._recap(recap.win, "games", uid, user)          # 1.22.4
        cfg = self._game_cfg(game)
        tail = "أول فوز له 🥇" if n == 1 else f"هذا فوزه رقم {n}"
        if game in minigames.QUICK_GAMES:              # 1.14.0
            self._log_activity("game", f"win:{minigames.GAME_NAMES[game]}:{word}", user)
            won = f"🎉 ‏@{user} فاز بتحدي السلم: {word}! " if game == "ladder" else f"🎉 ‏@{user} جاوب صح «{word}»! "
            if getattr(r, "why", ""):                  # 1.15.0 «الدخيل»: what the other three have in common
                won += f"(الباقي: {r.why}) "
            await self._send(self._game_ann(cfg) + won + tail, why="game", user=user)
            self._series_after_round((str(uid), user))        # 1.22.2
            return
        if game == "scramble":
            self._log_activity("game", f"win:رتب:{word}", user)
            await self._send(self._game_ann(cfg) + f"🎉 ‏@{user} رتّب الكلمة «{word}»! " + tail, why="game", user=user)
            self._series_after_round((str(uid), user))        # 1.22.2
            return
        self._log_activity("game", f"win:{r.cat}:{word}", user)
        await self._send(self._game_ann(cfg) + f"🎉 ‏@{user} فاز بكلمة «{word}»! " + tail, why="game", user=user)
        self._series_after_round((str(uid), user))            # 1.22.2

    @staticmethod
    def _game_ann(cfg) -> str:
        """Rounds, winners and "time's up" are announcements (the highlighted box), unless switched off in the game's settings."""
        return "/announce " if cfg.get("announce", True) else ""

    def game_view(self):
        """The round in progress, for the page (the game card's live box), or None."""
        r = self.round
        if r is None or r.over:
            return None
        now = time.time()
        out = {"game": getattr(r, "key", "letters"), "left": max(0, round(r.ends - now, 1)), "seconds": getattr(r, "seconds", 0) or max(1, round(r.ends - now))}
        sr = getattr(self, "_series", None)
        if sr:
            out["series"] = [sr["done"], sr["total"]]        # 1.22.2: "round 3 of 10" on the page
        if out["game"] in minigames.QUICK_GAMES:      # 1.14.0: the challenge (and the hint once given)
            out["prompt"], out["hint"] = r.prompt, (r.hint if r.hinted else "")
            if out["game"] == "ladder":
                out["letter"], out["count"] = getattr(r, "letter", ""), getattr(r, "count", 3)
            if out["game"] in ("translate", "capitals"):
                out["to"] = getattr(r, "to", "ar")       # «ترجم»: which language; 1.21.0 «عواصم»: capital or country        # 1.15.0: which language to write it in
            if out["game"] in ("trivia", "oddone"):
                out["choices"] = list(getattr(r, "choices", [])) if getattr(r, "show_choices", True) else []     # (never which one is right; none on hard)
        elif out["game"] == "scramble":
            out["tiles"] = list(r.tiles)
            out["hint"] = r.word[0] if r.hinted else ""
            out["category"] = getattr(r, "category", "") if self._game_cfg("scramble").get("show_category", True) else ""
        else:
            out["cat"], out["letter"] = r.cat, r.letter
        return out

    def _game_auto(self) -> None:
        """Automatic rounds while live: each game every N minutes of its own (its settings; 0 = off), counted from that
        game's last round — or, 1.19.0, one random game every N minutes (All games), which then stands in for those. Never two rounds at once, and at least a minute after any round ended (no rounds back to back)."""
        if not getattr(self, "is_live", False) or self.store.get("settings").get("paused"):
            return
        if getattr(self, "_series", None):          # 1.22.2: rounds in a row are going on
            return
        if self.round is not None and not self.round.over:
            return
        now = time.time()
        if now - self._last_round_end < 60 and getattr(self, "_auto_last", None) is not None:
            return
        if self._round_block() is not None:             # the round limit or the cooldown (All games) applies here too
            return
        last = self._auto_started()
        # 1.19.0: «a random game every N minutes» (All games). While it is on, the games' own timers wait.
        rand = int(self._game_cfg("shared").get("auto_random_minutes") or 0)
        if rand:
            if now - max(last.values()) < rand * 60:
                return
            on = [g for g in minigames.GAME_KEYS if self._game_cfg(g).get("enabled")]
            prev = getattr(self, "_auto_prev", None)
            pool = [g for g in on if g != prev] or on            # never the same game twice in a row (unless it is the only one)
            if pool:
                game = random.choice(pool)
                self._auto_prev = game
                last[game] = now
                self._last_round_end = now
                asyncio.create_task(self._game_start(game, self._game_cfg(game)))
            return
        due = []
        for game in minigames.GAME_KEYS:
            cfg = self._game_cfg(game)
            every = int(cfg.get("auto_minutes") or 0)
            if cfg.get("enabled") and every and now - last[game] >= every * 60:
                due.append((last[game], game, cfg))
        if due:
            _, game, cfg = min(due, key=lambda d: d[0])      # the game that waited longest goes first
            self._last_round_end = now
            asyncio.create_task(self._game_start(game, cfg))

    def _auto_started(self) -> dict:
        """When each game last had a round (for automatic rounds). Starts at the app's start (or the last round's end)."""
        last = getattr(self, "_auto_last", None)
        if last is None:
            last = self._auto_last = {k: self._last_round_end for k in minigames.GAME_KEYS}
        return last

    async def _manage(self, payload, action, args, user, level, prefix) -> None:
        if action in ("add", "edit") and level < 4 and URLFETCH.search(args):
            await self._send(f"@{user} Only the broadcaster can use $(urlfetch) in a command.", payload)
            return
        work = copy.deepcopy(self.store.get("commands"))
        settings = self.store.get("settings")
        nb = manage.nightbot_on(settings)
        try:
            if action == "add":
                name = manage.add_command(work, args, prefix, nightbot=nb)
                msg = f"Command {name} added."
            elif action in ("edit", "options"):
                name = manage.edit_command(work, args, prefix, options_only=(action == "options"), nightbot=nb)
                msg = f"Command {name} updated."
            else:
                name, whole = manage.delete_command(work, args, prefix)
                msg = f"Command {name} deleted." if whole else f"Alias {name} removed."
                if whole:
                    counters = self.store.get("counters")
                    if counters.pop(f"cmd:{name}", None) is not None:
                        self.store.save("counters", counters)
            if action in ("add", "edit"):
                games = dict(minigames.command_names(self.store.get("games") or {}),
                             **{n: "points" for n in pointsgames.command_names(pointsgames.cfg_of(self.store))})
                mine = [name] + list((work.get(name) or {}).get("aliases", []))
                clash = next((n for n in mine if n in games), None)
                if clash:          # a mini game would answer first and the command would never work
                    raise CommandError(f"{clash} is a mini game command. Choose another name.")
        except CommandError as e:
            await self._send(f"@{user} " + manage.in_names(self._bt(str(e)), settings), payload)
            return
        self.store.save("commands", work, by=self._who(user, level))      # 1.16.0: "sami (mod)" in Command history
        self._log_activity("manage", msg, user)
        await self._send(self._bt(f"@{user} {msg}"), payload)

    # ---------- stream detection ----------

    async def _live_loop(self) -> None:
        while True:
            try:
                TwitchBot._quiet_check(self)        # (works for any bot object, also the tests' minimal ones)
                if hasattr(self, "_game_auto"):
                    self._game_auto()
                stream = None
                async for s in self.fetch_streams(user_ids=[self.owner_id], type="live"):
                    stream = s
                    break
                self.live_fail = 0
                self.cert_fail = 0
                was_live = self.is_live
                self.is_live = stream is not None
                self.viewers = int(getattr(stream, "viewer_count", 0) or 0) if stream is not None else 0
                self.live_since = stream.started_at if stream else None
                try:
                    await self.session.step(stream is not None, self._stream_info(stream))
                except Exception:
                    log.exception("Stream messages failed")
                if self.is_live and hasattr(self, "_recap"):       # 1.22.4: Overlays > Stream recap
                    self._recap(recap.tick, self.viewers, recap.session_seconds(self.session.s))
                try:
                    streamgames.tick(self.store, TwitchBot._stream_info(stream))   # 1.21.0: $(lastgame)
                except Exception:
                    log.exception("Last game: saving failed")
                if self.is_live and hasattr(self, "_first_window_check"):
                    self._first_window_check()          # 1.14.0: nobody first in the first minutes = the streak is broken
                try:
                    chatbox.colors_tick(self.store, self.is_live, was_live)   # 1.18.0: !color lasts one stream
                except Exception:
                    log.exception("Chat box colors: reset failed")
                try:
                    if points.roles_waiting(self.store) and hasattr(self, "_set_role"):
                        self._tasks.append(asyncio.create_task(points.remod_due(self)))   # 1.22.1: mods timed out get mod back
                    gone = points.vip_tick(self.store, self.is_live, was_live)   # 1.21.0: VIP for the stream ends 30 min after it
                    if gone and hasattr(self, "_set_role"):
                        self._tasks.append(asyncio.create_task(points.take_back_vips(self, gone)))
                except Exception:
                    log.exception("Channel points: taking VIPs back failed")
                if self.is_live and not was_live:
                    log.info("Stream went LIVE - bot active")
                    sendgate.GATE.reset(self.owner_id)     # 1.21.0: Chat safety counts start again each stream
                elif was_live and not self.is_live:
                    log.info("Stream went offline - bot waiting")
            except asyncio.CancelledError:
                raise
            except Exception:
                self.live_fail += 1
                from . import netfix
                self.cert_fail = self.cert_fail + 1 if netfix.is_cert_error(sys.exc_info()[1]) else 0
                self._throttle.exception(log, "live", "Live check failed")
                self._login_trouble(sys.exc_info()[1])
            try:   # sleep until the next check, or until Twitch announces that the stream went online or offline
                await asyncio.wait_for(self._live_wake.wait(), timeout=max(15, self.store.get("settings").get("live_check_seconds", 60)))
            except asyncio.TimeoutError:
                pass
            self._live_wake.clear()

    @staticmethod
    def _stream_info(stream) -> dict | None:
        if stream is None:
            return None
        started = getattr(stream, "started_at", None)
        return {"started_at": started.timestamp() if started else None, "title": getattr(stream, "title", "") or "",
                "category": getattr(stream, "game_name", "") or ""}

    async def _follower_total(self):
        """How many followers the channel has right now (None if Twitch will not say). Asked directly (TwitchIO 3's
        PartialUser has no .followers, which is why the "new followers" stream message never worked before 1.7.0)."""
        token = (auth.load_token() or {}).get("access_token") or self.account.get("access_token")
        headers = {"Authorization": f"Bearer {token}", "Client-Id": auth.CLIENT_ID}
        try:
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=10)) as s:
                async with s.get("https://api.twitch.tv/helix/channels/followers", params={"broadcaster_id": str(self.owner_id), "first": "1"}, headers=headers) as r:
                    if r.status != 200:
                        log.warning("Follower total: Twitch answered %s", r.status)
                        return None
                    total = (await r.json()).get("total")
        except (aiohttp.ClientError, asyncio.TimeoutError, OSError):
            return None
        return int(total) if total is not None else None

    async def _make_clip(self) -> tuple:
        """1.15.0 $(clip): (link, None) or (None, why): "offline", "reconnect" (the login has no clips:edit yet),
        "busy" (Twitch's limit), "failed". Twitch clips the last moments of the stream; it needs a few seconds before the
        clip can be watched, so this waits (up to ~15 s) for it. A second $(clip) within 20 s gets the same link."""
        recent = getattr(self, "_last_clip", None)
        if recent and time.time() - recent[0] < 20:
            return recent[1], None
        if not self.is_live:
            return None, "offline"
        data = auth.load_token() or {}
        if "clips:edit" not in (data.get("scopes") or []):
            return None, "reconnect"
        headers = {"Authorization": f"Bearer {data.get('access_token')}", "Client-Id": auth.CLIENT_ID}
        try:
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=10)) as s:
                async with s.post("https://api.twitch.tv/helix/clips", params={"broadcaster_id": str(self.owner_id)}, headers=headers) as r:
                    if r.status == 401:
                        return None, "reconnect"
                    if r.status == 429:
                        return None, "busy"
                    if r.status not in (200, 202):
                        log.warning("$(clip): Twitch answered %s", r.status)
                        return None, "failed"
                    cid = ((await r.json()).get("data") or [{}])[0].get("id")
                if not cid:
                    return None, "failed"
                for _ in range(8):                  # wait until Twitch has made it (usually a few seconds)
                    await asyncio.sleep(2)
                    async with s.get("https://api.twitch.tv/helix/clips", params={"id": cid}, headers=headers) as r:
                        if r.status == 200 and (await r.json()).get("data"):
                            break
        except (aiohttp.ClientError, asyncio.TimeoutError, OSError):
            return None, "failed"
        link = f"https://clips.twitch.tv/{cid}"
        self._last_clip = (time.time(), link)
        return link, None

    # ---------- 1.21.0: Channel points ----------

    async def _points_loop(self) -> None:
        """Twitch's rewards follow the Channel points page: at start, after every change on the page (or the Arena
        switched on/off, the language), and every 15 minutes (a reward deleted on Twitch comes back)."""
        await asyncio.sleep(3)
        while True:
            try:
                cfg = points.cfg_of(self.store)
                made = any(((self.store.get("points_twitch") or {}).get("ids") or {}).values())
                if cfg["on"] or made:
                    if not points.has_scope(auth.load_token() or {}):
                        points._note(self.store, dict(self.store.get("points_twitch") or {}), dict((self.store.get("points_twitch") or {}).get("ids") or {}), "scopes")
                    else:
                        problem = await points.sync(self.store, self.points_tw)
                        if problem:
                            log.warning("Channel points: Twitch's rewards couldn't be updated (%s)", problem)
            except asyncio.CancelledError:
                raise
            except Exception:
                log.exception("Channel points: sync failed")
            try:
                await asyncio.wait_for(self.points_wake.wait(), timeout=900)
                await asyncio.sleep(1.5)            # (several quick changes on the page: one update)
            except asyncio.TimeoutError:
                pass
            self.points_wake.clear()

    async def event_custom_redemption_add(self, payload) -> None:
        """A viewer bought a reward. Only the app's own rewards are acted on; the streamer's other rewards are left alone."""
        try:
            kind = points.kind_of(self.store, getattr(getattr(payload, "reward", None), "id", "")) if servermode.allows("points") else None
            if kind:
                await points.redeem(self, kind, payload)
        except Exception:
            log.exception("Channel points: a redemption failed")

    async def event_stream_online(self, payload) -> None:
        self._live_wake.set()

    async def event_stream_offline(self, payload) -> None:
        self._live_wake.set()

    # ---------- timers ----------

    @staticmethod
    def _wins_periods(e: dict) -> str:
        """1.15.0: « — هالأسبوع 3، هالشهر 12» after a viewer's all-time wins (nothing when both are 0)."""
        w, m = minigames.wins_of(e, None, "week"), minigames.wins_of(e, None, "month")
        return f" — هالأسبوع {w}، هالشهر {m}" if w or m else ""

    def _lines_last_5min(self, now: float) -> int:
        """1.15.0: chat messages in the last 5 minutes (Nightbot's "chat lines")."""
        q = self._chat_times
        while q and q[0] < now - TIMER_WINDOW:
            q.popleft()
        return len(q)

    async def _timer_loop(self) -> None:
        """1.15.0 (owner): timers work like Nightbot's. Each timer has its own interval. When it's due, it posts only if
        chat had at least its "chat lines" in the last 5 minutes; if not, it skips this time and waits a whole interval
        again (it doesn't post the moment chat wakes up, so quiet chat never makes timers pile up). On top of that, two
        timer messages are never sent within TIMER_GAP seconds of each other: a timer due too soon after another waits,
        and the one that has waited longest goes first."""
        last: dict[str, float] = {}
        last_sent = 0.0                   # when any timer last posted
        was_live = False
        while True:
            await asyncio.sleep(10)
            try:
                if getattr(self, "stats", None) is not None:
                    self.stats.flush()                     # 1.14.0: Stream stats, saved at most once a minute
                if getattr(self, "vstats", None) is not None:
                    self.vstats.flush()                    # 1.18.0: messages and watch time, the same way
                await giveaway.tick(self.store, self)      # 1.13.0: a keyword giveaway closes when its time is up
                bl = self.store.get("blocklist")
                if blocks.prune(bl):                       # 1.15.0: a timed block that ended leaves the list
                    self.store.save("blocklist", bl)
                if self.is_live != was_live:
                    last.clear()  # restart timers' clocks on live/offline change
                    was_live = self.is_live
                if self.store.get("settings").get("paused"):
                    last.clear()   # timers start counting again from zero after Resume
                    continue
                if self.store.get("settings").get("only_when_live", True) and not self.is_live:
                    continue
                now = time.time()
                lines = self._lines_last_5min(now)
                due = []
                for t in self.store.get("timers"):
                    if not t.get("enabled", True):
                        continue
                    key = t["name"]
                    if key not in last:
                        last[key] = now
                        continue
                    late = now - last[key] - float(t.get("interval_minutes") or 0) * 60
                    if late < 0:
                        continue
                    if lines < int(t.get("min_lines") or 0):
                        last[key] = now                    # chat too quiet: skip this time, like Nightbot
                        continue
                    due.append((late, key, t))
                if not due or now - last_sent < TIMER_GAP:
                    continue                               # nothing due, or a timer was just sent: the due ones wait
                _, key, t = max(due, key=lambda d: d[0])   # one timer at a time: the one waiting longest
                ctx = self._ctx(self.account["login"], counter_key=f"timer:{key}")
                await self._send(await expand(t["message"], ctx), why="timer:" + key, user="")   # (shown in the Bot tab)
                last[key] = last_sent = now
            except asyncio.CancelledError:
                raise
            except Exception:
                self._throttle.exception(log, "timer", "Timer loop error")
                self._login_trouble(sys.exc_info()[1])