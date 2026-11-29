"""1.21.0 Chat safety: one gate every chat message passes through before it goes to Twitch.

Twitch's official limits (dev.twitch.tv/docs/irc, checked Nov 2026), counted PER SENDING ACCOUNT across every channel:
  - 20 messages per 30 seconds; 100 per 30 seconds where the account is the broadcaster, a moderator or a VIP;
  - where it is none of those: at most 1 message per second in a channel;
  - going over: Twitch ignores the account's messages for 1 hour;
  - the same message again within 30 seconds is not posted (msg_duplicate).
The gate stays well under them (about 80%): 15 per 30 s (80 where the account is broadcaster/mod), at least 1.2 s between
two messages in one channel (0.5 s for broadcaster/mod), and what the streamer types counts too.

What it does:
  - speed: a message waits for a free slot; important ones first (priority), and one that waited too long is dropped
    instead of arriving late ("late"); with too many waiting, the least important are dropped ("busy");
  - repeats: the same text in the same channel within 30 s is sent once ("repeat");
  - one account serving several channels: the same text isn't sent to two channels within a minute ("cross");
  - Twitch said "too fast" (or 429): half speed for 3 minutes; three times in 10 minutes: a 1-minute pause;
  - floods (many follows / first-time chatters at once) become one message (Merger).
Nothing here talks to Twitch: bot.py asks admit() before sending and tells twitch_said() what Twitch answered."""
import asyncio
import re
import time
from collections import deque

WINDOW = 30.0
LIMIT_NORMAL, LIMIT_ELEVATED = 15, 80
GAP_NORMAL, GAP_ELEVATED = 1.2, 0.5
REPEAT = 30.0
CROSS = 60.0
SLOW_FOR, PAUSE_FOR = 180.0, 60.0
STRIKES, STRIKE_WINDOW = 3, 600.0
BUSY_LOW, BUSY_ALL = 30, 60          # waiting messages: from here the least important are dropped
STEP = 0.05

# priority: 0 = must go out (giveaway winners, game rounds, channel points, moderation notes, Voice, the test),
# 1 = command replies, 2 = events, 3 = greetings and welcomes, 4 = timers. Max wait in seconds for each.
MAX_WAIT = {0: 60.0, 1: 20.0, 2: 60.0, 3: 45.0, 4: 30.0}
REASONS = ("late", "repeat", "busy", "cross")


def priority(why) -> int:
    k = str(why or "").split(":", 1)[0]
    if k in ("giveaway", "game", "points", "warn", "voice", "test", "arena"):
        return 0
    if k == "cmd":
        return 1
    if k in ("event", "stream"):
        return 2
    if k in ("greeting", "welcome"):
        return 3
    if k == "timer":
        return 4
    return 1


def norm(text: str) -> str:
    return re.sub(r"\s+", " ", str(text or "")).strip().casefold()


class _Account:
    def __init__(self):
        self.sent = deque()             # (time, channel)
        self.last = {}                  # channel -> last send time
        self.texts = {}                 # channel -> {norm text: time}
        self.waiting = []               # tickets: [prio, seq, channel, norm]
        self.slow_until = 0.0
        self.pause_until = 0.0
        self.strikes = deque()


