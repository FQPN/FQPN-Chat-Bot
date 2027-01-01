"""1.21.0: Channel points (its own page in the sidebar).

The app makes its own rewards on the streamer's Twitch channel (they never touch rewards the streamer made) and does
what each one says when a viewer buys it:

  fall  Something falls: a random object drops into the Arena and knocks out everyone under it.
  nuke  Nuke: the whole Arena is knocked out (they can !spawn again).
  vip   VIP for the stream: the viewer gets VIP; the app takes it back after the stream (30 minutes after it ended, so a
        short drop keeps it, the same rule as !color). Mods and viewers who already have VIP get their points back.
  to    1.22.1 Timeout: the viewer types @name and that person (a viewer, sub or VIP, never a mod) gets a timeout.
  tomod 1.22.1 Mod timeout (costs more): the same for a mod. Twitch never lets anyone time out a mod, so the app takes
        mod away, times them out, and gives mod back when it ends. What it must give back is saved first
        ("points_remod"), so mod comes back even if the app closed in between.
        Each of the two is paid with channel points or with Bits ("pay"): with Bits the viewer cheers the amount with
        @name in the message (Twitch never refunds Bits, so a refused one only gets a line in chat). The streamer, the
        bot, the buyer and the names in "protect" can never be the target.

Turning a reward off (or the whole page off) switches it off on Twitch: viewers stop seeing it. Nothing is ever deleted
on Twitch. A redemption the app can't carry out (the Arena is off or not open in OBS, VIP refused) is refunded.

Settings are the "points" section (kept in a backup). What the app made on Twitch is "points_twitch" (that channel's
reward ids, never in a backup: they belong to that one channel), and the VIPs it gave are "points_vips"."""
import asyncio
import logging
import time

log = logging.getLogger("twitchbot.points")

KINDS = ("fall", "nuke", "vip", "to", "tomod")
TO_KINDS = ("to", "tomod")
DEFAULTS = {
    "on": False,
    "manual": False,                    # 1.22.1: the streamer and mods Complete/Reject in Twitch's queue (the app only plays the effect)
    "fall": {"on": True, "cost": 500, "wait": 30},
    "nuke": {"on": True, "cost": 5000, "wait": 300},
    "vip": {"on": True, "cost": 20000, "per": 1},
    "to": {"on": False, "cost": 3000, "wait": 60, "pay": "points", "bits": 100, "secs": 30},       # 1.22.1
    "tomod": {"on": False, "cost": 15000, "wait": 300, "pay": "points", "bits": 500, "secs": 30},
}
SECS = (10, 30, 60, 120, 300, 600)          # 1.22.1: how long the timeout is
PAYS = ("points", "bits")
BITS_MAX = 100_000
PROTECT_MAX = 100
WAITS = {"fall": (0, 15, 30, 60, 120, 300), "nuke": (60, 300, 600, 900, 1800, 3600),
         "to": (0, 15, 30, 60, 120, 300), "tomod": (0, 60, 300, 600, 1800, 3600)}   # seconds between two redemptions (whole channel)
PERS = (1, 2, 3, 5, 10)                                     # VIPs per stream
COST_MAX = 1_000_000
ARENA_KINDS = ("fall", "nuke")
VIP_AFTER = 30 * 60                 # VIPs go 30 minutes after the stream ended
SCOPE = "channel:manage:redemptions"
HELIX = "https://api.twitch.tv/helix/"

