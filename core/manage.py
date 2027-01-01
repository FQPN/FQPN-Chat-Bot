"""Chat-side command management: !cmlist add/edit/delete/options and
!cmadd / !cmedit / !cmdel. Pure functions on the commands dict so they
can be tested without Twitch.

Command names are exactly what the creator typed (for example "!discord",
"discord" or "hello there"): there is no fixed prefix. Only the built-in
commands below always start with "!"."""

import re

# The built-in commands. The keys are the internal names (also what the settings remember); the values are what people
# type after "!". They are deliberately NOT Nightbot's names (!commands, !addcom, !editcom, !delcom, !title, !game), so
# running both bots in one chat never makes them answer the same message.
BUILTIN_NAMES = {"commands": "cmlist", "addcom": "cmadd", "editcom": "cmedit", "delcom": "cmdel",
                 "title": "settitle", "game": "setgame", "firstagain": "firstagain"}      # 1.22.2: !firstagain (mods): the first one cheated, another chance
# 1.12.0: built-ins that answer a whole message instead of a "!" command. "app": «app?» or «برنامج؟» -> the app's website.
PHRASE_BUILTINS = {"app"}
BUILTIN_KEYS = set(BUILTIN_NAMES) | PHRASE_BUILTINS        # internal names (what Commands > Built-in can switch off)
RESERVED = set(BUILTIN_NAMES.values())                    # typed names, always with "!"
BY_TYPED = {typed: key for key, typed in BUILTIN_NAMES.items()}
BUILTIN_PREFIX = "!"
# 1.22.4: Commands > Built-in > Nightbot names (off by default): the same commands under Nightbot's names, for streamers who
# don't run Nightbot any more. !firstagain and app? have no Nightbot name, so they stay. The first name is the one shown.
NIGHTBOT_NAMES = {"commands": ("commands", "coms"), "addcom": ("addcom",), "editcom": ("editcom",), "delcom": ("delcom",),
                  "title": ("title",), "game": ("game",)}
_OWN_WORDS = re.compile(r"!(" + "|".join(BUILTIN_NAMES[k] for k in NIGHTBOT_NAMES) + r")\b")
MAX_NAME = 60
USERLEVELS = {
    "everyone": "everyone",
    "sub": "subscriber", "subscriber": "subscriber",
    "vip": "vip",
    "mod": "moderator", "moderator": "moderator",
    "owner": "broadcaster", "broadcaster": "broadcaster",
}
USERLEVEL_HELP = "everyone, subscriber, vip, moderator, owner"
# Shortcut commands: instead of a reply, the command changes the stream's game or title (like Nightbot's !pg -a=!game ...).
# In !cmadd / !cmedit, -a=!setgame or -a=!settitle makes the command a shortcut; the text after the options is the game or title.
ACTIONS = ("text", "game", "title", "pinfirst")      # 1.13.0: "pinfirst" = Pin first message (core/pinfirst.py, set up in the app)
ACTION_BY_TARGET = {BUILTIN_PREFIX + BUILTIN_NAMES["game"]: "game", BUILTIN_PREFIX + BUILTIN_NAMES["title"]: "title"}
ACTION_MAX = {"text": 500, "game": 100, "title": 140, "pinfirst": 500}       # 500 = Twitch's chat message limit (like Nightbot; 1.12.0, was 450)
ACTION_LEVEL = 3          # a shortcut changes the channel: only moderators and the broadcaster, whatever its user level says


def effective_permission(cmd: dict) -> str:
    """The user level a command really needs (a shortcut always needs at least moderator)."""
    perm = cmd.get("permission", "everyone")
    if cmd.get("action", "text") in ("game", "title") and perm not in ("moderator", "broadcaster"):
        return "moderator"
    return perm
_FLAG = re.compile(r"^-(ul|cd|a)=(\S*)$", re.IGNORECASE)


class CommandError(Exception):
    pass


def nightbot_on(settings) -> bool:
    return bool((settings or {}).get("nightbot_names"))


def builtin_names(settings) -> dict:
    """What people type after "!" for each built-in now: {internal name: (typed names)}."""
    nb = nightbot_on(settings)
    return {k: (NIGHTBOT_NAMES.get(k) if nb else None) or (typed,) for k, typed in BUILTIN_NAMES.items()}


