"""Nightbot-style variables: $(user) $(touser) $(query) $(querystring)
$(count) $(urlfetch URL) $(eval MATH) $(channel) $(game) $(title) $(uptime) $(viewers)
1.13.0: $(accountage) $(random.chatter) $(followers) $(firststreak) $(weather CITY) $(time CITY)

Safety rules:
- Only the response template is expanded. Text that comes from chat (the
  query, usernames) or from a URL is never expanded again, so a viewer can't
  sneak in "$(urlfetch ...)" through $(query).
- $(urlfetch) only talks to public internet addresses, never to this PC or
  anything on the local network.
- $(eval) is a small, safe calculator (numbers, + - * / %, parentheses and a few
  Math functions). It is NOT a JavaScript engine, so it can't run code.
"""

import asyncio
import calendar
import ipaddress
import logging
import math
import random
import re
import socket
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Awaitable, Callable
from urllib.parse import quote, urljoin, urlsplit
from . import jseval, world

import aiohttp
from aiohttp.abc import AbstractResolver

log = logging.getLogger("twitchbot.variables")

_ALLOW_PRIVATE = False  # only flipped by tests
_EVAL_TOKEN = re.compile(r"\s*(?:(\d+\.?\d*|\.\d+)|([A-Za-z_][A-Za-z0-9_.]*)|(.))")


def _innermost(s: str) -> list[tuple[int, int]]:
    """(start, end) of every $( ... ) that has no other $( inside it. Plain ( ) inside are fine
    as long as they are balanced, so $(eval Math.floor(Math.random() * 101)) is one group."""
    found, i = [], 0
    while True:
        a = s.find("$(", i)
        if a < 0:
            return found
        depth, j = 1, a + 2
        while j < len(s) and depth:
            depth += (s[j] == "(") - (s[j] == ")")
            j += 1
        if depth or "$(" in s[a + 2:j - 1]:   # never closed, or has an inner group that goes first
            i = a + 2
            continue
        found.append((a, j))
        i = j
_TOKEN = re.compile(r"\x00(\d+)\x00")
LEGACY = {"{user}": "$(user)", "{streamer}": "$(channel)", "{uptime}": "$(uptime)", "{streak}": "$(streak)", "{channel}": "$(channel)"}


class FetchError(Exception):
    pass


# ---------- safe URL fetching ----------

class _SafeResolver(AbstractResolver):
    async def resolve(self, host, port=0, family=socket.AF_INET):
        infos = await asyncio.get_running_loop().getaddrinfo(host, port, type=socket.SOCK_STREAM)
        out = []
        for fam, _, _, _, addr in infos:
            if not _ALLOW_PRIVATE and not ipaddress.ip_address(addr[0]).is_global:
                raise OSError("blocked address")
            out.append({"hostname": host, "host": addr[0], "port": addr[1],
                        "family": fam, "proto": 0, "flags": socket.AI_NUMERICHOST})
        return out

    async def close(self):
        pass


_fetch_cache: dict[str, tuple[float, str]] = {}


async def fetch_url(url: str, cache_seconds: int = 20) -> str:
    url = url.strip()
    hit = _fetch_cache.get(url)
    if hit and time.time() - hit[0] < cache_seconds:
        return hit[1]

    text = None
    for _ in range(4):  # follow at most 3 redirects, re-checking each hop
        parts = urlsplit(url)
        if parts.scheme not in ("http", "https") or not parts.hostname:
            raise FetchError("invalid URL")
        try:
            ip = ipaddress.ip_address(parts.hostname)
        except ValueError:
            ip = None
        if ip is not None and not ip.is_global and not _ALLOW_PRIVATE:
            raise FetchError("blocked address")

        connector = aiohttp.TCPConnector(resolver=_SafeResolver())
        async with aiohttp.ClientSession(connector=connector, timeout=aiohttp.ClientTimeout(total=10)) as s:     # slow sites (like muckzz.com) get 10 s
            async with s.get(url, allow_redirects=False, headers={"User-Agent": "TwitchBot/1.0"}) as r:
                if r.status in (301, 302, 303, 307, 308) and r.headers.get("Location"):
                    url = urljoin(url, r.headers["Location"])
                    continue
                if r.status >= 400:
                    if (r.headers.get("Content-Type") or "").lower().startswith("text/plain"):
                        note = " ".join((await r.content.read(1024)).decode(r.charset or "utf-8", errors="replace").split())[:300]
                        if note:
                            return note   # the service explained the problem itself; not cached
                    raise FetchError(f"HTTP {r.status}")
                raw = await r.content.read(2048)
                text = raw.decode(r.charset or "utf-8", errors="replace")
        break
    if text is None:
        raise FetchError("too many redirects")

    text = " ".join(text.split())[:400]
    if len(_fetch_cache) > 100:
        _fetch_cache.clear()
    _fetch_cache[url] = (time.time(), text)
    return text


