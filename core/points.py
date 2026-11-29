"""1.21.0: Channel points (its own page in the sidebar).

The app makes its own rewards on the streamer's Twitch channel (they never touch rewards the streamer made) and does
what each one says when a viewer buys it:

  fall  Something falls: a random object drops into the Arena and knocks out everyone under it.
  nuke  Nuke: the whole Arena is knocked out (they can !spawn again).
  vip   VIP for the stream: the viewer gets VIP; the app takes it back after the stream (30 minutes after it ended, so a
        short drop keeps it, the same rule as !color). Mods and viewers who already have VIP get their points back.

Turning a reward off (or the whole page off) switches it off on Twitch: viewers stop seeing it. Nothing is ever deleted
on Twitch. A redemption the app can't carry out (the Arena is off or not open in OBS, VIP refused) is refunded.

Settings are the "points" section (kept in a backup). What the app made on Twitch is "points_twitch" (that channel's
reward ids, never in a backup: they belong to that one channel), and the VIPs it gave are "points_vips"."""
import asyncio
import logging
import time

log = logging.getLogger("twitchbot.points")

KINDS = ("fall", "nuke", "vip")
DEFAULTS = {
    "on": False,
    "fall": {"on": True, "cost": 500, "wait": 30},
    "nuke": {"on": True, "cost": 5000, "wait": 300},
    "vip": {"on": True, "cost": 20000, "per": 1},
}
WAITS = {"fall": (0, 15, 30, 60, 120, 300), "nuke": (60, 300, 600, 900, 1800, 3600)}   # seconds between two redemptions (whole channel)
PERS = (1, 2, 3, 5, 10)                                     # VIPs per stream
COST_MAX = 1_000_000
ARENA_KINDS = ("fall", "nuke")
VIP_AFTER = 30 * 60                 # VIPs go 30 minutes after the stream ended
SCOPE = "channel:manage:redemptions"
HELIX = "https://api.twitch.tv/helix/"

TITLES = {
    "en": {"fall": "Something falls", "nuke": "Nuke", "vip": "VIP for the stream"},
    "ar": {"fall": "شي يطيح من السما", "nuke": "نووي", "vip": "VIP لين نهاية البث"},
}
ALT = {"en": " (Arena)", "ar": " (الساحة)"}      # if the streamer already has a reward with that name
PROMPTS = {
    "en": {"fall": "A random object drops into the Arena on stream and knocks out everyone under it.",
           "nuke": "A nuke hits the Arena on stream: everyone in it is knocked out.",
           "vip": "You get VIP until the stream ends."},
    "ar": {"fall": "شي عشوائي يطيح في الساحة على البث ويطيّح كل اللي تحته.",
           "nuke": "قنبلة نووية تضرب الساحة على البث: كل اللي فيها يطيحون.",
           "vip": "تاخذ VIP لين نهاية البث."},
}
REFUNDED = {"en": " (points refunded)", "ar": " (رجعت النقاط)"}
COLORS = {"fall": "#D9822B", "nuke": "#9A1118", "vip": "#8F6CFF"}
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
    out = {"on": bool(data.get("on"))}
    for k in KINDS:
        r = data.get(k) if isinstance(data.get(k), dict) else {}
        d = DEFAULTS[k]
        x = {"on": bool(r.get("on", d["on"])), "cost": _int(r.get("cost", d["cost"]), 1, COST_MAX, "The cost")}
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
    return out


def cfg_of(store) -> dict:
    """The settings with every key filled in (a new install has none saved)."""
    saved = store.get("points") or {}
    out = {"on": bool(saved.get("on", DEFAULTS["on"]))}
    for k in KINDS:
        r = dict(DEFAULTS[k])
        if isinstance(saved.get(k), dict):
            r.update({a: b for a, b in saved[k].items() if a in r})
        out[k] = r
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
    ok = False
    if kind in ARENA_KINDS:
        why = arena_reward(store, kind, login, name)
        ok = not why
        if not ok:
            log.info("Channel points: %s from %s refunded (%s)", kind, login, why)
    elif kind == "vip":
        done, problem = await bot._set_role("vip", uid)
        ok = bool(done)
        if ok:
            vip_add(store, uid, login)
            msg = SAY[lang]["vip"]
        else:
            msg = SAY[lang]["vip_have" if problem in ("already", "is_mod") else "vip_full" if problem == "full" else "vip_fail"]
            if problem == "scopes":
                meta = dict(store.get("points_twitch") or {}, problem="scopes")
                store.save("points_twitch", meta, allow_empty=True)
        try:
            await bot._send(msg.replace("{u}", name), None, why="points:vip", user=name)
        except Exception:
            log.exception("Channel points: couldn't say the VIP line in chat")
    try:
        store.activity.add("event", TITLES[lang][kind] + ("" if ok else REFUNDED[lang]), name)
    except Exception:
        pass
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
