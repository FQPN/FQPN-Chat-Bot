"""1.21.0 Export commands (Share menu) and bringing that file back in (Import commands > From a file).

The file holds every command exactly as the app keeps it (reply type, aliases, levels, cooldowns...) plus their
$(count) numbers, so another PC (or a friend's app) gets them back the same. Importing goes through the same
"Choose" step as Nightbot/StreamElements: nothing is replaced unless you pick it."""
import json
import time

KIND = "fqpn-commands"
MAX_BYTES = 4 * 1024 * 1024


class FileError(Exception):
    pass


def file_name(channel: str, now=None) -> str:
    day = time.strftime("%Y-%m-%d", time.localtime(time.time() if now is None else now))
    ch = "".join(c for c in str(channel or "").lower() if c.isalnum() or c == "_")[:25].strip("_")
    return f"fqpn_commands_{ch}_{day}.json" if ch else f"fqpn_commands_{day}.json"


def make(store, channel: str, version: str) -> str:
    cmds = store.get("commands") or {}
    ctr = store.get("counters") or {}
    counts = {n: int(ctr.get(f"cmd:{n}") or 0) for n in cmds if int(ctr.get(f"cmd:{n}") or 0) > 0}
    doc = {"kind": KIND, "app_version": str(version), "channel": str(channel or ""), "saved": int(time.time()),
           "commands": cmds, "counts": counts}
    return json.dumps(doc, ensure_ascii=False, indent=1)


def read(text: str, existing: dict, validate) -> dict:
    """{"channel", "rows"}: rows in the Import window's shape, each carrying the whole command ("full").
    validate(section, data) checks the commands (the same check as saving them in the app)."""
    if not isinstance(text, str) or len(text.encode("utf-8", "ignore")) > MAX_BYTES:
        raise FileError("big")
    try:
        doc = json.loads(text)
    except ValueError:
        raise FileError("not")
    if not isinstance(doc, dict) or doc.get("kind") != KIND or not isinstance(doc.get("commands"), dict):
        raise FileError("not")
    taken = {}
    for n, c in (existing or {}).items():
        for a in [n] + list((c or {}).get("aliases", []) or []):
            taken[a] = n
    counts = doc.get("counts") if isinstance(doc.get("counts"), dict) else {}
    rows = []
    for name, c in list(doc["commands"].items())[:1000]:
        try:
            one = validate("commands", {name: c})
        except Exception:
            continue                                 # a broken command is left out (the rest still come)
        (name, c), = one.items()
        act = c.get("action", "text")
        reply = str(c.get("response") or "") if act in ("text", "game", "title") else ""
        if act == "pinfirst":
            reply = " · ".join(c.get("words") or [])
        rows.append({"name": name, "reply": reply, "action": act, "level": c.get("permission") or "everyone",
                     "cooldown": int(c.get("cooldown") or 0), "works": bool(c.get("enabled", True)), "notes": [],
                     "aliases": list(c.get("aliases") or []), "alias_of": None,
                     "clash": taken.get(name), "count": max(0, int(counts.get(name) or 0)) if str(counts.get(name) or "0").isdigit() else 0,
                     "full": c})
    rows.sort(key=lambda r: r["name"])
    return {"channel": str(doc.get("channel") or "")[:40], "rows": rows}
