"""1.22.2: Latest events on stream (Overlays > Latest events): the last follow, sub, Bits and donation, one after another in
the same place (or as a list), in one of the ten First in chat looks, each with its own layouts and icons, or your own mix.

The bot writes down the last one of each as it happens ("latest_events"), so they're still there after a restart. The settings
("latest") hold which ones show, their texts, the look, and the looks you saved. The overlay (core/overlays.py) draws them; its
drawings are in core/latest_art.py. A person on the blocklist, or a donation with a blocked word, is never kept."""
import re
import threading
import time

SECTION = "latest"
DATA = "latest_events"
KINDS = ("follow", "sub", "bits", "donation")
STYLES = ("pill", "bow", "neon", "podium", "ticket", "terminal", "royal", "tape", "arcade", "line", "bold", "sticker", "plate")
LAYOUTS = ("line", "stack", "card", "tag", "mini", "end", "under")
TWITCH_BITS = 5         # the Bits "icon" that is Twitch's own picture (its look changes with the amount)
ICONS_EACH = 4          # icons for each event (subs have one more, the gift); a look without the chosen one shows its first
FONTS_EN = ("own", "outfit", "bebas", "anton", "poppins", "montserrat", "bangers", "marker", "pirata", "metal", "stencil", "orbitron", "pixel")
FONTS_AR = ("own", "tajawal", "cairo", "changa", "lalezar", "rakkas", "blaka", "messiri", "kufi", "baloo")
LOOK = {
    "style": "pill", "color": "", "c_name": "", "c_label": "", "c_amount": "",
    "lay": "line", "icons": "own", "ic_follow": 1, "ic_sub": 1, "ic_gift": 5, "ic_bits": TWITCH_BITS, "ic_donation": 1, "isize": 100, "side": "auto",
    "font": "own", "font_ar": "own", "size": 100, "space": 0, "caps": False, "fx": "own",
    "glow": "own", "c_glow": "",
    "box": "own", "c_box": "#141418", "see": 90, "corner": 12, "border": 0, "c_border": "",
    "anim": "fade", "speed": 0.6, "move": True,
}
CHOICES = {
    "style": STYLES, "lay": LAYOUTS, "icons": ("own", "none"), "side": ("auto", "left", "right"), "font": FONTS_EN, "font_ar": FONTS_AR,
    "fx": ("own", "none", "shadow", "outline"), "glow": ("own", "off", "soft", "strong"),
    "box": ("own", "none", "box", "slant"), "anim": ("fade", "slide", "side", "zoom", "flip", "glitch", "none"),
}
NUMBERS = {"ic_follow": (1, ICONS_EACH), "ic_sub": (1, ICONS_EACH + 1), "ic_gift": (1, ICONS_EACH + 1), "ic_bits": (1, TWITCH_BITS), "ic_donation": (1, ICONS_EACH),
           "isize": (50, 180), "size": (60, 180), "space": (0, 12), "see": (0, 100), "corner": (0, 50), "border": (0, 6)}
COLORS = ("color", "c_name", "c_label", "c_amount", "c_glow", "c_box", "c_border")
BOOLS = ("caps", "move")
DEFAULTS = {"on": False, "layout": "one", "hold": 5, "jump": True, "badge": True}
MAX_SAVED = 20
TEXT_MAX = 40
FRESH = 60              # seconds the «New» badge stays on a new one
TEST_FOR = 15           # seconds a test event stays
_HEX = re.compile(r"#[0-9a-f]{6}")
_LOCK = threading.Lock()
_CHEER = []             # Twitch's own Bits pictures, from Twitch each time the bot connects (memory only): [(from, animated, still)]
_URL = re.compile(r"https://[a-z0-9.-]+\.(?:cloudfront\.net|jtvnw\.net|twitch\.tv)/[\w./-]+", re.I)
_TEST = {}              # a test event (memory only): {"k", "at"}


class LatestError(ValueError):
    pass


def _line(v, limit=TEXT_MAX) -> str:
    return re.sub(r"\s+", " ", str(v if v is not None else "")).strip()[:limit]


def _num(v, lo, hi, d, whole=True):
    try:
        f = float(v)
    except (TypeError, ValueError):
        return d
    if f != f:
        return d
    f = min(hi, max(lo, f))
    return int(round(f)) if whole else round(f, 1)


def clean_look(raw) -> dict:
    """Any look (saved, pasted from a friend, from a backup) made safe: only known keys, only allowed values."""
    raw = raw if isinstance(raw, dict) else {}
    out = dict(LOOK)
    for k, allowed in CHOICES.items():
        if raw.get(k) in allowed:
            out[k] = raw[k]
    for k, (lo, hi) in NUMBERS.items():
        if k in raw:
            out[k] = _num(raw[k], lo, hi, LOOK[k])
    for k in COLORS:
        c = str(raw.get(k) or "").strip().lower()
        if _HEX.fullmatch(c):
            out[k] = c
    for k in BOOLS:
        if isinstance(raw.get(k), bool):
            out[k] = raw[k]
    out["speed"] = _num(raw.get("speed", LOOK["speed"]), 0.2, 2, LOOK["speed"], whole=False)
    return out


