"""Starts the bot when it is installed with the installer (no Python needed).

The install folder is read-only, so everything the bot saves goes into the user's own folder instead:
    %APPDATA%\\TwitchChatBot\\data              commands, timers, greetings, events, settings
    %APPDATA%\\TwitchChatBot\\authentication    the Twitch login
    %APPDATA%\\TwitchChatBot\\bot.log           what the bot printed (useful when asking for help)
    %APPDATA%\\TwitchChatBot\\updates           a downloaded update, waiting to be installed
Reinstalling or updating never touches that folder.

The dashboard is shown in its own app window (pywebview). Depending on Settings > App, closing the window
either stops the bot or keeps it running in the system tray (pystray)."""

import asyncio
import json
import logging
import os
import sys
import threading
import time
from logging.handlers import RotatingFileHandler
from pathlib import Path

# With console=False there is no console, so sys.stdout / sys.stderr are None.
# Give them a harmless target so print() can never crash the app.
if sys.stdout is None:
    sys.stdout = open(os.devnull, "w", encoding="utf-8")
if sys.stderr is None:
    sys.stderr = open(os.devnull, "w", encoding="utf-8")

APP_NAME = "TwitchChatBot"
log = logging.getLogger("launcher")

PREF_DEFAULTS = {"startup": False, "start_minimized": False, "on_close": "quit", "auto_reconnect": True,
                 "auto_update": True, "notify": True, "notify_sound": False, "log_days": 30, "log_chat": False}


MUTEX_NAME = "Local\\FQPNsChatBot"        # one per Windows user
ERROR_ALREADY_EXISTS = 183


class WinMutex:
    """A Windows "named mutex". Only one copy of the app can own it, so a second launch knows another copy is running.
    On other systems it never blocks."""

    def __init__(self, name: str = MUTEX_NAME):
        self.name = name
        self.handle = None

    def acquire(self) -> bool:
        if sys.platform != "win32":
            return True
        import ctypes
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        k.CreateMutexW.restype = ctypes.c_void_p
        k.CloseHandle.argtypes = [ctypes.c_void_p]
        handle = k.CreateMutexW(None, False, self.name)
        if not handle:
            return True                       # could not tell: never stop the app from starting
        if ctypes.get_last_error() == ERROR_ALREADY_EXISTS:
            k.CloseHandle(handle)
            return False
        self.handle = handle                  # kept for as long as the program runs
        return True


