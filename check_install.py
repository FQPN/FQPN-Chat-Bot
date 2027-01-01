"""Checks that the update was copied in correctly and tells you, in plain words, what is wrong.

Run it inside your TwitchBot folder (the one that contains main.py and the core folder):
    python check_install.py
It only reads files; it changes nothing."""

import importlib
import py_compile
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
problems, notes = [], []

REQUIRED = ["main.py", "launcher.py", "core/__init__.py", "core/auth.py", "core/bot.py", "core/dashboard.py",
            "core/dashboard.html", "core/store.py", "core/manage.py", "core/variables.py", "core/greetings.py",
            "core/events.py", "core/version.py", "core/activity.py", "core/notify.py", "core/desktop.py", "core/updater.py", "core/botauth.py", "core/donations.py", "core/watchdog.py", "core/stream.py", "core/publiclist.py", "core/usage.py", "core/moderation.py", "core/logsafe.py", "core/jseval.py", "core/minigames.py", "core/gamewords.py", "core/winpos.py", "core/support.py", "core/accounts.py", "core/safefile.py", "core/botsender.py", "core/editor.py", "core/pinfirst.py", "core/world.py", "core/testchat.py", "core/giveaway.py", "core/titlebar.py", "core/netfix.py", "core/gamewords_easy.py", "core/backup.py", "core/perfmon.py", "core/chatstats.py", "core/trivia_ar.py", "core/riddles_ar.py", "core/translate_words.py", "core/opposites_ar.py", "core/blocks.py", "core/botsay.py", "core/gamesearch.py"]

# a phrase that only the NEW version of each file contains
NEW_IN = {
    "main.py": ["open_browser", "updater.loop", "apply_launch_defaults", "python launcher.py", "botauth", "donations", "watchdog", "publiclist.Syncer", "usage.Reporter"],
    "launcher.py": ["min_size=(1000, 650)", "class Shell", "ensure_single_instance", "fail_no_window", "edgechromium", "read_port", "fail_no_dashboard", "bring_on_screen", "winpos.start_watching", "def moved_handler", "def screen_handler"],
    "core/store.py": ["ActivityLog", '"prefs"', "apply_launch_defaults", "disabled_builtins", "separate_bot", "donation", "tourDone", "gsDone", "stream_state", "public_hidden", "publist_state", "_migrate_games"],
    "core/bot.py": ["store.activity", "notify.event", "_log_chat", "disabled_builtins", "builtin_of", "bot_account", "send_test", "on_donation", "live_fail", "StreamSession", "event_stream_online", "_find_game", "SEARCH_URL", "developer_messages", "event_mod_action", "ChannelModerateSubscription", "def _log_bot", "def _login_trouble", "def _quiet_check", "def _game_message", "helix/channels/followers", "def game_view", "def _pin_first", "reply_to_message_id", "def _random_chatter", "def _add_total", "def _fqpn_init", "giveaway.on_message"],
    "core/donations.py": ["class DonationManager", "parse_streamelements", "CryptProtectData"],
    "core/events.py": ["DECIMAL", "donation"],
    "core/notify.py": ["donation"],
    "core/botauth.py": ["def is_moderator", "bot_token.json"],
    "core/stream.py": ["class StreamSession", "DEFAULT_TEXT", "STALE"],
    "core/watchdog.py": ["class Watchdog", "channel.chat.message", "MAX_RESTARTS"],
    "core/manage.py": ["BUILTIN_NAMES", "BY_TYPED", "NIGHTBOT_NAMES", "ACTION_BY_TARGET", "def effective_permission"],
    "core/activity.py": ["def tab_of", "def counts", "EXTRA ="],
    "core/logsafe.py": ["def redact", "class Throttle"],
    "core/jseval.py": ["def evaluate", "MAX_STEPS"],
    "core/minigames.py": ["class Round", "def new_round", "def add_win", "class ScrambleRound", "def reset_game"],
    "core/usage.py": ["class Reporter", "def payload", "def set_banned"],
    "core/moderation.py": ["class Moderator", "def bad_word", "def bad_link", "def describe_action"],
    "core/winpos.py": ["def check_after_move", "SLACK ="],
    "core/variables.py": ["random.chatter", "world.weather"],
    "core/pinfirst.py": ["def claim", "PIN_CHOICES"],
    "core/world.py": ["def local_time", "open-meteo"],
    "core/testchat.py": ["class SimBot", "class SandboxStore"],
    "core/giveaway.py": ["def weighted_pick", "async def on_message"],
    "core/titlebar.py": ["def colorref", "DARK_MODE"],
    "core/greetings.py": ["DEVELOPERS", "def developer_messages"],
    "core/updater.py": ["NUDGE_GAP", "If-None-Match", "def nudge", "def announce"],
    "core/publiclist.py": ["class Syncer", "SITE =", "def build", "effective_permission", "def game_rows", "def example"],
    "core/dashboard.py": ['"prefs"', "updater", "/api/update/check", "/api/show", "disabled_builtins", "bind_first_free", "/api/botaccount/connect", "restart_bot", "/api/donations/", "tourDone", "gsDone", "/api/restart", "health_info", "The stream messages are invalid", "publist_info", "/api/publist/sync", "unknown reply type", "/api/update/nudge", "wnSeen", "section == \"moderation\"", "/api/dev/users", "/api/dev/ban", "bot.game_view()", "support_send", "channels_info", "bots_info", "def _pin_command", "/api/test/{action}", "/api/giveaway/{action}", "/api/titlebar"],
    "core/counters.py": ["def act", "def view", "class CounterError", "def reset_from_chat"],      # 1.15.0: Counters (1.16.0: reset from chat)
    "core/cmdhistory.py": ["def record", "def undo", "MAX_ENTRIES"],        # 1.16.0: Command history and undo
    "core/oddone_ar.py": ["RELATED", "HARD ="],                            # 1.15.0: «الدخيل»
    "core/capitals_ar.py": ["LEVELS =", "_HARD"],                          # 1.21.0: «عواصم»
    "core/points.py": ["def sync", "def redeem", "def vip_tick"],            # 1.21.0: Channel points
    "core/streamgames.py": ["def tick", "def text"],                          # 1.21.0: $(lastgame)
    "core/sendgate.py": ["class Gate", "class Merger", "def admit"],         # 1.21.0: Chat safety
    "core/servermode.py": ["def apply", "def app_only_path", "APP_ONLY"],     # 1.22.0: server mode (web version)
    "core/desktop.py": ["quit_app", "show_window"],
    "core/dashboard.html": ["data-pref", "spane-app", "updbtn", "toggleBuiltin", "transform-origin:15px 7px", 'class="sep"', "BNAME", "upop_title", "bac-cards", "botBanner", "dcards", "navActive", "ngrp", "startTour", "tourBtn", "v-greetings", "v-botaccount", "v-donations", "renderAccountMenu", "healthBanner", "renderStream", "renderPublist", "plmodal", "st_msg_on", "applyType", "mtype", "nudgeUpdate", "tr20_t", "usenote", "stmaster", "renderModeration", "mfmodal", "renderUsers", "appoff", "logtabs", "modRow", "botRow", "devgrp", "uspill", "renderMinigames", "mgmodal", "hl_heal_login", "tr22_t", "wnmodal", "wnCheck", "cmdSort", "cpager", "mgtabs", "mgLive", "v-support", "supSend", "chsw", "bamulti", "WNTOUR", "pinblock", "mreplyrow", "VGRP", "v-testchat", "TCREC", "v-giveaways", "gwChain"],
}

