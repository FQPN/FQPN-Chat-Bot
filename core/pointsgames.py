"""1.22.2 Points games («ألعاب النقاط» on the Mini games page): «صيد» (Hunt) and «قنبلة» (Bomb).

They are apart from the mini games (core/minigames.py) in every way: their own settings ("points_games"), their own
points ("hunt_points" and "bomb_points", never added together), and never part of the random game, the rounds, the wins
or the public leaderboard. They answer before a running mini game looks at the message, so neither stops the other.

Points are kept by Twitch ID: {user id: {"name", "login", "pts"}}. They are saved before anything else happens (the
timeout, the reply). A bomb that is waiting lives only in memory: closing the app cancels it and nobody loses points."""
import asyncio
import logging
import random
import re
import time

from . import blocks, greetings, minigames, onebot, points, recap

log = logging.getLogger(__name__)

SECTION = "points_games"
POINTS = {"hunt": "hunt_points", "bomb": "bomb_points"}
WIRES = ("أحمر", "أزرق", "أصفر", "أخضر")
_WIRE_OF = {minigames.norm(w): i for i, w in enumerate(WIRES)}
CHANCES = ("chance_normal", "chance_rare", "chance_self", "chance_impostor")
RESULTS = ("normal", "rare", "self", "impostor")

REPLIES = {
    "hunt": {
        "normal": "🎣 {user} صاد {caught}! +{points} (مجموعك {total})",
        "rare": "✨ {user} صاد صيدة نادرة {caught}! +{points} (مجموعك {total})",
        "streamer": "👑 {user} صاد البثاث {caught}! +{points} (مجموعك {total})",
        "self": "{user} يا الهطف صدت نفسك",
        "impostor": "🔪 {user} صاد {caught}... وطلع إمبوستر!",
        "lost": "-{points} (مجموعك {total})",            # after the impostor line, only when points were really lost
        "timeout": "تايم أوت {time}",                     # after it, only when the timeout really happened
        "nobody": "{user} ما فيه أحد تصيده الحين",
    },
    "bomb": {
        "start": "💣 {user} القنبلة على وشك الانفجار! اختر سلك تقطعه: أحمر، أزرق، أصفر، أخضر ({time})",
        "right": "✅ {user} قطعت السلك الصح ونجوت! +{points} (مجموعك {total})",
        "wrong": "💥 {user} انفجرت فيك! السلك الصح كان {wire}. -{points} (مجموعك {total})",
        "late": "💥 {user} خلص الوقت وانفجرت! -{points} (مجموعك {total})",
    },
}
# setting -> (default, lowest, highest)
NUMBERS = {
    "hunt": {"chance_normal": (70, 0, 100), "chance_rare": (15, 0, 100), "chance_self": (10, 0, 100), "chance_impostor": (5, 0, 100),
             "pts_normal": (1, 0, 1000), "pts_rare": (3, 0, 1000), "pts_streamer": (5, 0, 1000), "pts_impostor": (3, 0, 1000),
             "timeout": (30, 0, 3600), "wait": (30, 0, 3600)},
    "bomb": {"pts_won": (1, 0, 1000), "pts_lost": (1, 0, 1000), "seconds": (15, 0, 120), "wait": (30, 0, 3600)},
}
NAMES = {"hunt": ("صيد؟", "صيد?", "!صيد"), "bomb": ("قنبلة؟", "قنبلة?", "قنبله؟", "قنبله?", "!قنبلة", "!قنبله")}
MAX_REPLY = 300
NO_LIMIT = "خذ وقتك"         # 1.22.4: {time} for a bomb without a time limit ("seconds" 0)
BOMB_FORGET = 1800.0        # such a bomb is dropped quietly after this long, and nobody loses points

PEOPLE_FOR = 45.0           # who is in the chat is asked from Twitch at most this often
ROLES_FOR = 600.0           # the same for the lists of mods and VIPs
CHATTED = 1800.0            # without that list: people who chatted in the last 30 minutes
JUST_CHATTED = 300.0        # with it: also who chatted a moment ago (Twitch's list is a little late)
ASK_MAX = 5.0               # never keep the hunter waiting longer than this for one of Twitch's lists


class PointsGamesError(Exception):
    """Settings that can't be saved (the page shows the message)."""


# ---------- settings ----------

