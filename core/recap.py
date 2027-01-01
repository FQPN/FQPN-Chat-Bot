"""1.22.4: the stream recap (Overlays > Stream recap): a page for the ending scene in OBS that sums up the stream: numbers,
awards, the Arena's top three as 3D characters, and the new followers' names.

Settings ("recap"): on, the style, the colour, the title, the characters, which numbers and awards show and in what order.
What happened this stream ("recap_data") is kept here as it happens and starts over with every new stream; messages,
chatters, follows, subs and Bits come from Stream stats (core/chatstats.py). The Arena's knockouts happen inside the overlay
in OBS, so it reports them while it asks for news (see knockouts). The page itself is core/recap_page.py."""
import re
import time

from . import blocks, greetings

SECTION = "recap"
DATA = "recap_data"
STYLES = ("app", "poster", "stage", "scenes")
KINDS = ("arena", "polars", "soldiers", "bears", "cats", "ducks", "skeletons", "bags", "rabbits")     # arena = the Arena's own
NUMBERS = ("msg", "cht", "fol", "sub", "bit", "top")
AWARDS = ("chat", "game", "first", "raid", "gift", "hunt")
SHOW_MAX = 4                    # numbers, and awards, on screen
TITLE_MAX = 24
NAMES_MAX = 60                  # new followers remembered for the bar
PEOPLE_MAX = 3000               # people remembered per award
LIVE_REPORTER = 10              # seconds: one open overlay reports the knockouts; another takes over when it's gone this long
DEFAULTS = {"on": False, "style": "app", "color": "#c20f1c", "title": "", "kind": "arena",
            "num_order": list(NUMBERS), "nums": ["msg", "cht", "fol", "sub"],
            "award_order": list(AWARDS), "awards": ["chat", "game", "first", "raid"],
            "three": True, "followers": True, "confetti": True}
_HEX = re.compile(r"#[0-9a-f]{6}")
REPLAY = {"n": 0}               # «Play it on stream» was pressed this many times (the open page watches it)
_REPORTER = {"id": "", "at": 0.0}


# ------------------------------------------------------------------ settings
def _order(v, all_keys) -> list:
    out = [k for k in v if k in all_keys] if isinstance(v, list) else []
    out = list(dict.fromkeys(out))
    return out + [k for k in all_keys if k not in out]


def _some(v, all_keys, default, least) -> list:
    if not isinstance(v, list):
        return list(default)
    out = list(dict.fromkeys(k for k in v if k in all_keys))[:SHOW_MAX]
    return out if len(out) >= least else list(default)


def validate(data) -> dict:
    """Every setting checked; anything missing or unknown falls back to the default."""
    d = data if isinstance(data, dict) else {}
    out = {"on": d.get("on") is True,
           "style": d.get("style") if d.get("style") in STYLES else DEFAULTS["style"],
           "kind": d.get("kind") if d.get("kind") in KINDS else DEFAULTS["kind"],
           "title": re.sub(r"\s+", " ", str(d.get("title") or "")).strip()[:TITLE_MAX]}
    color = str(d.get("color") or "").strip().lower()
    out["color"] = color if _HEX.fullmatch(color) else DEFAULTS["color"]
    out["num_order"], out["award_order"] = _order(d.get("num_order"), NUMBERS), _order(d.get("award_order"), AWARDS)
    out["nums"] = _some(d.get("nums"), NUMBERS, DEFAULTS["nums"], 1)
    out["awards"] = _some(d.get("awards"), AWARDS, DEFAULTS["awards"], 0)
    for k in ("three", "followers", "confetti"):
        out[k] = d[k] is True if k in d else DEFAULTS[k]
    return out


def cfg_of(store) -> dict:
    return validate(store.get(SECTION) or {})


# ------------------------------------------------------------------ what happened this stream
def _empty(sid) -> dict:
    return {"id": sid, "peak": 0, "secs": 0, "followers": [], "raid": None, "gifts": {}, "games": {}, "hunt": {}, "ko": {}}


def _data(store) -> dict:
    d = store.get(DATA)
    d = d if isinstance(d, dict) else {}
    out = _empty(d.get("id"))
    for k, v in out.items():
        if k in d and isinstance(d[k], type(v)) or k == "raid" and isinstance(d.get("raid"), dict):
            out[k] = d[k].copy() if isinstance(d[k], (dict, list)) else d[k]
    return out