# ---------- $(eval): a small safe calculator ----------

class EvalError(Exception):
    pass


_MATH_FUNCS = {
    "Math.floor": (1, 1, lambda a: math.floor(a)),
    "Math.ceil": (1, 1, lambda a: math.ceil(a)),
    "Math.round": (1, 1, lambda a: math.floor(a + 0.5)),      # JavaScript rounds .5 up
    "Math.trunc": (1, 1, lambda a: math.trunc(a)),
    "Math.abs": (1, 1, lambda a: abs(a)),
    "Math.sqrt": (1, 1, lambda a: math.sqrt(a)),
    "Math.pow": (2, 2, lambda a, b: a ** b),
    "Math.min": (1, 10, lambda *a: min(a)),
    "Math.max": (1, 10, lambda *a: max(a)),
    "Math.random": (0, 0, lambda: random.random()),
}
_MATH_CONSTS = {"Math.PI": math.pi, "Math.E": math.e}


def safe_eval(expr: str) -> str:
    """$(eval ...): Nightbot-style JavaScript (variables, lists, text, Math, ...) run by core/jseval.py, which never runs
    real code. Raises EvalError when it can't (the old math-only reader below is kept only as a fallback)."""
    try:
        return jseval.evaluate(expr)
    except jseval.EvalError as e:
        try:
            return _math_eval(expr)
        except EvalError:
            raise EvalError(str(e))


def _math_eval(expr: str) -> str:
    """The old reader: numbers, + - * / %, parentheses and Math functions only."""
    if len(expr) > 200:
        raise EvalError("expression too long")
    toks, pos = [], 0
    expr = expr.strip()
    while pos < len(expr):
        m = _EVAL_TOKEN.match(expr, pos)
        if not m or m.end() == pos:
            raise EvalError("unexpected text")
        num, name, other = m.groups()
        toks.append(("n", float(num)) if num else ("i", name) if name else ("o", other))
        pos = m.end()
    if not toks:
        raise EvalError("empty expression")
    i = 0

    def peek():
        return toks[i] if i < len(toks) else (None, None)

    def take(kind=None, val=None):
        nonlocal i
        k, v = peek()
        if k is None or (kind and k != kind) or (val and v != val):
            raise EvalError("unexpected end or symbol")
        i += 1
        return v

    def check(x):
        if isinstance(x, complex) or not math.isfinite(x) or abs(x) > 1e300:
            raise EvalError("number out of range")
        return x

    def expr_(depth):
        if depth > 30:
            raise EvalError("too deeply nested")
        x = term(depth)
        while peek() in (("o", "+"), ("o", "-")):
            op = take()
            y = term(depth)
            x = check(x + y if op == "+" else x - y)
        return x

    def term(depth):
        x = unary(depth)
        while peek() in (("o", "*"), ("o", "/"), ("o", "%")):
            op = take()
            y = unary(depth)
            if op == "*":
                x = check(x * y)
            elif y == 0:
                raise EvalError("division by zero")
            else:
                x = check(x / y if op == "/" else math.fmod(x, y))
        return x

    def unary(depth):
        if peek() in (("o", "+"), ("o", "-")):
            return check(-unary(depth) if take() == "-" else unary(depth))
        return primary(depth)

    def primary(depth):
        k, v = peek()
        if k == "n":
            take()
            return v
        if k == "o" and v == "(":
            take()
            x = expr_(depth + 1)
            take("o", ")")
            return x
        if k == "i":
            take()
            if v in _MATH_CONSTS:
                return _MATH_CONSTS[v]
            if v not in _MATH_FUNCS:
                raise EvalError(f"unknown name {v}")
            lo, hi, fn = _MATH_FUNCS[v]
            take("o", "(")
            args = []
            if peek() != ("o", ")"):
                args.append(expr_(depth + 1))
                while peek() == ("o", ","):
                    take()
                    args.append(expr_(depth + 1))
            take("o", ")")
            if not lo <= len(args) <= hi:
                raise EvalError(f"{v} needs {lo} argument(s)")
            try:
                return check(fn(*args))
            except (ValueError, OverflowError, ZeroDivisionError, TypeError):
                raise EvalError("invalid number")
        raise EvalError("unexpected symbol")

    result = expr_(0)
    if i != len(toks):
        raise EvalError("unexpected symbol")
    if result == int(result) and abs(result) < 1e21:
        return str(int(result))
    return repr(float(result))


