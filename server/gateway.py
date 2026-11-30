"""Server mode (1.22.0, step 3): the door between fqpnbot.com and the streamers' bots on this server.

fqpnbot.com (the Cloudflare worker) checks who is signed in, then passes their dashboard's requests here as
/u/<their twitch id>/<the dashboard's own path>, with the server key. This passes each one to that streamer's own bot
(127.0.0.1:<their port>) and nowhere else: a streamer can only ever reach their own bot. Without the right key nothing
passes. It listens on this server only (127.0.0.1); Cloudflare's tunnel brings the website's requests to it, so no port
of this server is open to the internet."""
import hmac
import json
import logging
import os
import re

from aiohttp import ClientSession, ClientTimeout, web

HOST, PORT = "127.0.0.1", int(os.environ.get("FQPN_GATEWAY_PORT") or 8080)
MAX_BODY = 16 * 1024 * 1024
ID_RE = re.compile(r"^\d{1,20}$")
PASS_IN = ("Content-Type", "X-Channel", "Accept")
PASS_OUT = ("Content-Type", "Cache-Control", "Content-Disposition")

log = logging.getLogger("fqpn.gateway")


OV_RE = re.compile(r"^[A-Za-z0-9_-]{20,64}$")
OV_PATHS = ("overlay", "chat", "api/overlay", "art/", "overlay/")    # all an overlay page needs (OBS), nothing else
OV_RESCAN = 5.0


def make_app(users, key: str, root=None) -> web.Application:
    """users() -> {id: {"on", "port", ...}} (the supervisor's list as it is right now).
    1.22.0: /ov/<secret>/... is a streamer's overlay for OBS: the secret (in their own folder, data/ovkey.txt) is the
    only key, so it opens only the overlay's own pages, read-only (GET)."""
    import time
    from pathlib import Path
    session = {}
    ov = {"map": {}, "at": 0.0}

    def ov_uid(secret):
        now = time.monotonic()
        uid = ov["map"].get(secret)
        if uid is None and root is not None and now - ov["at"] >= OV_RESCAN:     # a new or changed link: look again (not more than every 5 s)
            m = {}
            for f in Path(root, "users").glob("*/data/ovkey.txt"):
                try:
                    m[f.read_text(encoding="utf-8").strip()] = f.parent.parent.name
                except OSError:
                    pass
            ov["map"], ov["at"] = m, now
            uid = m.get(secret)
        return uid

    async def overlay(request):
        secret, tail = request.match_info["secret"], request.match_info["tail"]
        if not OV_RE.match(secret) or ".." in tail or "//" in tail or not (tail in ("overlay", "chat", "api/overlay") or tail.startswith(("art/", "overlay/"))):
            return web.Response(status=404, text="Not found")
        uid = ov_uid(secret)
        u = (users() or {}).get(uid) if uid else None
        if not u or not u.get("on") or not u.get("port"):
            return web.Response(status=404, text="Not found", headers={"Cache-Control": "no-store"})
        url = f"http://127.0.0.1:{int(u['port'])}/{tail}"
        if "s" not in session or session["s"].closed:
            session["s"] = ClientSession(timeout=ClientTimeout(total=60), auto_decompress=False)
        try:
            async with session["s"].get(url, params=request.query, headers={"Host": f"127.0.0.1:{int(u['port'])}"}, allow_redirects=False) as r:
                data = await r.read()
                out = {h: r.headers[h] for h in PASS_OUT if h in r.headers}
                out["X-Robots-Tag"] = "noindex"
                return web.Response(status=r.status, body=data, headers=out)
        except Exception:
            return web.json_response({"error": "starting"}, status=503, headers={"Cache-Control": "no-store"})

    async def proxy(request: web.Request):
        if not key or len(key) < 32 or not hmac.compare_digest(request.headers.get("X-Server-Key", ""), key):
            return web.json_response({"error": "no"}, status=403)
        uid = request.match_info["uid"]
        u = (users() or {}).get(uid) if ID_RE.match(uid) else None
        if not u or not u.get("on") or not u.get("port"):
            return web.json_response({"error": "no_bot"}, status=404, headers={"Cache-Control": "no-store"})
        tail = request.match_info["tail"]
        if ".." in tail or "//" in tail:
            return web.json_response({"error": "no"}, status=400)
        url = f"http://127.0.0.1:{int(u['port'])}/{tail}"
        headers = {h: request.headers[h] for h in PASS_IN if h in request.headers}
        headers["Host"] = f"127.0.0.1:{int(u['port'])}"          # the bot only answers its own address; no Origin is passed
        body = await request.read() if request.can_read_body else None
        if "s" not in session or session["s"].closed:
            session["s"] = ClientSession(timeout=ClientTimeout(total=60), auto_decompress=False)
        try:
            async with session["s"].request(request.method, url, params=request.query, data=body, headers=headers,
                                             allow_redirects=False) as r:
                data = await r.read()
                out = {h: r.headers[h] for h in PASS_OUT if h in r.headers}
                return web.Response(status=r.status, body=data, headers=out)
        except Exception as e:
            log.info("bot %s didn't answer: %s", uid, type(e).__name__)
            return web.json_response({"error": "starting"}, status=503, headers={"Cache-Control": "no-store"})

    async def health(request):
        return web.json_response({"ok": True})

    async def close(app):
        if "s" in session and not session["s"].closed:
            await session["s"].close()

    app = web.Application(client_max_size=MAX_BODY)
    app.router.add_get("/health", health)
    app.router.add_route("*", "/u/{uid}/{tail:.*}", proxy)
    app.router.add_get("/ov/{secret}/{tail:.*}", overlay)
    app.on_cleanup.append(close)
    return app


async def start(users, key: str, port: int = PORT, root=None) -> web.AppRunner:
    runner = web.AppRunner(make_app(users, key, root), access_log=None)
    await runner.setup()
    await web.TCPSite(runner, HOST, port).start()
    log.info("Gateway on %s:%d%s", HOST, port, "" if key else " (no FQPN_SERVER_KEY: everything is refused)")
    return runner