def _edit(store, sid, fn) -> None:
    """Changes this stream's notes (a new stream starts empty). Nothing is written when nothing changed."""
    if not sid:
        return                          # offline: nothing counts
    d = _data(store)
    fresh = d["id"] != sid
    if fresh:
        d = _empty(sid)
    if fn(d) is not False or fresh:
        store.save(DATA, d, allow_empty=True)


def _add(people: dict, key: str, name: str, n: int) -> None:
    old = people.get(key) or [name, 0]
    people[key] = [str(name or old[0])[:40], int(old[1]) + int(n)] + list(old[2:])
    if len(people) > PEOPLE_MAX:
        for k in sorted(people, key=lambda k: people[k][1])[:len(people) - PEOPLE_MAX]:
            people.pop(k, None)


def event(store, sid, key, value, user, login) -> None:
    """A Twitch event: a follow's name, the biggest raid, gifted subs."""
    login = str(login or "").lower()

    def go(d):
        if key == "follow" and user:
            if user in d["followers"]:
                return False
            d["followers"] = (d["followers"] + [str(user)[:40]])[-NAMES_MAX:]
        elif key == "raid" and login:
            if int(value or 0) <= int((d["raid"] or {}).get("n") or 0):
                return False
            d["raid"] = {"name": str(user)[:40], "login": login, "n": int(value or 0)}
        elif key == "gift_sub" and login:                   # (an anonymous gift has no login: nobody to thank by name)
            _add(d["gifts"], login, user, max(1, int(value or 1)))
        else:
            return False
    if key in ("follow", "raid", "gift_sub"):
        _edit(store, sid, go)


def win(store, sid, what: str, key: str, name: str) -> None:
    """what: "games" (a mini game won) or "hunt" (a catch in «صيد؟»)."""
    _edit(store, sid, lambda d: _add(d[what], str(key), name, 1))


def tick(store, sid, viewers: int, secs: float) -> None:
    """After every live check: the most viewers, and how long the stream has been on."""
    def go(d):
        d["peak"], d["secs"] = max(int(d["peak"]), int(viewers or 0)), int(max(0, secs))
    _edit(store, sid, go)


def knockouts(store, sid, who: str, text: str, players: dict, now=None) -> None:
    """The Arena overlay's report: "login:look:colour,..." one for each knockout since it last asked. who = that overlay's own
    random name: with two open (two scenes in OBS), only one of them counts. Only people who really typed !spawn count."""
    now = time.time() if now is None else now
    who = str(who or "")[:40]
    if not who:
        return
    if _REPORTER["id"] != who and now - _REPORTER["at"] < LIVE_REPORTER:
        return
    _REPORTER.update(id=who, at=now)
    hits = []
    for part in str(text or "")[:2000].split(","):
        bits = part.split(":")
        login = bits[0].strip().lower()
        if len(bits) == 3 and login in players:
            look = int(bits[1]) if bits[1].isascii() and bits[1].isdigit() and len(bits[1]) < 8 else 0
            hits.append((login, look, "#" + bits[2].lower() if _HEX.fullmatch("#" + bits[2].lower()) else ""))
    if not hits:
        return

    def go(d):
        for login, look, color in hits[:60]:
            _add(d["ko"], login, players.get(login) or login, 1)
            if login in d["ko"]:
                d["ko"][login] = d["ko"][login][:2] + [look, color]
    _edit(store, sid, go)


def session_seconds(s: dict, now=None) -> float:
    """How long the stream was on, from the stream messages' session (core/stream.py): drops in between don't count."""
    now = time.time() if now is None else now
    s = s or {}
    total = float(s.get("live_seconds") or 0)
    if s.get("state") in ("live", "gap") and s.get("seg_start"):
        total += max(0.0, float(s.get("offline_since") or now) - float(s["seg_start"]))
    return total


# ------------------------------------------------------------------ the words, in the app's language
def _ar(n: int, one: str, two: str, few: str, many: str) -> str:
    """رسالة وحدة، رسالتين، 5 رسائل، 412 رسالة"""
    if n == 1:
        return one
    if n == 2:
        return two
    return f"{n:,} {few if 3 <= n % 100 <= 10 else many}"


def _en(n: int, one: str, many: str) -> str:
    return f"{n:,} {one if n == 1 else many}"


_AR_UNIT = {"msg": ("رسالة وحدة", "رسالتين", "رسائل", "رسالة"), "win": ("فوز واحد", "فوزين", "مرات فوز", "فوز"),
            "row": ("أول مرة", "بثين ورا بعض", "بثوث ورا بعض", "بث ورا بعض"), "view": ("مشاهد واحد", "مشاهدين", "مشاهدين", "مشاهد"),
            "sub": ("اشتراك واحد", "اشتراكين", "اشتراكات", "اشتراك"), "catch": ("صيدة وحدة", "صيدتين", "صيدات", "صيدة"),
            "ko": ("ضربة قاضية", "ضربتين قاضيتين", "ضربات قاضية", "ضربة قاضية")}