# a phrase that only the OLD version of a file contains (so it must NOT be there)
OLD_IN = {"core/dashboard.html": ["animation:tick", "transform-origin:0.75rem"],
          "launcher.py": ["webbrowser", "wait_for_port"], "main.py": ["webbrowser"]}   # the browser must not be used any more

# files that belong in the TwitchBot folder (next to main.py) and files that belong inside core
ROOT_FILES = ["launcher.py", "main.py", "check_install.py", "installer.iss", "requirements.txt", "README.md", "CHANGELOG.md",
              "RELEASING.md", "TwitchChatBot.spec", "icon.ico", "run.bat", "update.bat", "build.bat"]
CORE_FILES = ["auth.py", "bot.py", "dashboard.py", "dashboard.html", "store.py", "manage.py", "variables.py", "greetings.py",
              "events.py", "version.py", "activity.py", "notify.py", "desktop.py", "updater.py", "winpos.py", "support.py", "accounts.py", "safefile.py", "botsender.py", "editor.py", "pinfirst.py", "world.py", "testchat.py", "giveaway.py", "titlebar.py", "netfix.py", "gamewords_easy.py", "backup.py", "perfmon.py", "chatstats.py", "trivia_ar.py", "riddles_ar.py", "translate_words.py", "opposites_ar.py", "blocks.py", "botsay.py", "gamesearch.py", "oddone_ar.py", "capitals_ar.py", "points.py", "streamgames.py", "cmdfile.py", "sendgate.py", "servermode.py", "counters.py", "cmdhistory.py", "voice.py", "voiceparse.py", "sounds.py", "followdates.py", "chatbox.py", "voiceoverlay.py", "voicestyles.py", "nightbot.py", "streamelements.py"]


def ok(text):
    print("  OK       " + text)


def bad(text, fix):
    problems.append((text, fix))
    print("  PROBLEM  " + text)


print(f"Checking: {ROOT}\n")

# 1. the right folder?
if not (ROOT / "core" / "auth.py").exists():
    bad("This folder has no core/auth.py, so it is not your TwitchBot project (it may be the unzipped update pack).",
        "Run this file from your real TwitchBot folder, and copy the pack's files INTO that folder.")

# 2. every file present
missing = [f for f in REQUIRED if not (ROOT / f).exists()]
if missing:
    bad("Missing files: " + ", ".join(missing), "Copy them from the update pack into the same place in TwitchBot.")
else:
    ok("all the program files are there")