TITLES = {
    "en": {"fall": "Something falls", "nuke": "Nuke", "vip": "VIP for the stream", "to": "Timeout someone", "tomod": "Timeout a mod"},
    "ar": {"fall": "شي يطيح من السما", "nuke": "نووي", "vip": "VIP لين نهاية البث", "to": "تايم اوت لأحد", "tomod": "تايم اوت لمود"},
}
ALT = {"en": " (Arena)", "ar": " (الساحة)"}      # if the streamer already has a reward with that name
PROMPTS = {
    "en": {"fall": "A random object drops into the Arena on stream and knocks out everyone under it.",
           "nuke": "A nuke hits the Arena on stream: everyone in it is knocked out.",
           "vip": "You get VIP until the stream ends.",
           "to": "Type @name of who gets a {t} timeout (not a mod).",
           "tomod": "Type @name of the mod who gets a {t} timeout. They get mod back after."},
    "ar": {"fall": "شي عشوائي يطيح في الساحة على البث ويطيّح كل اللي تحته.",
           "nuke": "قنبلة نووية تضرب الساحة على البث: كل اللي فيها يطيحون.",
           "vip": "تاخذ VIP لين نهاية البث.",
           "to": "اكتب @اسم اللي ياخذ تايم اوت {t} (مو مود).",
           "tomod": "اكتب @اسم المود اللي ياخذ تايم اوت {t}. يرجع له المود بعدها."},
}
LEFT = {"en": " (left in the queue)", "ar": " (باقي في القائمة)"}      # 1.22.1: "manual" mode, an effect that could not play
REFUNDED = {"en": " (points refunded)", "ar": " (رجعت النقاط)"}
COLORS = {"fall": "#D9822B", "nuke": "#9A1118", "vip": "#8F6CFF", "to": "#E5484D", "tomod": "#00A35C"}
SAY = {
    "en": {"vip": "@{u} is VIP until the end of the stream!",
           "vip_have": "@{u} you already have VIP (or you're a mod), so your points are back.",
           "vip_full": "@{u} there are no VIP spots left on this channel, so your points are back.",
           "vip_fail": "@{u} VIP didn't work this time, so your points are back."},
    "ar": {"vip": "@{u} صار VIP لين نهاية البث!",
           "vip_have": "@{u} عندك VIP من قبل (أو أنت مود)، رجعت لك نقاطك.",
           "vip_full": "@{u} ما بقى مكان VIP في القناة، رجعت لك نقاطك.",
           "vip_fail": "@{u} ما زبط الـ VIP هالمرة، رجعت لك نقاطك."},
}

# 1.22.1: the same lines for "manual" mode, where the app does not refund anything itself
SAYM = {
    "en": {"vip_have": "@{u} you already have VIP (or you're a mod), so it wasn't given. The streamer or a mod will sort your points.",
           "vip_full": "@{u} there are no VIP spots left on this channel. The streamer or a mod will sort your points.",
           "vip_fail": "@{u} VIP didn't work this time. The streamer or a mod will sort your points."},
    "ar": {"vip_have": "@{u} عندك VIP من قبل (أو أنت مود)، فما انعطى. الستريمر أو أحد المودز يرتب لك نقاطك.",
           "vip_full": "@{u} ما بقى مكان VIP في القناة. الستريمر أو أحد المودز يرتب لك نقاطك.",
           "vip_fail": "@{u} ما زبط الـ VIP هالمرة. الستريمر أو أحد المودز يرتب لك نقاطك."},
}


# 1.22.1: Timeout / Mod timeout. {b} = who paid, {t} = the target, {s} = how long, {n} = Bits needed.
# A refusal gets a tail: points back (TAIL), the streamer sorts it in manual mode (TAILM), or nothing with Bits.
SAYT = {
    "en": {"done": "@{b} gave @{t} a {s} timeout!",
           "done_mod": "@{b} gave mod @{t} a {s} timeout! Mod comes back after.",
           "noname": "@{b} type @name of who should get the timeout.",
           "self": "@{b} you can't time yourself out.",
           "protected": "@{t} can't be timed out with this.",
           "notfound": "@{b} nobody called {t} was found on Twitch.",
           "is_mod": "@{t} is a mod: that needs the mod timeout.",
           "not_mod": "@{t} isn't a mod: use the normal timeout.",
           "bits_mod": "@{b} a mod timeout needs {n} Bits.",
           "fail": "@{b} the timeout didn't work this time."},
    "ar": {"done": "@{b} عطى @{t} تايم اوت {s}!",
           "done_mod": "@{b} عطى المود @{t} تايم اوت {s}! يرجع له المود بعدها.",
           "noname": "@{b} اكتب @اسم اللي تبي تعطيه تايم اوت.",
           "self": "@{b} ما تقدر تعطي نفسك تايم اوت.",
           "protected": "@{t} ما ينعطى تايم اوت بهذي.",
           "notfound": "@{b} ما لقيت أحد اسمه {t} في تويتش.",
           "is_mod": "@{t} مود: يبي له تايم اوت المود.",
           "not_mod": "@{t} مو مود: استخدم التايم اوت العادي.",
           "bits_mod": "@{b} تايم اوت المود يبي له {n} بتس.",
           "fail": "@{b} ما زبط التايم اوت هالمرة."},
}
TAIL = {"en": " Your points are back.", "ar": " رجعت لك نقاطك."}
TAILM = {"en": " The streamer or a mod will sort your points.", "ar": " الستريمر أو أحد المودز يرتب لك نقاطك."}
SECS_TEXT = {"en": {10: "10 second", 30: "30 second", 60: "1 minute", 120: "2 minute", 300: "5 minute", 600: "10 minute"},
             "ar": {10: "10 ثواني", 30: "30 ثانية", 60: "دقيقة", 120: "دقيقتين", 300: "5 دقايق", 600: "10 دقايق"}}
