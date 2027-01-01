"""Local JSON data store. Files are re-read automatically when they change,
so the future web dashboard can edit them while the bot is running."""

import copy
import json
import logging
import time
from pathlib import Path

from . import manage, minigames, moderation, safefile
from .activity import ActivityLog

log = logging.getLogger("twitchbot.store")

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
# 1.12.0 (several channels): these stay in data/ and are shared by every channel; everything else is per channel, in
# data/channels/<twitch user id>/. A Store without a channel uses data/ for everything (the layout before 1.12.0).
SHARED = ("ui", "prefs")
# Never replace a real list with an empty one in one save (a bug or a half-loaded page must not wipe your commands).
# A list of at least this many entries can only become empty with allow_empty=True (a deliberate "remove everything").
EMPTY_GUARD_MIN = 3
GUARDED = {
    "commands": lambda d: len(d) if isinstance(d, dict) else 0,
    "timers": lambda d: len(d) if isinstance(d, list) else 0,
    "greetings": lambda d: len((d or {}).get("users") or []) if isinstance(d, dict) else 0,
    "blocklist": lambda d: len((d or {}).get("users") or []) if isinstance(d, dict) else 0,      # (1.15.0: timed blocks end on their own, so they never count here)
}


class EmptySaveRefused(ValueError):
    """A save would have replaced a real list (commands, timers, ...) with an empty one."""

