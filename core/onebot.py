"""1.22.0 (owner): one bot per channel.

The PC app and the website version (the server) can both run the same channel's bot, and then every command got two
answers. Rule: the app wins. While the app is open, it tells fqpnbot.com "I'm running" every APP_EVERY seconds
(POST /api/alive). The website version asks every WEB_EVERY seconds (GET /api/alive?side=web); while the app has been
heard from in the last ALIVE_FOR seconds (the website decides that), the website bot goes quiet: it reads chat but
answers nothing and sends nothing (core/bot.py checks QUIET). When the app closes or the PC turns off, the app stops
saying it's running and the website bot answers again by itself, within about two minutes.

If fqpnbot.com can't be reached, nothing changes (the bot keeps doing what it was doing). Users who never signed in on
the website are told so (web: false) and the app then asks only every NO_WEB_EVERY seconds.
"""
import asyncio
import logging

from . import auth, publiclist, servermode

log = logging.getLogger(__name__)

APP_EVERY = 45            # the app says "I'm running"
WEB_EVERY = 30            # the website version asks "is the app running?"
NO_WEB_EVERY = 1800       # this channel doesn't use the website version: ask rarely
QUIET = False             # True = the website bot stays quiet (only ever set on the server; the app never goes quiet)


class Guard:
    def __init__(self, send=None):
        self.send = send or publiclist.http_send

    async def step(self) -> int:
        """One check. Returns how many seconds to wait before the next one."""
        global QUIET
        token = (auth.load_token() or {}).get("access_token") or ""
        if not token:
            return APP_EVERY
        if servermode.ON:
            code, body, _ = await self.send("GET", token, None, path="/api/alive?side=web")
            if code == 200:
                quiet = bool(body.get("app"))
                if quiet != QUIET:
                    QUIET = quiet
                    log.info("The app is open on the PC, so the website bot is quiet" if quiet else
                             "The app on the PC closed, so the website bot answers again")
            return WEB_EVERY
        code, body, _ = await self.send("POST", token, {"side": "app"}, path="/api/alive")
        if code == 200 and body.get("web") is False:
            return NO_WEB_EVERY
        return APP_EVERY

    async def run(self) -> None:
        while True:
            try:
                wait = await self.step()
            except asyncio.CancelledError:
                raise
            except Exception:
                log.exception("One bot per channel: the check failed")
                wait = APP_EVERY
            await asyncio.sleep(wait)