def read_port(home: Path):
    """The port the running copy's dashboard uses (it writes it to a file when it starts), or None."""
    try:
        port = int((home / "dashboard.port").read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        return None
    return port if 1024 <= port <= 65535 else None


def clear_port(home: Path) -> None:
    try:
        (home / "dashboard.port").unlink()
    except OSError:
        pass


def wake_existing(port, timeout: float = 3.0) -> str:
    """Asks the copy that is already running to show its window.
    Returns "shown", "nowindow" (it has no window yet) or "" (could not reach it)."""
    if not port:
        return ""
    import urllib.request
    req = urllib.request.Request(f"http://127.0.0.1:{port}/api/show", data=b"{}", method="POST",
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return "shown" if json.load(r).get("shown") else "nowindow"
    except Exception:
        return ""


def local_api(home: Path, path: str, body=None, timeout: float = 4.0):
    """1.22.2: asks this app's own dashboard (the tray icon's Pause / Restart). None = it couldn't be reached."""
    port = read_port(home)
    if not port:
        return None
    import urllib.request
    data = None if body is None else json.dumps(body).encode("utf-8")
    req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", data=data, method="POST" if body is not None else "GET",
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.load(r)
    except Exception:
        return None


TRAY_TEXT = {   # 1.22.2: the tray menu in the app's language
    "en": {"open": "Open FQPN's Chat Bot", "restart": "Restart the bot", "pause": "Pause the bot", "resume": "Resume the bot",
           "quit": "Quit", "restarting": "The bot is restarting…", "paused": "The bot is paused: it won't reply or send timers.",
           "resumed": "The bot is active again.", "noapp": "The bot isn't ready yet. Try again in a moment."},
    "ar": {"open": "افتح FQPN's Chat Bot", "restart": "أعد تشغيل البوت", "pause": "أوقف البوت مؤقتًا", "resume": "شغّل البوت",
           "quit": "إغلاق", "restarting": "البوت يعيد التشغيل…", "paused": "البوت متوقف مؤقتًا: ما يرد ولا يرسل المؤقتات.",
           "resumed": "البوت رجع يشتغل.", "noapp": "البوت مو جاهز للحين. جرّب بعد شوي."},
}


def _allow_foreground() -> None:
    """Lets the copy that is already running come to the front when asked (Windows normally forbids that)."""
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.user32.AllowSetForegroundWindow(-1)
        except Exception:
            pass


def _message_box(text: str) -> None:
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.user32.MessageBoxW(0, text, "FQPN's Chat Bot", 0x40)
            return
        except Exception:
            pass
    print(text)


def ensure_single_instance(get_port, mutex=None, wake=wake_existing, sleep=time.sleep, wait: float = 20.0,
                           step: float = 0.5, quiet: bool = False, say=_message_box) -> bool:
    """True: this is the only copy, carry on. False: another copy is running (it was asked to show its window, or the
    user was told), so this one must exit. Two copies would both answer in chat.
    The dashboard is only ever shown in the app window, never in a browser: if the other copy has no window yet
    (it is still starting), this waits and asks again."""
    mutex = mutex or WinMutex()
    end = time.time() + wait
    while True:
        if mutex.acquire():
            return True
        if quiet:                             # started by Windows with --minimized while a copy runs: stay silent
            return False
        _allow_foreground()
        if wake(get_port()) == "shown":       # "nowindow" or "" means the other copy is still starting up
            return False
        if time.time() >= end:                # still nothing: it may be stuck
            say("FQPN's Chat Bot is already running, but its window isn't ready. Wait a few seconds and try again, "
                "look for its icon in the system tray, or close it in Task Manager and start it again.")
            return False
        sleep(step)                           # it may also just be closing (for example during an update): try again


WINDOW_HELP = ("FQPN's Chat Bot couldn't open its window.\n\n"
               "It needs the free Microsoft Edge WebView2 Runtime. Install it from:\n"
               "https://developer.microsoft.com/microsoft-edge/webview2/\n\n"
               "Then start the app again. More details are in bot.log inside %APPDATA%\\TwitchChatBot.")


def fail_no_window(say=_message_box, leave=os._exit) -> None:
    """The app window could not open. The dashboard is never shown in a browser, so tell the user what to do and stop
    (a bot running with no window at all would be impossible to control)."""
    log.error("The app window could not open")
    say(WINDOW_HELP)
    leave(1)


def fail_no_dashboard(error, say=_message_box, leave=os._exit) -> None:
    """The dashboard could not start (no free local port). Say so plainly and stop."""
    log.error("The dashboard could not start: %s", error)
    say("FQPN's Chat Bot couldn't start its dashboard" + (f" ({error})" if error else "") + ".\n\n"
        "Another program is using the local network ports it needs. Close other programs that run a local web server "
        "(for example a Flask or Node app), or restart the computer, then start the app again.")
    leave(1)


def user_home() -> Path:
    base = Path(os.environ.get("APPDATA") or (Path.home() / ".config"))
    home = base / APP_NAME
    home.mkdir(parents=True, exist_ok=True)
    return home


def resource_dir() -> Path:
    """Where the files bundled with the program are (the dashboard page, the icon)."""
    return Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))


def configure(home: Path, resources: Path) -> None:
    """Points the bot at the per-user folders and at the bundled dashboard page."""
    from core import auth, dashboard, store, updater
    store.DATA_DIR = home / "data"
    auth.AUTH_DIR = home / "authentication"
    auth.TOKEN_FILE = auth.AUTH_DIR / "token.json"
    dashboard.PAGE = resources / "core" / "dashboard.html"
    dashboard.PORT_FILE = home / "dashboard.port"
    updater.UPDATES_DIR = home / "updates"