# 3a. files put in the wrong folder (the usual cause of "No module named 'core'")
misplaced = [f"core/{n}  ->  should be in the TwitchBot folder, next to main.py" for n in ROOT_FILES if (ROOT / "core" / n).exists()]
misplaced += [f"{n}  ->  should be inside the core folder" for n in CORE_FILES if (ROOT / n).exists()]
if (ROOT / "core" / "core").exists():
    misplaced.append("core/core  ->  a folder inside a folder: its files belong one level up, inside core")
if misplaced:
    bad("Files in the wrong place:\n               " + "\n               ".join(misplaced),
        "Drag each one to where it belongs and choose Replace. Unzip updates into the TwitchBot folder itself, never into core.")
else:
    ok("no file is in the wrong folder")

# 3. no typos or half-pasted code
broken = []
for f in REQUIRED:
    p = ROOT / f
    if p.suffix == ".py" and p.exists():
        try:
            py_compile.compile(str(p), cfile=str(Path(tempfile.gettempdir()) / "check_install.pyc"), doraise=True)
        except py_compile.PyCompileError as e:
            broken.append(f"{f}: {str(e).strip().splitlines()[-1]}")
if broken:
    bad("Code errors: " + " | ".join(broken), "Copy that file again from the update pack instead of pasting parts of it.")
elif not missing:
    ok("every Python file is readable")

# 4. old and new files mixed together
old = []
for f, phrases in NEW_IN.items():
    p = ROOT / f
    if p.exists():
        text = p.read_text(encoding="utf-8", errors="replace")
        if not all(x in text for x in phrases) or any(x in text for x in OLD_IN.get(f, [])):
            old.append(f)
if old:
    bad("These files are still the OLD version: " + ", ".join(old),
        "Replace them with the ones from the update pack. The new files only work together.")
elif not missing:
    ok("main.py, launcher, store, bot, dashboard and the page are all the new version")

# 5. libraries
for name, needed, pip in [("aiohttp", True, "aiohttp"), ("twitchio", True, "twitchio"),
                          ("webview", False, "pywebview"), ("pystray", False, "pystray"), ("PIL", False, "Pillow"), ("truststore", False, "truststore")]:
    try:
        importlib.import_module(name)
        ok(f"library {pip} is installed")
    except Exception:
        if needed:
            bad(f"The library {pip} is not installed in this Python.", "Run:  pip install -r requirements.txt   (with your venv active)")
        else:
            notes.append(f"{pip} is not installed. " + ("Without it, an antivirus / VPN that checks secure connections can keep the bot disconnected" if pip == "truststore" else "Only needed for the app window and tray icon") + ": pip install -r requirements.txt")

# 6. can the program actually load?
if not problems:
    sys.path.insert(0, str(ROOT))
    for mod in ["core.version", "core.activity", "core.notify", "core.desktop", "core.updater", "core.store",
                "core.auth", "core.events", "core.bot", "core.dashboard"]:
        try:
            importlib.import_module(mod)
        except Exception as e:
            bad(f"{mod} could not load: {e.__class__.__name__}: {e}", "Send me this line.")
            break
    else:
        ok("the program loads")

# 7. (1.13.0) the bot never reuses a name TwitchIO uses itself: a method called "_setup" once replaced TwitchIO's own
#    login step and the bot couldn't start. This compares with the REAL TwitchIO installed here.
if not problems:
    try:
        import inspect as _inspect
        import re as _re
        from twitchio.ext import commands as _tc
        from core import bot as _cb
        theirs = set()
        for _cls in _tc.Bot.__mro__:
            if _cls is object:
                continue
            theirs |= set(vars(_cls))
            try:
                theirs |= set(_re.findall(r"self\.(\w+)\s*(?::[^=\n]+)?=", _inspect.getsource(_cls.__init__)))
            except (TypeError, OSError):
                pass
        ours = {k for k in vars(_cb.TwitchBot) if k.startswith("_") and not k.startswith("__")}
        ours |= set(_re.findall(r"self\.(_\w+)\s*(?::[^=\n]+)?=", _inspect.getsource(_cb.TwitchBot._fqpn_init)))
        # names the app sets on purpose (set before TwitchIO starts, and used the same way since 1.0)
        clash = sorted(n for n in ours & theirs if not n.startswith("__"))
        if clash:
            bad("The bot uses names that TwitchIO also uses: " + ", ".join(clash), "Send me this line (the bot may not start).")
        else:
            ok("the bot's names don't clash with TwitchIO's")
    except Exception as e:
        notes.append(f"Could not compare the bot with TwitchIO ({e.__class__.__name__}: {e}). Send me this line.")

print()
for n in notes:
    print("  note     " + n)
if problems:
    print("\nWhat to do:")
    for i, (_, fix) in enumerate(problems, 1):
        print(f"  {i}. {fix}")
    print("\nIf it still fails, copy everything this program printed and send it to me.")
else:
    try:
        from core import version
        print(f"All good. App version {version.VERSION}. Start it with:  python main.py")
    except Exception:
        print("All good. Start it with:  python main.py")