REMOD_GIVEUP = 24 * 3600            # a mod that can't be given back for a day (banned since) is let go
_NAME = __import__("re").compile(r"^[a-z0-9_]{1,25}$")


def secs_text(secs: int, lang: str) -> str:
    return SECS_TEXT[lang].get(int(secs)) or (f"{int(secs)} second" if lang == "en" else f"{int(secs)} ثانية")


class PointsError(ValueError):
    pass


def _int(v, lo, hi, name):
    try:
        n = int(v)
    except (TypeError, ValueError):
        raise PointsError(f"{name} must be a number.")
    if n < lo or n > hi:
        raise PointsError(f"{name} must be between {lo:,} and {hi:,}.")
    return n


def validate(data) -> dict:
    """The page's save: every key checked, anything unknown dropped."""
    if not isinstance(data, dict):
        raise PointsError("The channel points settings are invalid.")
    out = {"on": bool(data.get("on")), "manual": bool(data.get("manual"))}
    for k in KINDS:
        r = data.get(k) if isinstance(data.get(k), dict) else {}
        d = DEFAULTS[k]
        x = {"on": bool(r.get("on", d["on"])), "cost": _int(r.get("cost", d["cost"]), 1, COST_MAX, "The cost")}
        if k in TO_KINDS:
            pay = str(r.get("pay", d["pay"]))
            if pay not in PAYS:
                raise PointsError("Pick channel points or Bits.")
            secs = _int(r.get("secs", d["secs"]), 1, 86400, "The timeout")
            if secs not in SECS:
                raise PointsError("Pick one of the timeouts in the list.")
            x.update(pay=pay, bits=_int(r.get("bits", d["bits"]), 1, BITS_MAX, "The Bits"), secs=secs)
        if k in WAITS:
            w = _int(r.get("wait", d["wait"]), 0, 86400, "The wait")
            if w not in WAITS[k]:
                raise PointsError("Pick one of the waits in the list.")
            x["wait"] = w
        else:
            p = _int(r.get("per", d["per"]), 1, 100, "VIPs per stream")
            if p not in PERS:
                raise PointsError("Pick one of the numbers in the list.")
            x["per"] = p
        out[k] = x
    out["protect"] = clean_names(data.get("protect"))
    return out


def clean_names(v) -> list:
    """1.22.1: the names that can never get a timeout from these rewards (Twitch logins, no @, at most 100)."""
    if isinstance(v, str):
        v = v.replace(",", " ").split()
    out = []
    for n in (v if isinstance(v, (list, tuple)) else []):
        n = str(n or "").strip().lstrip("@").lower()
        if _NAME.match(n) and n not in out:
            out.append(n)
    return out[:PROTECT_MAX]


def cfg_of(store) -> dict:
    """The settings with every key filled in (a new install has none saved)."""
    saved = store.get("points") or {}
    out = {"on": bool(saved.get("on", DEFAULTS["on"])), "manual": bool(saved.get("manual", DEFAULTS["manual"]))}
    for k in KINDS:
        r = dict(DEFAULTS[k])
        if isinstance(saved.get(k), dict):
            r.update({a: b for a, b in saved[k].items() if a in r})
        out[k] = r
    out["protect"] = clean_names(saved.get("protect"))
    return out


def lang_of(store) -> str:
    return "ar" if (store.get("ui") or {}).get("language") == "ar" else "en"


def arena_on(store) -> bool:
    from . import arena
    return bool(arena.cfg_of(store).get("on"))


def wanted(store) -> dict:
    """kind -> what the reward should look like on Twitch now (title, cost, on/off, wait or per-stream limit)."""
    c = cfg_of(store)
    lang = lang_of(store)
    ar_on = arena_on(store)
    out = {}
    for k in KINDS:
        r = c[k]
        body = {"title": TITLES[lang][k], "cost": int(r["cost"]), "prompt": PROMPTS[lang][k], "background_color": COLORS[k],
                "is_enabled": bool(c["on"] and r["on"] and (ar_on or k not in ARENA_KINDS)),
                "is_user_input_required": False, "should_redemptions_skip_request_queue": False}
        if k in TO_KINDS:           # 1.22.1: the viewer types @name; paid with Bits = the channel points reward is off
            body["prompt"] = PROMPTS[lang][k].replace("{t}", secs_text(r["secs"], lang))
            body["is_user_input_required"] = True
            body["is_enabled"] = bool(body["is_enabled"] and r.get("pay") == "points")
        if k in WAITS:
            body["is_global_cooldown_enabled"] = int(r["wait"]) > 0
            body["global_cooldown_seconds"] = max(1, int(r["wait"]))
            body["is_max_per_stream_enabled"] = False
        else:
            body["is_global_cooldown_enabled"] = False
            body["is_max_per_stream_enabled"] = True
            body["max_per_stream"] = int(r["per"])
        out[k] = body
    return out