def _events(raw) -> list:
    out, seen = [], set()
    for e in raw if isinstance(raw, list) else []:
        if isinstance(e, dict) and e.get("k") in KINDS and e["k"] not in seen:
            seen.add(e["k"])
            out.append({"k": e["k"], "on": e.get("on") is not False, "label": _line(e.get("label")), "amount": _line(e.get("amount"))})
    return out + [{"k": k, "on": True, "label": "", "amount": ""} for k in KINDS if k not in seen]


def validate(data) -> dict:
    if not isinstance(data, dict):
        raise LatestError("The Latest events settings are invalid.")
    out = dict(DEFAULTS)
    for k in ("on", "jump", "badge"):
        if isinstance(data.get(k), bool):
            out[k] = data[k]
    out["layout"] = data["layout"] if data.get("layout") in ("one", "list") else "one"
    out["hold"] = _num(data.get("hold", 5), 2, 30, 5)
    out["events"] = _events(data.get("events"))
    out["look"] = clean_look(data.get("look"))
    saved, names = [], set()
    for s in data.get("saved") if isinstance(data.get("saved"), list) else []:
        if not isinstance(s, dict):
            continue
        name = _line(s.get("name"), 30)
        if not name or name.casefold() in names:
            raise LatestError("Give each of your styles its own name.")
        names.add(name.casefold())
        saved.append({"name": name, "look": clean_look(s.get("look"))})
    if len(saved) > MAX_SAVED:
        raise LatestError("You can save up to %d styles." % MAX_SAVED)
    out["saved"] = saved
    return out


def cfg_of(store) -> dict:
    try:
        return validate(store.get(SECTION) or {})
    except LatestError:
        raw = dict(store.get(SECTION) or {})
        raw.pop("saved", None)
        return validate(raw)


# ---------- what happened ----------
def clean_events(raw) -> dict:
    out = {}
    for k, v in raw.items() if isinstance(raw, dict) else []:
        if k in KINDS and isinstance(v, dict) and _line(v.get("name")):
            e = {"name": _line(v["name"]), "at": _num(v.get("at"), 0, 4e9, 0)}
            for f, t in (("n", 12), ("cur", 8), ("how", 8), ("text", TEXT_MAX)):
                if v.get(f) not in (None, ""):
                    e[f] = _line(v[f], t)
            out[k] = e
    return out


def note(store, key: str, value, user: str, extra=None) -> bool:
    """The bot saw an event: keep it if it's one of the four."""
    extra = extra or {}
    name = _line(user)
    if extra.get("_hide") or extra.get("_test") or not name:
        return False
    e = {"name": name, "at": int(time.time())}
    if key == "follow":
        kind = "follow"
    elif key == "subscription":
        kind, e["how"], e["n"] = "sub", "months", str(int(value or 1))
    elif key == "gift_sub":
        kind, e["how"], e["n"] = "sub", "gift", str(int(value or 1))
    elif key == "bits":
        kind, e["n"] = "bits", str(int(value or 0))
    elif key == "donation":
        kind, e["n"], e["cur"] = "donation", _line(extra.get("amount", value), 12), _line(extra.get("currency"), 8).upper()
    else:
        return False
    with _LOCK:
        store.save(DATA, dict(clean_events(store.get(DATA)), **{kind: e}))
    return True


def set_by_hand(store, kind: str, name: str, text: str) -> None:
    """The page: type the name yourself (for example your last sub from before you had this), or empty it."""
    if kind not in KINDS:
        raise LatestError("That isn't one of the events.")
    with _LOCK:
        data = clean_events(store.get(DATA))
        name = _line(name)
        if name:
            data[kind] = {"name": name, "at": 0, "text": _line(text)}
        else:
            data.pop(kind, None)
        store.save(DATA, data, allow_empty=True)


SIGNS = {"USD": "$", "EUR": "€", "GBP": "£"}
AR_CUR = {"SAR": "ريال", "AED": "درهم", "KWD": "دينار", "BHD": "دينار", "QAR": "ريال", "OMR": "ريال", "EGP": "جنيه"}


def amount_text(kind: str, e: dict, lang: str) -> str:
    if e.get("text"):
        return e["text"]
    n, ar = str(e.get("n") or ""), lang == "ar"
    if not n:
        return ""
    if kind == "sub":
        i = _num(n, 0, 1e6, 1)
        if e.get("how") == "gift":
            return ("أهدى %d" if ar else "gifted %d") % i
        if i <= 1:
            return "جديد" if ar else "new"
        if ar:
            return "شهرين" if i == 2 else "%d %s" % (i, "شهور" if i <= 10 else "شهر")
        return "%d months" % i
    if kind == "bits":
        i = "{:,}".format(_num(n, 0, 1e9, 0))
        return i + (" بتس" if ar else " bits")
    if kind == "donation":
        cur = e.get("cur") or ""
        if cur in SIGNS:
            return SIGNS[cur] + n
        return (n + " " + (AR_CUR.get(cur, cur) if ar else cur)).strip()
    return ""