_EN_UNIT = {"msg": ("message", "messages"), "win": ("win", "wins"), "row": ("stream in a row", "streams in a row"), "view": ("viewer", "viewers"),
            "sub": ("sub", "subs"), "catch": ("catch", "catches"), "ko": ("knockout", "knockouts")}
_LABEL = {"en": {"msg": ("Message", "Messages"), "cht": ("Chatter", "Chatters"), "fol": ("New follower", "New followers"), "sub": ("New sub", "New subs"),
                 "bit": ("Bit", "Bits"), "top": ("Most viewers", "Most viewers")},
          # the word under a big number: 1, 2, 3-10, 11+
          "ar": {"msg": ("رسالة", "رسائل", "رسائل", "رسالة"), "cht": ("تكلم في الشات", "تكلموا في الشات", "تكلموا في الشات", "متفاعل في الشات"),
                 "fol": ("متابع جديد", "متابعين جدد", "متابعين جدد", "متابع جديد"), "sub": ("اشتراك جديد", "اشتراكات جديدة", "اشتراكات جديدة", "اشتراك جديد"),
                 "bit": ("بتس",) * 4, "top": ("أعلى مشاهدة",) * 4}}
_AWARD = {"en": {"chat": "Top chatter", "game": "Mini games winner", "first": "First in chat", "raid": "Biggest raid", "gift": "Most gifted subs", "hunt": "Best hunter"},
          "ar": {"chat": "أكثر واحد كتب", "game": "بطل الألعاب", "first": "أول واحد في الشات", "raid": "أكبر رايد", "gift": "أكثر واحد أهدى", "hunt": "أفضل صياد"}}


def unit(k: str, n: int, lang: str) -> str:
    if k == "row" and n == 1:
        return "أول اليوم" if lang == "ar" else "First today"
    return _ar(n, *_AR_UNIT[k]) if lang == "ar" else _en(n, *_EN_UNIT[k])


def label(k: str, n: int, lang: str) -> str:
    w = _LABEL[lang][k]
    if lang != "ar":
        return w[0] if n == 1 else w[1]
    return w[0] if n == 1 else w[1] if n == 2 else w[2] if 3 <= n % 100 <= 10 else w[3]


def live_text(secs: float, lang: str) -> str:
    """Live for 4 h 12 min / بث 4 ساعات و12 دقيقة ("" when it isn't known)."""
    m = int(secs or 0) // 60
    if m < 1:
        return ""
    h, m = divmod(m, 60)
    if lang != "ar":
        return "Live for " + " ".join(x for x in (f"{h} h" if h else "", f"{m} min" if m else "") if x)
    parts = ([_ar(h, "ساعة", "ساعتين", "ساعات", "ساعة")] if h else []) + ([_ar(m, "دقيقة", "دقيقتين", "دقايق", "دقيقة")] if m else [])
    return "بث " + " و".join(parts)


# ------------------------------------------------------------------ what the page shows
def _hash(s: str) -> int:
    n = 7
    for c in str(s):
        n = (n * 31 + ord(c)) % 1_000_003
    return n