def own_answers(commands: dict, text: str) -> bool:
    """One of the streamer's own switched-on commands answers this message."""
    found = match_command(commands or {}, text)
    return bool(found) and commands[found[0]].get("enabled", True) is not False


def builtin_of(text: str, settings, commands: dict):
    """The built-in this message runs: (internal name, the rest of the message), or None. With Nightbot's names on, an own
    command with the same name (many people have their own !game) keeps answering."""
    if not text.startswith(BUILTIN_PREFIX):
        return None
    name, _, rest = text[len(BUILTIN_PREFIX):].partition(" ")
    name = name.lower()
    key = next((k for k, names in builtin_names(settings).items() if name in names), None)
    if key is None or (name not in RESERVED and own_answers(commands, text)):
        return None
    return key, rest.strip()


def in_names(text: str, settings) -> str:
    """A help text with the names in use now: "Use !cmedit" -> "Use !editcom" when Nightbot's names are on."""
    if not nightbot_on(settings) or "built-in command" in text:
        return text
    return _OWN_WORDS.sub(lambda m: BUILTIN_PREFIX + NIGHTBOT_NAMES[BY_TYPED[m.group(1)]][0], text)


def is_reserved(name: str) -> bool:
    """True for names that would collide with a built-in command (!settitle, !setgame, ...)."""
    if name.startswith(BUILTIN_PREFIX):
        first = name[len(BUILTIN_PREFIX):].split(" ", 1)[0]
        return first in RESERVED
    return False


def clean_name(raw: str, prefix: str = "!") -> str:
    """Normalises a name: extra spaces collapsed and lowercase. Nothing else is added or removed."""
    name = " ".join(str(raw).split()).lower()
    if not name:
        raise CommandError("Give the command a name.")
    if len(name) > MAX_NAME:
        raise CommandError(f"Command names can be at most {MAX_NAME} characters.")
    if is_reserved(name):
        raise CommandError(f"'{name}' is a built-in command and can't be used as a name.")
    return name


def names_in_use(commands: dict) -> dict[str, str]:
    """Every command name and alias -> the command it belongs to."""
    used = {}
    for name, c in commands.items():
        used[name] = name
        for a in c.get("aliases", []):
            used[a] = name
    return used


def check_aliases(commands: dict, owner: str, aliases: list[str]) -> None:
    used = names_in_use(commands)
    for a in aliases:
        if is_reserved(a):
            raise CommandError(f"'{a}' is a built-in command and can't be used as a name.")
        if a in used and used[a] != owner:
            raise CommandError(f"'{a}' is already used by another command.")


def match_command(commands: dict, text: str):
    """Finds the command a chat message starts with. Returns (command, rest_of_message) or None.
    The longest matching name wins, so "hello there" beats "hello"."""
    words = text.split()
    low = [w.lower() for w in words]
    best = None
    for key, owner in names_in_use(commands).items():
        kw = key.split()
        n = len(kw)
        if n == 0 or n > len(low) or low[:n] != kw:
            continue
        score = (n, len(key))
        if best is None or score > best[0]:
            best = (score, owner, n)
    if best is None:
        return None
    return best[1], " ".join(words[best[2]:])


def split_name(rest: str) -> tuple[str, str]:
    """Reads the command name from the start of `rest`. Put quotes around a name with spaces:
    !cmadd "hello there" Hi!  ->  ("hello there", "Hi!")"""
    rest = rest.strip()
    if rest[:1] in ('"', "\u201c"):
        close = '"' if rest[0] == '"' else "\u201d"
        end = rest.find(close, 1)
        if end > 0:
            return rest[1:end], rest[end + 1:].strip()
    name, _, tail = rest.partition(" ")
    return name, tail.strip()