def kind_of(store, reward_id: str) -> str:
    """Which of the app's rewards this Twitch reward is ("" = not one of ours: the streamer's own rewards are left alone)."""
    ids = (store.get("points_twitch") or {}).get("ids") or {}
    rid = str(reward_id or "")
    return next((k for k, v in ids.items() if v and v == rid), "") if rid else ""


# ---------- Twitch ----------

class Twitch:
    """The channel account's Helix calls (only the channel itself may manage its rewards and VIPs).
    `http(method, url, params, body) -> (status, json)` can be swapped for tests."""

    def __init__(self, token_fn, client_id: str, owner_id: str, http=None):
        self.token_fn = token_fn
        self.client_id = client_id
        self.owner_id = str(owner_id)
        self.http = http or self._http

    async def _http(self, method, url, params, body):
        import aiohttp
        tok = (self.token_fn() or {}).get("access_token") or ""
        headers = {"Authorization": f"Bearer {tok}", "Client-Id": self.client_id}
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=12)) as s:
            async with s.request(method, url, params=params, headers=headers, json=body) as r:
                try:
                    data = await r.json(content_type=None)
                except Exception:
                    data = {}
                return r.status, (data if isinstance(data, dict) else {})

    async def call(self, method, path, params=None, body=None):
        q = dict(params or {}, broadcaster_id=self.owner_id)
        try:
            return await self.http(method, HELIX + path, q, body)
        except (asyncio.TimeoutError, OSError) as e:
            log.warning("Channel points: couldn't reach Twitch (%s)", e.__class__.__name__)
            return 0, {}
        except Exception as e:      # aiohttp's own errors
            log.warning("Channel points: couldn't reach Twitch (%s)", e.__class__.__name__)
            return 0, {}


def _problem(status: int, data: dict) -> str:
    msg = str((data or {}).get("message") or "").lower()
    if status == 0:
        return "net"
    if status == 401 or "scope" in msg or "oauth" in msg or "token" in msg:
        return "scopes"
    if status == 403 and ("partner" in msg or "affiliate" in msg):
        return "affiliate"
    if status == 403:
        return "scopes"
    if "duplicate" in msg or "same title" in msg:
        return "dup"
    if "maximum" in msg and "reward" in msg:
        return "full"
    return f"twitch {status}"


def has_scope(token: dict) -> bool:
    """False only when the saved login lists its permissions and this one isn't there (an older login: log in again)."""
    sc = (token or {}).get("scopes")
    if not sc:
        return True
    if isinstance(sc, str):
        sc = sc.split()
    return SCOPE in sc


async def sync(store, tw: Twitch) -> str:
    """Makes Twitch match the page: creates what's missing, updates the rest. Returns "" or a problem
    (scopes | affiliate | dup | full | net | twitch NNN). Remembers the problem for the page."""
    meta = dict(store.get("points_twitch") or {})
    ids = dict(meta.get("ids") or {})
    want = wanted(store)
    lang = lang_of(store)
    problem = ""
    if not cfg_of(store)["on"] and not any(ids.values()):
        _note(store, meta, ids, "")            # never switched on: nothing to make
        return ""
    for k in KINDS:
        body = dict(want[k])
        rid = ids.get(k)
        if rid:
            st, data = await tw.call("PATCH", "channel_points/custom_rewards", {"id": rid}, body)
            if st == 404:                        # the streamer deleted it on Twitch: make it again (if it's wanted)
                rid = ids[k] = ""
            elif st == 400 and _problem(st, data) == "dup":
                body["title"] = TITLES[lang][k] + ALT[lang]
                st, data = await tw.call("PATCH", "channel_points/custom_rewards", {"id": rid}, body)
            if rid and st != 200:
                problem = problem or _problem(st, data)
                if problem in ("scopes", "net"):
                    break
                continue
        if not rid:
            if not body["is_enabled"]:
                continue                         # never made one that is off
            st, data = await tw.call("POST", "channel_points/custom_rewards", None, body)
            if st == 400 and _problem(st, data) == "dup":
                body["title"] = TITLES[lang][k] + ALT[lang]
                st, data = await tw.call("POST", "channel_points/custom_rewards", None, body)
            if st == 200 and (data.get("data") or []):
                ids[k] = str(data["data"][0].get("id") or "")
            else:
                problem = problem or _problem(st, data)
                if problem in ("scopes", "affiliate", "net"):
                    break
    _note(store, meta, ids, problem)
    return problem