DEFAULTS = {
    "moderation": moderation.defaults(),    # the Moderation page: bad words, links, caps, emotes, symbols, repeats (all off at first)
    "games": minigames.defaults(),          # Mini games: letters (اسم، جماد، نبات، حيوان، بلاد) and scramble (رتب); off at first
    "game_rounds": {"stream": None, "rounds": 0},   # rounds played this stream (the "rounds per stream" limit; refills each stream)
    "game_wins": {},                        # wins per viewer: {user_id: {"name": ..., "wins": total, "games": {"letters": n, "scramble": m}}}
    "points_games": {},                     # 1.22.2: Points games («صيد», «قنبلة»): their settings (core/pointsgames.py fills in every one)
    "hunt_points": {},                      # 1.22.2: «صيد» points per viewer: {user_id: {"name", "login", "pts"}}; never part of game_wins
    "bomb_points": {},                      # 1.22.2: «قنبلة» points, the same way, on their own
    "stream": {                       # the messages the bot says when your stream starts, comes back and ends (off until switched on)
        "enabled": True,              # the master switch for all four (each one also has its own switch)
        "start": {"enabled": False, "text": ""},       # an empty text means "the default in the app's language"
        "followers": {"enabled": False, "text": ""},
        "resume": {"enabled": False, "text": ""},
        "end": {"enabled": False, "text": ""},
        "end_after_minutes": 2,        # offline this long = the stream really ended (a shorter drop is ignored)
        "resume_within_minutes": 15,   # back within this long after a drop = the same stream continues
    },
    "usage_state": {"banned": False},       # kept by the app, not a setting: did the developer turn the app off for this channel
    "giveaway": {},                         # 1.13.0: the current giveaway and its settings (core/giveaway.py)
    "giveaway_winners": [],                 # 1.13.0: the last 20 giveaway winners
    "event_totals": {},                     # 1.13.0: {total} in event replies: {"gift_sub"|"bits"|"donation": {login[|CUR]: amount}}
    "game_radar": {"switch": "ask", "games": {}, "ignored": []},   # 1.20.0: Game Radar (core/gameradar.py)
    "cloud_backup": {"target": "", "mode": "auto", "folder": "", "email": "", "asked": False, "last": None, "error": "",
                     "error_detail": "", "drive_folder": ""},   # 1.20.0: Cloud backup (core/cloudbackup.py); never inside a backup itself
    "first_state": {},                      # 1.13.0: Pin first message: who was first this stream, and their streak (per command)
    "editor_state": {"active": False},      # 1.13.0: the editor link (url, when it ends, how many edits applied); never the password
    "publist_state": {                # kept by the app, not a setting: what was last sent to the public list website
        "uploaded": False, "digest": "", "login": "", "at": None,
    },
    "stream_state": {                 # kept by the app, not a setting: where the current stream session stands
        "state": "idle", "seg_start": None, "live_seconds": 0.0, "offline_since": None, "ended_at": None,
        "last_seen": 0.0, "end_total": None, "title": "", "category": "",
    },
    "commands": {
        "discord": {
            "response": "Join the Discord!",
            "permission": "everyone",
            "cooldown": 10,
            "enabled": True,
            "aliases": [],
        },
        "uptime": {
            "response": "$(channel) has been live for $(uptime).",
            "permission": "everyone",
            "cooldown": 15,
            "enabled": True,
            "aliases": [],
        },
    },
    "timers": [
        {
            "name": "follow",
            "message": "Don't forget to follow!",
            "interval_minutes": 20,
            "enabled": False,
            "min_lines": 2,
        }
    ],
    "blocklist": {"users": [], "words": [], "timed": []},      # 1.15.0: timed = [{user, from, until}]
    "settings": {
        "only_when_live": True,
        "paused": False,
        "start_active": True,   # when off, the bot starts paused every time the app opens
        "live_check_seconds": 60,
        "commands_url": "",
        "disabled_builtins": [],   # built-in commands switched off in Commands > Built-in
        "nightbot_names": False,   # 1.22.4: the built-ins answer to Nightbot's names (!addcom, !commands, ...) instead of !cmadd, !cmlist
        "bot_as_viewer": False,    # 1.20.0: what a person types on the bot account counts like a viewer
        "separate_bot": False,     # the bot talks from its own Twitch account (Settings > Bot > Chat account)
        # 1.15.0 (owner): which kinds of messages that bot account sends (the rest come from your own account)
        "bot_sends": ["commands", "games", "timers", "events", "greetings", "stream", "giveaways", "warnings"],
        "public_examples": True,      # 1.13.0: the public page shows a short example of each command's reply
        "public_leaderboard": True,   # 1.13.0: the games leaderboard on the public page too (viewers' names + wins)
        "public_list": True,       # keep a public copy of the command list on the website (Commands > Public list). On for NEW
                                   # installs since 1.10.0; existing settings files keep their value (missing = off)
        "public_page": {},         # 1.22.4: Customize your page (core/publiclist.py clean_page); {} = automatic
        "public_hidden": [],       # command names left off the public list (kept here so the commands themselves don't change)
        "chat_reset": True,        # 1.16.0 (owner): mods can reset a command's counters from chat ("!deaths reset")
        "chat_reset_who": "moderator",   # who can: "moderator" (mods and the streamer) or "broadcaster" (the streamer only)
    },
    "prefs": {   # how the installed app behaves (Settings > App, Notifications, Logs and data)
        "labs_radar": False,       # 1.20.0 (beta): Settings > Labs > Game Radar
        "boot_anim": True,         # 1.19.0: the start-up animation when the app opens
        "boot_sound": True,        # 1.19.0: ... and its sound
        "startup": False,          # start with Windows
        "start_minimized": False,  # when started with Windows, go to the tray instead of showing the window
        "on_close": "quit",        # "quit" or "tray"
        "auto_reconnect": True,    # start the bot again by itself if the Twitch connection drops
        "auto_update": True,       # look for new versions and download them quietly
        "notify": True,            # desktop pop-ups
        "notify_sound": False,
        "log_days": 30,            # keep logs for this many days (0 = forever)
        "log_chat": False,         # also save viewers' chat messages
    },
    "ui": {   # how the dashboard looks (saved here so it also sticks inside the installed app)
        "dark": True,
        "language": "en",
        "fontSize": "medium",
        "accent": "#9a1118",
        "compact": False,
        "reduceMotion": False,
        "tourDone": False,         # the guided tour has been seen (finished or skipped), so it does not start by itself again
        "gsDone": False,           # the "Getting started" checklist reached 5 of 5: it stays hidden from then on
        "newSeen": [],             # 1.13.0: the "New" tags already looked at (they don't show again)
    },
    "events": {   # automatic replies to Twitch events; each has tiers picked by the event's number
        "watch_streak": {"enabled": True, "tiers": [
            {"min": 1, "response": "ستريييك خرافي! {streak} بث ورا بعض 🔥"}]},
        "follow": {"enabled": False, "tiers": [
            {"min": 0, "response": "حياك الله {user}! ❤️"}]},
        "subscription": {"enabled": False, "tiers": [
            {"min": 1, "response": "شكرا على الاشتراك يا {user}! 🔥"},
            {"min": 2, "response": "رجعت يا {user}! شكرا على تجديد الاشتراك 🔥 (( الشهر رقم {total} ))"},
            {"min": 12, "response": "{total} شهر؟! {user}، أكثر من سنة دعم. شكرا من القلب! 🚨🔥"}]},
        "gift_sub": {"enabled": False, "tiers": [
            {"min": 1, "response": "اشتراك هدية من {user}! شكرا ❤️ (( مجموع الهدايا: {total} ))"},
            {"min": 5, "response": "{gifts} هدايا؟! شكرا يا {user}! 🔥 (( مجموع الهدايا: {total} ))"},
            {"min": 10, "response": "مطر هدايا من {user}! العدد: {gifts} 🔥🔥 (( مجموع الهدايا: {total} ))"},
            {"min": 25, "response": "أسطورة يا {user}! {gifts} هدية مرة وحدة!!! 🚨🔥 (( مجموع الهدايا: {total} ))"}]},
        "raid": {"enabled": False, "tiers": [
            {"min": 1, "response": "ريد قوي! حياكم الله {raider} والجماعة 🔥 (( عددهم: {viewers} ))"}]},
        "hype_train": {"enabled": False, "tiers": [
            {"min": 1, "response": "قطار الحماس، المستوى {level}! 🚂"},
            {"min": 5, "response": "المستوى {level}؟! الشات ولّع 🔥"}]},
        "bits": {"enabled": False, "tiers": [
            {"min": 1, "response": "شكرا على {bits} بتس يا {user}! ❤️ (( المجموع: {total} ))"},
            {"min": 100, "response": "{bits} بتس من {user}! 🔥 (( المجموع: {total} ))"},
            {"min": 500, "response": "يا سلام! {bits} بتس من {user}!!! 🚨 (( المجموع: {total} ))"},
            {"min": 1000, "response": "{bits} بتس؟! {user}، هذا جنون! 🔥🔥🔥 (( المجموع: {total} ))"}]},
        "falkorie_level": {"enabled": True, "tiers": [
            {"min": 1, "response": "مستوى {level} يا {user}، كفو!"},
            {"min": 10, "response": "مستوى {level} بعد؟ {user} كفووو"}]},
        "falkorie_streak": {"enabled": True, "tiers": [
            {"min": 1, "response": "{streak} بث ورا بعض يا {user}! شكرا على وجودك"},
            {"min": 50, "response": "{streak} بث ورا بعض؟! {user} ولا بث فاتك"}]},
        "follow_anniversary": {"enabled": True, "tiers": [   # 1.18.0: a follower's first message on their follow anniversary; {years}
            {"min": 1, "response": "{user} صار لك سنة كاملة متابع/ة! شكرا على وجودك"},
            {"min": 2, "response": "{user} صار لك سنتين متابع/ة! شكرا على وجودك"},
            {"min": 3, "response": "{user} صار لك {years} سنوات متابع/ة! شكرا على وجودك"},
            {"min": 11, "response": "{user} صار لك {years} سنة متابع/ة! شكرا على وجودك"}]},
        "donation": {"enabled": False, "tiers": [
            {"min": 0, "response": "شكرا يا {user} على دعم {amount} {currency}! ❤️ (( المجموع: {total} {currency} ))"},
            {"min": 50, "response": "واو! دعم {amount} {currency} من {user}! كفو والله 🔥 (( المجموع: {total} {currency} ))"}]},
    },
    "greetings": {"enabled": True, "users": []},   # people to greet, each with one or more messages (1.18.0: + "welcome", First-time chatters; missing = its defaults)
    "greeted": {"session": "", "users": [], "last": {}},   # who was already greeted during the current stream
    "counters": {},
    "counter_meta": {},                     # 1.15.0 (owner): each counter's last change, for the Counters page
    "counter_overlay": {"show": [], "first": True, "pos": {}},   # 1.17.0: on stream (OBS: /overlay): these counters, First in chat, and where each one sits
    "command_history": [],                  # 1.16.0 (owner): every change to a command, for History and Undo (core/cmdhistory.py)
    "chat_stats": {},                       # 1.14.0: Dashboard > Stream stats (core/chatstats.py), kept by the app
    "follow_dates": {},                     # 1.18.0: the first follow date of every follower seen (core/followdates.py)
    "falkorie_streak_seen": {"session": "", "users": []},   # 1.18.0: who got a Falkorie streak reply this stream
    "voice_fixes": {"items": []},
    "chatbox": {},
    "arena": {},                 # 1.19.0: Overlays > Arena (core/arena.py fills in every setting)
    "latest": {},                # 1.22.2: Overlays > Latest events: which ones, texts, the look and your saved looks (core/latest.py)
    "recap": {},                 # 1.22.4: Overlays > Stream recap: on, the style, colour, title, what shows (core/recap.py)
    "recap_data": {},            # 1.22.4: what happened this stream (knockouts, wins, the biggest raid...), for the recap
    "latest_events": {},         # 1.22.2: the last follow, sub, Bits and donation, kept by the bot
    "points": {},                # 1.21.0: Channel points (core/points.py fills in every setting)
    "points_twitch": {},         # 1.21.0: the rewards the app made on Twitch (their ids) and the last problem
    "dev_greet": {},             # 1.21.0: developers who turned their greeting in users' channels off (from the website)
    "stream_games": {},          # 1.21.0: $(lastgame): the games of the last streams and how long each was played
    "points_remod": {},          # 1.22.1: mods timed out, who get mod back when it ends (core/points.py)
    "hunt_caught": {"ids": []},  # 1.22.4: «صيد؟»: who was caught, oldest first, so the same people don't come again soon
    "points_revip": {},          # 1.22.4: the same for VIPs («صيد؟»)
    "points_vips": {},           # 1.21.0: VIPs bought with points, taken back 30 minutes after the stream
    "public_banner": {"data": "", "pos": 50},   # 1.18.0: the public page's banner (base64 picture; its own file)                         # 1.18.0: the Chat box overlay's settings (core/chatbox.py fills in the rest)           # 1.18.0: Voice spelling fixes: yours and the learned ones (core/voice.py)
    "chat_colors": {},                      # 1.18.0: the name colors viewers chose with !color (core/chatbox.py)
    "chat_colors_live": {},                 # 1.18.0: when the stream was last seen live (!color resets 30 min after)
    "first_alias": {},                      # 1.18.0: First in chat: live again within 30 minutes = the same stream
    "viewer_stats": {},                     # 1.18.0: each viewer's messages and watch time (core/viewerstats.py), kept by the app
    "panel": {"on": False},                 # 1.18.0: the Twitch panel: send its leaderboard to the website (off until switched on)
    "panel_state": {},                      # 1.18.0: what was last sent for the Twitch panel, and the viewers' pictures
    "sync_state": {},                       # 1.22.2: Sync with the website version (core/websync.py), kept on this side only
    "follow_anniv": {},                     # 1.18.0: the year each person's follow anniversary was last celebrated
}