def defaults() -> dict:
    out = {g: dict({"enabled": False}, **{k: v[0] for k, v in nums.items()}, replies=dict(REPLIES[g])) for g, nums in NUMBERS.items()}
    out["hunt"]["impostor"] = "both"        # both = timeout and points | timeout = only the timeout
    out["hunt"]["mods"] = True              # 1.22.4: mods get the timeout too (mod is taken, then given back when it ends)
    return out


def cfg_of(store) -> dict:
    """The settings, everything filled in."""
    saved = store.get(SECTION) or {}
    try:
        return clean(saved)
    except PointsGamesError:
        log.warning("Points games: the saved settings can't be used; the usual ones are used until they're saved again")
        out = defaults()
        for g in out:
            out[g]["enabled"] = isinstance(saved, dict) and (saved.get(g) or {}).get("enabled") is True
        return out


def clean(data) -> dict:
    """Checks the settings (raises PointsGamesError with a plain reason)."""
    if not isinstance(data, dict) or not all(isinstance(data.get(g, {}), dict) for g in NUMBERS):
        raise PointsGamesError("The points games settings are invalid.")
    out = defaults()
    for g, nums in NUMBERS.items():
        src, dst = data.get(g) or {}, out[g]
        if "enabled" in src:
            if not isinstance(src["enabled"], bool):
                raise PointsGamesError("The points games settings are invalid.")
            dst["enabled"] = src["enabled"]
        for k, (_, lo, hi) in nums.items():
            if k not in src:
                continue
            v = src[k]
            if isinstance(v, bool) or not isinstance(v, (int, float)) or v != v or v != int(v) or not lo <= v <= hi:
                raise PointsGamesError(f"Every number must be a whole number in its range ({lo} to {hi}).")
            dst[k] = int(v)
        texts = src.get("replies") or {}
        if not isinstance(texts, dict):
            raise PointsGamesError("The points games settings are invalid.")
        for k in REPLIES[g]:
            v = texts.get(k)
            if v is None:
                continue
            v = " ".join(str(v).split())
            if len(v) > MAX_REPLY:
                raise PointsGamesError(f"A reply can have at most {MAX_REPLY} letters.")
            dst["replies"][k] = v or REPLIES[g][k]          # an emptied reply goes back to the ready one
    if 0 < out["bomb"]["seconds"] < 5:      # 0 = no time limit; shorter than 5 seconds can't be answered
        out["bomb"]["seconds"] = 5
    h = data.get("hunt") or {}
    if "pts_streamer" not in h:             # 1.22.4: settings saved before it: the streamer is worth more than a mod or VIP
        out["hunt"]["pts_streamer"] = min(1000, max(5, out["hunt"]["pts_rare"] + 2, out["hunt"]["pts_normal"] + 2))
    if "impostor" in h:
        if h["impostor"] not in ("both", "timeout"):
            raise PointsGamesError("The points games settings are invalid.")
        out["hunt"]["impostor"] = h["impostor"]
    if "mods" in h:
        if not isinstance(h["mods"], bool):
            raise PointsGamesError("The points games settings are invalid.")
        out["hunt"]["mods"] = h["mods"]
    total = sum(out["hunt"][k] for k in CHANCES)
    if total != 100:
        raise PointsGamesError(f"The four chances must add up to 100 (now {total}).")
    return out


def clean_points(data) -> dict:
    """A list of points (a backup, the website, the page's reset), checked."""
    if not isinstance(data, dict) or len(data) > 500000:
        raise PointsGamesError("The points list is invalid.")
    out = {}
    for uid, e in data.items():
        if not isinstance(e, dict):
            raise PointsGamesError("The points list is invalid.")
        n = e.get("pts", 0)
        if isinstance(n, bool) or not isinstance(n, (int, float)) or n != n or n < 0 or n > 10 ** 12:
            raise PointsGamesError("The points list is invalid.")
        out[str(uid)[:30]] = {"name": str(e.get("name") or "?")[:40], "login": str(e.get("login") or "")[:25].lower(), "pts": int(n)}
    return out


def command_names(cfg) -> list:
    """The words the switched-on points games answer to (for clash checks)."""
    return [n for g, names in NAMES.items() if ((cfg or {}).get(g) or {}).get("enabled") for n in names]


# ---------- points ----------

def points_of(store, game: str, uid: str) -> int:
    e = (store.get(POINTS[game]) or {}).get(str(uid)) or {}
    return int(e.get("pts") or 0)