def _note(store, meta, ids, problem):
    meta = dict(meta, ids=ids, problem=problem, at=int(time.time()))
    if meta != (store.get("points_twitch") or {}):
        store.save("points_twitch", meta, allow_empty=True)


async def finish(tw: Twitch, reward_id: str, redemption_id: str, ok: bool) -> bool:
    """Marks a redemption done (FULFILLED) or refunds it (CANCELED)."""
    st, _ = await tw.call("PATCH", "channel_points/custom_rewards/redemptions", {"reward_id": reward_id, "id": redemption_id},
                          {"status": "FULFILLED" if ok else "CANCELED"})
    if st != 200:
        log.warning("Channel points: couldn't mark the redemption %s (Twitch answered %s)", "done" if ok else "refunded", st)
    return st == 200


def status(store) -> dict:
    meta = store.get("points_twitch") or {}
    from . import arena
    return {"problem": str(meta.get("problem") or ""), "made": {k: bool((meta.get("ids") or {}).get(k)) for k in KINDS},
            "at": int(meta.get("at") or 0), "arena": arena_on(store), "overlay": arena.ARENA.overlay_open(),
            "vips": len((store.get("points_vips") or {}).get("items") or [])}


# ---------- what a redemption does ----------

def arena_reward(store, kind: str, login: str, name: str, test: bool = False) -> str:
    """Something falls / Nuke into the Arena. Returns "" (done) or why not: "arena_off" | "no_overlay"."""
    from . import arena
    if not arena_on(store):
        return "arena_off"
    if not test and not arena.ARENA.overlay_open():
        return "no_overlay"
    arena.ARENA.reward(kind, login, name)
    return ""


def vip_add(store, uid: str, login: str, now=None) -> None:
    v = dict(store.get("points_vips") or {})
    items = [x for x in (v.get("items") or []) if isinstance(x, dict) and str(x.get("uid")) != str(uid)]
    items.append({"uid": str(uid), "login": str(login or "").lower(), "at": int(time.time() if now is None else now)})
    v["items"] = items[-200:]
    store.save("points_vips", v, allow_empty=True)


def vip_drop(store, uid: str) -> None:
    v = dict(store.get("points_vips") or {})
    v["items"] = [x for x in (v.get("items") or []) if str(x.get("uid")) != str(uid)]
    store.save("points_vips", v, allow_empty=True)


def vip_tick(store, live: bool, was_live: bool, now=None) -> list:
    """At every live check: while live, note the time (at most once a minute). 30 minutes after the stream ended
    (a short drop keeps them), returns the VIPs given before it ended: the caller takes them back. A VIP bought
    after the stream (for the next one) stays."""
    now = time.time() if now is None else now
    v = dict(store.get("points_vips") or {})
    if live:
        if now - float(v.get("seen") or 0) >= 60:
            v["seen"] = int(now)
            v.pop("ended", None)
            store.save("points_vips", v, allow_empty=True)
        return []
    if was_live:
        v["ended"] = int(now)
        store.save("points_vips", v, allow_empty=True)
    end = float(v.get("ended") or v.get("seen") or 0)       # (the app was closed while live: the last time it saw it live)
    if not end or now - end < VIP_AFTER:
        return []
    return [x for x in (v.get("items") or []) if isinstance(x, dict) and float(x.get("at") or 0) <= end + 120]   # ("seen" is noted once a minute)