def view(store, cfg: dict, lang: str, sid=None, first=None, skip=(), secs=None, stream=None) -> dict:
    """This stream's recap; offline (sid None), the last stream's. first: (login, name, streak) of First in chat.
    stream: Stream stats' numbers as they are now (they're saved once a minute).
    skip: the streamer and the bot: never in an award. Blocked people and known bots are left out too."""
    st = stream if stream is not None else (store.get("chat_stats") or {}).get("stream") or {}
    d = _data(store)
    if sid is None:                             # offline: the last stream either of them knows
        sid = d["id"] or st.get("id")
    if st.get("id") != sid:
        st = {}
    if d["id"] != sid:
        d = _empty(sid)
    out_of = {str(x).lower() for x in skip if x} | set(blocks.blocked_logins(store.get("blocklist"))) | set(greetings.KNOWN_BOTS)
    ok = lambda login: str(login).lower() not in out_of
    chatters = {k: v for k, v in (st.get("chatters") or {}).items() if ok(k)}
    ev = st.get("ev") or {}
    vals = {"msg": int(st.get("msgs") or 0), "cht": len(chatters), "fol": int(ev.get("follow") or 0), "sub": int(ev.get("subs") or 0),
            "bit": int(ev.get("bits") or 0), "top": int(d["peak"] or 0)}
    picked = [k for k in cfg["num_order"] if k in cfg["nums"]]
    shown = [k for k in picked if vals[k] > 0] or picked[:1]          # a zero isn't worth a line («0 new subs»)
    best = lambda people: max(((k, v) for k, v in people.items() if ok(k)), key=lambda kv: kv[1][1], default=None)
    found = {}
    top = best(chatters)
    if top:
        found["chat"] = (top[0], top[1][0], unit("msg", top[1][1], lang))
    g = max(((k, v) for k, v in d["games"].items() if ok(v[0])), key=lambda kv: kv[1][1], default=None)       # (kept by account id)
    if g:
        found["game"] = (g[1][0], g[1][0], unit("win", g[1][1], lang))
    if first and first[0] and ok(first[0]):
        found["first"] = (first[0], first[1] or first[0], unit("row", max(1, int(first[2] or 1)), lang))
    if d["raid"] and ok(d["raid"].get("login")):
        found["raid"] = (d["raid"]["login"], d["raid"]["name"], unit("view", int(d["raid"]["n"]), lang))
    for k, part, u in (("gift", "gifts", "sub"), ("hunt", "hunt", "catch")):
        b = best(d[part])
        if b:
            found[k] = (b[0], b[1][0], unit(u, b[1][1], lang))
    look = lambda login: (d["ko"][login][2] if len(d["ko"].get(login) or []) > 2 else _hash(login))
    color = lambda login: (d["ko"][login][3] if len(d["ko"].get(login) or []) > 3 else "")
    aw = [{"k": k, "t": _AWARD[lang][k], "n": found[k][1], "u": found[k][2], "l": look(str(found[k][0]).lower()), "c": color(str(found[k][0]).lower())}
          for k in cfg["award_order"] if k in cfg["awards"] and k in found]
    fighters = sorted(((k, v) for k, v in d["ko"].items() if ok(k)), key=lambda kv: -kv[1][1])[:3]
    pod = [{"n": v[0], "u": unit("ko", v[1], lang), "l": look(k), "c": color(k)} for k, v in fighters]
    if not pod and top:                        # no Arena this stream: whoever wrote the most stands there alone
        pod = [{"n": top[1][0], "u": unit("msg", top[1][1], lang), "l": look(top[0]), "c": ""}]
    return {"nums": [{"k": k, "v": vals[k], "t": label(k, vals[k], lang)} for k in shown], "awards": aw,
            "pod": pod, "podt": ("أبطال الساحة" if lang == "ar" else "Arena winners") if fighters else _AWARD[lang]["chat"],
            "fol": [f for f in d["followers"] if ok(f)][::-1],
            "live": live_text(d["secs"] if secs is None else max(float(secs), float(d["secs"])), lang)}


def sample(cfg: dict, lang: str) -> dict:
    """Made-up names and numbers for the preview in the app (the same kind of test names as the Arena's)."""
    vals = {"msg": 3482, "cht": 214, "fol": 27, "sub": 9, "bit": 1250, "top": 186}
    who = {"chat": ("Test_4", "msg", 412, 0), "game": ("تجربة_7", "win", 7, 1), "first": ("Test_1", "row", 9, 3), "raid": ("Test_12", "view", 86, 2),
           "gift": ("Test_15", "sub", 5, 1), "hunt": ("تجربة_3", "catch", 6, 0)}
    return {"nums": [{"k": k, "v": vals[k], "t": label(k, vals[k], lang)} for k in cfg["num_order"] if k in cfg["nums"]],
            "awards": [{"k": k, "t": _AWARD[lang][k], "n": who[k][0], "u": unit(who[k][1], who[k][2], lang), "l": who[k][3], "c": ""}
                       for k in cfg["award_order"] if k in cfg["awards"]],
            "pod": [{"n": "Test_4", "u": unit("ko", 14, lang), "l": 0, "c": "#ffb02e"}, {"n": "تجربة_7", "u": unit("ko", 9, lang), "l": 1, "c": "#4db8ff"},
                    {"n": "Test_9", "u": unit("ko", 6, lang), "l": 2, "c": "#7be37b"}],
            "podt": "أبطال الساحة" if lang == "ar" else "Arena winners",
            "fol": ["Test_21", "تجربة_22", "Test_23", "تجربة_24", "Test_25", "Test_26", "تجربة_27", "Test_28", "تجربة_29", "Test_30"],
            "live": live_text(4 * 3600 + 12 * 60, lang)}