def read_prefs(home: Path) -> dict:
    """The app settings (Settings > App ...), read fresh each time so a change takes effect without a restart."""
    prefs = dict(PREF_DEFAULTS)
    try:
        data = json.loads((home / "data" / "prefs.json").read_text(encoding="utf-8"))
        if isinstance(data, dict):
            prefs.update({k: v for k, v in data.items() if k in PREF_DEFAULTS})
    except (OSError, ValueError):
        pass
    return prefs


_CTRL_HANDLER = None      # kept alive: Windows calls it later, and a freed callback would crash the app


def ctrl_c_quits(shell) -> None:
    """1.15.0 (owner): running from a terminal (VS Code), Ctrl+C closes the app, also while it sits in the tray.
    The window's loop is Windows' own, so Python never sees Ctrl+C there; Windows tells this handler instead (on its
    own thread), and it quits the way the tray's Quit does. Without a terminal (the installed app) it does nothing."""
    global _CTRL_HANDLER
    if sys.platform != "win32":
        return
    try:
        import ctypes
        from ctypes import wintypes

        @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.DWORD)
        def handler(kind):
            if kind in (0, 1, 2):          # Ctrl+C, Ctrl+Break, the terminal closing
                print("Closing FQPN's Chat Bot...")
                threading.Thread(target=shell.quit, daemon=True).start()
                return True
            return False

        if ctypes.windll.kernel32.SetConsoleCtrlHandler(handler, True):
            _CTRL_HANDLER = handler
    except Exception:
        log.exception("Ctrl+C won't close the app from the terminal")


def tray_importable() -> bool:
    try:
        import pystray  # noqa: F401
        from PIL import Image  # noqa: F401
        return True
    except Exception:
        return False


def tray_image(resources: Path):
    from PIL import Image
    try:
        return Image.open(resources / "icon.ico").convert("RGBA")
    except Exception:
        return Image.new("RGBA", (64, 64), (154, 17, 24, 255))     # a plain red square if the icon is missing


WINDOW_TITLE = "FQPN's Chat Bot"
BELOW_NORMAL = 0x00004000      # Windows priority class


def background_priority() -> bool:
    """1.9.0: the app runs at "below normal" priority on Windows, so a game always gets the CPU first (the bot mostly waits
    for Twitch, so it loses nothing). Done before the window opens: its Edge (WebView2) helpers start from this process and
    get the same priority. True when it was set."""
    if sys.platform != "win32":
        return False
    try:
        import ctypes
        k = ctypes.windll.kernel32
        return bool(k.SetPriorityClass(k.GetCurrentProcess(), BELOW_NORMAL))
    except Exception:
        log.exception("Could not lower the app's priority")
        return False