async def redeem(bot, kind: str, payload) -> None:
    """One redemption of one of the app's rewards (bot = the TwitchBot: store, _set_role, _send, points_tw)."""
    store = bot.store
    user = getattr(payload, "user", None)
    login = str(getattr(user, "name", "") or "").lower()
    name = str(getattr(user, "display_name", "") or login)
    uid = str(getattr(user, "id", "") or "")
    rid = str(getattr(getattr(payload, "reward", None), "id", "") or "")
    lang = lang_of(store)
    manual = bool(cfg_of(store).get("manual"))       # 1.22.1: leave the redemption in Twitch's queue (the streamer and mods Complete or Reject it)
    ok = False
    if kind in ARENA_KINDS:
        why = arena_reward(store, kind, login, name)
        ok = not why
        if not ok:
            log.info("Channel points: %s from %s %s (%s)", kind, login, "left in the queue" if manual else "refunded", why)
    elif kind in TO_KINDS:
        ok = await timeout_reward(bot, kind, login, name, str(getattr(payload, "user_input", "") or ""), "manual" if manual else "points")
    elif kind == "vip":
        done, problem = await bot._set_role("vip", uid)
        ok = bool(done)
        if ok:
            vip_add(store, uid, login)
            msg = SAY[lang]["vip"]
        else:
            msg = (SAYM if manual else SAY)[lang]["vip_have" if problem in ("already", "is_mod") else "vip_full" if problem == "full" else "vip_fail"]
            if problem == "scopes":
                meta = dict(store.get("points_twitch") or {}, problem="scopes")
                store.save("points_twitch", meta, allow_empty=True)
        try:
            await bot._send(msg.replace("{u}", name), None, why="points:vip", user=name)
        except Exception:
            log.exception("Channel points: couldn't say the VIP line in chat")
    try:
        store.activity.add("event", TITLES[lang][kind] + ("" if ok else (LEFT if manual else REFUNDED)[lang]), name)
    except Exception:
        pass
    if manual:
        return                  # 1.22.1: the app does not Complete or refund: the streamer and the mods do, in Twitch's queue
    await finish(bot.points_tw, rid, str(getattr(payload, "id", "") or ""), ok)


async def take_back_vips(bot, items) -> None:
    """The stream's VIPs go. One that isn't VIP any more (the streamer removed it) is just forgotten; a network
    problem keeps it for the next check."""
    for x in items:
        done, problem = await bot._set_role("unvip", x.get("uid"))
        if done or problem in ("already", "banned"):
            vip_drop(bot.store, x.get("uid"))
            log.info("Channel points: VIP for the stream taken back from %s", x.get("login"))
        await asyncio.sleep(0.4)


# ---------- 1.22.1: Timeout / Mod timeout ----------

def target_of(text: str, need_at: bool = False) -> str:
    """The login a viewer typed: "@name" anywhere (or, for channel points, just the first word). "" = none."""
    import re
    m = re.search(r"@([A-Za-z0-9_]{1,25})\b", str(text or ""))
    if m:
        return m.group(1).lower()
    if need_at:
        return ""
    w = str(text or "").strip().split()
    n = w[0].lower() if w else ""
    return n if _NAME.match(n) else ""


async def is_mod(bot, uid: str):
    """True / False, or None when Twitch couldn't say (the channel's own login asks: it can manage its mods)."""
    try:
        st, data = await bot.points_tw.call("GET", "moderation/moderators", {"user_id": str(uid)})
    except Exception:
        return None
    if st != 200:
        return None
    return bool(data.get("data"))


async def _check(bot, text: str, buyer: str, need_at: bool):
    """Who it's for: (login, uid, name, mod, why). why "" = go on."""
    store = bot.store
    login = target_of(text, need_at)
    if not login:
        return "", "", "", None, "noname"
    if login == buyer:
        return login, "", login, None, "self"
    me = str((getattr(bot, "account", None) or {}).get("login") or "").lower()
    botl = str((getattr(bot, "bot_account", None) or {}).get("login") or "").lower()
    snd = getattr(bot, "sender", None)
    if login in (me, botl, str(getattr(snd, "login", "") or "").lower()) or login in cfg_of(store)["protect"]:
        return login, "", login, None, "protected"
    uid, name = await bot._uid_of(login)
    if not uid:
        return login, "", login, None, "notfound"
    return login, str(uid), name or login, await is_mod(bot, uid), ""


async def _ban(bot, uid: str, secs: int, why: str) -> bool:
    return await bot._mod_api("POST", "moderation/bans", {}, {"data": {"user_id": str(uid), "duration": int(secs), "reason": why}})


def remod_add(store, uid: str, login: str, due: float) -> None:
    v = dict(store.get("points_remod") or {})
    items = [x for x in (v.get("items") or []) if isinstance(x, dict) and str(x.get("uid")) != str(uid)]
    items.append({"uid": str(uid), "login": login, "due": int(due), "at": int(time.time())})
    v["items"] = items[-200:]
    store.save("points_remod", v, allow_empty=True)


def remod_drop(store, uid: str) -> None:
    v = dict(store.get("points_remod") or {})
    v["items"] = [x for x in (v.get("items") or []) if str(x.get("uid")) != str(uid)]
    store.save("points_remod", v, allow_empty=True)


