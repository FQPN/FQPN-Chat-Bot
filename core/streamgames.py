"""1.21.0 $(lastgame): what you played last stream.

At every live check the app notes the Twitch category and adds the time since the last check to it. When the stream
ends, that stream goes into a short list; $(lastgame) is the game played the longest in the stream before this one
(while offline: the stream that just ended). A short drop (back within 10 minutes) is the same stream."""
import time

SECTION = "stream_games"
MAX_STEP = 300          # a gap longer than this between two checks (the PC slept...) only counts 5 minutes
MERGE_GAP = 600         # back live within 10 minutes = the same stream
KEEP = 5


def _clean(name) -> str:
    return str(name or "").strip()[:80]


def tick(store, info, now=None) -> None:
    """info: the live check's stream info ({"started_at", "category"}) or None when offline."""
    now = time.time() if now is None else now
    st = dict(store.get(SECTION) or {})
    cur = st.get("cur") if isinstance(st.get("cur"), dict) else None
    past = [s for s in (st.get("past") or []) if isinstance(s, dict)]
    changed = False
    if info is None:
        if cur:                                     # the stream ended (or the app was closed while live)
            if cur.get("games"):
                cur["ended"] = int(cur.get("seen") or now)
                past.insert(0, cur)
            st["cur"] = None
            changed = True
    else:
        started = int(info.get("started_at") or now)
        game = _clean(info.get("category"))
        if cur and int(cur.get("started") or 0) != started and now - float(cur.get("seen") or 0) > MERGE_GAP:
            if cur.get("games"):                    # an old stream the app never saw end
                cur["ended"] = int(cur.get("seen") or now)
                past.insert(0, cur)
            cur = None
        if cur is None:
            if past and now - float(past[0].get("ended") or 0) <= MERGE_GAP:
                cur = past.pop(0)                   # a short drop: carry on with the same stream
                cur.pop("ended", None)
                cur["seen"] = int(now)
            else:
                cur = {"started": started, "games": {}, "seen": int(now)}
            changed = True
        if not cur.get("since"):
            cur["since"] = int(cur.get("started") or now)       # 1.22.2: $(categorytime) (the stream's start until a switch)
        step = min(MAX_STEP, max(0.0, now - float(cur.get("seen") or now)))
        last = _clean(cur.get("game"))
        if last and step:
            g = dict(cur.get("games") or {})
            g[last] = int(g.get(last, 0) + step)
            cur["games"] = g
            changed = True
        if game:
            cur.setdefault("games", {}).setdefault(game, 0)
        if game != last:
            if last:                                # 1.22.2: a real switch: $(categorytime) starts again
                cur["since"] = int(now)
            cur["game"] = game
            changed = True
        cur["seen"] = int(now)
        st["cur"] = cur
        if now - float(st.get("saved") or 0) >= 60:
            changed = True
    if changed:
        st["past"] = past[:KEEP]
        st["saved"] = int(now)
        store.save(SECTION, st)


def last_stream(store, live: bool):
    """The stream before this one (or, offline, the one that just ended): {"games": {name: seconds}} or None."""
    st = store.get(SECTION) or {}
    past = [s for s in (st.get("past") or []) if isinstance(s, dict) and s.get("games")]
    return past[0] if past else None


def ranked(stream) -> list:
    g = (stream or {}).get("games") or {}
    g = {str(k): float(v) for k, v in g.items() if k and isinstance(v, (int, float)) and not isinstance(v, bool)} if isinstance(g, dict) else {}
    return [k for k, _ in sorted(g.items(), key=lambda kv: -kv[1])]


def text(store, live: bool, lang: str = "en", every: bool = False) -> str:
    """$(lastgame): the game played the longest last stream. $(lastgame all): every game, the longest first."""
    names = ranked(last_stream(store, live))
    if not names:
        return "(ما فيه بث سابق محفوظ)" if lang == "ar" else "(no earlier stream saved yet)"
    if every:
        return ("، " if lang == "ar" else ", ").join(names[:6])
    return names[0]


def category_seconds(store, live: bool, now=None):
    """1.22.2 $(categorytime): how long you've been in the current game since you switched to it this stream (the
    stream's start if you never switched). None = offline or not known yet."""
    if not live:
        return None
    now = time.time() if now is None else now
    cur = (store.get(SECTION) or {}).get("cur")
    if not isinstance(cur, dict) or not cur.get("since"):
        return None
    return max(0.0, now - float(cur["since"]))