def add_points(store, game: str, uid: str, login: str, name: str, change: int) -> tuple:
    """Adds (or takes) points, never below 0, and saves. Returns (their total now, what really changed)."""
    book = store.get(POINTS[game]) or {}
    e = book.get(str(uid)) or {}
    old = int(e.get("pts") or 0)
    new = max(0, old + int(change))
    if e or new:
        book[str(uid)] = {"name": str(name)[:40], "login": str(login)[:25].lower(), "pts": new}
        store.save(POINTS[game], book)
    return new, new - old


def top(store, game: str, n: int = 5) -> list:
    rows = [(e.get("name") or "?", int(e.get("pts") or 0)) for e in (store.get(POINTS[game]) or {}).values() if isinstance(e, dict)]
    return sorted([r for r in rows if r[1] > 0], key=lambda r: (-r[1], str(r[0]).casefold()))[:n]


# ---------- texts ----------

_NO_LOSS = re.compile(r"\s*[-−–]\s*\{points\}")


def fill(template: str, **v) -> str:
    """The reply with its values. When no points changed hands, «-{points}» is left out (never «-0»)."""
    if v.get("points") == 0:
        template = _NO_LOSS.sub("", template)
    return re.sub(r"\{(\w+)\}", lambda m: str(v[m.group(1)]) if m.group(1) in v else m.group(0), template)


def dress(text: str) -> str:
    """Arabic lines read from the right, and «+1» keeps its sign in front of the number."""
    text = " ".join(str(text).split())
    if not re.search(r"[\u0600-\u06ff]", text) or text.startswith("/"):
        return text
    return "\u200f" + re.sub(r"(?<!\S)([+\-]\d)", "\u200e\\1", text)


def tag(login: str, name: str) -> str:
    """@name. Twitch only tags people by their Twitch name, so an Arabic display name becomes that (like the event replies)."""
    name, login = str(name or login or "?"), str(login or "")
    return "@" + (login if login and name.casefold() != login.casefold() else name)


def seconds_text(n: int) -> str:
    n = int(n)
    if n >= 60:
        return f"{n // 60}:{n % 60:02d} دقيقة" if n % 60 else ("دقيقة" if n == 60 else "دقيقتين" if n == 120 else f"{n // 60} {'دقائق' if n // 60 <= 10 else 'دقيقة'}")
    return "ثانية" if n == 1 else "ثانيتين" if n == 2 else f"{n} {'ثواني' if n <= 10 else 'ثانية'}"


# ---------- what was typed ----------

_AT = re.compile(r"^(?:@\S+\s+)+")               # answering with Twitch's Reply puts @name in front
_HUNT = re.compile(r"^صيد\s*[؟?]+$")
_BOMB = re.compile(r"^قنبل[ةه]\s*[؟?]+$")
_HUNT_TOP = re.compile(r"^!\s*صيد\s*[؟?]*$")
_BOMB_TOP = re.compile(r"^!\s*قنبل[ةه]\s*[؟?]*$")


def wire_in(text: str):
    """Which wire this message cuts (0 to 3), or None when it isn't a colour alone."""
    return _WIRE_OF.get(minigames.norm(text))


# ---------- the games ----------