async def remod_due(bot, now=None) -> int:
    """Gives mod back to everyone whose timeout has ended (at every live check, so also right after the app starts).
    A network problem, or "banned" (still timed out: the streamer may have made it longer), keeps them for the next
    check; after a day it gives up (logged). Returns how many got mod back."""
    now = time.time() if now is None else now
    n = 0
    n += await _revip_due(bot, now)
    for x in list((bot.store.get("points_remod") or {}).get("items") or []):
        if not isinstance(x, dict) or float(x.get("due") or 0) > now:
            continue
        done, problem = await bot._set_role("mod", x.get("uid"))
        if done or problem in ("already", "is_vip"):
            if problem == "is_vip":
                log.warning("Channel points: %s has VIP now, so mod wasn't given back", x.get("login"))
            remod_drop(bot.store, x.get("uid"))
            n += 1 if done else 0
            log.info("Channel points: mod given back to %s", x.get("login"))
        elif now - float(x.get("due") or 0) > REMOD_GIVEUP:
            remod_drop(bot.store, x.get("uid"))
            log.warning("Channel points: couldn't give mod back to %s for a day (%s), so it was let go", x.get("login"), problem)
    return n


# 1.22.4: VIPs timed out by «صيد؟». They keep VIP during a timeout; this puts it back if Twitch took it. Its own section:
# an older version of the app would give everyone in "points_remod" mod.
def revip_add(store, uid: str, login: str, due: float) -> None:
    items = [x for x in ((store.get("points_revip") or {}).get("items") or []) if isinstance(x, dict) and str(x.get("uid")) != str(uid)]
    bought = any(str(x.get("uid")) == str(uid) for x in (store.get("points_vips") or {}).get("items") or [])
    items.append({"uid": str(uid), "login": login, "due": int(due), "bought": bought})
    store.save("points_revip", {"items": items[-200:]}, allow_empty=True)


def revip_drop(store, uid: str) -> None:
    items = [x for x in ((store.get("points_revip") or {}).get("items") or []) if str(x.get("uid")) != str(uid)]
    store.save("points_revip", {"items": items}, allow_empty=True)


async def _revip_due(bot, now: float) -> int:
    n = 0
    for x in list((bot.store.get("points_revip") or {}).get("items") or []):
        if not isinstance(x, dict) or float(x.get("due") or 0) > now:
            continue
        uid = str(x.get("uid"))
        if x.get("bought") and not any(str(v.get("uid")) == uid for v in (bot.store.get("points_vips") or {}).get("items") or []):
            revip_drop(bot.store, uid)              # VIP for the stream ended meanwhile: it isn't given again
            continue
        done, problem = await bot._set_role("vip", uid)
        if done or problem in ("already", "is_mod", "scopes") or now - float(x.get("due") or 0) > REMOD_GIVEUP:
            revip_drop(bot.store, uid)
            n += 1 if done else 0
            if done:
                log.info("Hunt: VIP given back to %s", x.get("login"))
    return n


def roles_waiting(store, uid: str = "") -> bool:
    """Is someone (or this person) still waiting to get mod or VIP back?"""
    return any(not uid or str(x.get("uid")) == str(uid) for k in ("points_remod", "points_revip")
               for x in (store.get(k) or {}).get("items") or [] if isinstance(x, dict))


async def _remod_later(bot, uid: str, due: float) -> None:
    await asyncio.sleep(max(0.0, due - time.time()) + 0.5)
    for pause in (2, 4, 8, 0):                  # Twitch can say "still timed out" for a moment after the end
        try:
            await remod_due(bot)
        except Exception:
            log.exception("Channel points: giving mod back failed (the next live check tries again)")
        if not pause or not roles_waiting(bot.store, uid):
            return
        await asyncio.sleep(pause)


def back_later(bot, uid: str, due: float) -> None:
    if hasattr(bot, "_side"):
        bot._side(_remod_later(bot, uid, due))          # (stopped when the bot closes; the next live check goes on)
    else:
        asyncio.create_task(_remod_later(bot, uid, due))