class Shell:
    """The app window plus its tray icon. Everything about the tray is optional: if it cannot start, the app simply
    behaves as it did before (closing the window stops the bot)."""

    def __init__(self, home: Path, resources: Path):
        self.home, self.resources = home, resources
        self.window = None
        self.icon = None
        self.quitting = False
        self._move_lock = threading.Lock()      # one "is it still on the screen?" check after a move at a time

    def closing(self):
        """Called just before the window closes. Returning False keeps it alive in the tray instead."""
        if self.quitting or self.icon is None or read_prefs(self.home).get("on_close") != "tray":
            return True
        threading.Thread(target=self.hide, daemon=True).start()
        return False

    def page_visible(self, visible: bool) -> None:
        """Tells the dashboard whether anyone can see it: hidden or minimized, it stops refreshing and animating."""
        try:
            self.window.evaluate_js("window.appVisible&&window.appVisible(%s)" % ("true" if visible else "false"))
        except Exception:
            pass                               # the page may not be loaded yet: it also watches for this itself

    def visibility_handler(self, visible: bool):
        """A handler for pywebview's minimized / restored / ... events. It takes NO arguments on purpose: pywebview passes
        the window to handlers that accept one, which would replace `visible`."""
        def handler():
            threading.Thread(target=self.page_visible, args=(visible,), daemon=True).start()
        return handler

    def hide(self):
        self.page_visible(False)
        try:
            self.window.hide()
        except Exception:
            log.exception("Could not hide the window")

    def show(self):
        try:
            self.window.show()
            if hasattr(self.window, "restore"):
                self.window.restore()
        except Exception:
            log.exception("Could not show the window")
        threading.Thread(target=self.page_visible, args=(True,), daemon=True).start()
        threading.Thread(target=self.bring_on_screen, daemon=True).start()
        def _front():                   # 1.20.0: from the tray or a second launch: really in front, not behind other windows
            try:
                from core import winpos
                time.sleep(0.2)
                winpos.bring_to_front(WINDOW_TITLE, wait=2)
            except Exception:
                log.exception("Could not bring the window to the front")
        threading.Thread(target=_front, daemon=True).start()

    def moved_handler(self):
        """pywebview's "moved" event (1.9.1): fires many times while dragging, so only one check runs at a time; it waits
        for the mouse button to be let go, then fixes the window at once. Takes NO arguments (pywebview passes x, y)."""
        def handler():
            if not self._move_lock.acquire(blocking=False):
                return
            def go():
                try:
                    from core import winpos
                    winpos.check_after_move(WINDOW_TITLE)
                except Exception:
                    log.exception("Could not check the window position")
                finally:
                    self._move_lock.release()
            threading.Thread(target=go, daemon=True).start()
        return handler

    def screen_handler(self):
        """pywebview's "restored" / "shown" events: check at once that the window is on a screen. Takes NO arguments."""
        def handler():
            threading.Thread(target=self.bring_on_screen, daemon=True).start()
        return handler

    def bring_on_screen(self, wait: float = 0.15):
        """After showing it from the tray / a second launch: if Windows put it off the screen, move it back."""
        try:
            from core import winpos
            time.sleep(wait)                              # let Windows finish restoring it first
            winpos.keep_on_screen(WINDOW_TITLE)
        except Exception:
            log.exception("Could not check the window position")

    def quit(self):
        """Really closes the app (the tray's Quit, and installing an update)."""
        self.quitting = True
        try:
            if self.icon is not None:
                self.icon.stop()
        except Exception:
            pass
        try:
            self.window.destroy()
        except Exception:
            log.exception("Could not close the window")

    def start_tray(self, started_hidden: bool = False):
        """Runs on a helper thread once the window exists."""
        from core import desktop, notify
        if not started_hidden:          # 1.20.0: open in front of the other windows, like other apps
            def _front():
                try:
                    from core import winpos
                    winpos.bring_to_front(WINDOW_TITLE)
                except Exception:
                    log.exception("Could not bring the window to the front")
            threading.Thread(target=_front, daemon=True).start()
        try:      # keeps the window reachable: never lost off the screen after minimizing, the tray, or a monitor change
            from core import winpos
            winpos.start_watching(WINDOW_TITLE, stop=lambda: self.quitting)
        except Exception:
            log.exception("Could not start the window position check")
        try:
            import pystray
            image = tray_image(self.resources)
            self.tray_state = {"paused": False, "lang": "en"}
            tx = lambda k: TRAY_TEXT.get(self.tray_state.get("lang"), TRAY_TEXT["en"])[k]
            menu = pystray.Menu(
                pystray.MenuItem(lambda item: tx("open"), lambda icon, item: self.show(), default=True),
                pystray.Menu.SEPARATOR,
                pystray.MenuItem(lambda item: tx("restart"), lambda icon, item: self.tray_restart()),     # 1.22.2
                pystray.MenuItem(lambda item: tx("resume") if self.tray_state.get("paused") else tx("pause"),
                                 lambda icon, item: self.tray_pause()),
                pystray.Menu.SEPARATOR,
                pystray.MenuItem(lambda item: tx("quit"), lambda icon, item: self.quit()),
            )
            icon = pystray.Icon("FQPNsChatBot", image, "FQPN's Chat Bot", menu)
            icon.run_detached()
            self.icon = icon
            notify.register(lambda title, message: icon.notify(message, title))
            desktop.caps["tray"] = True
            desktop.caps["notify"] = True
            desktop.quit_app = self.quit
            threading.Thread(target=self._tray_watch, daemon=True).start()
        except ImportError:
            self.icon = None
            log.warning("No tray icon: pystray or Pillow is not installed (pip install -r requirements.txt)")
            if started_hidden:
                self.show()
        except Exception:
            self.icon = None
            log.exception("The tray icon could not start; the app works without it")
            if started_hidden:
                self.show()      # never leave the user with a window nobody can open

    # ---------- 1.22.2: Restart / Pause from the tray ----------

    def _tray_say(self, key: str) -> None:
        try:
            if self.icon is not None:
                self.icon.notify(TRAY_TEXT.get(self.tray_state.get("lang"), TRAY_TEXT["en"])[key], "FQPN's Chat Bot")
        except Exception:
            pass

    def _tray_refresh(self) -> bool:
        st = local_api(self.home, "/api/tray")
        if not st:
            return False
        new = {"paused": bool(st.get("paused")), "lang": "ar" if st.get("lang") == "ar" else "en"}
        if new != self.tray_state:
            self.tray_state = new
            try:
                self.icon.update_menu()
            except Exception:
                pass
        return True

    def _tray_watch(self) -> None:
        """Keeps the menu's words and the Pause/Resume item in step with the app (also when you pause on the page)."""
        while not self.quitting:
            try:
                self._tray_refresh()
            except Exception:
                log.exception("The tray menu couldn't check the app")
            time.sleep(5)

    def tray_restart(self) -> None:
        def go():
            if local_api(self.home, "/api/restart", {}) is None:
                self._tray_say("noapp")
                return
            self._tray_say("restarting")
        threading.Thread(target=go, daemon=True).start()

    def tray_pause(self) -> None:
        def go():
            want = not self.tray_state.get("paused")
            st = local_api(self.home, "/api/tray", {"pause": want})
            if st is None:
                self._tray_say("noapp")
                return
            self._tray_refresh()
            self._tray_say("paused" if st.get("paused") else "resumed")
        threading.Thread(target=go, daemon=True).start()

    def shutdown(self):
        try:
            if self.icon is not None:
                self.icon.stop()
        except Exception:
            pass