# 1.13.0: the event replies as they came before {total} existed. A reply list still EXACTLY like this was never touched by
# the user, so it gets the new texts; anything the user changed stays as they wrote it.
OLD_EVENT_TEXTS = {"subscription": [{"min": 1, "response": "THANK YOU FOR THE SUB, {user}! 🔥"}], "gift_sub": [{"min": 1, "response": "{user} gifted a sub! THANK YOU! ❤️"}, {"min": 5, "response": "{gifts} SUBS?! THANK YOU {user}! 🔥"}, {"min": 10, "response": "{gifts} GIFTED SUBS FROM {user}!!! 🔥🔥"}, {"min": 25, "response": "{user} JUST GIFTED {gifts} SUBS!!! ABSOLUTE LEGEND! 🚨🔥"}], "bits": [{"min": 1, "response": "Thanks for the Bits, {user}! ❤️"}, {"min": 100, "response": "{user} JUST DROPPED {bits} BITS! 🔥"}, {"min": 500, "response": "{user} WITH {bits} BITS!!! 🚨"}, {"min": 1000, "response": "{user} JUST DROPPED {bits} BITS!!! ABSOLUTE MADNESS! 🔥🔥🔥"}], "donation": [{"min": 0, "response": "Thank you {user} for the {amount} {currency} donation! ❤️"}, {"min": 50, "response": "WOW! {user} donated {amount} {currency}! You are amazing! 🔥"}], "follow_anniversary": [{"min": 1, "response": "{user} has been following for a whole year! Thank you for being here"}, {"min": 2, "response": "{years} years of following, {user}! Thank you for sticking around"}], "falkorie_level": [{"min": 1, "response": "GG {user}! Level {level} unlocked"}, {"min": 10, "response": "LEVEL {level}?! {user} is a real one"}]}