class Gate:
    def __init__(self, clock=time.time, sleep=asyncio.sleep):
        self.clock, self.sleep = clock, sleep
        self.accounts = {}
        self.stats = {}                 # channel -> {"since", "held": {reason: n}, "slowed", "merged", "last"}
        self._seq = 0

    def _acc(self, account) -> _Account:
        return self.accounts.setdefault(str(account), _Account())

    def _st(self, channel) -> dict:
        return self.stats.setdefault(str(channel), {"since": int(self.clock()), "held": {}, "slowed": 0, "merged": 0, "last": None})

    def reset(self, channel) -> None:
        """A new stream: the counts on the Dashboard start again."""
        self.stats[str(channel)] = {"since": int(self.clock()), "held": {}, "slowed": 0, "merged": 0, "last": None}

    def _clean(self, a: _Account, now: float) -> None:
        while a.sent and now - a.sent[0][0] > max(WINDOW, CROSS):
            a.sent.popleft()
        for ch, d in a.texts.items():
            for k in [k for k, t in d.items() if now - t > CROSS]:
                d.pop(k, None)

    def _count(self, a: _Account, now: float) -> int:
        return sum(1 for t, _ in a.sent if now - t <= WINDOW)

    def _ready(self, a: _Account, channel: str, text: str, elevated: bool, now: float):
        """None = this channel may get a message now; else what it waits for ("gap" | "cross")."""
        gap = GAP_ELEVATED if elevated else GAP_NORMAL
        if now < a.slow_until:
            gap *= 2
        if now - a.last.get(channel, -1e9) < gap:
            return "gap"
        for ch, d in a.texts.items():
            if ch != channel and now - d.get(text, -1e9) < CROSS:
                return "cross"
        return None

    def _limit(self, a: _Account, elevated: bool, now: float) -> int:
        lim = LIMIT_ELEVATED if elevated else LIMIT_NORMAL
        return max(1, lim // 2) if now < a.slow_until else lim

    async def admit(self, account, channel, text: str, why=None, elevated: bool = False) -> str:
        """Waits for a slot. "" = send it now (already counted); else why it was held back: late | repeat | busy | cross."""
        account, channel, key = str(account), str(channel), norm(text)
        a, now = self._acc(account), self.clock()
        self._clean(a, now)
        prio = priority(why)
        if now - a.texts.get(channel, {}).get(key, -1e9) < REPEAT or any(t[2] == channel and t[3] == key for t in a.waiting):
            return self._held(channel, "repeat", text, why)
        if len(a.waiting) >= BUSY_ALL and prio >= 1 or len(a.waiting) >= BUSY_LOW and prio >= 3:
            return self._held(channel, "busy", text, why)
        self._seq += 1
        ticket = [prio, self._seq, channel, key, elevated]
        a.waiting.append(ticket)
        deadline = now + MAX_WAIT.get(prio, 20.0)
        last_wait = None
        try:
            while True:
                now = self.clock()
                self._clean(a, now)
                wait = self._ready(a, channel, key, elevated, now)
                if wait is None and now >= a.pause_until and self._count(a, now) < self._limit(a, elevated, now):
                    better = [t for t in a.waiting if t is not ticket and (t[0], t[1]) < (prio, ticket[1])
                              and self._ready(a, t[2], t[3], t[4], now) is None]
                    if not better:
                        a.sent.append((now, channel))
                        a.last[channel] = now
                        a.texts.setdefault(channel, {})[key] = now
                        return ""
                last_wait = wait
                if now >= deadline:
                    return self._held(channel, "cross" if last_wait == "cross" else "late", text, why)
                await self.sleep(STEP)
        finally:
            if ticket in a.waiting:
                a.waiting.remove(ticket)

    def note(self, account, channel, text: str) -> None:
        """Something the account typed itself (the streamer, or someone on the bot account): it counts toward the limits."""
        a, now = self._acc(account), self.clock()
        self._clean(a, now)
        a.sent.append((now, str(channel)))
        a.last[str(channel)] = now
        a.texts.setdefault(str(channel), {})[norm(text)] = now

    def twitch_said(self, account, channel, code: str) -> bool:
        """Twitch refused a message as too fast (or 429): slow down. True = this started a slow-down (tell the streamer)."""
        code = str(code or "").lower()
        if not any(w in code for w in ("ratelimit", "rate_limit", "too quickly", "429", "too many")):
            return False
        a, now = self._acc(account), self.clock()
        fresh = now >= a.slow_until
        a.slow_until = now + SLOW_FOR
        a.strikes.append(now)
        while a.strikes and now - a.strikes[0] > STRIKE_WINDOW:
            a.strikes.popleft()
        if len(a.strikes) >= STRIKES:
            a.pause_until = now + PAUSE_FOR
            a.strikes.clear()
        self._st(channel)["slowed"] += 1
        return fresh

    def slowed(self, account) -> bool:
        a = self.accounts.get(str(account))
        return bool(a and self.clock() < max(a.slow_until, a.pause_until))

    def _held(self, channel, reason: str, text: str, why) -> str:
        st = self._st(channel)
        st["held"][reason] = st["held"].get(reason, 0) + 1
        st["last"] = {"at": int(self.clock()), "reason": reason, "why": str(why or "")[:40], "text": str(text)[:120]}
        return reason

    def merged(self, channel, n: int) -> None:
        self._st(channel)["merged"] += max(0, int(n))

    def view(self, channel, account=None) -> dict:
        st = dict(self._st(channel))
        st["held"] = dict(st["held"])
        st["total"] = sum(st["held"].values())
        st["slow_now"] = self.slowed(account) if account is not None else False
        return st


class Merger:
    """Floods become one message: from the `threshold`-th one within `window` seconds, the names are collected for `hold`
    seconds and sent together. Before that each one gets its own normal reply."""

    def __init__(self, threshold: int = 3, window: float = 20.0, hold: float = 8.0, clock=time.time):
        self.threshold, self.window, self.hold, self.clock = threshold, window, hold, clock
        self.times = deque()
        self.names = []
        self.open = False                # a combined message is being collected

    def offer(self, name: str) -> bool:
        """True = it's a flood: the name was added to the combined message (send nothing now)."""
        now = self.clock()
        self.times.append(now)
        while self.times and now - self.times[0] > self.window:
            self.times.popleft()
        if self.open or len(self.times) > self.threshold:
            if name and name not in self.names:
                self.names.append(name)
            return True
        return False

    def start(self) -> bool:
        """True = the caller should schedule the send (once per combined message)."""
        if self.open:
            return False
        self.open = True
        return True

    def take(self) -> list:
        names, self.names, self.open = self.names, [], False
        return names


TEXTS = {
    "en": {"follow": "Thanks for the follows {names}!", "welcome": "Welcome {names}!", "more": "and {n} more", "and": "and"},
    "ar": {"follow": "شكراً عالفولو {names}!", "welcome": "حياكم {names}، نورتوا!", "more": "و{n} غيرهم", "and": "و"},
}
SHOW = 5


def combined(kind: str, names: list, lang: str = "en") -> str:
    T = TEXTS["ar" if lang == "ar" else "en"]
    tags = ["@" + str(n).lstrip("@") for n in names if n]
    if not tags:
        return ""
    sep = "، " if lang == "ar" else ", "
    if len(tags) > SHOW:
        shown = sep.join(tags[:SHOW]) + " " + T["more"].format(n=len(tags) - SHOW)
    elif len(tags) > 1:
        shown = sep.join(tags[:-1]) + " " + T["and"] + (" " if lang != "ar" else "") + tags[-1]
    else:
        shown = tags[0]
    return T[kind].format(names=shown)


GATE = Gate()