def install_pending_update(home: Path) -> None:
    """If an update was downloaded and 'Check for updates automatically' is on, install it now that the app closes."""
    try:
        from core import updater
        if read_prefs(home).get("auto_update", True) or updater.U.get("back") == "withdrawn":      # 1.22.4: a cancelled version always goes back
            path = updater.ready_installer(updater.U)
            if path:
                log.info("Installing the downloaded update %s", path.name)
                updater.launch_installer(path, relaunch=False)
                updater.U["status"] = "installing"
    except Exception:
        log.exception("Could not start the update installer")


def run() -> None:
    home = user_home()
    if not ensure_single_instance(lambda: read_port(home), quiet="--minimized" in sys.argv):
        os._exit(0)                                   # another copy is running: it has been asked to show its window
    for stream in (sys.stdout, sys.stderr):          # Arabic names and emoji in the log
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        handlers=[
            logging.StreamHandler(),
            RotatingFileHandler(home / "bot.log", maxBytes=1_000_000, backupCount=2, encoding="utf-8"),
        ],
    )
    from core import logsafe, netfix
    logsafe.install()          # no Twitch login keys in bot.log
    netfix.use_system_certs()  # 1.14.0: secure connections checked like Windows does (antivirus / VPN certificates): before any connection
    configure(home, resource_dir())
    log.info("Data folder: %s", home)
    try:                       # 1.14.0: one line a minute in perf.log (CPU, RAM, threads, how responsive the bot is)
        from core import perfmon
        perfmon.start(home)
    except Exception:
        log.exception("The health log could not start")

    import main
    from core import dashboard, desktop

    # The bot runs in a background thread because the app window must use the main thread.
    def bot_thread():
        try:
            asyncio.run(main.main())
        except Exception:
            log.exception("The bot crashed")

    background_priority()                    # before anything else starts: games get the CPU first
    threading.Thread(target=bot_thread, daemon=True).start()

    # Wait until OUR dashboard is listening (not just until "something" answers on port 5000: another program may use it).
    if not dashboard.ready.wait(30) or dashboard.start_error:
        fail_no_dashboard(dashboard.start_error)
    url = f"http://127.0.0.1:{dashboard.PORT}"        # the port really in use; 127.0.0.1 can never be mistaken for another address
    try:
        import webview
        # Started by Windows with "Start minimized" on: go straight to the tray (only if a tray icon is possible)
        hidden = "--minimized" in sys.argv and tray_importable()
        shell = Shell(home, resource_dir())
        shell.window = webview.create_window(WINDOW_TITLE, url, width=1280, height=800, min_size=(1000, 650), hidden=hidden)
        shell.window.events.closing += shell.closing
        for name, visible in (("minimized", False), ("restored", True), ("maximized", True), ("shown", True)):
            ev = getattr(shell.window.events, name, None)        # (older pywebview versions don't have every event)
            if ev is not None:
                ev += shell.visibility_handler(visible)
                if name in ("restored", "shown"):
                    ev += shell.screen_handler()          # 1.9.1: back from minimized / the tray -> on a screen at once
        moved = getattr(shell.window.events, "moved", None)
        if moved is not None:
            moved += shell.moved_handler()                # 1.9.1: dragged partly above the screen -> fixed when you let go
        desktop.show_window = shell.show              # a second launch asks this copy to show its window
        ctrl_c_quits(shell)
        def _titlebar(bg, fg, dark):                  # 1.13.0: the top bar in the app's colors (Windows paints it)
            from core import titlebar
            threading.Thread(target=titlebar.apply, args=(WINDOW_TITLE, bg, fg, dark), daemon=True).start()
        desktop.set_titlebar = _titlebar
        def _save_dialog(name, kind="backup"):        # 1.14.0: Backup > "Save a backup": Windows' own "Save as" window (1.21.0: + Export commands)
            types = ("Commands file (*.json)", "All files (*.*)") if kind == "json" else ("FQPN backup (*.fqpn)", "All files (*.*)")
            r = shell.window.create_file_dialog(webview.SAVE_DIALOG, save_filename=name, file_types=types)
            if isinstance(r, (list, tuple)):
                r = r[0] if r else None
            return str(r) if r else None
        desktop.save_dialog = _save_dialog
        def _folder_dialog():                         # 1.20.0: Cloud backup > "A folder on this PC": Windows' own folder picker
            r = shell.window.create_file_dialog(webview.FOLDER_DIALOG)
            if isinstance(r, (list, tuple)):
                r = r[0] if r else None
            return str(r) if r else None
        desktop.folder_dialog = _folder_dialog
        # 1.19.0: the start-up animation plays its sound without a click first. (The variable replaces the window's own
        # extra arguments, so pywebview's one is repeated here; anything already set on this PC is kept.)
        _wv = os.environ.get("WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS", "")
        if "--autoplay-policy" not in _wv:
            os.environ["WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS"] = " ".join(
                x for x in (_wv or "--disable-features=ElasticOverscroll", "--autoplay-policy=no-user-gesture-required") if x)
        # private_mode=False + storage_path keeps the dashboard's theme/language between launches
        # On Windows the window must be the Edge (WebView2) one: the old built-in engine cannot show this dashboard properly.
        webview.start(shell.start_tray, (hidden,), private_mode=False, storage_path=str(home / "webview"),
                      gui="edgechromium" if sys.platform == "win32" else None)
        # Window closed for real -> stop the tray, install a waiting update, and end the program.
        shell.shutdown()
        try:                                  # 1.17.0 (beta): the speech engine of Voice commands stops with the app
            from core.voice import VOICE
            VOICE.shutdown()
        except Exception:
            pass
        clear_port(home)
        install_pending_update(home)
        logging.shutdown()
        os._exit(0)
    except Exception:
        log.exception("Could not open the app window")
        fail_no_window()


if __name__ == "__main__":
    run()