# 1.18.0: the English event replies of 1.13.0–1.17.1. A reply list still EXACTLY like one of these was never changed by
# the user, so it becomes the new Arabic default; anything the user changed stays as they wrote it.
OLD_EVENT_TEXTS_EN = {"watch_streak": [{"min": 1, "response": "HUGEEEEEE STREAKKKKKKK! {streak}-STREAM!"}], "follow": [{"min": 0, "response": "Welcome {user}! ❤️"}], "subscription": [{"min": 1, "response": "THANK YOU FOR THE SUB, {user}! 🔥"}, {"min": 2, "response": "{user} IS BACK! THANK YOU FOR THE RESUB! 🔥 (( {total} months subbed ))"}, {"min": 12, "response": "{total} MONTHS?! {user}, OVER A YEAR OF SUPPORT. THANK YOU! 🚨🔥"}], "gift_sub": [{"min": 1, "response": "{user} gifted a sub! THANK YOU! ❤️ (( {total} gifted in total ))"}, {"min": 5, "response": "{gifts} SUBS?! THANK YOU {user}! 🔥 (( has gifted {total} subs ))"}, {"min": 10, "response": "{gifts} GIFTED SUBS FROM {user}!!! 🔥🔥 (( {total} subs gifted so far ))"}, {"min": 25, "response": "{user} JUST GIFTED {gifts} SUBS!!! ABSOLUTE LEGEND! 🚨🔥 (( {total} gifted in total ))"}], "raid": [{"min": 1, "response": "HUGE RAID! Welcome {raider} and {viewers} raiders! 🔥"}], "hype_train": [{"min": 1, "response": "HYPE TRAIN LEVEL {level}! 🚂"}, {"min": 5, "response": "LEVEL {level}?! CHAT IS INSANE 🔥"}], "bits": [{"min": 1, "response": "Thanks for the {bits} Bits, {user}! ❤️ (( {total} Bits in total ))"}, {"min": 100, "response": "{user} JUST DROPPED {bits} BITS! 🔥 (( {total} Bits so far ))"}, {"min": 500, "response": "{user} WITH {bits} BITS!!! 🚨 (( {total} Bits in total ))"}, {"min": 1000, "response": "{bits} BITS?! {user}, THAT'S ABSOLUTE MADNESS! 🔥🔥🔥 (( {total} Bits so far ))"}], "falkorie_level": [{"min": 1, "response": "Huge level {level}, {user}"}, {"min": 10, "response": "Level {level} already, {user}? Huge"}], "falkorie_streak": [{"min": 1, "response": "{streak} in a row, {user}! Thank you for being here"}, {"min": 50, "response": "{streak} STREAMS IN A ROW?! {user} never misses one"}], "donation": [{"min": 0, "response": "Thank you {user} for the {amount} {currency} donation! ❤️ (( {total} {currency} in total ))"}, {"min": 50, "response": "WOW! {user} donated {amount} {currency}! You are amazing! 🔥 (( {total} {currency} in total ))"}]}