# ---------- expansion ----------

_AR_MONTHS = ("يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو", "يوليو", "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر")


def follow_date(dt: datetime, lang: str = "en") -> str:
    if lang == "ar":                    # 1.22.1: «5 ديسمبر 2025» when the app is in Arabic
        return _rtl(f"{dt.day} {_AR_MONTHS[dt.month - 1]} {dt.year}", "ar")
    return f"{dt:%B} {dt.day}, {dt.year}"


# 1.22.1: the short notes variables answer with when there's nothing to show, in Arabic when the app is in Arabic
_AR_NOTES = {"(unknown)": "(غير معروف)", "(no game set)": "(ما فيه لعبة)", "(no title set)": "(ما فيه عنوان)",
             "(channel owner)": "(صاحب القناة)", "owns this channel": "صاحب القناة", "(not following)": "(ما يتابع)",
             "(follow lookup failed)": "(ما قدرت أعرف المتابعة)", "(eval failed)": "(ما قدرت أحسبها)",
             "(urlfetch failed)": "(ما قدرت أجيب الرابط)", "offline": "البث مو شغال"}


def note(text: str, lang: str) -> str:
    return _AR_NOTES.get(text, text) if lang == "ar" else text


def uptime_text(seconds: float, lang: str = "en") -> str:
    """$(uptime): '1h 17m' / «ساعة و17 دقيقة» (1.22.1: Arabic when the app is in Arabic)."""
    seconds = int(seconds)
    h, rem = divmod(seconds, 3600)
    m, sec = divmod(rem, 60)
    if lang != "ar":
        return f"{h}h {m}m" if h else f"{m}m {sec}s" if m else f"{sec}s"
    parts = [(h, "hour"), (m, "minute")] if h else [(m, "minute"), (sec, "second")] if m else [(sec, "second")]
    parts = [_unit(n, w, "ar") for n, w in parts if n] or [_unit(0, "second", "ar")]
    return _rtl(" و".join(parts), "ar")


def round_number(text: str) -> str:
    """1.22.1 $(eval): a plain number with a long tail (10/3 = 3.3333333333333335) is shown with 2 decimals (3.33)."""
    if re.fullmatch(r"-?\d+\.\d{3,}", text or ""):
        r = f"{float(text):.2f}".rstrip("0").rstrip(".")
        return "0" if r in ("-0", "") else r
    return text


def _add_months(dt: datetime, n: int) -> datetime:
    y, m = divmod(dt.month - 1 + n, 12)
    year, month = dt.year + y, m + 1
    return dt.replace(year=year, month=month, day=min(dt.day, calendar.monthrange(year, month)[1]))


_AR_UNITS = {"year": ("سنة", "سنتين", "سنوات"), "month": ("شهر", "شهرين", "أشهر"), "day": ("يوم", "يومين", "أيام"),
             "hour": ("ساعة", "ساعتين", "ساعات"), "minute": ("دقيقة", "دقيقتين", "دقائق"), "second": ("ثانية", "ثانيتين", "ثوانٍ")}


def _unit(n: int, word: str, lang: str) -> str:
    if lang == "ar":
        one, two, few = _AR_UNITS[word]
        return one if n == 1 else two if n == 2 else f"{n} {few}" if 3 <= n % 100 <= 10 else f"{n} {one}"
    return f"{n} {word}{'' if n == 1 else 's'}"