def parse_options(text: str, prefix: str = "!", nightbot: bool = False) -> tuple[dict, str]:
    """Reads -ul= -cd= -a= flags at the start, and (like Nightbot) at the end. Everything else is the response:
    !cmadd !pg -a=!setgame pubg -ul=mod  ->  ({"action": "game", "permission": "moderator"}, "pubg")"""
    opts: dict = {}
    words = text.split()
    tail = []
    while words and _FLAG.match(words[-1]):     # flags written after the response
        tail.insert(0, words.pop())
    rest = " ".join(words + tail) if tail else text.strip()
    if tail:                                      # put them in front, then read everything the usual way
        rest = " ".join(tail + words)
    while True:
        first, _, remainder = rest.partition(" ")
        m = _FLAG.match(first)
        if not m:
            break
        key, val = m.group(1).lower(), m.group(2)
        if key == "ul":
            level = USERLEVELS.get(val.lower())
            if not level:
                raise CommandError(f"Unknown user level '{val}'. Use: {USERLEVEL_HELP}.")
            opts["permission"] = level
        elif key == "cd":
            if not val.isdigit() or int(val) > 86400:
                raise CommandError("-cd needs a number of seconds, like -cd=30.")
            opts["cooldown"] = int(val)
        else:
            for a in filter(None, val.split(",")):
                target = ACTION_BY_TARGET.get(a.lower()) or ({"!game": "game", "!title": "title"}.get(a.lower()) if nightbot else None)
                if target:          # -a=!setgame / -a=!settitle: a shortcut, not an extra name
                    opts["action"] = target
                else:
                    opts.setdefault("aliases", []).append(clean_name(a))
            if not val:
                raise CommandError("-a needs an alias, like -a=!dc.")
        rest = remainder.strip()
    return opts, rest


def _resolve(commands: dict, raw: str, prefix: str = "!") -> tuple[str, str]:
    name = clean_name(raw)
    owner = names_in_use(commands).get(name)
    if owner is None:
        raise CommandError(f"{name} doesn't exist.")
    return name, owner


def add_command(commands: dict, rest: str, prefix: str = "!", nightbot: bool = False) -> str:
    raw, tail = split_name(rest)
    if not raw:
        raise CommandError('Usage: !cmadd name [-ul=level] [-cd=seconds] [-a=alias] response  (use "quotes" around a name with spaces)')
    name = clean_name(raw)
    if name in names_in_use(commands):
        raise CommandError(f"{name} already exists. Use !cmedit to change it.")
    opts, response = parse_options(tail, nightbot=nightbot)
    action = opts.get("action", "text")
    if not response:
        raise CommandError({"game": "Add the game after -a=!setgame, like: !cmadd !pg -a=!setgame pubg",
                            "title": "Add the title after -a=!settitle."}.get(action, "Add the response after the options."))
    aliases = list(dict.fromkeys(opts.get("aliases", [])))
    if name in aliases:
        raise CommandError("A command can't be its own alias.")
    check_aliases(commands, name, aliases)
    commands[name] = {
        "response": response[:ACTION_MAX[action]],
        "permission": opts.get("permission", "everyone"),
        "cooldown": opts.get("cooldown", 5),
        "enabled": True,
        "aliases": aliases,
    }
    if action != "text":
        commands[name]["action"] = action
    return name


def edit_command(commands: dict, rest: str, prefix: str = "!", options_only: bool = False, nightbot: bool = False) -> str:
    raw, tail = split_name(rest)
    if not raw:
        raise CommandError("Usage: !cmedit name [options] new response")
    _, owner = _resolve(commands, raw)
    opts, response = parse_options(tail, nightbot=nightbot)
    if options_only and response:
        raise CommandError("Options only: -ul=, -cd= or -a=. Use edit to change the response.")
    if "action" in opts:
        if not response:
            raise CommandError("Add the game or title after -a=!setgame / -a=!settitle.")
        commands[owner]["action"] = opts["action"]
    if not opts and not response:
        raise CommandError("Nothing to change. Give a new response or options.")
    if "aliases" in opts:
        new = [a for a in dict.fromkeys(opts["aliases"]) if a != owner]
        check_aliases(commands, owner, new)
        merged = list(dict.fromkeys(commands[owner].get("aliases", []) + new))
        commands[owner]["aliases"] = merged
    if "permission" in opts:
        commands[owner]["permission"] = opts["permission"]
    if "cooldown" in opts:
        commands[owner]["cooldown"] = opts["cooldown"]
    if response:
        commands[owner]["response"] = response[:ACTION_MAX[commands[owner].get("action", "text")]]
    return owner


def delete_command(commands: dict, rest: str, prefix: str = "!") -> tuple[str, bool]:
    """Returns (name, was_whole_command). Deleting an alias removes only the alias."""
    raw, _ = split_name(rest)
    if not raw:
        raise CommandError("Usage: !cmdel name")
    name, owner = _resolve(commands, raw)
    if name != owner:
        commands[owner]["aliases"] = [a for a in commands[owner].get("aliases", []) if a != name]
        return name, False
    del commands[owner]
    return name, True