class Store:
    def __init__(self, channel=None):
        self.channel = str(channel) if channel else None     # None = everything in data/ (before 1.12.0)
        self.problems: dict = {}                             # section -> what happened to a damaged file (shown in the app)
        self.dir.mkdir(parents=True, exist_ok=True)
        DATA_DIR.mkdir(exist_ok=True)
        self._cache: dict[str, tuple[float, object]] = {}
        # 1.9.0: counts every save, so the dashboard reloads the settings only when something changed (it used to download
        # every section every 6 seconds). "boot" makes the value new after a restart.
        self.boot = int(time.time() * 1000)
        self.rev = 0
        for name in DEFAULTS:
            # A missing file gets its defaults. A damaged one is NEVER replaced by the defaults: it is copied aside and its
            # last good backup is used; with no good backup the defaults are only used in memory, and the app warns.
            status, _ = safefile.read(self._path(name))
            if status == "missing":
                self.save(name, copy.deepcopy(DEFAULTS[name]))
            elif status == "corrupt":
                self._recover(name)
        self._migrate()
        self._migrate_events()
        self._migrate_blocked_words()
        self._migrate_games()
        self._migrate_publist_on()
        self._migrate_timer_lines()
        self._migrate_games_everyone()
        # the activity shown on the Logs page, saved so it survives a restart
        self.activity = ActivityLog(self.dir / "activity.jsonl", days_fn=lambda: self.get("prefs").get("log_days", 30))

    @property
    def dir(self) -> Path:
        """Where this channel's files are: data/channels/<id>/ (or data/ for the layout before 1.12.0)."""
        return DATA_DIR / "channels" / self.channel if self.channel else DATA_DIR

    def _recover(self, name: str):
        """A damaged file: copy it aside, then use its last good backup if there is one. Returns the data or None."""
        path = self._path(name)
        kept = safefile.quarantine(path)
        data = safefile.restore_backup(path)
        if data is not None:
            self.problems[name] = {"what": "restored", "kept": kept.name if kept else ""}
            log.warning("%s was damaged: restored its last good backup (the damaged copy is kept as %s)", path.name, kept)
        else:
            self.problems[name] = {"what": "damaged", "kept": kept.name if kept else ""}
            log.error("%s is damaged and has no good backup: it is kept as it is (copy: %s); the defaults are used in "
                      "memory until something is saved", path.name, kept)
        self._cache.pop(name, None)
        return data

    def use_channel(self, channel) -> None:
        """Switches this store to a channel's folder (after the one-time move to one folder per channel)."""
        self.__init__(channel)

    def apply_launch_defaults(self) -> None:
        """Run once when the app opens: 'Start the bot when the app opens' decides whether the bot starts active or paused."""
        settings = dict(self.get("settings"))
        want_paused = settings.get("start_active", True) is False
        if bool(settings.get("paused")) != want_paused:
            settings["paused"] = want_paused
            self.save("settings", settings)

    def _migrate_blocked_words(self) -> None:
        """1.5.0 removed "Blocked words" from the Blocklist. Words saved there move into Moderation > Bad words, which stays
        switched off, so nothing changes in chat until the streamer turns it on (blocked words only made the bot ignore a message)."""
        block = self._read("blocklist")
        if not isinstance(block, dict) or not block.get("words"):
            return
        mod = self._read("moderation")
        mod = mod if isinstance(mod, dict) else copy.deepcopy(DEFAULTS["moderation"])
        bw = mod.setdefault("badwords", copy.deepcopy(DEFAULTS["moderation"]["badwords"]))
        have = {str(e.get("w", "")).lower() for e in bw.get("words", []) if isinstance(e, dict)}
        for w in block["words"]:
            w = " ".join(str(w).split())
            if w and w.lower() not in have:
                bw.setdefault("words", []).append({"w": w, "anywhere": True})   # blocked words matched anywhere, so they keep doing that
                have.add(w.lower())
        self.save("moderation", mod)
        block["words"] = []
        self.save("blocklist", block)

    def _migrate_publist_on(self) -> None:
        """1.14.0, once per channel: the public command list is switched on (the owner's choice), and !cmlist sends its link.
        Marked in publist_state, so a streamer who switches it off again afterwards keeps it off."""
        try:
            ps = dict(self.get("publist_state") or {})
            if ps.get("on_114"):
                return
            settings = dict(self.get("settings"))
            if settings.get("public_list") is not True:
                settings["public_list"] = True
                self.save("settings", settings)
            ps["on_114"] = True
            self.save("publist_state", ps)
        except Exception:
            log.exception("Could not switch the public command list on")

    def _migrate_games_everyone(self) -> None:
        """1.15.0, once per channel (the owner's choice): every mini game can be started by everyone. Marked in
        publist_state (like on_114), so a streamer who sets a game back to moderators afterwards keeps it that way."""
        try:
            ps = dict(self.get("publist_state") or {})
            if ps.get("games_everyone_115"):
                return
            games = copy.deepcopy(self.get("games"))
            changed = False
            for k in minigames.GAME_KEYS:
                g = games.get(k) if isinstance(games, dict) else None
                if isinstance(g, dict) and g.get("who_starts") != "everyone":
                    g["who_starts"] = "everyone"
                    changed = True
            if changed:
                self.save("games", games)
            ps["games_everyone_115"] = True
            self.save("publist_state", ps)
        except Exception:
            log.exception("Could not let everyone start the mini games")

    def _migrate_timer_lines(self) -> None:
        """1.15.0, once per channel: every timer with Chat lines off gets 2 (the new default, the owner's choice).
        Marked in publist_state (like on_114), so a streamer who sets one back to off afterwards keeps it off."""
        try:
            ps = dict(self.get("publist_state") or {})
            if ps.get("timer_lines_115"):
                return
            timers = copy.deepcopy(self.get("timers"))
            changed = False
            for t in timers if isinstance(timers, list) else []:
                if isinstance(t, dict) and not t.get("min_lines"):
                    t["min_lines"] = 2
                    changed = True
            if changed:
                self.save("timers", timers)
            ps["timer_lines_115"] = True
            self.save("publist_state", ps)
        except Exception:
            log.exception("Could not set the timers' chat lines to 2")

    def _migrate_games(self) -> None:
        """1.9.0 added «رتب»: a game missing from games.json gets its default settings (switched off), and saved wins
        get the per-game count (every win before 1.9.0 was a letters-game win), so the leaderboards keep everyone's wins."""
        games = self._read("games")
        if isinstance(games, dict):
            missing = [k for k in minigames.GAME_KEYS if not isinstance(games.get(k), dict)]
            for k in missing:
                games[k] = copy.deepcopy(DEFAULTS["games"][k])
            commands = self._read("commands")
            custom = manage.names_in_use(commands) if isinstance(commands, dict) else {}
            if minigames.upgrade_games(games, custom) or missing:      # the shared commands move to "All games"
                self.save("games", games)
        wins = self._read("game_wins")
        if isinstance(wins, dict) and minigames.upgrade_wins(wins):
            self.save("game_wins", wins)

    def _migrate_events(self) -> None:
        """Older versions stored the Watch Streak reply as {response, min_streak}. It becomes one tier, and any
        event that is missing gets its default, so nothing changes for people who already set things up."""
        ev = self._read("events")
        if not isinstance(ev, dict):
            return
        changed = False
        ws = ev.get("watch_streak")
        if isinstance(ws, dict) and "tiers" not in ws:
            try:
                low = max(1, int(ws.get("min_streak", 1)))
            except (TypeError, ValueError):
                low = 1
            text = str(ws.get("response") or "").strip() or DEFAULTS["events"]["watch_streak"]["tiers"][0]["response"]
            ev["watch_streak"] = {"enabled": bool(ws.get("enabled", True)), "tiers": [{"min": low, "response": text}]}
            changed = True
        for key, default in DEFAULTS["events"].items():
            if key not in ev:
                ev[key] = copy.deepcopy(default)
                changed = True
            elif isinstance(ev[key], dict) and ev[key].get("tiers") in (OLD_EVENT_TEXTS.get(key), OLD_EVENT_TEXTS_EN.get(key)):
                ev[key]["tiers"] = copy.deepcopy(default["tiers"])     # never changed by the user -> the newest default texts
                changed = True
        if changed:
            self.save("events", ev)

    def _migrate(self) -> None:
        """Older versions kept a command prefix in settings and stored names without it.
        Now the creator picks each name exactly, so the old prefix is added to the names once."""
        settings = self._read("settings")
        if not isinstance(settings, dict) or "prefix" not in settings:
            return
        prefix = str(settings.pop("prefix") or "")
        commands = self._read("commands")
        if prefix and isinstance(commands, dict):
            counters = self._read("counters")
            counters = counters if isinstance(counters, dict) else {}
            new = {}
            for name, c in commands.items():
                full = (prefix + name).lower()
                if isinstance(c, dict):
                    c["aliases"] = [(prefix + a).lower() for a in c.get("aliases", [])]
                new[full] = c
                if f"cmd:{name}" in counters:
                    counters[f"cmd:{full}"] = counters.pop(f"cmd:{name}")
            self.save("commands", new, by="")
            self.save("counters", counters)
        self.save("settings", settings)

    def _path(self, name: str) -> Path:
        return (DATA_DIR if name in SHARED else self.dir) / f"{name}.json"

    def _read(self, name: str):
        status, data = safefile.read(self._path(name))
        if status == "ok":
            return data
        if status == "corrupt" and name in DEFAULTS and self.problems.get(name, {}).get("what") != "damaged":
            return self._recover(name)        # damaged while the app runs (edited by hand?): same care as at start
        return None

    def get(self, name: str):
        path = self._path(name)
        try:
            mtime = path.stat().st_mtime
        except FileNotFoundError:
            return copy.deepcopy(DEFAULTS[name])
        cached = self._cache.get(name)
        if cached and cached[0] == mtime:
            return cached[1]
        data = self._read(name)
        if data is None:
            data = copy.deepcopy(DEFAULTS[name])
        self._cache[name] = (mtime, data)
        return data

    def save(self, name: str, data, allow_empty: bool = False, by: str = "you") -> None:
        """by (commands only, 1.16.0): who made the change, for Command history ("you", "sami (mod)", ...; "" = not kept)."""
        count = GUARDED.get(name)
        if count is not None and not allow_empty and count(data) == 0:
            status, old = safefile.read(self._path(name))
            if status == "ok" and count(old) >= EMPTY_GUARD_MIN:
                log.error("Refused to save an empty %s over %d entries", name, count(old))
                raise EmptySaveRefused(f"Refused to replace {count(old)} saved {name} with an empty list.")
        before = None
        if name == "commands" and by:
            status, before = safefile.read(self._path(name))
            before = before if status == "ok" and isinstance(before, dict) else None
        safefile.write(self._path(name), data)
        if before is not None:
            try:
                from . import cmdhistory
                cmdhistory.record(self, before, data, by)
            except Exception:
                log.exception("Could not keep the command history")
        self._finish_save(name)

    def save_raw(self, name: str, data) -> None:
        """A save with no guard and no history (the history file itself)."""
        safefile.write(self._path(name), data)
        self._finish_save(name)

    def _finish_save(self, name: str) -> None:
        self.problems.pop(name, None) if self.problems.get(name, {}).get("what") == "damaged" else None
        self._cache.pop(name, None)
        self.rev = getattr(self, "rev", 0) + 1