AR_RE = re.compile(r"[\u0600-\u06FF]")


def _rtl(text: str, lang: str) -> str:
    """1.18.0: an Arabic answer that starts with a number («258 ساعة و16 دقيقة») gets an invisible right-to-left mark in
    front, or Twitch's chat (left to right) shows its words out of order."""
    return "\u200f" + text if lang == "ar" and text[:1].isdigit() else text


def watch_time(seconds: int, lang: str = "en") -> str:
    """1.18.0 $(watchtime): '34 hours, 12 minutes' / «34 ساعة و12 دقيقة» («ساعتين»، «3 ساعات»)."""
    h, m = int(seconds) // 3600, int(seconds) % 3600 // 60
    if not h and not m:
        return "أقل من دقيقة" if lang == "ar" else "less than a minute"
    parts = [_unit(n, w, lang) for n, w in ((h, "hour"), (m, "minute")) if n]
    return _rtl(" و".join(parts), lang) if lang == "ar" else ", ".join(parts)


def follow_age(start: datetime, now: datetime | None = None, lang: str = "en") -> str:
    """The full time between start and now, every part that isn't zero (long form, 1.7.0):
    '7 months, 5 hours, 26 seconds' / '1 year, 2 months, 3 days, 4 hours, 10 minutes, 8 seconds' (Arabic too)."""
    now = now or datetime.now(timezone.utc)
    if start.tzinfo is None:
        start = start.replace(tzinfo=timezone.utc)
    if now <= start:
        return "الآن" if lang == "ar" else "just now"
    months = (now.year - start.year) * 12 + now.month - start.month
    if _add_months(start, months) > now:
        months -= 1
    anchor = _add_months(start, months)
    rest = now - anchor
    d, secs = rest.days, rest.seconds
    h, mi, s = secs // 3600, secs % 3600 // 60, secs % 60
    parts = [_unit(n, w, lang) for n, w in ((months // 12, "year"), (months % 12, "month"), (d, "day"), (h, "hour"), (mi, "minute"), (s, "second")) if n]
    return _rtl(("، " if lang == "ar" else ", ").join(parts), lang) or ("الآن" if lang == "ar" else "just now")


@dataclass
class Context:
    user: str = ""
    query: str = ""
    channel: str = ""
    uptime: str = ""
    uptime_seconds: float | None = None     # 1.22.1: for an Arabic $(uptime)
    viewers: int = 0        # how many people are watching right now (updated with every live check)
    count: Callable[[], int] = lambda: 0
    named_count: Callable[[str, bool], int] | None = None   # 1.14.0: $(count name) / $(getcount name), shared by commands
    game: Callable[[], Awaitable[str]] | None = None
    title: Callable[[], Awaitable[str]] | None = None
    followed_at: Callable[[], Awaitable[datetime | None]] | None = None
    lang: str = "en"        # the app's language: $(followage) in English or Arabic
    is_owner: bool = False
    login: str = ""          # the viewer's Twitch login name (always plain letters/numbers)
    streak: int | None = None   # a viewer's Watch Streak (only set for the Watch Streak reply)
    extra: dict = field(default_factory=dict)   # variables of a Twitch event: bits, gifts, raider, viewers, level, tier, months, message
    fetch: Callable[[str], Awaitable[str]] = fetch_url
    # 1.13.0
    account_created: Callable[[str | None], Awaitable[datetime | None]] | None = None   # (a login, or None = the viewer)
    random_chatter: Callable[[], str] | None = None      # someone who wrote in chat lately
    followers: Callable[[], Awaitable[int | None]] | None = None
    clip: Callable[[], Awaitable[tuple]] | None = None        # 1.15.0 $(clip): (link, None) or (None, why)
    first_streak: Callable[[], int] | None = None         # how many streams in a row this viewer was first (Pin first message)
    first_peak: Callable[[], int] | None = None           # 1.14.0: this viewer's best streak ever ($(firststreakpeak))
    followed_of: Callable | None = None                   # 1.14.0: $(followage name): (account exists, followed at | None)
    first_of: Callable[[str, bool], int] | None = None    # 1.14.0: $(firststreak name) / $(firststreakpeak name)
    world_fetch: Callable[[str], Awaitable[dict]] = world.get_json
    viewer_stat: Callable[[str | None, str], int] | None = None   # 1.18.0: $(watchtime) / $(messages) (login None = the viewer)
    playing: Callable[[], dict | None] | None = None              # 1.20.0: Game Radar, the game open on the PC ($(gameinfo))
    last_game: Callable | None = None                             # 1.21.0: $(lastgame) (every=False, lang)
    chatters: Callable[[], int] | None = None                     # 1.22.2: $(chatters): people who chatted in the last 10 minutes
    stream_messages: Callable[[str | None], int] | None = None    # 1.22.3: $(streammessages): chat messages this stream (1.22.4: a login = theirs; None = everyone's)
    nobody: bool = False                                          # 1.22.4: a timer's message: no viewer used it
    category_time: Callable[[], float | None] | None = None       # 1.22.2: $(categorytime): seconds in the current game

    @property
    def args(self) -> list[str]:
        return self.query.split()


def uses_variable(template: str, name: str) -> bool:
    return f"$({name}" in translate_legacy(template).lower()


def translate_legacy(template: str) -> str:
    for old, new in LEGACY.items():
        template = template.replace(old, new)
    return template


async def expand(template: str, ctx: Context) -> str:
    template = translate_legacy(template).replace("\x00", "")
    for name in ctx.extra:   # {bits} works like $(bits) in an event reply
        template = template.replace("{" + name + "}", "$(" + name + ")")
    values: list[str] = []

    url_values: list[str] = []   # the same values as they must look inside a web address

    def tok(v: str, url_form: str | None = None) -> str:
        v = str(v).replace("\x00", "")
        values.append(v)
        url_values.append(v if url_form is None else str(url_form).replace("\x00", ""))
        return f"\x00{len(values) - 1}\x00"

    def restore(s: str) -> str:
        return _TOKEN.sub(lambda m: values[int(m.group(1))], s)

    def restore_url(s: str) -> str:
        return _TOKEN.sub(lambda m: url_values[int(m.group(1))], s)

    async def resolve(body: str, original: str) -> tuple[str, str]:
        """(text for chat, text for use inside a $(urlfetch ...) address).
        Inside an address everything a viewer can type is percent-encoded, and $(user) and the
        default $(touser) use the plain login name (display names can be in other alphabets)."""
        value = await resolve_text(body, original)
        key = body.strip().partition(" ")[0].lower()
        if key == "querystring":
            return value, value
        if key in ("user", "touser"):
            name = ctx.login or ctx.user
            if key == "touser" and ctx.args and ctx.args[0].lstrip("@"):
                name = ctx.args[0].lstrip("@")
            return value, quote(name, safe="")
        return value, quote(value, safe="")

    async def resolve_text(body: str, original: str) -> str:
        name, _, arg = body.strip().partition(" ")
        key = name.lower()
        if key == "user":
            return ctx.user
        if key == "touser":
            return (ctx.args[0].lstrip("@") if ctx.args else "") or ctx.user
        if key == "query":
            return ctx.query
        if key == "querystring":
            return quote(ctx.query, safe="")
        if key == "count":
            if arg.strip():                               # 1.14.0: a named counter, shared by every command that uses it
                return str(ctx.named_count(arg, True)) if ctx.named_count else "0"
            return str(ctx.count())
        if key == "getcount":                             # 1.14.0: read a named counter (it doesn't go up)
            return str(ctx.named_count(arg, False)) if ctx.named_count and arg.strip() else "0"
        if key == "channel":
            return ctx.channel
        if key == "uptime":
            if ctx.uptime_seconds is not None:          # 1.22.1: Arabic when the app is in Arabic
                return uptime_text(ctx.uptime_seconds, ctx.lang)
            return note(ctx.uptime, ctx.lang)
        if key == "game" and ctx.game:
            return note(await ctx.game(), ctx.lang)
        if key == "title" and ctx.title:
            return note(await ctx.title(), ctx.lang)
        if key in ("follow", "followdate", "followage") and arg.strip():   # 1.14.0: about the name given, like $(followage $(touser))
            other = restore(arg.strip()).lstrip("@").strip()
            if other.lower() == str(ctx.channel or "").lower():
                return note("owns this channel" if key == "follow" else "(channel owner)", ctx.lang)
            if not ctx.followed_of or not other:
                return note("(unknown)", ctx.lang)
            try:
                exists, when = await ctx.followed_of(other)
            except Exception:
                log.exception("$(%s name) lookup failed", key)
                return note("(follow lookup failed)", ctx.lang)
            if not exists:
                return "(no such account)" if ctx.lang != "ar" else "(لا يوجد حساب بهذا الاسم)"
            if when is None:
                if key == "follow":
                    return f"ما يتابع {ctx.channel}" if ctx.lang == "ar" else f"isn't following {ctx.channel}"
                return note("(not following)", ctx.lang)
            if key == "followdate":
                return follow_date(when, ctx.lang)
            if key == "followage":
                return follow_age(when, lang=ctx.lang)
            if ctx.lang == "ar":
                return f"يتابع {ctx.channel} من {follow_date(when, 'ar')} (صار له {follow_age(when, lang='ar')})"
            return f"followed {ctx.channel} on {follow_date(when)} ({follow_age(when)} ago)"
        if key in ("follow", "followdate", "followage"):
            if ctx.is_owner:
                return note("owns this channel" if key == "follow" else "(channel owner)", ctx.lang)
            if not ctx.followed_at:
                return note("(unknown)", ctx.lang)
            try:
                when = await ctx.followed_at()
            except Exception:
                return note("(follow lookup failed)", ctx.lang)
            if when is None:
                if key == "follow":
                    return f"ما يتابع {ctx.channel}" if ctx.lang == "ar" else f"isn't following {ctx.channel}"
                return note("(not following)", ctx.lang)
            if key == "followdate":
                return follow_date(when, ctx.lang)
            if key == "followage":
                return follow_age(when, lang=ctx.lang)
            if ctx.lang == "ar":
                return f"يتابع {ctx.channel} من {follow_date(when, 'ar')} (صار له {follow_age(when, lang='ar')})"
            return f"followed {ctx.channel} on {follow_date(when)} ({follow_age(when)} ago)"
        if key == "accountage":
            other = arg.strip().lstrip("@") or (ctx.args[0].lstrip("@") if ctx.args else "")
            if not ctx.account_created:
                return "(unknown)"
            try:
                when = await ctx.account_created(restore(other) or None)
            except Exception:
                log.exception("$(accountage) lookup failed")
                return "(account lookup failed)"
            if when is None:
                return "(no such account)" if ctx.lang != "ar" else "(لا يوجد حساب بهذا الاسم)"
            return follow_age(when, lang=ctx.lang)
        if key in ("gameinfo", "gamename"):           # 1.20.0: Game Radar (the game open on the streamer's PC)
            from . import gameradar
            g = ctx.playing() if ctx.playing else None
            return gameradar.info_text(g, ctx.lang) if key == "gameinfo" else gameradar.name_text(g, ctx.lang)
        if key == "chatters":                       # 1.22.2
            return f"{int(ctx.chatters() if ctx.chatters else 0):,}"
        if key == "streammessages":                 # 1.22.3: this stream (offline: the last one)
            # 1.22.4: whoever used the command; a name or the word touser = that person's; all = everyone's.
            # A timer isn't used by anyone, so there it's everyone's too.
            who = restore(arg.strip()).lstrip("@").strip() or ("all" if ctx.nobody else "user")
            if who.lower() == "all":
                who = None
            elif who.lower() == "touser":
                who = (ctx.args[0].lstrip("@") if ctx.args else "") or ctx.login or ctx.user
            elif who.lower() == "user":
                who = ctx.login or ctx.user
            return f"{int(ctx.stream_messages(who) if ctx.stream_messages else 0):,}"
        if key == "categorytime":                   # 1.22.2: since the switch to this game this stream
            secs = ctx.category_time() if ctx.category_time else None
            if secs is None:
                return "(مو لايف)" if ctx.lang == "ar" else "(not live)"
            return uptime_text(secs, ctx.lang)
        if key == "lastgame":                       # 1.21.0: the game played the longest last stream ("all": every game)
            if not ctx.last_game:
                return "(ما فيه بث سابق محفوظ)" if ctx.lang == "ar" else "(no earlier stream saved yet)"
            return ctx.last_game(arg.strip().lower() in ("all", "كل", "الكل"), ctx.lang)
        if key == "random.chatter":
            return (ctx.random_chatter() if ctx.random_chatter else "") or ctx.user
        if key == "clip":                  # 1.15.0 (owner): makes a Twitch clip of the last moments and gives its link
            try:
                link, why = await ctx.clip() if ctx.clip else (None, "failed")
            except Exception:
                log.exception("$(clip) failed")
                link, why = None, "failed"
            if link:
                return link
            ar = ctx.lang == "ar"
            return {"offline": "(الكليب يشتغل وقت البث بس)" if ar else "(clips only work while you're live)",
                    "reconnect": "(الكليب يحتاج إعادة ربط تويتش مرة وحدة من قائمة الحساب)" if ar else "(clips need Twitch reconnected once: account menu)",
                    "busy": "(تويتش يقول: كليبات كثير، جرّب بعد شوي)" if ar else "(Twitch says: too many clips, try again soon)"}.get(
                why, "(ما قدرت أسوي الكليب)" if ar else "(the clip couldn't be made)")
        if key == "followers":
            try:
                n = await ctx.followers() if ctx.followers else None
            except Exception:
                n = None
            return note("(unknown)", ctx.lang) if n is None else str(n)
        if key in ("firststreak", "firststreakpeak") and arg.strip():    # 1.14.0: someone else's streak
            other = restore(arg.strip()).lstrip("@").strip().lower()
            return str(ctx.first_of(other, key == "firststreakpeak") if ctx.first_of and other else 0)
        if key in ("watchtime", "messages"):       # 1.18.0: counted by the app (or continued from WizeBot's import)
            other = restore(arg.strip()).lstrip("@").strip().lower() if arg.strip() else None
            n = int(ctx.viewer_stat(other, "t" if key == "watchtime" else "m") or 0) if ctx.viewer_stat else 0
            return watch_time(n, ctx.lang) if key == "watchtime" else f"{n:,}"
        if key == "firststreak":
            return str(ctx.first_streak() if ctx.first_streak else 0)
        if key == "firststreakpeak":
            return str(ctx.first_peak() if ctx.first_peak else 0)
        if key in ("weather", "time"):
            city = restore(arg)
            if key == "weather":
                return await world.weather(city, ctx.lang, ctx.world_fetch)
            return await world.local_time(city, ctx.lang, ctx.world_fetch)
        if key == "streak" and ctx.streak is not None:
            return str(ctx.streak)
        if key == "viewers" and "viewers" not in ctx.extra:
            return str(ctx.viewers)          # in a raid reply, $(viewers) still means the size of the raid (it is in ctx.extra)
        if key in ctx.extra:
            return str(ctx.extra[key])
        if key == "eval":
            try:
                return round_number(safe_eval(restore(arg)))
            except EvalError as e:
                log.warning("$(eval) failed for %r: %s", restore(arg), e)
                return note("(eval failed)", ctx.lang)
        if key == "urlfetch":
            address = restore_url(arg)
            try:
                return await ctx.fetch(address)
            except (FetchError, aiohttp.ClientError, OSError, asyncio.TimeoutError, ValueError) as e:
                log.warning("$(urlfetch) failed for %s: %r", address, e)   # shown in the terminal so the cause can be found
                return note("(urlfetch failed)", ctx.lang)
            except Exception:
                # anything unexpected must never stop the command from answering
                log.exception("$(urlfetch) crashed for %s", address)
                return note("(urlfetch failed)", ctx.lang)
        return original  # unknown variable: leave it as typed

    s = template
    for _ in range(10):  # innermost first, so $(urlfetch x$(querystring)) works
        groups = _innermost(s)
        if not groups:
            break
        out, last = [], 0
        for a, b in groups:
            out.append(s[last:a])
            text_form, url_form = await resolve(s[a + 2:b - 1], s[a:b])
            out.append(tok(text_form, url_form))
            last = b
        out.append(s[last:])
        s = "".join(out)
    s = restore(s)
    if s[:1].isdigit() and AR_RE.search(s):      # 1.18.0: «1,250 رسالة» keeps its order in Twitch's chat (see _rtl)
        s = "\u200f" + s
    return s