class Games:
    """One bot's points games. `bot` is the TwitchBot (or the Test chat's pretend one)."""

    def __init__(self, bot, rng=None):
        self.bot = bot
        self.rng = rng or random.SystemRandom()
        # who was caught in Hunt, oldest first: they come round again last (1.22.4: remembered when the app is closed)
        ids = (bot.store.get("hunt_caught") or {}).get("ids")
        self.caught = {str(u): 1 for u in ids} if isinstance(ids, list) else {}
        self.seen = {}              # user id -> (when, login, name, level, a bot?)
        self.bombs = {}             # user id -> the bomb they have to cut now
        self._people = (0.0, None)
        self._roles = (0.0, None)

    # ----- who is here -----
    def note(self, chatter, level: int, badges=()) -> None:
        uid, login = str(getattr(chatter, "id", "") or ""), str(getattr(chatter, "name", "") or "").lower()
        if not uid or not login:
            return
        now = time.time()
        self.seen[uid] = (now, login, str(getattr(chatter, "display_name", None) or login), level, greetings.is_bot(login, badges))
        if len(self.seen) > 4000:
            self.seen = {k: v for k, v in self.seen.items() if now - v[0] <= CHATTED}

    async def _ask(self, coro):
        try:
            return await asyncio.wait_for(coro, ASK_MAX)
        except asyncio.CancelledError:
            raise
        except Exception:
            log.info("Points games: one of Twitch's lists didn't come in time")
            return None

    async def _in_chat(self):
        """Everyone in the chat, also who only watches: [(id, login, name)], or None when Twitch won't say."""
        if time.time() - self._people[0] >= PEOPLE_FOR:
            self._people = (time.time(), await self._ask(self.bot._in_chat_now()))
        return self._people[1]

    async def _levels(self) -> dict:
        """{user id: 3 (mod) or 2 (VIP)} from Twitch; {} when it won't say (then the badges seen in chat are used)."""
        if self._roles[1] is None or time.time() - self._roles[0] >= ROLES_FOR:
            got = await self._ask(self._ask_levels())
            self._roles = (time.time(), got if got is not None else (self._roles[1] or {}))
        return self._roles[1]

    async def _ask_levels(self) -> dict:
        out = {}
        for path, level in (("channels/vips", 2), ("moderation/moderators", 3)):
            after = None
            for _ in range(10):
                q = {"first": "100"}
                if after:
                    q["after"] = after
                st, data = await self.bot.points_tw.call("GET", path, q)
                if st != 200:
                    break
                for u in data.get("data") or []:
                    out[str(u.get("user_id") or "")] = level
                after = (data.get("pagination") or {}).get("cursor")
                if not after:
                    break
        return out

    def _own_ids(self) -> set:
        """The accounts the bot writes from: never timed out, and (but for the streamer) never caught."""
        b = self.bot
        own = {str(getattr(b, "writer_id", "") or "")}
        if not b._bot_sends("game:hunt"):           # (the channel's own account sends the games' messages)
            own.add(str(b.owner_id or ""))
        return own - {""}

    async def pool(self, hunter: str) -> tuple:
        """Who can be caught: (normal people, mods and VIPs), each [(id, login, name)]."""
        in_chat, levels = await asyncio.gather(self._in_chat(), self._levels())
        now = time.time()
        people = {u: (u, l, n or l) for u, l, n in in_chat or []}
        window = CHATTED if in_chat is None else JUST_CHATTED
        for u, (at, login, name, _, _) in self.seen.items():
            if now - at <= window:
                people.setdefault(u, (u, login, name))
        blocked = blocks.blocked_logins(self.bot.store.get("blocklist"))
        out = (self._own_ids() - {str(self.bot.owner_id)}) | {hunter}       # 1.22.4: the streamer can always be caught
        normal, rare = [], []
        for u, login, name in people.values():
            s = self.seen.get(u)
            if u in out or not login or login in blocked or greetings.is_bot(login) or (s and s[4]):
                continue
            if u == str(self.bot.owner_id):
                normal.append((u, login, name))
                continue
            level = levels.get(u) or (s[3] if s else 0)
            (rare if level in (2, 3) else normal).append((u, login, name))
        return normal, rare

    # ----- waiting between two games -----
    def _waiting(self, key: str, seconds: int) -> bool:
        b = self.bot
        if seconds <= 0 or time.time() - b._cooldowns.get(key, 0) >= seconds:
            return False
        if hasattr(b, "note"):              # the Test chat says that it would wait, and answers anyway
            b.note("cooldown", s=seconds)
            return False
        return True

    async def _say(self, text: str, payload, why: str, user: str) -> None:
        await self.bot._send(dress(text), payload, why=why, user=user)

    # ----- a chat message -----
    async def message(self, payload, text: str, level: int) -> bool:
        """True when it was for one of the points games (nothing else answers it then)."""
        ch = payload.chatter
        uid = str(getattr(ch, "id", "") or "")
        self.note(ch, level, getattr(payload, "badges", None) or ())
        cfg = cfg_of(self.bot.store)
        hunt, bomb = cfg["hunt"], cfg["bomb"]
        if not uid or not (hunt["enabled"] or bomb["enabled"] or uid in self.bombs):
            return False
        login = str(getattr(ch, "name", "") or "").lower()
        name = str(getattr(ch, "display_name", None) or login)
        text = _AT.sub("", str(text or "").strip())
        if not bomb["enabled"]:
            self.bombs.pop(uid, None)       # switched off while their bomb was waiting: cancelled, no points taken
        if uid in self.bombs:
            wire = wire_in(text)
            if wire is not None:            # their first colour: it never reaches a mini game that is running
                await self._cut(self.bombs.pop(uid), wire, bomb, payload)
                return True
        if hunt["enabled"]:
            if _HUNT.match(text):
                await self._hunt(hunt, payload, uid, login, name, level)
                return True
            if _HUNT_TOP.match(text):
                await self._top("hunt", payload, uid, login, name)
                return True
        if bomb["enabled"]:
            if _BOMB.match(text):
                await self._bomb(bomb, payload, uid, login, name)
                return True
            if _BOMB_TOP.match(text):
                await self._top("bomb", payload, uid, login, name)
                return True
        return False

    async def _top(self, game: str, payload, uid: str, login: str, name: str) -> None:
        if self._waiting(f"pg:top:{game}:{uid}", 5):
            return
        self.bot._cooldowns[f"pg:top:{game}:{uid}"] = time.time()
        best = top(self.bot.store, game)
        icon, head = ("🎣", "أفضل الصيادين") if game == "hunt" else ("💣", "أفضل من فك القنبلة")
        line = " | ".join(f"{i}. {n} ({p})" for i, (n, p) in enumerate(best, 1)) if best else "ما فيه أحد للحين"
        await self._say(f"{icon} {head}: {line} | {tag(login, name)} نقاطك {points_of(self.bot.store, game, uid)}",
                        payload, f"game:{game}", name)

    # ----- «صيد؟» -----
    def draw(self, c: dict) -> str:
        """The result, by the four chances (always 100 in total)."""
        r = self.rng.random() * 100
        for k, result in zip(CHANCES, RESULTS):
            r -= c[k]
            if r < 0:
                return result
        return "normal"

    def pick(self, group: list) -> tuple:
        """Someone who wasn't caught yet; when everyone was, one of those caught longest ago."""
        new = [p for p in group if p[0] not in self.caught]
        if not new:
            order = {u: i for i, u in enumerate(self.caught)}
            new = sorted(group, key=lambda p: order[p[0]])[:max(1, len(group) // 3)]
        p = self.rng.choice(new)
        self.caught.pop(p[0], None)
        self.caught[p[0]] = 1
        while len(self.caught) > 1000:
            del self.caught[next(iter(self.caught))]
        try:
            self.bot.store.save("hunt_caught", {"ids": list(self.caught)}, allow_empty=True)
        except Exception:
            log.exception("Points games: couldn't save who was caught")
        return p

    def _all_recent(self, group: list, everyone: int) -> bool:
        """Was everyone in this group among the last ones caught (the last half of the people here, at least 3)?"""
        return {p[0] for p in group} <= set(list(self.caught)[-max(3, everyone // 2):])

    async def _hunt(self, c: dict, payload, uid: str, login: str, name: str, level: int) -> None:
        store, key = self.bot.store, f"pg:hunt:{uid}"
        if self._waiting(key, c["wait"]):
            return
        self.bot._cooldowns[key] = time.time()          # taken now, so two quick tries can't both count
        me, T = tag(login, name), c["replies"]
        result, caught = self.draw(c), None
        if result != "self":
            normal, rare = await self.pool(uid)
            n = len(normal) + len(rare)
            if result == "rare" and (not rare or (normal and self._all_recent(rare, n))):
                result = "normal"           # no VIP or mod here, or all of them were caught just now
            elif result == "normal" and normal and rare and self._all_recent(normal, n) and not self._all_recent(rare, n):
                result = "rare"             # 1.22.4: the same the other way round: few viewers and many mods and VIPs
            group = rare if result == "rare" else (normal or rare) if result == "normal" else normal + rare
            if not group:
                await self._say(fill(T["nobody"], user=me), payload, "game:hunt", name)
                return
            who, l, n = self.pick(group)
            caught = tag(l, n)
            if who == str(self.bot.owner_id) and result != "impostor":
                result = "streamer"         # 1.22.4: the best catch
        if result in ("normal", "rare", "streamer"):
            total, got = add_points(store, "hunt", uid, login, name, c["pts_" + result])
            if hasattr(self.bot, "_recap"):
                self.bot._recap(recap.win, "hunt", login, name)          # 1.22.4: the stream recap's best hunter
            await self._say(fill(T[result], user=me, caught=caught, points=got, total=total), payload, "game:hunt", name)
            return
        text = fill(T[result], user=me, caught=caught or me)
        if result == "impostor" and c["impostor"] == "both":
            total, lost = add_points(store, "hunt", uid, login, name, -c["pts_impostor"])       # saved before the timeout
            if lost:
                text += " " + fill(T["lost"], user=me, points=-lost, total=total)
        timed_out = c["timeout"] > 0 and await self._timeout(uid, login, level, c["timeout"], c["mods"] and result != "self")      # a mod who caught themselves: only the reply
        if timed_out and result == "impostor":
            text += " " + fill(T["timeout"], user=me, time=seconds_text(c["timeout"]))
        await self._say(text, payload, "game:hunt", name)

    async def _timeout(self, uid: str, login: str, level: int, seconds: int, mods: bool) -> bool:
        """Times the hunter out; False = it didn't happen. Never the streamer. A mod loses mod for the timeout and gets it
        back when it ends (also when the app was closed in between); a VIP gets VIP back if Twitch took it."""
        if level >= 4 or uid == str(self.bot.owner_id) or uid in self._own_ids():
            return False
        role = 3 if level == 3 else (self._roles[1] or {}).get(uid) or level
        try:
            if role == 3:
                if not mods:
                    return False
                why = await points.timeout_mod(self.bot, uid, login, int(seconds), "صيد")
                if why != "not_mod":            # (not a mod any more: a timeout like everyone's)
                    return not why
            vip = role == 2 or level == 2
            if vip:
                points.revip_add(self.bot.store, uid, login, time.time() + seconds + 1)
            ok = bool(await self.bot._mod_api("POST", "moderation/bans", {}, {"data": {"user_id": uid, "duration": int(seconds), "reason": "صيد"}}))
            if vip:
                if ok:
                    points.back_later(self.bot, uid, time.time() + seconds + 1)
                else:
                    points.revip_drop(self.bot.store, uid)
            return ok
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("Points games: the timeout failed (the game goes on)")
            return False

    # ----- «قنبلة؟» -----
    async def _bomb(self, c: dict, payload, uid: str, login: str, name: str) -> None:
        if uid in self.bombs:
            if not c["seconds"] and not self._waiting(f"pg:again:{uid}", 5):        # no time limit: it still waits, say so again
                self.bot._cooldowns[f"pg:again:{uid}"] = time.time()
                await self._say(fill(c["replies"]["start"], user=tag(login, name), time=NO_LIMIT), payload, "game:bomb", name)
            return
        if self._waiting(f"pg:bomb:{uid}", c["wait"]):
            return
        b = {"uid": uid, "login": login, "name": name, "wire": self.rng.randrange(len(WIRES))}
        self.bombs[uid] = b                             # (the right wire is only here: never logged, never sent)
        try:
            await self._say(fill(c["replies"]["start"], user=tag(login, name), time=seconds_text(c["seconds"]) if c["seconds"] else NO_LIMIT), payload, "game:bomb", name)
        except BaseException:
            if self.bombs.get(uid) is b:                # they never saw it: no bomb, and nothing is lost
                del self.bombs[uid]
            raise
        if self.bombs.get(uid) is b:
            self.bot._side(self._fuse(b, c["seconds"]))

    async def _fuse(self, b: dict, seconds: int) -> None:
        await asyncio.sleep(seconds or BOMB_FORGET)
        if self.bombs.get(b["uid"]) is not b:
            return
        del self.bombs[b["uid"]]
        if not seconds:
            return                                      # no time limit: forgotten, no points taken
        store = self.bot.store
        c = cfg_of(store)["bomb"]
        if not c["enabled"] or onebot.QUIET or (store.get("settings") or {}).get("paused"):
            return                                      # switched off, paused, or the app answers now: cancelled
        try:
            await self._blow(b, "late", c, None)
        except Exception:
            log.exception("Points games: a bomb's end failed")

    async def _cut(self, b: dict, wire: int, c: dict, payload) -> None:
        if wire != b["wire"]:
            await self._blow(b, "wrong", c, payload)
            return
        total, got = add_points(self.bot.store, "bomb", b["uid"], b["login"], b["name"], c["pts_won"])
        self.bot._cooldowns["pg:bomb:" + b["uid"]] = time.time()
        await self._say(fill(c["replies"]["right"], user=tag(b["login"], b["name"]), points=got, total=total), payload, "game:bomb", b["name"])

    async def _blow(self, b: dict, how: str, c: dict, payload) -> None:
        total, lost = add_points(self.bot.store, "bomb", b["uid"], b["login"], b["name"], -c["pts_lost"])
        self.bot._cooldowns["pg:bomb:" + b["uid"]] = time.time()
        await self._say(fill(c["replies"][how], user=tag(b["login"], b["name"]), points=-lost, total=total, wire="ال" + WIRES[b["wire"]]),
                        payload, "game:bomb", b["name"])


def games_of(bot) -> Games:
    g = getattr(bot, "_points_games", None)
    if g is None:
        g = bot._points_games = Games(bot)
    return g