def number_of(kind: str, e: dict, lang: str) -> str:
    """The amount as a plain number («AINZ974 25000»); "" when there's no number (a text written by hand stays as it is)."""
    n = str(e.get("n") or "")
    if e.get("text") or not n or kind == "donation":
        return ""                       # (a donation keeps its currency)
    return str(_num(n, 0, 1e9, 0))


LABELS = {"en": {"follow": "Latest follow", "sub": "Latest sub", "bits": "Latest bits", "donation": "Latest donation"},
          "ar": {"follow": "آخر متابع", "sub": "آخر اشتراك", "bits": "آخر بتس", "donation": "آخر دعم"}}
SAMPLES = {"en": {"follow": {"name": "Ahmed"}, "sub": {"name": "Sara", "how": "months", "n": "7"}, "gift": {"name": "Lina", "how": "gift", "n": "5"}, "bits": {"name": "Ali", "n": "500"},
                  "donation": {"name": "Noor", "n": "10", "cur": "USD"}},
           "ar": {"follow": {"name": "أحمد"}, "sub": {"name": "سارة", "how": "months", "n": "7"}, "gift": {"name": "لينا", "how": "gift", "n": "5"}, "bits": {"name": "علي", "n": "500"},
                  "donation": {"name": "نورة", "n": "50", "cur": "SAR"}}}


def set_cheer(tiers) -> int:
    """Twitch's Bits pictures: [(smallest amount, moving picture, still picture)]. Only pictures on Twitch's own servers."""
    ok = sorted((int(n), str(a), str(s)) for n, a, s in tiers if _URL.fullmatch(str(a)) and _URL.fullmatch(str(s)))
    if ok:
        _CHEER[:] = ok
    return len(ok)


def cheer_picture(e: dict, move: bool) -> str:
    """The picture Twitch uses for this many Bits ("" = not loaded yet: the overlay shows the look's own gem)."""
    if not _CHEER:
        return ""
    digits = re.sub(r"[^0-9]", "", str(e.get("n") or e.get("text") or ""))[:9]
    n, pick = int(digits or 1), _CHEER[0]
    for t in _CHEER:
        if n >= t[0]:
            pick = t
    return pick[1] if move else pick[2]


def test(kind: str = "") -> str:
    """The page's Test button: a made-up event on your overlay for a few seconds (nothing is kept)."""
    kinds = ("follow", "sub", "gift", "bits", "donation")      # (a gift sub is a sub with its own icon)
    last = _TEST.get("k")
    k = kind if kind in kinds else kinds[(kinds.index(last) + 1) % len(kinds) if last in kinds else 0]      # each press shows the next one
    _TEST.update(k=k, at=time.time())
    return k


def view(store, lang: str = "en", samples: bool = False) -> dict:
    """What the overlay draws. samples: the app's own preview fills the missing ones with made-up people."""
    cfg = cfg_of(store)
    have, now, items = clean_events(store.get(DATA)), time.time(), []
    lang = "ar" if lang == "ar" else "en"
    testing = _TEST.get("k") if now - _TEST.get("at", 0) < TEST_FOR else None
    for ev in cfg["events"]:
        k = ev["k"]
        e, tid = have.get(k), ""
        if testing and k == ("sub" if testing == "gift" else testing):
            e, tid = dict(SAMPLES[lang][testing], at=int(_TEST["at"])), "t"
        elif e is None and samples:
            e = dict(SAMPLES[lang][k], at=0)
        if not e or not (ev["on"] or tid):
            continue
        amount = amount_text(k, e, lang)
        img = {"img": cheer_picture(e, cfg["look"]["move"])} if k == "bits" and _CHEER else {}
        gift = {"gift": True} if k == "sub" and e.get("how") == "gift" else {}
        items.append({**img, **gift, "k": k, "name": e["name"], "id": "%s%s:%s:%s" % (tid, k, e.get("at", 0), e["name"]),
                      "label": ev["label"] or LABELS[lang][k],
                      "amount": ev["amount"].replace("{amount}", amount).strip() if ev["amount"] else amount,
                      "num": number_of(k, e, lang) if ev["amount"] in ("", "{amount}") else "",      # just the number, for Bold, Sticker and Plate
                      "fresh": bool(cfg["badge"] and e.get("at") and now - e["at"] < FRESH)})
    return {"on": cfg["on"], "layout": cfg["layout"], "hold": cfg["hold"], "jump": cfg["jump"], "look": cfg["look"], "items": items}