async def timeout_mod(bot, uid: str, login: str, secs: int, why: str) -> str:
    """Takes mod, times out, and gives mod back when it ends (Twitch never times out a mod). "" = done, else why not
    (fail | not_mod). Who they are is saved before mod is taken, and only forgotten once they surely have it."""
    remod_add(bot.store, uid, login, time.time() + secs + 3)
    done, problem = await bot._set_role("unmod", uid)
    if not done:
        if problem == "net":                            # no answer: mod may be gone, so it's given again to be sure
            remod_add(bot.store, uid, login, time.time())
            back_later(bot, uid, time.time())
            return "fail"
        remod_drop(bot.store, uid)
        return "not_mod" if problem == "already" else "fail"
    ok = await _ban(bot, uid, secs, why)
    if not ok:                                          # Twitch can take a moment to see they aren't a mod any more
        await asyncio.sleep(1.5)
        ok = await _ban(bot, uid, secs, why)
    if not ok:
        done, problem = await bot._set_role("mod", uid)
        if done or problem == "already":
            remod_drop(bot.store, uid)
        else:                                           # it didn't come back at once: tried again until it does
            remod_add(bot.store, uid, login, time.time())
            back_later(bot, uid, time.time() + 2)
        return "fail"
    remod_add(bot.store, uid, login, time.time() + secs + 1)
    back_later(bot, uid, time.time() + secs + 1)
    return ""


async def _apply(bot, kind: str, uid: str, login: str, secs: int, buyer_name: str) -> str:
    """Does the timeout. "" = done, else why not (fail | not_mod)."""
    why = f"Channel points: {TITLES['en'][kind]} by {buyer_name}"
    if kind == "to":
        return "" if await _ban(bot, uid, secs, why) else "fail"
    return await timeout_mod(bot, uid, login, secs, why)


async def _say(bot, key: str, how: str, b: str, t: str = "", s: str = "", n: int = 0) -> None:
    lang = lang_of(bot.store)
    msg = SAYT[lang][key].replace("{b}", b).replace("{t}", t).replace("{s}", s).replace("{n}", f"{n:,}")
    if not key.startswith("done") and key != "bits_mod":
        msg += {"points": TAIL, "manual": TAILM}.get(how, {"en": "", "ar": ""})[lang]
    try:
        await bot._send(msg, None, why="points:timeout", user=b)
    except Exception:
        log.exception("Channel points: couldn't say the timeout line in chat")


async def timeout_reward(bot, kind: str, buyer: str, buyer_name: str, text: str, how: str) -> bool:
    """A Timeout / Mod timeout bought with channel points (how = points | manual). True = done."""
    r = cfg_of(bot.store)[kind]
    login, uid, name, mod, why = await _check(bot, text, buyer, False)
    if not why:
        if kind == "to" and mod is True:
            why = "is_mod"
        elif kind == "tomod" and mod is False:
            why = "not_mod"
    if not why:
        why = await _apply(bot, kind, uid, login, int(r["secs"]), buyer_name)
    lang = lang_of(bot.store)
    if why:
        log.info("Channel points: %s from %s for %s not done (%s)", kind, buyer, login or "-", why)
        await _say(bot, why, how, buyer_name, name or login)
        return False
    await _say(bot, "done_mod" if kind == "tomod" else "done", how, buyer_name, name, secs_text(r["secs"], lang))
    return True


async def cheer(bot, bits: int, buyer: str, buyer_name: str, text: str) -> bool:
    """1.22.1: Bits with @name in the message, when a Timeout is paid with Bits. A cheer without @name, or under the
    smallest amount, is just a cheer (nothing is said). True = a timeout was given."""
    c = cfg_of(bot.store)
    if not c["on"]:
        return False
    live = {k: c[k] for k in TO_KINDS if c[k].get("on") and c[k].get("pay") == "bits"}
    if not live or bits < min(int(r["bits"]) for r in live.values()) or not target_of(text, True):
        return False
    login, uid, name, mod, why = await _check(bot, text, buyer, True)
    kind = ""
    if not why:
        if mod is True or (mod is None and "to" not in live):
            kind = "tomod" if "tomod" in live and bits >= int(live["tomod"]["bits"]) else ""
            if not kind:
                why = "bits_mod" if "tomod" in live else "is_mod"
        else:
            kind = "to" if "to" in live and bits >= int(live["to"]["bits"]) else ""
            if not kind:
                return False                # a cheer that mentions someone, not a timeout
    if not why:
        why = await _apply(bot, kind, uid, login, int(live[kind]["secs"]), buyer_name)
    lang = lang_of(bot.store)
    if why:
        log.info("Channel points: Bits timeout from %s for %s not done (%s)", buyer, login or "-", why)
        await _say(bot, why, "bits", buyer_name, name or login, n=int(live.get("tomod", {}).get("bits") or 0))
        return False
    await _say(bot, "done_mod" if kind == "tomod" else "done", "bits", buyer_name, name, secs_text(live[kind]["secs"], lang))
    try:
        bot.store.activity.add("event", TITLES[lang][kind] + " (Bits)", buyer_name)
    except Exception:
        pass
    return True
