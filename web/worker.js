// FQPN's Chat Bot: public command lists.
//
// One Cloudflare Worker with one D1 database (bound as DB). The app sends a channel's public commands here and viewers open
// SITE/<channel> to see them. Setup steps: web/SETUP.md.
//
//   GET    /                    the app's home page: download, features, install steps, FAQ (and what the lists are)
//   GET    /download/windows    the newest installer (asks GitHub's releases; two path parts, so never a channel name)
//   GET    /api/latest          the newest release as JSON (version, date, size, installer link)
//   POST   /api/support         a suggestion or problem from the app's Support page, forwarded to the developers' Discord
//                                (the webhook link is the secret DISCORD_WEBHOOK_URL: it never leaves Cloudflare)
//   GET    /<channel>           the channel's command list (English / Arabic)
//   GET    /api/list/<channel>  the same list as JSON
//   PUT    /api/list            save your list    (Authorization: OAuth <your Twitch login token from the app>)
//   DELETE /api/list            remove your list  (same)
//   PUT    /api/dev/greet       developers only: {on} their greeting in users' channels (the apps learn it from /api/seen)
//   PUT    /api/seen            "this channel uses the app, version X" (once a day from every app; same login check)
//   GET    /api/dev/users       the users list, ONLY for the app's developers (their Twitch login, checked by user ID)
//   PUT    /api/dev/ban         ban / unban a channel from using the app (developers only)
//   GET/POST /api/dev/webaccess 1.22.1: who may sign in to the website version (developers only): the list, add by channel name (the ID is saved), remove, limit on/off
//
// The Twitch token is only used to ask Twitch whose channel it is. It is never stored or logged.

const FORMAT = 1;              // the newest data format the app sends; older formats keep working
const MAX_COMMANDS = 500;
const MAX_NAME = 60;
const MAX_BODY = 256 * 1024;   // bytes (1.13.0: 64 -> 256 KB, each command can carry a short example)
const MAX_EX = 100;             // 1.13.0: an example reply, at most this many characters
const TOPICS = ["link", "stream", "you", "count", "fun", "chat"];      // 1.22.4: the page groups the commands by what they do, in this order
const GROUP_IDS = [...TOPICS, "subscriber", "vip", "moderator", "broadcaster", "games", "builtin"];
const OWN_GROUP = /^c[0-9]{1,4}$/;      // a group the streamer made
const BI_KEYS = ["commands", "title", "game", "app", "addcom", "editcom", "delcom"];
const GAME_ROWS = { letters: ["start", "approve"], scramble: ["start"], emoji: ["start"], reverse: ["start"], math: ["start"], ladder: ["start"], trivia: ["start"], riddle: ["start"], translate: ["start"], opposite: ["start"], oddone: ["start"], capitals: ["start"], shared: ["wins", "top", "random", "list"] };
const LB_KEYS = ["l", "u", "e", "r", "m", "s", "q", "g", "t", "o", "d", "c"];   // 1.21.0: + عواصم      // 1.15.0: + الدخيل      // 1.15.0: + لغز, ترجم, ضد          // 1.14.0: حروف, رتب, ايموجي, عكس, احسب
const MIN_GAP = 5;             // seconds between two saves of the same channel
const PERMS = ["everyone", "subscriber", "vip", "moderator", "broadcaster"];
const LOGIN_RE = /^[a-z0-9_]{1,25}$/;
const VERSION_RE = /^[0-9A-Za-z.+-]{1,32}$/;
const SEEN_GAP = 3600;
// The app's developers by permanent Twitch user ID (same list as core/greetings.py). To add one, add the ID in both places.
const DEVELOPERS = new Set(["1299878164" /* 1asoom */, "754527671" /* fqpn_ */]);         // one report per channel per hour is plenty (the app sends once a day)
const AVATAR_RE = /^https:\/\/static-cdn\.jtvnw\.net\/[A-Za-z0-9._\/-]+$/;
// The download (home page): the newest release of the app on GitHub, asked at most every 10 minutes.
const REPO = "FQPN/FQPN-Chat-Bot";
const RELEASES = "https://github.com/" + REPO + "/releases";
const LATEST_TTL = 600;        // seconds a good answer from GitHub is kept
const LATEST_RETRY = 60;       // seconds before asking again after GitHub failed
const LOGO = "data:image/png;base64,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";
let latestCache = null;        // { at, data } (one copy per worker instance; Cloudflare's cache keeps GitHub's answer too)

async function latest() {
  const now = Date.now();
  if (latestCache && now - latestCache.at < (latestCache.data ? LATEST_TTL : LATEST_RETRY) * 1000) return latestCache.data;
  let data = null;
  try {
    const r = await fetch("https://api.github.com/repos/" + REPO + "/releases/latest", {
      headers: { "User-Agent": "FQPN-Chat-Bot-website", Accept: "application/vnd.github+json" },
      cf: { cacheTtl: LATEST_TTL, cacheEverything: true } });
    if (r.ok) {
      const j = await r.json();
      const assets = Array.isArray(j.assets) ? j.assets : [];
      const a = assets.find((x) => /setup.*\.exe$/i.test(x.name || "")) || assets.find((x) => /\.exe$/i.test(x.name || ""));
      const v = String(j.tag_name || "").replace(/^v/i, "");
      if (a && /^\d+\.\d+\.\d+$/.test(v) && /^https:\/\/github\.com\//.test(a.browser_download_url || "")) {
        const t = Date.parse(j.published_at || "");
        data = { version: v, date: Number.isFinite(t) ? Math.floor(t / 1000) : 0, size: Number(a.size) || 0, url: a.browser_download_url,
                 notes: /^https:\/\/github\.com\//.test(j.html_url || "") ? j.html_url : RELEASES };
      }
    }
  } catch { data = null; }
  // GitHub down: keep showing the last good answer (and ask again in a minute)
  latestCache = { at: now, data: data || (latestCache && latestCache.data) || null };
  if (!data && latestCache.data) latestCache.at = now - (LATEST_TTL - LATEST_RETRY) * 1000;
  return latestCache.data;
}

function logoBytes() {
  const b = atob(LOGO.split(",")[1]);
  const u = new Uint8Array(b.length);
  for (let i = 0; i < b.length; i++) u[i] = b.charCodeAt(i);
  return u;
}

let tablesReady = false;
async function setup(db) {
  if (tablesReady) return;
  await db.batch([
    db.prepare("CREATE TABLE IF NOT EXISTS lists (login TEXT PRIMARY KEY, user_id TEXT NOT NULL, display TEXT, avatar TEXT, data TEXT NOT NULL, updated INTEGER NOT NULL)"),
    db.prepare("CREATE INDEX IF NOT EXISTS lists_user ON lists(user_id)"),
    db.prepare("CREATE TABLE IF NOT EXISTS blocked (who TEXT PRIMARY KEY, note TEXT)"),
    db.prepare("CREATE TABLE IF NOT EXISTS bans (user_id TEXT PRIMARY KEY, login TEXT, at INTEGER NOT NULL, by TEXT)"),
    db.prepare("CREATE TABLE IF NOT EXISTS support (user_id TEXT NOT NULL, at INTEGER NOT NULL)"),
    db.prepare("CREATE TABLE IF NOT EXISTS dev_prefs (user_id TEXT PRIMARY KEY, greet INTEGER NOT NULL, at INTEGER NOT NULL)"),   // 1.21.0
    db.prepare("CREATE INDEX IF NOT EXISTS support_at ON support(at)"),
    db.prepare("CREATE TABLE IF NOT EXISTS seen (user_id TEXT PRIMARY KEY, login TEXT NOT NULL, display TEXT, version TEXT, first_seen INTEGER NOT NULL, last_seen INTEGER NOT NULL)"),
    // 1.18.0: a channel's banner on its public page (one picture, chosen in the app; base64)
    db.prepare("CREATE TABLE IF NOT EXISTS panels (user_id TEXT PRIMARY KEY, login TEXT NOT NULL, data TEXT NOT NULL, updated INTEGER NOT NULL)"),   // 1.18.0: the Twitch panel
    db.prepare("CREATE TABLE IF NOT EXISTS banners (user_id TEXT PRIMARY KEY, login TEXT NOT NULL, kind TEXT NOT NULL, data TEXT NOT NULL, pos INTEGER NOT NULL, hash TEXT NOT NULL, updated INTEGER NOT NULL)"),
    db.prepare("CREATE INDEX IF NOT EXISTS banners_login ON banners(login)"),
  ]);
  tablesReady = true;
}

export default {
  async fetch(request, env) {
    try {
      return await handle(request, env);
    } catch (e) {
      // The usual reason after moving the worker (a new Cloudflare account): no database connected. Say exactly that.
      if (!env || !env.DB) {
        const msg = "The website's database isn't connected. In Cloudflare: this worker → Settings → Bindings → Add → D1 database, variable name DB.";
        if (new URL(request.url).pathname.startsWith("/api/")) return json({ error: msg }, 503);
        return page(`<section class="hero"><h1>Website not set up yet</h1><p class="lead">${esc(msg)}</p>` +
          `<p class="lead" dir="rtl" lang="ar">قاعدة بيانات الموقع غير موصولة. في Cloudflare: هذا الـ worker ← Settings ← Bindings ← Add ← D1 database، والاسم DB.</p></section>`,
          "Website not set up", 503, 0);
      }
      return json({ error: "Something went wrong on the website. Try again later." }, 500);
    }
  },
};

async function handle(req, env) {
  const url = new URL(req.url);
  const path = url.pathname;
  if (path === "/api/server/pickup" || path.startsWith("/api/web/")) return web(req, env, url);     // 1.22.0: the web version (sign-in)
  if (path === "/api/list") {
    if (req.method === "PUT") return saveList(req, env, url);
    if (req.method === "DELETE") return deleteList(req, env);
    return json({ error: "Method not allowed." }, 405, { Allow: "PUT, DELETE" });
  }
  if (path === "/api/banner") {                    // 1.18.0: the channel's banner (from the app)
    if (req.method === "PUT") return saveBanner(req, env);
    if (req.method === "DELETE") return deleteBanner(req, env);
    return json({ error: "Method not allowed." }, 405, { Allow: "PUT, DELETE" });
  }
  if (path === "/api/panel") {                     // 1.18.0: the Twitch panel's leaderboards (from the app)
    if (req.method === "PUT") return savePanel(req, env);
    if (req.method === "DELETE") return deletePanel(req, env);
    return json({ error: "Method not allowed." }, 405, { Allow: "PUT, DELETE" });
  }
  if (path === "/api/seen") {
    if (req.method === "PUT") return saveSeen(req, env);
    return json({ error: "Method not allowed." }, 405, { Allow: "PUT" });
  }
  if (path === "/api/support") {
    if (req.method !== "POST") return json({ error: "Method not allowed." }, 405, { Allow: "POST" });
    return support(req, env);
  }
  if (path === "/api/move") return move(req, env, url);     // 1.22.0: Move your setup between the app and the website
  if (path === "/api/sync") return syncApi(req, env);       // 1.22.2: the app and the website version keep each other up to date
  if (path === "/api/alive") return alive(req, env, url);   // 1.22.0: one bot per channel (the app wins over the website version)
  if (path === "/api/dev/users") {
    if (req.method !== "GET") return json({ error: "Method not allowed." }, 405, { Allow: "GET" });
    return devUsers(req, env);
  }
  if (path === "/api/dev/greet") {                // 1.21.0: a developer turns their greeting in users' channels on or off
    if (req.method !== "PUT") return json({ error: "Method not allowed." }, 405, { Allow: "PUT" });
    return devGreet(req, env);
  }
  if (path === "/api/dev/ban") {
    if (req.method !== "PUT") return json({ error: "Method not allowed." }, 405, { Allow: "PUT" });
    return devBan(req, env);
  }
  if (path === "/api/dev/webaccess") {            // 1.22.1: who may sign in to the website version
    if (req.method === "GET") return devWebAccess(req, env);
    if (req.method === "POST") return devWebAccessPost(req, env);
    return json({ error: "Method not allowed." }, 405, { Allow: "GET, POST" });
  }
  if (path.startsWith("/api/editor/")) {          // 1.13.0: the editor link
    return ["/api/editor/link", "/api/editor/page", "/api/editor/data", "/api/editor/changes", "/api/editor/ack"].includes(path) ? editorOwner(req, env, url) : editorGuest(req, env, url);
  }
  if (path === "/nightbot/start" || path === "/nightbot/callback" || path === "/api/nightbot/token") return nightbot(req, env, url);   // 1.17.0
  if (path === "/gdrive/start" || path === "/gdrive/callback" || path === "/api/gdrive/token" || path === "/api/gdrive/refresh") return gdrive(req, env, url);   // 1.20.0: Cloud backup
  if ((path === "/dashboard" || path.startsWith("/dashboard/b/")) && webMode(env)) return webDash(req, env, url);   // 1.22.0 step 3
  if (req.method !== "GET" && req.method !== "HEAD") return json({ error: "Method not allowed." }, 405, { Allow: "GET" });
  if (path === "/") return webMode(env)
    ? page(homeBody(url.origin, await latest(), await userCount(env)) + `<div id="webon" data-mode="${webMode(env)}" hidden></div>`, "FQPN's Chat Bot · Twitch moderation chat bot", 200, 600, null, CLIENT + WEB_JS, "connect-src 'self'; ")
    : page(homeBody(url.origin, await latest(), await userCount(env)), "FQPN's Chat Bot · Twitch moderation chat bot", 200, 600);
  if (path === "/variables" || path === "/variables/") return page(varsBody(), "Variables · FQPN's Chat Bot: Twitch bot variables in Arabic and English", 200, 600, { vars: 1 });   // 1.17.0
  if (path === "/download/windows" || path === "/download") {
    const l = await latest();                      // the newest installer, or the releases page when GitHub can't be reached
    return new Response(null, { status: 302, headers: { Location: l ? l.url : RELEASES + "/latest", "Cache-Control": "no-store" } });
  }
  if (path === "/api/latest") {
    const l = await latest();
    return l ? json({ version: l.version, date: l.date, size: l.size, url: l.url }, 200, { ...CORS, "Cache-Control": "public, max-age=300" })
             : json({ error: "GitHub can't be reached right now.", releases: RELEASES }, 503, CORS);
  }
  if (path === "/robots.txt") return new Response("User-agent: *\nAllow: /\n", { headers: { "Content-Type": "text/plain; charset=utf-8" } });
  if (path === "/favicon.ico" || path === "/favicon.png" || path === "/icon.ico") {
    return new Response(logoBytes(), { headers: { "Content-Type": "image/png", "Cache-Control": "public, max-age=86400" } });
  }

  if (path === "/privacy" || path === "/terms") return page(legalBody(path.slice(1)), path === "/privacy" ? "Privacy · FQPN's Chat Bot" : "Terms · FQPN's Chat Bot", 200, 3600);   // 1.18.0
  let m = path.match(/^\/api\/panel\/(\d{1,20})$/);
  if (m) {                                         // 1.18.0: what the Twitch panel shows, by the channel's Twitch ID
    await setup(env.DB);
    const row = await env.DB.prepare("SELECT login, data, updated FROM panels WHERE user_id = ?").bind(m[1]).first();
    if (!row) return json({ error: "Not found." }, 404, { ...CORS, "Cache-Control": "public, max-age=60" });
    let data = {};
    try { data = JSON.parse(row.data); } catch { data = {}; }
    return json({ ...data, login: row.login, updated: row.updated }, 200, { ...CORS, "Cache-Control": "public, max-age=60" });
  }
  m = path.match(/^\/api\/list\/([^/]+)$/);
  if (m) {
    const login = cleanLogin(m[1]);
    if (!login) return json({ error: "Not found." }, 404, CORS);
    await setup(env.DB);
    const row = await env.DB.prepare("SELECT * FROM lists WHERE login = ?").bind(login).first();
    if (!row) return json({ error: "Not found." }, 404, CORS);
    return json(publicView(row, await bannerOf(env, login)), 200, { ...CORS, "Cache-Control": "public, max-age=30" });
  }
  m = path.match(/^\/@?([^/]+)\/edit\/([^/]+)\/app\/?$/);
  if (m) {                                         // 1.13.0: the app's own page, working on this channel through the link
    let raw; try { raw = decodeURIComponent(m[1]); } catch { raw = ""; }
    const login = cleanLogin(raw) || "", token = m[2];
    const link = login ? await editorLink(env, login, token) : null;
    const pg = link ? await env.DB.prepare("SELECT html FROM editor_page WHERE login = ?").bind(login).first() : null;
    if (!pg) return Response.redirect(new URL("/" + login + "/edit/" + token, url).toString(), 302);
    const boot = `<script>window.REMOTE=${JSON.stringify({ login, token, expires: link.expires }).replace(/</g, "\\u003c")};</script>`;
    const html = pg.html.replace(/<head>/i, "<head>" + boot);
    return new Response(html, { headers: { "Content-Type": "text/html; charset=utf-8", "Cache-Control": "no-store", "Referrer-Policy": "no-referrer",
      "X-Robots-Tag": "noindex, nofollow", "X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY",
      // the app's page uses inline scripts and styles (it is the app's own file, uploaded by the channel's app)
      "Content-Security-Policy": "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline' https://fonts.googleapis.com; font-src https://fonts.gstatic.com data:; img-src 'self' data: https://static-cdn.jtvnw.net; connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'" } });
  }
  m = path.match(/^\/@?([^/]+)\/edit\/([^/]+)\/?$/);
  if (m) {                                         // 1.13.0: the editor page (a secret link; three path parts, never a channel)
    let raw; try { raw = decodeURIComponent(m[1]); } catch { raw = ""; }
    const login = cleanLogin(raw) || "", token = m[2];
    const link = login ? await editorLink(env, login, token) : null;
    const row = link ? await env.DB.prepare("SELECT display FROM lists WHERE login = ?").bind(login).first() : null;
    // the editor's script runs INSIDE the page script, so it can use its helpers ($, t, toast) and its language switch
    const script = CLIENT.replace(/\napply\(\);\n\}\)\(\);$/, "\napply();\n" + EDITOR_JS + "\n})();");
    const resp = page(editorBody(login, row && row.display, token, !!link), "FQPN's Chat Bot · " + TEXT.en.ed_t, link ? 200 : 410, 0, null, script, "connect-src 'self'; ");
    resp.headers.set("Referrer-Policy", "no-referrer");       // the secret link never goes to another site
    resp.headers.set("X-Robots-Tag", "noindex, nofollow");
    return resp;
  }
  m = path.match(/^\/@?([^/]+)\/banner$/);
  if (m) {                                         // 1.18.0: the banner picture itself
    let raw; try { raw = decodeURIComponent(m[1]); } catch { raw = ""; }
    const login = cleanLogin(raw);
    await setup(env.DB);
    const b = login ? await env.DB.prepare("SELECT kind, data, hash FROM banners WHERE login = ?").bind(login).first() : null;
    if (!b) return new Response("Not found", { status: 404, headers: { "Content-Type": "text/plain; charset=utf-8", "Cache-Control": "public, max-age=60" } });
    const bytes = Uint8Array.from(atob(b.data), (c) => c.charCodeAt(0));
    const fresh = url.searchParams.get("v") === b.hash;          // the page asks with the picture's hash: it can be kept a long time
    return new Response(req.method === "HEAD" ? null : bytes, { headers: { "Content-Type": BANNER_TYPES[b.kind] || "application/octet-stream",
      "Cache-Control": fresh ? "public, max-age=31536000, immutable" : "public, max-age=300", "X-Content-Type-Options": "nosniff",
      "Content-Security-Policy": "default-src 'none'" } });
  }
  m = path.match(/^\/@?([^/]+?)(\/leaderboard|\/first)?\/?$/);
  if (m) {
    let raw;
    try { raw = decodeURIComponent(m[1]); } catch { raw = ""; }
    const login = cleanLogin(raw);
    if (!login) return page(missingBody(""), "Not found", 404, 60);
    const tab = m[2] === "/first" ? "first" : m[2] ? "lb" : "cmds", canon = "/" + login + (m[2] || "");
    if (path !== canon) return Response.redirect(url.origin + canon, 301);
    await setup(env.DB);
    const row = await env.DB.prepare("SELECT * FROM lists WHERE login = ?").bind(login).first();
    if (!row) return page(missingBody(login), "Not found", 404, 30);
    const view = publicView(row, await bannerOf(env, login));
    return page(listBody(view), (view.display || login) + (tab === "lb" ? " · leaderboard" : tab === "first" ? " · first in chat" : " · commands"), 200, 30, { ...view, tab }, CLIENT, "connect-src 'self'; ");   // 1.21.0: the page fetches its own fresh copy
  }
  return page(missingBody(""), "Not found", 404, 60);
}

const CORS = { "Access-Control-Allow-Origin": "*" };

function cleanLogin(s) {
  const login = String(s || "").trim().replace(/^@/, "").toLowerCase();
  return LOGIN_RE.test(login) ? login : "";
}

async function bannerOf(env, login) {       // 1.18.0: {v: hash, pos} or null (never the picture itself)
  try {
    const b = await env.DB.prepare("SELECT hash, pos FROM banners WHERE login = ?").bind(login).first();
    return b ? { v: String(b.hash), pos: [0, 50, 100].includes(Number(b.pos)) ? Number(b.pos) : 50 } : null;
  } catch { return null; }
}

function publicView(row, banner = null) {
  let data = {};
  try { data = JSON.parse(row.data); } catch { data = {}; }
  return { v: FORMAT, login: row.login, display: row.display || row.login, avatar: row.avatar || "",
           updated: row.updated, commands: Array.isArray(data.commands) ? data.commands : [],
           accent: (typeof data.accent === "string" && HEX_RE.test(data.accent)) ? data.accent : "",
           leaderboard: data.leaderboard && typeof data.leaderboard === "object" ? data.leaderboard : null,
           firsts: data.firsts && typeof data.firsts === "object" && Array.isArray(data.firsts.peak) ? data.firsts : null,
           page: data.page && typeof data.page === "object" ? data.page : null,      // 1.22.4
           banner: banner || null };
}

// ----------------------------------------------------------------------------------------------- saving and removing

async function whoIs(req, env) {
  const m = (req.headers.get("Authorization") || "").match(/^(?:OAuth|Bearer)\s+([A-Za-z0-9]{10,200})$/);
  if (!m) return { status: 401, error: "Connect Twitch in the app first." };
  let r;
  try {
    r = await fetch("https://id.twitch.tv/oauth2/validate", { headers: { Authorization: "OAuth " + m[1] } });
  } catch {
    return { status: 503, error: "Twitch can't be reached right now." };
  }
  if (r.status === 401) return { status: 401, error: "Twitch didn't accept this login. Connect Twitch again in the app." };
  if (!r.ok) return { status: 503, error: "Twitch can't be reached right now." };
  const v = await r.json();
  const login = cleanLogin(v.login);
  if (!login || !v.user_id) return { status: 401, error: "Twitch didn't accept this login." };
  if (env.TWITCH_CLIENT_ID && v.client_id !== env.TWITCH_CLIENT_ID) {
    return { status: 403, error: "Only FQPN's Chat Bot can save lists here." };
  }
  return { login, userId: String(v.user_id), token: m[1], clientId: v.client_id };
}

async function profile(who) {
  // the channel's display name and picture, for the page (if Twitch does not answer, the login is shown instead)
  try {
    const r = await fetch("https://api.twitch.tv/helix/users", { headers: { Authorization: "Bearer " + who.token, "Client-Id": who.clientId } });
    if (!r.ok) return {};
    const u = ((await r.json()).data || [])[0] || {};
    const display = typeof u.display_name === "string" && u.display_name.toLowerCase() === who.login ? u.display_name : "";
    const avatar = typeof u.profile_image_url === "string" && AVATAR_RE.test(u.profile_image_url) ? u.profile_image_url : "";
    return { display, avatar };
  } catch {
    return {};
  }
}

function cleanLeaderboard(lb) {
  if (!lb || typeof lb !== "object" || Array.isArray(lb)) return null;
  const n = (x) => Math.max(0, Math.min(1e9, Math.floor(Number(x) || 0)));
  const rows = (a, parts) => (Array.isArray(a) ? a : []).slice(0, 10).map((r) => {
    const name = String((r && r.n) || "").replace(/[\u0000-\u001f\u007f\u202a-\u202e\u2066-\u2069]/g, "").trim().slice(0, 40);
    if (!name) return null;
    const out = { n: name, w: n(r.w) };
    if (parts) LB_KEYS.forEach((k) => { out[k] = n(r[k]); });
    return out;
  }).filter((r) => r && r.w > 0);
  const board = (b) => {
    const o = { all: rows(b.all, true) };
    LB_KEYS.forEach((k) => { o[k] = rows(b[k], false); });
    return o;
  };
  const out = board(lb);
  ["week", "month"].forEach((p) => {        // 1.15.0: this week / this month (same shape), when the app sends them
    if (lb[p] && typeof lb[p] === "object" && !Array.isArray(lb[p])) out[p] = board(lb[p]);
  });
  return out;
}

function cleanFirsts(f) {
  if (!f || typeof f !== "object" || Array.isArray(f)) return null;
  const one = (r) => {
    const n = String((r && r.n) || "").replace(/[\u0000-\u001f\u007f\u202a-\u202e\u2066-\u2069]/g, "").trim().slice(0, 40);
    const v = Math.max(0, Math.min(1e6, Math.floor(Number(r && r.v) || 0)));
    return n && v > 0 ? { n, v } : null;
  };
  const rows = (a) => (Array.isArray(a) ? a : []).slice(0, 10).map(one).filter(Boolean);
  const out = { peak: rows(f.peak), count: rows(f.count), now: f.now ? one(f.now) : null };
  return out.peak.length ? out : null;
}

function cleanPage(p) {       // 1.22.4: how the streamer arranged the page: groups, pinned commands, a welcome text and links
  if (!p || typeof p !== "object" || Array.isArray(p)) return null;
  const txt = (s, n) => [...String(s || "").replace(/[\u0000-\u001f\u007f\u202a-\u202e\u2066-\u2069]/g, " ").trim()].slice(0, n).join("");
  const arr = (a, n) => (Array.isArray(a) ? a : []).slice(0, n);
  const seen = new Set(), groups = [];
  for (const g of arr(p.groups, 40)) {
    const id = String((g && g.id) || ""), name = txt(g && g.name, 30);
    if (seen.has(id) || !(GROUP_IDS.includes(id) || (OWN_GROUP.test(id) && name))) continue;
    seen.add(id); groups.push(name ? { id, name } : { id });
  }
  const links = arr(p.links, 8).filter((u) => typeof u === "string" && u.length <= 200).map((u) => {
    try { const x = new URL(u); return /^https?:$/.test(x.protocol) && !x.username && !x.password && x.hostname.includes(".") ? x.href : ""; } catch { return ""; }
  }).filter(Boolean);
  const out = { groups, pins: arr(p.pins, 12).map((n) => txt(n, MAX_NAME)).filter(Boolean), welcome: txt(p.welcome, 200), links };
  return groups.length || out.pins.length || out.welcome || links.length ? out : null;
}

function cleanList(body) {
  if (!body || typeof body !== "object" || Array.isArray(body)) return { error: "The list couldn't be read." };
  const v = Number(body.v);
  if (!Number.isInteger(v) || v < 1) return { error: "The list couldn't be read." };
  if (!Array.isArray(body.commands)) return { error: "The list couldn't be read." };
  if (body.commands.length > MAX_COMMANDS) return { error: `A list can have at most ${MAX_COMMANDS} commands.` };
  const seen = new Set();
  const commands = [];
  for (const c of body.commands) {
    if (!c || typeof c !== "object") continue;
    // keep printable text only: no control characters, no invisible direction overrides
    const name = String(c.name ?? "").replace(/[\u0000-\u001f\u007f\u202a-\u202e\u2066-\u2069]/g, "").trim();
    if (!name || [...name].length > MAX_NAME || seen.has(name)) continue;
    seen.add(name);
    const row = { name, perm: PERMS.includes(c.perm) ? c.perm : "everyone" };
    if (c.builtin === true) {                          // 1.12.0: the app's built-in commands (shown in their own group)
      row.builtin = true;
      if (BI_KEYS.includes(c.key)) row.key = c.key;      // 1.13.0: the page words what it does
    } else if (GAME_ROWS[c.game] && GAME_ROWS[c.game].includes(c.what)) {
      row.game = c.game; row.what = c.what;            // 1.13.0: a mini game's command (its own group)
    } else if (typeof c.ex === "string") {
      const ex = [...c.ex.replace(/[\u0000-\u001f\u007f\u202a-\u202e\u2066-\u2069]/g, "").trim()].slice(0, MAX_EX).join("");
      if (ex) row.ex = ex;                               // 1.13.0: a short example of the reply
    }
    if (!row.builtin && !row.game && (GROUP_IDS.includes(c.topic) || OWN_GROUP.test(String(c.topic || "")))) row.topic = c.topic;      // 1.22.4: the group it belongs to on the page
    commands.push(row);
  }
  const accent = typeof body.accent === "string" && HEX_RE.test(body.accent.trim().toLowerCase()) ? body.accent.trim().toLowerCase() : "";
  const lb = cleanLeaderboard(body.leaderboard);        // 1.13.0: the games' top 10 (only when the app sends it)
  const fs = cleanFirsts(body.firsts);                  // 1.18.0: First in chat (a «First» tab)
  const pg = cleanPage(body.page);                      // 1.22.4
  return { list: { v: FORMAT, commands, ...(pg ? { page: pg } : {}), ...(accent ? { accent } : {}), ...(lb ? { leaderboard: lb } : {}), ...(fs ? { firsts: fs } : {}) } };
}

async function saveList(req, env, url) {
  const text = await req.text();
  if (new TextEncoder().encode(text).length > MAX_BODY) return json({ error: "The list is too big." }, 413);
  let body;
  try { body = JSON.parse(text); } catch { return json({ error: "The list couldn't be read." }, 400); }
  const clean = cleanList(body);
  if (clean.error) return json({ error: clean.error }, 400);
  const who = await whoIs(req, env);
  if (who.error) return json({ error: who.error }, who.status);
  await setup(env.DB);
  const blocked = await env.DB.prepare("SELECT 1 FROM blocked WHERE who IN (?, ?)").bind(who.login, "id:" + who.userId).first();
  if (blocked) return json({ error: "This channel can't publish a list here." }, 403);
  const now = Math.floor(Date.now() / 1000);
  const last = await env.DB.prepare("SELECT MAX(updated) AS t FROM lists WHERE user_id = ?").bind(who.userId).first();
  if (last && last.t && now - last.t < MIN_GAP) {
    return json({ error: "Saving too often. Wait a few seconds." }, 429, { "Retry-After": String(MIN_GAP) });
  }
  const p = await profile(who);
  await env.DB.batch([
    // a channel that changed its name: the list moves to the new name
    env.DB.prepare("DELETE FROM lists WHERE user_id = ? AND login <> ?").bind(who.userId, who.login),
    env.DB.prepare("INSERT INTO lists (login, user_id, display, avatar, data, updated) VALUES (?, ?, ?, ?, ?, ?) " +
                   "ON CONFLICT(login) DO UPDATE SET user_id = excluded.user_id, display = excluded.display, " +
                   "avatar = excluded.avatar, data = excluded.data, updated = excluded.updated")
      .bind(who.login, who.userId, p.display || who.login, p.avatar || "", JSON.stringify(clean.list), now),
  ]);
  // 1.13.0: what this website understands, so a newer app knows it can send them (an older website says nothing -> the app
  // keeps the mini games' commands back instead of seeing them land among the streamer's own commands)
  return json({ ok: true, login: who.login, count: clean.list.commands.length, url: url.origin + "/" + who.login, features: ["examples", "games", "builtin_keys", "banner"] });
}

async function deleteList(req, env) {
  const who = await whoIs(req, env);
  if (who.error) return json({ error: who.error }, who.status);
  await setup(env.DB);
  await env.DB.batch([env.DB.prepare("DELETE FROM lists WHERE user_id = ?").bind(who.userId),
                      env.DB.prepare("DELETE FROM banners WHERE user_id = ?").bind(who.userId)]);    // 1.18.0: the banner goes too (the Twitch panel has its own switch)
  return json({ ok: true });
}

// 1.18.0: the banner on a channel's public page. The app makes the picture small first (about 1600 pixels wide); here it
// must really be a JPEG, PNG or WebP picture (its first bytes, not what it says) and at most BANNER_MAX bytes.
const BANNER_MAX = 900 * 1024;
const BANNER_TYPES = { jpg: "image/jpeg", png: "image/png", webp: "image/webp" };

async function saveBanner(req, env) {
  const text = await req.text();
  if (text.length > BANNER_MAX * 1.4 + 1024) return json({ error: "The picture is too big." }, 413);
  let body;
  try { body = JSON.parse(text); } catch { return json({ error: "The picture couldn't be read." }, 400); }
  const data = String((body && body.data) || "");
  if (!/^[A-Za-z0-9+/]+={0,2}$/.test(data)) return json({ error: "The picture couldn't be read." }, 400);
  let bytes;
  try { bytes = Uint8Array.from(atob(data), (c) => c.charCodeAt(0)); } catch { return json({ error: "The picture couldn't be read." }, 400); }
  if (!bytes.length || bytes.length > BANNER_MAX) return json({ error: "The picture is too big." }, 413);
  const kind = await imageKind(new Blob([bytes.slice(0, 12)]));
  if (!BANNER_TYPES[kind]) return json({ error: "Only JPEG, PNG or WebP pictures." }, 400);
  const pos = [0, 50, 100].includes(Number(body.pos)) ? Number(body.pos) : 50;
  const who = await whoIs(req, env);
  if (who.error) return json({ error: who.error }, who.status);
  await setup(env.DB);
  const blocked = await env.DB.prepare("SELECT 1 FROM blocked WHERE who IN (?, ?)").bind(who.login, "id:" + who.userId).first();
  if (blocked) return json({ error: "This channel can't publish a list here." }, 403);
  const now = Math.floor(Date.now() / 1000);
  const last = await env.DB.prepare("SELECT updated FROM banners WHERE user_id = ?").bind(who.userId).first();
  if (last && now - last.updated < MIN_GAP) return json({ error: "Saving too often. Wait a few seconds." }, 429, { "Retry-After": String(MIN_GAP) });
  const hash = (await sha256hex(data)).slice(0, 16);
  await env.DB.prepare("INSERT INTO banners (user_id, login, kind, data, pos, hash, updated) VALUES (?, ?, ?, ?, ?, ?, ?) " +
                       "ON CONFLICT(user_id) DO UPDATE SET login = excluded.login, kind = excluded.kind, data = excluded.data, pos = excluded.pos, hash = excluded.hash, updated = excluded.updated")
    .bind(who.userId, who.login, kind, data, pos, hash, now).run();
  return json({ ok: true, hash });
}

// 1.18.0: the Twitch panel ("FQPN Leaderboard"). The app sends the channel's leaderboards; the panel reads them by the
// channel's Twitch ID. Rows are [viewer's Twitch ID or "@login", name, number]; pictures only from Twitch's own address.
const PANEL_MAX = 200 * 1024;
const PANEL_BOARDS = { t: ["all", "week", "month"], m: ["all", "week", "month"], g: ["all", "week", "month"], f: ["peak", "count"] };

function cleanPanel(body) {
  if (!body || typeof body !== "object" || Array.isArray(body) || body.v !== 1 || !body.b || typeof body.b !== "object") return null;
  const name = (x) => String(x ?? "").replace(/[\u0000-\u001f\u007f\u202a-\u202e\u2066-\u2069]/g, "").trim().slice(0, 40);
  const key = (x) => { const k = String(x ?? ""); return /^(\d{1,20}|@[a-z0-9_]{1,25}|wz:[a-z0-9_]{1,25})$/.test(k) ? k : ""; };
  const num = (x) => Math.max(0, Math.min(1e12, Math.floor(Number(x) || 0)));
  const rows = (a, n) => (Array.isArray(a) ? a : []).slice(0, n).map((r) => Array.isArray(r) ? [key(r[0]), name(r[1]), num(r[2])] : null)
    .filter((r) => r && r[1] && r[2] > 0);
  const b = {};
  for (const [k, periods] of Object.entries(PANEL_BOARDS)) {
    const src = body.b[k] && typeof body.b[k] === "object" ? body.b[k] : {};
    b[k] = {};
    for (const p of periods) b[k][p] = rows(src[p], k === "t" || k === "m" ? 100 : 10);
  }
  const now = body.b.f && Array.isArray(body.b.f.now) ? rows([body.b.f.now], 1)[0] : null;
  b.f.now = now || null;
  const av = {};
  if (body.av && typeof body.av === "object") {
    for (const [k, u] of Object.entries(body.av).slice(0, 400)) if (key(k) && typeof u === "string" && AVATAR_RE.test(u)) av[k] = u;
  }
  const accent = typeof body.accent === "string" && HEX_RE.test(body.accent) ? body.accent : "";
  return { v: 1, lang: body.lang === "ar" ? "ar" : "en", accent, b, av };
}

async function savePanel(req, env) {
  const text = await req.text();
  if (new TextEncoder().encode(text).length > PANEL_MAX) return json({ error: "Too big." }, 413);
  let body;
  try { body = JSON.parse(text); } catch { return json({ error: "The leaderboard couldn't be read." }, 400); }
  const clean = cleanPanel(body);
  if (!clean) return json({ error: "The leaderboard couldn't be read." }, 400);
  const who = await whoIs(req, env);
  if (who.error) return json({ error: who.error }, who.status);
  await setup(env.DB);
  const blocked = await env.DB.prepare("SELECT 1 FROM blocked WHERE who IN (?, ?)").bind(who.login, "id:" + who.userId).first();
  if (blocked) return json({ error: "This channel can't publish here." }, 403);
  const now = Math.floor(Date.now() / 1000);
  const last = await env.DB.prepare("SELECT updated FROM panels WHERE user_id = ?").bind(who.userId).first();
  if (last && now - last.updated < 60) return json({ error: "Saving too often. Wait a minute." }, 429, { "Retry-After": "60" });
  await env.DB.prepare("INSERT INTO panels (user_id, login, data, updated) VALUES (?, ?, ?, ?) " +
                       "ON CONFLICT(user_id) DO UPDATE SET login = excluded.login, data = excluded.data, updated = excluded.updated")
    .bind(who.userId, who.login, JSON.stringify(clean), now).run();
  return json({ ok: true });
}

async function deletePanel(req, env) {
  const who = await whoIs(req, env);
  if (who.error) return json({ error: who.error }, who.status);
  await setup(env.DB);
  await env.DB.prepare("DELETE FROM panels WHERE user_id = ?").bind(who.userId).run();
  return json({ ok: true });
}

function legalBody(kind) {                 // 1.18.0: the privacy policy and terms (the Twitch panel needs both)
  const P = {
    privacy: { t: "Privacy policy", ta: "سياسة الخصوصية", en: [      // 1.21.0: everything the app and the website keep or send
      "This covers FQPN's Chat Bot (the Windows app), fqpnbot.com, and the FQPN Leaderboard panel on Twitch.",
      "The app runs on the streamer's own PC and keeps its data there: commands, settings, logs, and what it counts from the channel's own chat (viewers' names, messages, watch time, mini game wins, follow dates). It is never sold, and only leaves the PC as described below.",
      "Always: about once a day the app tells fqpnbot.com which channel uses it and the app version, so the developers know which channels use the app and can stop abuse. A channel that hasn't used the app for 6 months is forgotten.",
      "To prove which channel is talking, the app sends its Twitch login with each request to fqpnbot.com. The website only asks Twitch whose login it is and never keeps it.",
      "Only what the streamer switches on: the public command list and the page's banner; the Twitch panel's leaderboards; the editor link (a copy of the commands and settings being edited and the changes waiting for the app, removed when the link is turned off); the Nightbot and StreamElements import (their sign-in is kept for at most 10 minutes).",
      "Only when the streamer presses Send on the Support page: their message, pictures and the end of the app's log file (it can include viewers' names from chat) go to the developers' Discord. The website keeps only when it was sent, for a day.",
      "The Twitch panel shows, for one channel: viewers' Twitch names, their public Twitch profile pictures, and their numbers (watch time, chat messages, mini game wins, First in chat). These come from the streamer's app, which counts them from the channel's own chat.",
      "The panel collects nothing from viewers. It asks Twitch which channel it is on, to show that channel's leaderboard. If a viewer presses \"Show my place\", Twitch tells the panel their user ID inside their own browser so their row can be highlighted; it is not sent anywhere or stored.",
      "The leaderboards are kept on fqpnbot.com (Cloudflare) until the streamer switches the panel off in the app, which removes them. No ads, no trackers, and nothing is sold or shared.",
      "Cloud backup with Google Drive (only if the streamer turns it on): the app asks Google for the drive.file permission, so it can only see and change the backup files it made itself, in the folder \"FQPN's Chat Bot backups\" in the streamer's own Drive, never any other file. The backups go straight from the streamer's PC to their Drive; fqpnbot.com only helps with the sign-in and keeps nothing (the sign-in code is deleted within 10 minutes). Backups never hold Twitch logins or keys. Disconnecting in the app removes the app's access. FQPN's Chat Bot's use of information received from Google APIs adheres to the Google API Services User Data Policy, including the Limited Use requirements.",
      "The website version (only for streamers who sign in on fqpnbot.com with Twitch): their bot runs on our server instead of their PC, so the same data as above (commands, settings, logs and what it counts from their chat) is kept on that server, and their Twitch login is kept there to run the bot. The website keeps a sign-in cookie (only a random code; the site saves its fingerprint, never the code itself) for 30 days, and passes the Twitch login to the server within minutes, then deletes it. Removing the app under Twitch Settings › Connections stops the bot on the server too.",
      "Streamers can stop all of this at any time: switching a feature off removes its data from fqpnbot.com, and removing \"FQPN's Chat Bot\" under Twitch Settings › Connections stops the app's access to their account.",
      "Questions or a request to remove your name: write to the streamer of the channel, or to FQPN on Twitch (twitch.tv/fqpn_)."], ar: [
      "تشمل هذي الصفحة برنامج FQPN's Chat Bot على ويندوز، وموقع fqpnbot.com، وبانل FQPN Leaderboard في تويتش.",
      "البرنامج يشتغل على جهاز الستريمر ويحفظ بياناته عنده: الأوامر، الإعدادات، السجلات، واللي يحسبه من شات القناة نفسها (أسماء المشاهدين، رسائلهم، وقت المشاهدة، الفوز بالألعاب، تواريخ المتابعة). ما ينباع أبداً، وما يطلع من الجهاز إلا مثل ما هو مكتوب تحت.",
      "دايماً: تقريباً مرة باليوم البرنامج يقول لـ fqpnbot.com أي قناة تستخدمه ونسخة البرنامج، عشان المطورين يعرفون القنوات اللي تستخدمه ويقدرون يوقفون الإساءة. القناة اللي ما استخدمت البرنامج 6 شهور تنمسح.",
      "عشان يثبت أي قناة تكلّم الموقع، البرنامج يرسل تسجيل دخول تويتش حقه مع كل طلب لـ fqpnbot.com. الموقع بس يسأل تويتش لمين هذا التسجيل، وما يحفظه أبداً.",
      "بس اللي يشغّله الستريمر: قائمة الأوامر وبانر الصفحة؛ ترتيب بانل تويتش؛ رابط التعديل (نسخة من الأوامر والإعدادات اللي تتعدل والتعديلات اللي تنتظر البرنامج، وتنمسح لما ينطفي الرابط)؛ والاستيراد من نايت بوت وStreamElements (تسجيل دخولهم ينحفظ 10 دقايق بالكثير).",
      "بس لما يضغط الستريمر «إرسال» في صفحة الدعم: رسالته، صوره، وآخر جزء من ملف سجل البرنامج (ممكن يكون فيه أسماء مشاهدين من الشات) تروح لديسكورد المطورين. الموقع يحفظ بس وقت الإرسال، ليوم واحد.",
      "بانل تويتش يعرض لقناة وحدة: أسماء المشاهدين في تويتش، صورهم العامة، وأرقامهم (وقت المشاهدة، الرسائل، الفوز بالألعاب، أول في الشات). تجي من برنامج الستريمر اللي يحسبها من شات القناة نفسها.",
      "البانل ما يجمع شي من المشاهدين. يسأل تويتش هو في أي قناة عشان يعرض ترتيبها. ولو ضغط المشاهد «اعرض مكاني»، تويتش يعطي البانل رقم حسابه داخل متصفحه بس عشان يبيّن صفه، وما ينرسل لأي مكان ولا ينحفظ.",
      "الترتيب محفوظ في fqpnbot.com (Cloudflare) لين يطفّي الستريمر البانل من البرنامج، وقتها ينحذف. ما فيه إعلانات ولا تتبّع، ولا ينباع ولا ينشارك شي.",
      "النسخ السحابي في Google Drive (بس إذا شغّله الستريمر): البرنامج يطلب من Google صلاحية \u2066drive.file\u2069، يعني يشوف ويعدّل بس ملفات النسخ اللي سوّاها هو، في مجلد \u2066\"FQPN's Chat Bot backups\"\u2069 في درايف الستريمر نفسه، وأبداً أي ملف ثاني. النسخ تروح مباشرة من جهاز الستريمر لدرايفه؛ fqpnbot.com يساعد بس في تسجيل الدخول وما يحفظ شي (رمز الدخول ينحذف خلال 10 دقايق). النسخ ما فيها أبداً تسجيل دخول تويتش أو مفاتيح. الفصل من البرنامج يشيل صلاحية البرنامج.",
      "نسخة الموقع (بس للستريمر اللي يسجّل دخوله في fqpnbot.com بتويتش): البوت حقه يشتغل على سيرفرنا بدل جهازه، فنفس البيانات اللي فوق (الأوامر، الإعدادات، السجلات، واللي يحسبه من الشات) تنحفظ على السيرفر، وتسجيل دخول تويتش حقه ينحفظ هناك عشان يشغّل البوت. الموقع يحفظ كوكي تسجيل دخول (كود عشوائي بس؛ الموقع يحفظ بصمته وما يحفظ الكود نفسه) لمدة 30 يوم، ويوصّل تسجيل دخول تويتش للسيرفر خلال دقايق وبعدها يمسحه. إزالة البرنامج من إعدادات تويتش › الاتصالات توقف البوت على السيرفر بعد.",
      "الستريمر يقدر يوقف كل هذا بأي وقت: إطفاء أي ميزة يمسح بياناتها من fqpnbot.com، وإزالة \u2066\"FQPN's Chat Bot\"\u2069 من إعدادات تويتش › الاتصالات يوقف وصول البرنامج لحسابه.",
      "لأي سؤال أو طلب حذف اسمك: كلّم ستريمر القناة، أو FQPN في تويتش \u2066(twitch.tv/fqpn_)\u2069."] },
    terms: { t: "Terms of use", ta: "شروط الاستخدام", en: [
      "FQPN's Chat Bot, fqpnbot.com and the FQPN Leaderboard panel are free to use.",
      "They are provided as they are, without any guarantee. We do our best to keep them working, but they may change, pause or stop.",
      "Streamers are responsible for their own channel: their commands, what their bot says, and what their pages show.",
      "Don't use them to break Twitch's rules or the law. A channel that abuses them can be blocked from fqpnbot.com.",
      "These terms may be updated; the newest version is always on this page."], ar: [
      "برنامج FQPN's Chat Bot وموقع fqpnbot.com وبانل FQPN Leaderboard مجانية.",
      "تُقدَّم مثل ما هي بدون أي ضمان. نسوي جهدنا عشان تشتغل، بس ممكن تتغيّر أو توقف.",
      "الستريمر مسؤول عن قناته: أوامره، وش يقول البوت حقه، ووش تعرض صفحاته.",
      "لا تستخدمها بشي يخالف قوانين تويتش أو القانون. القناة اللي تسيء استخدامها ممكن تنمنع من fqpnbot.com.",
      "ممكن تتحدّث هذي الشروط، وآخر نسخة دايم في هذي الصفحة."] } }[kind];
  const ps = (a) => a.map((x) => `<p class="lead">${esc(x)}</p>`).join("");
  return `<header class="top"><div class="who"><div class="mark" aria-hidden="true"></div><div><h1>${esc(P.t)}</h1></div></div></header>
<section>${ps(P.en)}</section><section dir="rtl" lang="ar"><h2>${esc(P.ta)}</h2>${ps(P.ar)}</section>
<footer class="foot"><a href="/privacy">Privacy</a> · <a href="/terms">Terms</a></footer>`;
}

async function deleteBanner(req, env) {
  const who = await whoIs(req, env);
  if (who.error) return json({ error: who.error }, who.status);
  await setup(env.DB);
  await env.DB.prepare("DELETE FROM banners WHERE user_id = ?").bind(who.userId).run();
  return json({ ok: true });
}

// ----------------------------------------------------------------------------------------------- who uses the app

async function saveSeen(req, env) {
  const text = await req.text();
  if (text.length > 1024) return json({ error: "Too big." }, 413);
  let body;
  try { body = JSON.parse(text); } catch { return json({ error: "The report couldn't be read." }, 400); }
  const version = String((body && body.version) || "");
  if (!VERSION_RE.test(version)) return json({ error: "The report couldn't be read." }, 400);
  const who = await whoIs(req, env);
  if (who.error) return json({ error: who.error }, who.status);
  await setup(env.DB);
  const now = Math.floor(Date.now() / 1000);
  const banned = !!(await env.DB.prepare("SELECT 1 FROM bans WHERE user_id = ?").bind(who.userId).first());
  const row = await env.DB.prepare("SELECT last_seen, version FROM seen WHERE user_id = ?").bind(who.userId).first();
  // 1.15.0: a NEW version is always saved at once (an update shows on the developers' Users page right away);
  // the same version is still counted at most once an hour
  const dev_greet_off = await greetOff(env);       // 1.21.0: developers who turned their greeting in users' channels off
  if (row && now - row.last_seen < SEEN_GAP && row.version === version) return json({ ok: true, counted: false, banned, dev_greet_off }, 429, { "Retry-After": String(SEEN_GAP) });
  const p = await profile(who);
  await env.DB.prepare("INSERT INTO seen (user_id, login, display, version, first_seen, last_seen) VALUES (?, ?, ?, ?, ?, ?) " +
                       "ON CONFLICT(user_id) DO UPDATE SET login = excluded.login, display = excluded.display, version = excluded.version, last_seen = excluded.last_seen")
    .bind(who.userId, who.login, p.display || who.login, version, now, now).run();
  if (Math.random() < 0.02)       // 1.21.0: channels that stopped using the app are forgotten after 6 months
    await env.DB.prepare("DELETE FROM seen WHERE last_seen < ?").bind(now - SEEN_FORGET).run();
  return json({ ok: true, counted: true, banned, dev_greet_off });
}

async function greetOff(env) {
  const rows = (await env.DB.prepare("SELECT user_id FROM dev_prefs WHERE greet = 0").all()).results || [];
  return rows.map((r) => String(r.user_id)).filter((u) => DEVELOPERS.has(u));
}

async function devGreet(req, env) {
  const d = await devWho(req, env);
  if (d.res) return d.res;
  let body;
  try { body = JSON.parse(await req.text()); } catch { return json({ error: "The request couldn't be read." }, 400); }
  if (!body || typeof body.on !== "boolean") return json({ error: "The request couldn't be read." }, 400);
  await setup(env.DB);
  await env.DB.prepare("INSERT INTO dev_prefs (user_id, greet, at) VALUES (?, ?, ?) ON CONFLICT(user_id) DO UPDATE SET greet = excluded.greet, at = excluded.at")
    .bind(d.who.userId, body.on ? 1 : 0, Math.floor(Date.now() / 1000)).run();
  return json({ ok: true, greet: body.on });
}

const SEEN_FORGET = 183 * 86400;
// ---- Support (1.11.0): the app's Support page -> here -> the developers' Discord channel
const SUPPORT = { text: 2000, contact: 50, images: 4, imageBytes: 4 * 1024 * 1024, allBytes: 8 * 1024 * 1024, logBytes: 256 * 1024,
                  perHour: 5, allPerHour: 120 };
const IMAGE_TYPES = [["png", [0x89, 0x50, 0x4e, 0x47]], ["jpg", [0xff, 0xd8, 0xff]], ["gif", [0x47, 0x49, 0x46, 0x38]], ["webp", [0x52, 0x49, 0x46, 0x46]]];

async function imageKind(file) {            // what the file really is (its first bytes), not what its name says
  const head = new Uint8Array(await file.slice(0, 12).arrayBuffer());
  for (const [kind, magic] of IMAGE_TYPES) {
    if (magic.every((b, i) => head[i] === b) && (kind !== "webp" || String.fromCharCode(...head.slice(8, 12)) === "WEBP")) return kind;
  }
  return "";
}

function oneLine(s, max) { return String(s || "").replace(/[\u0000-\u001f\u007f]+/g, " ").trim().slice(0, max); }

async function support(req, env) {
  if (!env.DISCORD_WEBHOOK_URL) return json({ error: "Support isn't set up on the website yet." }, 503);
  if (Number(req.headers.get("Content-Length") || 0) > SUPPORT.allBytes + SUPPORT.logBytes + 64 * 1024) return json({ error: "The message is too big." }, 413);
  let form;
  try { form = await req.formData(); } catch { return json({ error: "The message couldn't be read." }, 400); }
  const kind = form.get("kind") === "problem" ? "problem" : form.get("kind") === "suggestion" ? "suggestion" : "";
  const text = String(form.get("text") || "").replace(/\r\n?/g, "\n").trim();
  const contact = oneLine(form.get("contact"), SUPPORT.contact);
  const version = oneLine(form.get("version"), 40), os = oneLine(form.get("os"), 80);
  if (!kind) return json({ error: "Choose Suggestion or Problem." }, 400);
  if (text.length < 5) return json({ error: "Write a few words first." }, 400);
  if (text.length > SUPPORT.text) return json({ error: `A message can be at most ${SUPPORT.text} characters.` }, 400);
  const images = form.getAll("image").filter((f) => typeof f === "object" && f && f.size > 0);
  if (images.length > SUPPORT.images) return json({ error: `At most ${SUPPORT.images} images.` }, 400);
  let total = 0;
  const files = [];
  for (const f of images) {
    const k = await imageKind(f);
    if (!k) return json({ error: "Only pictures can be sent (PNG, JPG, WebP or GIF)." }, 400);
    if (f.size > SUPPORT.imageBytes) return json({ error: "A picture can be at most 4 MB." }, 400);
    total += f.size;
    files.push([f, "image" + (files.length + 1) + "." + k]);
  }
  if (total > SUPPORT.allBytes) return json({ error: "All pictures together can be at most 8 MB." }, 400);
  const log = form.get("log");
  if (log && typeof log === "object" && log.size > 0) {
    if (kind !== "problem" || log.size > SUPPORT.logBytes) return json({ error: "The log couldn't be attached." }, 400);
    files.push([log, "bot.log.txt"]);
  }
  const who = await whoIs(req, env);
  if (who.error) return json({ error: who.error }, who.status);
  await setup(env.DB);
  if (await env.DB.prepare("SELECT 1 FROM bans WHERE user_id = ?").bind(who.userId).first()) return json({ error: "This channel can't send messages." }, 403);
  const now = Math.floor(Date.now() / 1000);
  const mine = await env.DB.prepare("SELECT COUNT(*) AS n FROM support WHERE user_id = ? AND at > ?").bind(who.userId, now - 3600).first();
  if (!DEVELOPERS.has(who.userId) && mine && mine.n >= SUPPORT.perHour) {
    return json({ error: `You can send ${SUPPORT.perHour} messages an hour. Try again later.` }, 429, { "Retry-After": "3600" });
  }
  const all = await env.DB.prepare("SELECT COUNT(*) AS n FROM support WHERE at > ?").bind(now - 3600).first();
  if (all && all.n >= SUPPORT.allPerHour) return json({ error: "Too many messages right now. Try again later." }, 429, { "Retry-After": "600" });

  const p = await profile(who);
  const embed = {
    title: (kind === "problem" ? "🐞 Problem" : "💡 Suggestion") + " · " + (p.display || who.login),
    url: "https://www.twitch.tv/" + who.login,
    description: text,
    color: kind === "problem" ? 0xe5484d : 0xe5b74b,
    fields: [{ name: "Channel", value: `[${who.login}](https://www.twitch.tv/${who.login})`, inline: true },
             { name: "App", value: version || "?", inline: true }].concat(
             contact ? [{ name: "Contact", value: contact.replace(/([*_~`|>\\])/g, "\\$1"), inline: true }] : [],
             os ? [{ name: "Windows", value: os, inline: true }] : []),
    timestamp: new Date(now * 1000).toISOString(),
  };
  if (files.length && files[0][1].startsWith("image")) embed.image = { url: "attachment://" + files[0][1] };
  const out = new FormData();
  // allowed_mentions: nobody is pinged, whatever the message says (no @everyone, no roles, no users)
  out.append("payload_json", JSON.stringify({ username: "FQPN's Chat Bot · Support", embeds: [embed], allowed_mentions: { parse: [] } }));
  files.forEach(([f, name], i) => out.append("files[" + i + "]", f, name));
  let r;
  try { r = await fetch(env.DISCORD_WEBHOOK_URL, { method: "POST", body: out }); } catch { r = null; }
  if (!r || !r.ok) {
    return json({ error: r && r.status === 429 ? "Too many messages right now. Try again later." : "The message couldn't be delivered. Try again later." },
                r && r.status === 429 ? 429 : 502);
  }
  await env.DB.batch([env.DB.prepare("INSERT INTO support (user_id, at) VALUES (?, ?)").bind(who.userId, now),
                      env.DB.prepare("DELETE FROM support WHERE at < ?").bind(now - 86400)]);
  return json({ ok: true });
}

// ---- Editor link (1.13.0): someone the streamer trusts edits the commands from a secret link + password
// The app makes the link (a 256-bit secret in the URL) and a new password each time; the website only keeps their SHA-256
// hashes (never the link or the password). One link per channel, it ends when the app cancels it, after 5 wrong passwords,
// or when its time runs out (1.20.0: the streamer picks 24 h, 7 days, or no end date: "until I cancel it"). The edits wait here; the streamer's app takes them, checks them with its own rules, saves them and says
// which were applied or refused. The commands the editor sees are a private copy the app uploads (not the public page).
const ED = { maxHours: 24, forever: 10 * 365 * 86400, attempts: 5, pending: 100, perHour: 120, name: 40, response: 500, aliases: 10, cooldown: 86400,
             pageMax: 1800000, dataMax: 1500000, putMax: 600000 };
// 1.13.0: the editor works on the APP'S OWN page (uploaded by the app with the link), on these tools; the rest isn't there
// 1.20.0: the app looks for edits every few seconds and says so here at most every 30 s; quiet for longer = the app is closed.
// While it is closed the website keeps the editor's latest copy itself, so editing goes on with no waiting; the app takes it all when it opens.
const ED_SEEN_WRITE = 30, ED_SEEN_ON = 75;
async function edAppOn(db, login, now) {
  const r = await db.prepare("SELECT at FROM editor_seen WHERE login = ?").bind(login).first();
  return !!(r && now - r.at <= ED_SEEN_ON);
}
function edOverlay(full, pending) {      // the copy the editor sees = the app's copy + the edits still waiting for the app
  if (!full || typeof full !== "object" || Array.isArray(full) || !full.sections) return full;
  for (const p of pending) { try { full.sections[p.name] = JSON.parse(p.cmd); } catch { /* (skip a broken one) */ } }
  return full;
}
const ED_SECTIONS = ["commands", "timers", "greetings", "events", "blocklist", "moderation", "games", "points_games", "settings"];
async function sha256hex(s) {
  const b = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(String(s)));
  return [...new Uint8Array(b)].map((x) => x.toString(16).padStart(2, "0")).join("");
}
function randHex(n) { return [...crypto.getRandomValues(new Uint8Array(n))].map((x) => x.toString(16).padStart(2, "0")).join(""); }
const HEX_RE = /^#[0-9a-f]{6}$/;
const EDTOKEN_RE = /^[A-Za-z0-9_-]{30,100}$/;
function cleanText(s, max) { return String(s ?? "").replace(/[\u0000-\u0008\u000b-\u001f\u007f]/g, "").trim().slice(0, max); }
function cleanCmdName(s) { return String(s ?? "").replace(/[\u0000-\u001f\u007f\u202a-\u202e\u2066-\u2069]/g, "").trim(); }

async function edTables(db) {
  await db.batch([
    db.prepare("CREATE TABLE IF NOT EXISTS editor_links (login TEXT PRIMARY KEY, user_id TEXT NOT NULL, token_hash TEXT NOT NULL, pw_salt TEXT NOT NULL, pw_hash TEXT NOT NULL, expires INTEGER NOT NULL, attempts INTEGER NOT NULL DEFAULT 0, created INTEGER NOT NULL)"),
    db.prepare("CREATE TABLE IF NOT EXISTS editor_data (login TEXT PRIMARY KEY, data TEXT NOT NULL, updated INTEGER NOT NULL)"),
    db.prepare("CREATE TABLE IF NOT EXISTS editor_sessions (id_hash TEXT PRIMARY KEY, login TEXT NOT NULL, token_hash TEXT NOT NULL, name TEXT, expires INTEGER NOT NULL)"),
    db.prepare("CREATE TABLE IF NOT EXISTS editor_changes (id INTEGER PRIMARY KEY AUTOINCREMENT, login TEXT NOT NULL, token_hash TEXT NOT NULL, at INTEGER NOT NULL, editor TEXT, op TEXT NOT NULL, name TEXT NOT NULL, old_name TEXT, cmd TEXT, status TEXT NOT NULL, note TEXT)"),
    db.prepare("CREATE INDEX IF NOT EXISTS editor_changes_login ON editor_changes(login, status)"),
    db.prepare("CREATE TABLE IF NOT EXISTS editor_page (login TEXT PRIMARY KEY, html TEXT NOT NULL, updated INTEGER NOT NULL)"),
    db.prepare("CREATE TABLE IF NOT EXISTS editor_seen (login TEXT PRIMARY KEY, at INTEGER NOT NULL)"),     // 1.20.0: when the app last looked for edits
  ]);
}

function edSnapshot(body) {        // the app's private copy of the commands, for the editor page
  if (!body || !Array.isArray(body.commands)) return null;
  const out = [];
  for (const c of body.commands.slice(0, MAX_COMMANDS)) {
    if (!c || typeof c !== "object") continue;
    const name = cleanCmdName(c.name);
    if (!name || [...name].length > MAX_NAME) continue;
    out.push({ name, response: cleanText(c.response, ED.response), perm: PERMS.includes(c.perm) ? c.perm : "everyone",
               cooldown: Math.max(0, Math.min(ED.cooldown, Math.floor(Number(c.cooldown) || 0))), enabled: c.enabled !== false,
               aliases: (Array.isArray(c.aliases) ? c.aliases : []).map(cleanCmdName).filter((a) => a && [...a].length <= MAX_NAME).slice(0, ED.aliases),
               locked: c.locked === true });          // (a shortcut or a game command: shown, but changed in the app only)
  }
  return out;
}

async function editorOwner(req, env, url) {        // the streamer's app: PUT/DELETE the link, the copy, the edits
  const who = await whoIs(req, env);
  if (who.error) return json({ error: who.error }, who.status);
  await setup(env.DB); await edTables(env.DB);
  const now = Math.floor(Date.now() / 1000), db = env.DB, path = url.pathname;
  if (path === "/api/editor/link" && req.method === "PUT") {
    let body; try { body = await req.json(); } catch { body = null; }
    const th = String(body?.token_hash || ""), salt = String(body?.pw_salt || ""), ph = String(body?.pw_hash || "");
    if (!/^[0-9a-f]{64}$/.test(th) || !/^[0-9a-f]{32}$/.test(salt) || !/^[0-9a-f]{64}$/.test(ph)) return json({ error: "The link couldn't be read." }, 400);
    const snap = edSnapshot(body);
    if (!snap) return json({ error: "The commands couldn't be read." }, 400);
    const hours = [0, 24, 168].includes(body?.hours) ? body.hours : ED.maxHours;     // (an older app sends no "hours": 24 h)
    const expires = hours === 0 ? now + ED.forever : now + hours * 3600;
    await db.batch([       // a new link replaces the old one at once (its sessions and waiting edits end with it)
      db.prepare("INSERT OR REPLACE INTO editor_links (login, user_id, token_hash, pw_salt, pw_hash, expires, attempts, created) VALUES (?, ?, ?, ?, ?, ?, 0, ?)").bind(who.login, who.userId, th, salt, ph, expires, now),
      db.prepare("INSERT OR REPLACE INTO editor_data (login, data, updated) VALUES (?, ?, ?)").bind(who.login, JSON.stringify(snap), now),
      db.prepare("DELETE FROM editor_sessions WHERE login = ?").bind(who.login),
      db.prepare("DELETE FROM editor_changes WHERE login = ? AND token_hash != ?").bind(who.login, th),
    ]);
    return json({ ok: true, login: who.login, expires, forever: hours === 0 });
  }
  if (path === "/api/editor/page" && req.method === "PUT") {
    const raw = await req.text();
    if (raw.length > ED.pageMax + 100) return json({ error: "The app's page is too big." }, 413);
    let body; try { body = JSON.parse(raw); } catch { body = null; }
    const html = typeof body?.html === "string" ? body.html : "";
    if (!html.startsWith("<!doctype html>") && !html.startsWith("<!DOCTYPE html>")) return json({ error: "The app's page couldn't be read." }, 400);
    await db.prepare("INSERT OR REPLACE INTO editor_page (login, html, updated) VALUES (?, ?, ?)").bind(who.login, html, now).run();
    return json({ ok: true });
  }
  if (path === "/api/editor/link" && req.method === "DELETE") {
    await db.batch([db.prepare("DELETE FROM editor_page WHERE login = ?").bind(who.login),
                    db.prepare("DELETE FROM editor_links WHERE login = ?").bind(who.login), db.prepare("DELETE FROM editor_sessions WHERE login = ?").bind(who.login),
                    db.prepare("DELETE FROM editor_data WHERE login = ?").bind(who.login), db.prepare("DELETE FROM editor_changes WHERE login = ?").bind(who.login),
                    db.prepare("DELETE FROM editor_seen WHERE login = ?").bind(who.login)]);
    return json({ ok: true });
  }
  const link = await db.prepare("SELECT * FROM editor_links WHERE login = ?").bind(who.login).first();
  if (!link || link.expires <= now) return json({ ok: true, active: false, changes: [] });
  if (path === "/api/editor/data" && req.method === "PUT") {
    const raw = await req.text();
    if (raw.length > ED.dataMax) return json({ error: "Too much data." }, 413);
    let body; try { body = JSON.parse(raw); } catch { body = null; }
    const snap = edSnapshot(body);
    if (!snap) return json({ error: "The commands couldn't be read." }, 400);
    const rev = (v) => /^[0-9a-f]{8,64}$/.test(String(v || "")) ? String(v) : "";      // 1.20.0: what changed (tools / logs)
    let full = body && typeof body.sections === "object" && body.sections ? { commands: snap, sections: body.sections, digests: body.digests || {}, logs: body.logs || {}, status: body.status || {}, rev: rev(body.rev), logrev: rev(body.logrev) } : snap;
    const waiting = (await db.prepare("SELECT name, cmd FROM editor_changes WHERE login = ? AND token_hash = ? AND status = 'pending' AND op = 'put' ORDER BY id").bind(who.login, link.token_hash).all()).results || [];
    if (waiting.length) { full = edOverlay(full, waiting); if (full.rev !== undefined) full.rev = (full.rev || "r") + "w" + waiting.length; }   // (an edit not taken yet stays on the editor's page)
    await db.prepare("INSERT OR REPLACE INTO editor_data (login, data, updated) VALUES (?, ?, ?)").bind(who.login, JSON.stringify(full), now).run();
    return json({ ok: true });
  }
  if (path === "/api/editor/changes" && req.method === "GET") {
    await db.prepare("INSERT INTO editor_seen (login, at) VALUES (?, ?) ON CONFLICT(login) DO UPDATE SET at = excluded.at WHERE excluded.at - editor_seen.at >= ?").bind(who.login, now, ED_SEEN_WRITE).run();
    const rows = (await db.prepare("SELECT id, at, editor, op, name, old_name, cmd FROM editor_changes WHERE login = ? AND token_hash = ? AND status = 'pending' ORDER BY id LIMIT 50").bind(who.login, link.token_hash).all()).results || [];
    return json({ ok: true, active: true, expires: link.expires, changes: rows.map((r) => r.op === "put"
      ? { id: r.id, at: r.at, editor: r.editor, op: "put", section: r.name, base: r.old_name || "", data: r.cmd ? JSON.parse(r.cmd) : null }
      : { ...r, cmd: r.cmd ? JSON.parse(r.cmd) : null }) });
  }
  if (path === "/api/editor/ack" && req.method === "POST") {
    let body; try { body = await req.json(); } catch { body = null; }
    const res = Array.isArray(body?.results) ? body.results.slice(0, 100) : [];
    const stmts = res.filter((r) => Number.isInteger(r?.id)).map((r) => db.prepare("UPDATE editor_changes SET status = ?, note = ? WHERE id = ? AND login = ?")
      .bind(r.ok ? "applied" : "refused", cleanText(r.error, 200), r.id, who.login));
    if (stmts.length) await db.batch(stmts);
    return json({ ok: true });
  }
  return json({ error: "Not found." }, 404);
}

async function editorLink(env, login, token) {
  await setup(env.DB); await edTables(env.DB);
  if (!LOGIN_RE.test(login) || !EDTOKEN_RE.test(token)) return null;
  const link = await env.DB.prepare("SELECT * FROM editor_links WHERE login = ?").bind(login).first();
  if (!link || link.expires <= Math.floor(Date.now() / 1000) || link.attempts >= ED.attempts) return null;
  return link.token_hash === await sha256hex(token) ? link : null;
}

async function editorGuest(req, env, url) {        // the editor's page: password, then read / change
  const path = url.pathname, db = env.DB, now = Math.floor(Date.now() / 1000);
  let body = null;
  if (req.method === "POST") { try { body = await req.json(); } catch { body = null; } }
  const login = cleanLogin(String((body?.login ?? req.headers.get("X-Editor-Login")) || "")), token = String((body?.token ?? req.headers.get("X-Editor-Token")) || "");
  const link = await editorLink(env, login, token);
  if (!link) return json({ error: "expired" }, 410);
  if (path === "/api/editor/session" && req.method === "POST") {
    const name = cleanText(body?.name, ED.name);
    if (!name) return json({ error: "name" }, 400);
    if (await sha256hex(link.pw_salt + String(body?.password || "").trim().toUpperCase()) !== link.pw_hash) {
      await db.prepare("UPDATE editor_links SET attempts = attempts + 1 WHERE login = ?").bind(login).run();
      const left = ED.attempts - link.attempts - 1;
      return json({ error: left > 0 ? "password" : "locked", left }, 403);
    }
    const sid = randHex(32);
    await db.prepare("INSERT INTO editor_sessions (id_hash, login, token_hash, name, expires) VALUES (?, ?, ?, ?, ?)").bind(await sha256hex(sid), login, link.token_hash, name, link.expires).run();
    return json({ ok: true, session: sid, expires: link.expires });
  }
  const sid = String(req.headers.get("X-Editor-Session") || "");
  const ses = /^[0-9a-f]{64}$/.test(sid) ? await db.prepare("SELECT * FROM editor_sessions WHERE id_hash = ?").bind(await sha256hex(sid)).first() : null;
  if (!ses || ses.login !== login || ses.token_hash !== link.token_hash || ses.expires <= now) return json({ error: "session" }, 401);
  if (path === "/api/editor/state" && req.method === "GET") {
    const recent = (await db.prepare("SELECT id, at, editor, op, name, status, note FROM editor_changes WHERE login = ? AND token_hash = ? ORDER BY id DESC LIMIT 30").bind(login, link.token_hash).all()).results || [];
    // 1.20.0: the page says which copy it has (?have=updated): if the app sent nothing newer, a small answer (no copy, no logs)
    const have = Number(url.searchParams.get("have") || 0);
    if (have) {
      const u = await db.prepare("SELECT updated FROM editor_data WHERE login = ?").bind(login).first();
      if (u && u.updated === have) return json({ ok: true, same: true, app_on: await edAppOn(db, login, now), updated: u.updated, expires: link.expires, forever: link.expires - now > 5 * 365 * 86400, changes: recent, me: ses.name, login });
    }
    const data = await db.prepare("SELECT data, updated FROM editor_data WHERE login = ?").bind(login).first();
    const d = data ? JSON.parse(data.data) : [];
    const full = Array.isArray(d) ? { commands: d } : d;
    return json({ ok: true, commands: full.commands || [], sections: full.sections || null, digests: full.digests || {}, logs: full.logs || {}, status: full.status || {},
                  rev: full.rev || "", logrev: full.logrev || "", updated: data ? data.updated : 0, app_on: await edAppOn(db, login, now), expires: link.expires,
                  forever: link.expires - now > 5 * 365 * 86400, changes: recent, me: ses.name, login });
  }
  if (path === "/api/editor/change" && req.method === "POST") {
    if (body?.op === "put") {               // a whole tool, saved on the app's own page
      const section = String(body.section || "");
      if (!ED_SECTIONS.includes(section)) return json({ error: "This can't be changed through the editor link." }, 400);
      const data = JSON.stringify(body.data ?? null);
      if (data.length > ED.putMax) return json({ error: "Too much data in one change." }, 413);
      let base = /^[0-9a-f]{64}$/.test(String(body.base || "")) ? String(body.base) : "";
      const appOn = await edAppOn(db, login, now);
      const same = appOn ? [] : (await db.prepare("SELECT id, old_name FROM editor_changes WHERE login = ? AND token_hash = ? AND status = 'pending' AND op = 'put' AND name = ? ORDER BY id").bind(login, link.token_hash, section).all()).results || [];
      if (same.length) {     // 1.20.0: the app is closed: this save replaces the waiting one for the same tool (it already holds it), from the app's same starting point
        base = same[0].old_name || "";
        await db.batch(same.map((x) => db.prepare("DELETE FROM editor_changes WHERE id = ? AND login = ? AND status = 'pending'").bind(x.id, login)));
      }
      const pending = await db.prepare("SELECT COUNT(*) AS n FROM editor_changes WHERE login = ? AND status = 'pending'").bind(login).first();
      if (pending && pending.n >= ED.pending) return json({ error: "Too many changes are waiting for the app. Try again when it has taken them." }, 429);
      const hour = await db.prepare("SELECT COUNT(*) AS n FROM editor_changes WHERE login = ? AND at > ?").bind(login, now - 3600).first();
      if (hour && hour.n >= ED.perHour) return json({ error: "Too many changes this hour. Try again later." }, 429);
      const r = await db.prepare("INSERT INTO editor_changes (login, token_hash, at, editor, op, name, old_name, cmd, status) VALUES (?, ?, ?, ?, 'put', ?, ?, ?, 'pending')")
        .bind(login, link.token_hash, now, ses.name, section, base || null, data).run();
      const cur = await db.prepare("SELECT data, updated FROM editor_data WHERE login = ?").bind(login).first();     // the website's copy follows at once (a reload, or another editor, sees it)
      if (cur) {
        let d = null; try { d = JSON.parse(cur.data); } catch { d = null; }
        if (d && !Array.isArray(d) && d.sections) {
          d.sections[section] = body.data ?? null; d.rev = (d.rev || "r") + "e";
          if (d.rev.length > 200) d.rev = "e" + now;
          await db.prepare("UPDATE editor_data SET data = ?, updated = ? WHERE login = ?").bind(JSON.stringify(d), Math.max(now, cur.updated + 1), login).run();
        }
      }
      return json({ ok: true, id: r.meta?.last_row_id ?? null, app_on: appOn });
    }
    const op = body?.op === "delete" ? "delete" : body?.op === "set" ? "set" : "";
    const name = cleanCmdName(body?.name), old = body?.old_name ? cleanCmdName(body.old_name) : "";
    if (!op || !name || [...name].length > MAX_NAME || /\s{2,}/.test(name)) return json({ error: "A command name is 1 to 60 characters." }, 400);
    let cmd = null;
    if (op === "set") {
      const c = body?.cmd || {};
      const response = cleanText(c.response, ED.response + 1);
      if (!response) return json({ error: "Write the reply." }, 400);
      if ([...response].length > ED.response) return json({ error: `A reply can be at most ${ED.response} characters.` }, 400);
      cmd = { response, permission: PERMS.includes(c.permission) ? c.permission : "everyone",
              cooldown: Math.max(0, Math.min(ED.cooldown, Math.floor(Number(c.cooldown) || 0))), enabled: c.enabled !== false,
              aliases: (Array.isArray(c.aliases) ? c.aliases : []).map(cleanCmdName).filter(Boolean).slice(0, ED.aliases) };
      if (cmd.aliases.some((a) => [...a].length > MAX_NAME)) return json({ error: "An extra name is at most 60 characters." }, 400);
    }
    const pending = await db.prepare("SELECT COUNT(*) AS n FROM editor_changes WHERE login = ? AND status = 'pending'").bind(login).first();
    if (pending && pending.n >= ED.pending) return json({ error: "Too many changes are waiting for the app. Try again when it has taken them." }, 429);
    const hour = await db.prepare("SELECT COUNT(*) AS n FROM editor_changes WHERE login = ? AND at > ?").bind(login, now - 3600).first();
    if (hour && hour.n >= ED.perHour) return json({ error: "Too many changes this hour. Try again later." }, 429);
    const r = await db.prepare("INSERT INTO editor_changes (login, token_hash, at, editor, op, name, old_name, cmd, status) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'pending')")
      .bind(login, link.token_hash, now, ses.name, op, name, old || null, cmd ? JSON.stringify(cmd) : null).run();
    return json({ ok: true, id: r.meta?.last_row_id ?? null });
  }
  return json({ error: "Not found." }, 404);
}

function editorBody(login, display, token, ok) {
  if (!ok) return `<header class="top"><div class="who"><div class="av mark" aria-hidden="true"></div><div><h1 data-t="ed_t">${T("ed_t")}</h1></div></div>${langBtn()}</header>
<div class="miss"><h2 data-t="ed_gone_t">${T("ed_gone_t")}</h2><p data-t="ed_gone_d">${T("ed_gone_d")}</p></div>`;
  return `<header class="top"><div class="who"><div class="av mark" aria-hidden="true"></div><div><h1><bdi>${esc(display || login)}</bdi> <span class="sub2" data-t="ed_t">${T("ed_t")}</span></h1><p class="count" id="edexp"></p></div></div>${langBtn()}</header>
<div id="ed" data-login="${esc(login)}" data-token="${esc(token)}">
<form class="edlogin" id="edlogin" autocomplete="off"><h2 data-t="ed_in_t">${T("ed_in_t")}</h2><p class="lead small" data-t="ed_in_d">${T("ed_in_d")}</p>
<label for="edname" data-t="ed_name">${T("ed_name")}</label><input id="edname" maxlength="40" required>
<label for="edpw" data-t="ed_pw">${T("ed_pw")}</label><input id="edpw" maxlength="20" required spellcheck="false" autocapitalize="characters" dir="ltr">
<p class="ederr" id="ederr" role="alert" hidden></p><button class="edbtn" type="submit" data-t="ed_go">${T("ed_go")}</button></form>
<section id="edmain" hidden>
<p class="ednote" data-t="ed_how">${T("ed_how")}</p>
<div class="edbar"><input id="q" type="search" autocomplete="off"><button class="edbtn" type="button" id="edadd" data-t="ed_add">${T("ed_add")}</button></div>
<form class="edform" id="edform" hidden autocomplete="off">
<h2 id="edftitle"></h2>
<label for="efname" data-t="ed_cmd">${T("ed_cmd")}</label><input id="efname" maxlength="60" required dir="auto">
<label for="efresp" data-t="ed_resp">${T("ed_resp")}</label><textarea id="efresp" maxlength="500" rows="4" required dir="auto"></textarea><span class="edcount" id="efcnt"></span>
<div class="edrow"><div><label for="efperm" data-t="ed_who">${T("ed_who")}</label><select id="efperm">${PERMS.map((p) => `<option value="${p}" data-t="g_${p}">${T("g_" + p)}</option>`).join("")}</select></div>
<div><label for="efcd" data-t="ed_cd">${T("ed_cd")}</label><input id="efcd" type="number" min="0" max="86400" value="5"></div></div>
<label for="efal" data-t="ed_al">${T("ed_al")}</label><input id="efal" dir="auto">
<label class="edcheck"><input type="checkbox" id="efon" checked><span data-t="ed_on">${T("ed_on")}</span></label>
<p class="ederr" id="eferr" role="alert" hidden></p>
<div class="edrow end"><button class="edbtn ghost" type="button" id="efcancel" data-t="ed_cancel">${T("ed_cancel")}</button><button class="edbtn" type="submit" data-t="ed_save">${T("ed_save")}</button></div></form>
<div id="edlist" class="edlist"></div>
<h2 class="edh" data-t="ed_recent">${T("ed_recent")}</h2><div id="edrecent" class="edrecent"></div>
</section></div>
<div class="toast" id="toast" role="status" aria-live="polite"></div>`;
}

const EDITOR_JS = `
;(function(){var box=$("ed");if(!box)return;var L=box.dataset.login,TK=box.dataset.token,SID=null,ST=null,EDIT=null,poll=null;
try{SID=sessionStorage.getItem("ed:"+TK)}catch(e){}
function esc2(s){return String(s==null?"":s).replace(/[&<>"]/g,function(c){return{"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]})}
async function api(path,body){var h={"X-Editor-Login":L,"X-Editor-Token":TK,"X-Editor-Session":SID||""};if(body)h["Content-Type"]="application/json";
  var r,d={};try{r=await fetch(path,{method:body?"POST":"GET",headers:h,body:body?JSON.stringify(Object.assign({login:L,token:TK},body)):undefined});d=await r.json()}catch(e){return {ok:false,status:0,d:{error:"net"}}}
  if(r.status==410){gone();return {ok:false,status:410,d:d}}
  if(r.status==401){SID=null;try{sessionStorage.removeItem("ed:"+TK)}catch(e){}$("edmain").hidden=true;$("edlogin").hidden=false}
  return {ok:r.ok,status:r.status,d:d}}
function gone(){box.innerHTML='<div class="miss"><h2>'+esc2(t("ed_gone_t"))+'</h2><p>'+esc2(t("ed_gone_d"))+'</p></div>';clearInterval(poll)}
function err(id,msg){var e=$(id);e.textContent=msg||"";e.hidden=!msg}
function left(){if(!ST)return;var s=ST.expires-Date.now()/1000,h=Math.floor(s/3600),m=Math.max(0,Math.floor(s%3600/60));$("edexp").textContent=s<=0?t("ed_gone_t"):s>5*365*86400?t("ed_forever"):h>0?t("ed_left_h",{h:h,m:m}):t("ed_left_m",{m:m})}
$("edlogin").addEventListener("submit",async function(e){e.preventDefault();err("ederr","");
  var r=await api("/api/editor/session",{name:$("edname").value,password:$("edpw").value});
  if(r.ok){SID=r.d.session;try{sessionStorage.setItem("ed:"+TK,SID)}catch(e){}location.replace(location.pathname.replace(/\\/$/,"")+"/app");return}
  var c=r.d.error;err("ederr",c=="password"?t("ed_wrong",{n:r.d.left}):c=="locked"?t("ed_locked"):c=="name"?t("ed_need_name"):c=="net"?t("ed_net"):t("ed_gone_t"));if(c=="locked")setTimeout(gone,2500)});
async function load(){var r=await api("/api/editor/state");if(!r.ok)return;ST=r.d;draw2();left()}
function permName(p){return t("g_"+p)}
function draw2(){if(!ST)return;var q=($("q").value||"").trim().toLowerCase();
  var rows=ST.commands.filter(function(c){return !q||c.name.toLowerCase().indexOf(q)>=0||c.response.toLowerCase().indexOf(q)>=0});
  $("edlist").innerHTML=rows.length?rows.map(function(c,i){return '<div class="edcmd'+(c.enabled?"":" off")+'"><div class="edtop"><bdi class="edname">'+esc2(c.name)+'</bdi>'
     +'<span class="edmeta">'+esc2(permName(c.perm))+' · '+esc2(t("ed_cd_s",{n:c.cooldown}))+(c.enabled?"":' · '+esc2(t("ed_offl")))+(c.aliases.length?' · '+esc2(c.aliases.join(", ")):"")+'</span>'
     +(c.locked?'<span class="edlock">'+esc2(t("ed_locked_cmd"))+'</span>':'<span class="edbtns"><button type="button" class="edbtn ghost sm" data-edit="'+esc2(c.name)+'">'+esc2(t("ed_edit"))+'</button><button type="button" class="edbtn ghost sm danger" data-del="'+esc2(c.name)+'">'+esc2(t("ed_del"))+'</button></span>')
     +'</div><p class="edresp" dir="auto">'+esc2(c.response)+'</p></div>'}).join(""):'<p class="ednote">'+esc2(t(ST.commands.length?"none":"ed_empty"))+'</p>';
  var waiting=ST.changes.filter(function(x){return x.status=="pending"}).length;
  $("edrecent").innerHTML=ST.changes.length?ST.changes.map(function(x){var st=x.status=="pending"?["wait",t("ed_st_wait")]:x.status=="applied"?["ok",t("ed_st_ok")]:["bad",t("ed_st_bad")+(x.note?": "+x.note:"")];
     return '<div class="edch"><i class="edot '+st[0]+'"></i><span><bdi>'+esc2(x.name)+'</bdi> · '+esc2(t(x.op=="delete"?"ed_op_del":"ed_op_set"))+' · '+esc2(x.editor||"")+'</span><span class="edst '+st[0]+'">'+esc2(st[1])+'</span></div>'}).join(""):'<p class="ednote">'+esc2(t("ed_no_recent"))+'</p>';
  clearInterval(poll);poll=setInterval(function(){load()},waiting?3000:15000)}
function openForm(c){EDIT=c?c.name:null;$("edform").hidden=false;$("edftitle").textContent=c?t("ed_edit_t",{n:c.name}):t("ed_add_t");
  $("efname").value=c?c.name:"";$("efresp").value=c?c.response:"";$("efperm").value=c?c.perm:"everyone";$("efcd").value=c?c.cooldown:5;$("efal").value=c?c.aliases.join(", "):"";$("efon").checked=c?c.enabled:true;err("eferr","");cnt();$("efname").focus();window.scrollTo(0,0)}
function cnt(){var n=[...$("efresp").value].length;$("efcnt").textContent=n+"/500";$("efcnt").classList.toggle("over",n>500)}
$("efresp").addEventListener("input",cnt);
$("edadd").onclick=function(){openForm(null)};$("efcancel").onclick=function(){$("edform").hidden=true;EDIT=null};
$("q").addEventListener("input",draw2);
$("edlist").addEventListener("click",async function(e){var b=e.target.closest("[data-edit]"),d=e.target.closest("[data-del]");
  if(b){openForm(ST.commands.filter(function(c){return c.name==b.dataset.edit})[0]);return}
  if(d&&confirm(t("ed_del_q",{n:d.dataset.del}))){var r=await api("/api/editor/change",{op:"delete",name:d.dataset.del});toast(r.ok?t("ed_sent"):(r.d.error||t("ed_net")));load()}});
$("edform").addEventListener("submit",async function(e){e.preventDefault();err("eferr","");
  var cmd={response:$("efresp").value,permission:$("efperm").value,cooldown:+$("efcd").value||0,enabled:$("efon").checked,aliases:$("efal").value.split(",").map(function(s){return s.trim()}).filter(Boolean)};
  var r=await api("/api/editor/change",{op:"set",name:$("efname").value,old_name:EDIT&&EDIT!=$("efname").value.trim()?EDIT:"",cmd:cmd});
  if(!r.ok){err("eferr",r.d.error||t("ed_net"));return}$("edform").hidden=true;EDIT=null;toast(t("ed_sent"));load()});
function start(){$("edlogin").hidden=true;$("edmain").hidden=false;load();setInterval(left,30000)}
var q=$("q");q.placeholder=t("search");
if($("lang"))$("lang").addEventListener("click",function(){setTimeout(function(){draw2();left();q.placeholder=t("search")},0)});   // the lists follow the language
if(SID)location.replace(location.pathname.replace(/\\/$/,"")+"/app");
})();
`;


// ---- developers only: checked here by Twitch user ID, whatever the app shows
async function devWho(req, env) {
  const who = await whoIs(req, env);
  if (who.error) return { res: json({ error: who.error }, who.status) };
  if (!DEVELOPERS.has(who.userId)) {
    await new Promise((r) => setTimeout(r, 500));
    return { res: json({ error: "Only the app's developers can see this." }, 403) };
  }
  return { who };
}

async function devUsers(req, env) {
  const d = await devWho(req, env);
  if (d.res) return d.res;
  await setup(env.DB);
  const rows = (await env.DB.prepare("SELECT s.user_id, s.login, s.display, s.version, s.first_seen, s.last_seen, (b.user_id IS NOT NULL) AS banned, " +
                                     "(l.login IS NOT NULL) AS has_list FROM seen s LEFT JOIN bans b ON b.user_id = s.user_id " +
                                     "LEFT JOIN lists l ON l.login = s.login ORDER BY s.last_seen DESC").all()).results || [];
  // 1.22.1: the website's users too. Each row says if the channel uses the app (a report arrived) and/or the website (it signed in there).
  const webMap = new Map();
  let webOnly = [];
  try {
    await webTables(env.DB);
    for (const w of (await env.DB.prepare("SELECT user_id, first, last FROM web_users").all()).results || []) webMap.set(String(w.user_id), w);
    const known = new Set(rows.map((r) => String(r.user_id)));
    webOnly = ((await env.DB.prepare("SELECT w.user_id AS user_id, w.login AS login, w.first AS first_seen, w.last AS last_seen, (b.user_id IS NOT NULL) AS banned, " +
                                     "(l.login IS NOT NULL) AS has_list FROM web_users w LEFT JOIN bans b ON b.user_id = w.user_id LEFT JOIN lists l ON l.login = w.login").all()).results || [])
      .filter((r) => !known.has(String(r.user_id))).map((r) => ({ ...r, display: null, version: null, app: false, web: true }));
  } catch { webOnly = [] }                 // the website side is extra: if it fails, the app users still show
  for (const r of rows) {
    const w = webMap.get(String(r.user_id));
    r.app = true; r.web = !!w;
    if (w) { r.first_seen = Math.min(Number(r.first_seen) || w.first, Number(w.first) || r.first_seen); r.last_seen = Math.max(Number(r.last_seen) || 0, Number(w.last) || 0) }
  }
  rows.push(...webOnly);
  rows.sort((a, b) => (Number(b.last_seen) || 0) - (Number(a.last_seen) || 0));
  const live = await liveNow(d.who, rows.map((r) => String(r.user_id)));     // 1.14.0: who is live right now (null: Twitch didn't answer)
  // 1.22.0: today's names from Twitch (by ID), so a renamed channel shows its new name at once; the saved name is updated too
  const names = await namesNow(d.who, rows.map((r) => String(r.user_id)));
  const fix = [];
  for (const r of rows) {
    const n = names && names.get(String(r.user_id));
    if (n && (n.login !== r.login || n.display !== r.display)) { r.login = n.login; r.display = n.display; fix.push(r) }
  }
  if (fix.length) await env.DB.batch(fix.map((r) => env.DB.prepare("UPDATE seen SET login = ?, display = ? WHERE user_id = ?").bind(r.login, r.display, String(r.user_id))));
  const gp = await env.DB.prepare("SELECT greet FROM dev_prefs WHERE user_id = ?").bind(d.who.userId).first();
  return json({ now: Math.floor(Date.now() / 1000), live_checked: live !== null, greet: !gp || !!gp.greet, users: rows.map((r) => {
    const l = live && live.get(String(r.user_id));
    return { ...r, app: !!r.app, web: !!r.web, banned: !!r.banned, developer: DEVELOPERS.has(String(r.user_id)), has_list: !!r.has_list,
             live: live === null ? null : !!l, viewers: l ? l.viewers : 0, game: l ? l.game : "", live_since: l ? l.since : 0 };
  }) });
}

// 1.22.0: Twitch's "Get Users" by ID with the developer's own login: up to 100 a call. Map user_id -> { login, display }; null on failure.
async function namesNow(who, ids) {
  const out = new Map();
  try {
    for (let i = 0; i < ids.length; i += 100) {
      const q = ids.slice(i, i + 100).filter((x) => /^\d{1,20}$/.test(x)).map((x) => "id=" + x).join("&");
      if (!q) continue;
      const r = await fetch("https://api.twitch.tv/helix/users?" + q, { headers: { Authorization: "Bearer " + who.token, "Client-Id": who.clientId } });
      if (!r.ok) return null;
      const j = await r.json();
      for (const u of j.data || []) {
        const login = String(u.login || "").toLowerCase();
        if (/^[a-z0-9_]{1,25}$/.test(login)) out.set(String(u.id), { login, display: String(u.display_name || login).slice(0, 40) });
      }
    }
  } catch { return null }
  return out;
}

// 1.14.0: Twitch's "Get Streams" with the developer's own login (any Twitch login may ask it): up to 100 channels a call.
// Map user_id -> { viewers, game, since } for the ones live now; null when Twitch can't be asked (the page then says so).
async function liveNow(who, ids) {
  const out = new Map();
  try {
    for (let i = 0; i < ids.length; i += 100) {
      const q = ids.slice(i, i + 100).filter((x) => /^\d{1,20}$/.test(x)).map((x) => "user_id=" + x).join("&");
      if (!q) continue;
      const r = await fetch("https://api.twitch.tv/helix/streams?first=100&" + q, { headers: { Authorization: "Bearer " + who.token, "Client-Id": who.clientId } });
      if (!r.ok) return null;
      const j = await r.json();
      for (const st of j.data || []) {
        if (st.type !== "live") continue;
        out.set(String(st.user_id), { viewers: Number(st.viewer_count) || 0, game: String(st.game_name || "").slice(0, 80),
                                      since: Math.floor(Date.parse(st.started_at || "") / 1000) || 0 });
      }
    }
  } catch (e) {
    return null;
  }
  return out;
}

// ----- 1.22.1: who may sign in to the website version (developers' Users page)
// The website is invite-only (the switch is on until a developer turns it off). Allowed: the developers and the channels on the list,
// nobody else (also not someone who used the website before: they're signed out, and the server stops their bot, keeping their data).
// A channel is added by its NAME: Twitch tells us its ID and the ID is what is saved, so a rename never locks anyone out.
const WEB_ALLOW_MAX = 1000;
async function webLimited(db) {
  const r = await db.prepare("SELECT v FROM web_cfg WHERE k = 'limited'").first().catch(() => null);
  return !r || r.v !== "0";
}
async function webAllowed(db, uid) {
  if (DEVELOPERS.has(uid)) return true;
  if (!(await webLimited(db))) return true;
  return !!(await db.prepare("SELECT 1 FROM web_allow WHERE user_id = ?").bind(uid).first().catch(() => null));
}

async function devWebAccess(req, env) {
  const d = await devWho(req, env);
  if (d.res) return d.res;
  await webTables(env.DB);
  const list = (await env.DB.prepare("SELECT a.user_id, a.login, a.display, a.added, a.by, (u.user_id IS NOT NULL) AS signed_in FROM web_allow a " +
                                     "LEFT JOIN web_users u ON u.user_id = a.user_id ORDER BY a.added DESC").all()).results || [];
  const existing = (await env.DB.prepare("SELECT COUNT(*) AS n FROM web_users").first()) || { n: 0 };
  const outside = ((await env.DB.prepare("SELECT u.user_id, u.login FROM web_users u LEFT JOIN web_allow a ON a.user_id = u.user_id WHERE a.user_id IS NULL ORDER BY u.last DESC").all()).results || [])
    .filter((r) => !DEVELOPERS.has(String(r.user_id)));          // used the website but aren't on the list: they can't use it while the list is on
  return json({ limited: await webLimited(env.DB), existing: Number(existing.n) || 0, outside, list: list.map((r) => ({ ...r, signed_in: !!r.signed_in })) });
}

async function devWebAccessPost(req, env) {
  const d = await devWho(req, env);
  if (d.res) return d.res;
  let body;
  try { body = JSON.parse(await req.text()); } catch { return json({ error: "The request couldn't be read." }, 400); }
  if (!body || typeof body !== "object") return json({ error: "The request couldn't be read." }, 400);
  await webTables(env.DB);
  const now = Math.floor(Date.now() / 1000);
  if (body.action === "limit") {
    if (typeof body.limited !== "boolean") return json({ error: "The request couldn't be read." }, 400);
    await env.DB.prepare("INSERT INTO web_cfg (k, v) VALUES ('limited', ?) ON CONFLICT(k) DO UPDATE SET v = excluded.v").bind(body.limited ? "1" : "0").run();
    return json({ ok: true, limited: body.limited });
  }
  if (body.action === "remove") {
    const uid = String(body.user_id || "");
    if (!/^\d{1,20}$/.test(uid)) return json({ error: "The request couldn't be read." }, 400);
    await env.DB.prepare("DELETE FROM web_allow WHERE user_id = ?").bind(uid).run();
    return json({ ok: true });
  }
  if (body.action === "add") {
    const names = [], invalid = [];
    for (const raw of (Array.isArray(body.logins) ? body.logins : []).slice(0, 60)) {
      const t = String(raw || "").trim().replace(/^(?:https?:\/\/)?(?:www\.)?twitch\.tv\//i, "").replace(/[\/?#].*$/, "");
      const c = cleanLogin(t);
      if (c) { if (!names.includes(c)) names.push(c); } else if (t) invalid.push(t.slice(0, 40));
    }
    if (!names.length) return json({ error: "Write at least one Twitch channel name (letters, numbers and _).", invalid }, 400);
    const n = Number(((await env.DB.prepare("SELECT COUNT(*) AS n FROM web_allow").first()) || {}).n) || 0;
    if (n + names.length > WEB_ALLOW_MAX) return json({ error: "The list is full." }, 400);
    let users;
    try {
      const q = names.map((l) => "login=" + encodeURIComponent(l)).join("&");
      const r = await fetch("https://api.twitch.tv/helix/users?" + q, { headers: { Authorization: "Bearer " + d.who.token, "Client-Id": d.who.clientId } });
      if (!r.ok) return json({ error: "Twitch can't be reached right now." }, 503);
      users = (await r.json()).data || [];
    } catch { return json({ error: "Twitch can't be reached right now." }, 503); }
    const found = new Set(), added = [];
    for (const u of users) {
      const uid = String((u && u.id) || ""), login = cleanLogin(u && u.login);
      if (!/^\d{1,20}$/.test(uid) || !login) continue;
      found.add(login);
      const display = String(u.display_name || login).slice(0, 60);
      await env.DB.prepare("INSERT INTO web_allow (user_id, login, display, added, by) VALUES (?, ?, ?, ?, ?) ON CONFLICT(user_id) DO UPDATE SET login = excluded.login, display = excluded.display")
        .bind(uid, login, display, now, d.who.login).run();
      added.push({ user_id: uid, login, display });
    }
    return json({ ok: true, added, missing: names.filter((x) => !found.has(x)), invalid });
  }
  return json({ error: "The request couldn't be read." }, 400);
}

async function devBan(req, env) {
  const d = await devWho(req, env);
  if (d.res) return d.res;
  let body;
  try { body = JSON.parse(await req.text()); } catch { return json({ error: "The request couldn't be read." }, 400); }
  const uid = String((body && body.user_id) || "");
  if (!/^\d{1,20}$/.test(uid)) return json({ error: "The request couldn't be read." }, 400);
  if (DEVELOPERS.has(uid)) return json({ error: "A developer can't be banned." }, 400);
  await setup(env.DB);
  if (body.banned) {
    const s = await env.DB.prepare("SELECT login FROM seen WHERE user_id = ?").bind(uid).first();
    await env.DB.prepare("INSERT INTO bans (user_id, login, at, by) VALUES (?, ?, ?, ?) ON CONFLICT(user_id) DO UPDATE SET at = excluded.at, by = excluded.by")
      .bind(uid, (s && s.login) || "", Math.floor(Date.now() / 1000), d.who.login).run();
  } else {
    await env.DB.prepare("DELETE FROM bans WHERE user_id = ?").bind(uid).run();
  }
  return json({ ok: true, user_id: uid, banned: !!body.banned });
}

// ----------------------------------------------------------------------------------------------- answers

/* ===== 1.17.0 (owner): "Sign in with Nightbot" for the app's Import from Nightbot =====
   Nightbot's sign-in needs a secret key that must never be inside the app, so this website does the one step that
   needs it. The app makes a long random code (state), opens /nightbot/start?state=… in the browser, and asks
   /api/nightbot/token?state=… every 2 seconds. After the streamer says yes on Nightbot, /nightbot/callback swaps
   Nightbot's code for a key (read-only use: commands and timers) and keeps it for the app for at most 10 minutes;
   the app gets it once, then it's deleted here. Only the hash of the state is stored.
   Setup: NIGHTBOT_CLIENT_ID (Text) and NIGHTBOT_CLIENT_SECRET (Secret) in the worker's Variables and Secrets. */
async function nightbot(req, env, url) {
  const db = env.DB, now = Math.floor(Date.now() / 1000), path = url.pathname;
  await db.prepare("CREATE TABLE IF NOT EXISTS nightbot_auth (state_hash TEXT PRIMARY KEY, token TEXT, error TEXT, created INTEGER NOT NULL)").run();
  await db.prepare("DELETE FROM nightbot_auth WHERE created < ?").bind(now - 600).run();
  const redirect = url.origin + "/nightbot/callback";
  const state = String(url.searchParams.get("state") || "");
  const okState = /^[A-Za-z0-9_-]{32,128}$/.test(state);
  const say = (en, ar, status = 200) => page(`<section class="hero"><h1>${esc(en)}</h1><p class="lead" dir="rtl" lang="ar">${esc(ar)}</p></section>`, "Nightbot · FQPN's Chat Bot", status, 0);
  if (path === "/nightbot/start") {
    if (!env.NIGHTBOT_CLIENT_ID || !env.NIGHTBOT_CLIENT_SECRET) return say("Sign in with Nightbot isn't set up on this website yet.", "تسجيل الدخول بنايت بوت غير مفعّل في الموقع بعد.", 503);
    if (!okState) return say("This link isn't complete. Start again from the app.", "الرابط ناقص. ابدأ من جديد من البرنامج.", 400);
    const q = new URLSearchParams({ response_type: "code", client_id: env.NIGHTBOT_CLIENT_ID, redirect_uri: redirect, scope: "commands timers", state });
    return new Response(null, { status: 302, headers: { Location: "https://api.nightbot.tv/oauth2/authorize?" + q.toString(), "Cache-Control": "no-store" } });
  }
  if (path === "/nightbot/callback") {
    if (!okState) return say("This link isn't complete. Start again from the app.", "الرابط ناقص. ابدأ من جديد من البرنامج.", 400);
    const h = await sha256hex("nb:" + state);
    const code = url.searchParams.get("code");
    if (!code) {
      await db.prepare("INSERT OR REPLACE INTO nightbot_auth (state_hash, token, error, created) VALUES (?, NULL, ?, ?)").bind(h, "denied", now).run();
      return say("Nightbot wasn't connected. You can close this tab.", "ما انربط نايت بوت. تقدر تقفل هذي الصفحة.");
    }
    const r = await fetch("https://api.nightbot.tv/oauth2/token", { method: "POST", headers: { "Content-Type": "application/x-www-form-urlencoded" },
      body: new URLSearchParams({ client_id: env.NIGHTBOT_CLIENT_ID, client_secret: env.NIGHTBOT_CLIENT_SECRET, grant_type: "authorization_code", redirect_uri: redirect, code }) });
    const data = r.ok ? await r.json().catch(() => ({})) : {};
    if (!data.access_token) {
      await db.prepare("INSERT OR REPLACE INTO nightbot_auth (state_hash, token, error, created) VALUES (?, NULL, ?, ?)").bind(h, "nightbot " + r.status, now).run();
      return say("Nightbot didn't accept the sign-in. Try again from the app.", "نايت بوت ما قبل تسجيل الدخول. حاول مرة ثانية من البرنامج.", 502);
    }
    await db.prepare("INSERT OR REPLACE INTO nightbot_auth (state_hash, token, error, created) VALUES (?, ?, NULL, ?)").bind(h, data.access_token, now).run();
    return say("Nightbot is connected ✓ Go back to the app: your commands are loading.", "انربط نايت بوت ✓ ارجع للبرنامج: أوامرك تتحمّل الحين.");
  }
  // /api/nightbot/token: the app asks for the key (once)
  if (req.method !== "GET") return json({ error: "Method not allowed." }, 405, { Allow: "GET" });
  if (!env.NIGHTBOT_CLIENT_ID || !env.NIGHTBOT_CLIENT_SECRET) return json({ status: "error", error: "not_setup" });   // the app says so at once
  if (!okState) return json({ error: "Bad state." }, 400);
  const h = await sha256hex("nb:" + state);
  const row = await db.prepare("SELECT token, error FROM nightbot_auth WHERE state_hash = ?").bind(h).first();
  if (!row) return json({ status: "waiting" });
  await db.prepare("DELETE FROM nightbot_auth WHERE state_hash = ?").bind(h).run();
  return row.token ? json({ status: "ok", token: row.token }) : json({ status: "error", error: row.error || "denied" });
}

/* ===== 1.20.0: "Cloud backup" to the streamer's own Google Drive =====
   Google's sign-in needs a secret key that must never be inside the app, so (like Sign in with Nightbot) this website
   does the steps that need it. The app makes a long random code (state), opens /gdrive/start?state=… in the browser and
   asks /api/gdrive/token?state=… every 2 seconds. After the streamer says yes on Google, /gdrive/callback swaps Google's
   code for the keys and keeps them for the app for at most 10 minutes; the app gets them once, then they're deleted here.
   Later the app asks /api/gdrive/refresh for a fresh 1-hour key (POST, its own long-term key in the body): this website
   adds the secret and passes Google's answer on. Nothing is kept for that. Only the hash of a state is ever stored.
   The permission asked is drive.file: the app can only see and change the files IT made (its backups), nothing else.
   Setup: GOOGLE_CLIENT_ID (Text) and GOOGLE_CLIENT_SECRET (Secret) in the worker's Variables and Secrets. */
async function gdrive(req, env, url) {
  const db = env.DB, now = Math.floor(Date.now() / 1000), path = url.pathname;
  const ready = !!(env.GOOGLE_CLIENT_ID && env.GOOGLE_CLIENT_SECRET);
  const redirect = url.origin + "/gdrive/callback";
  const say = (en, ar, status = 200) => page(`<section class="hero"><h1>${esc(en)}</h1><p class="lead" dir="rtl" lang="ar">${esc(ar)}</p></section>`, "Google Drive · FQPN's Chat Bot", status, 0);
  if (path === "/api/gdrive/refresh") {
    if (req.method !== "POST") return json({ error: "Method not allowed." }, 405, { Allow: "POST" });
    if (!ready) return json({ error: "not_setup" }, 503);
    const body = await req.json().catch(() => ({}));
    const rt = String(body?.refresh_token || "");
    if (!rt || rt.length > 512 || /\s/.test(rt)) return json({ error: "bad_token" }, 400);
    const r = await fetch("https://oauth2.googleapis.com/token", { method: "POST", headers: { "Content-Type": "application/x-www-form-urlencoded" },
      body: new URLSearchParams({ client_id: env.GOOGLE_CLIENT_ID, client_secret: env.GOOGLE_CLIENT_SECRET, grant_type: "refresh_token", refresh_token: rt }) });
    const data = await r.json().catch(() => ({}));
    if (!r.ok || !data.access_token) return json({ error: data.error === "invalid_grant" ? "revoked" : "google " + r.status }, r.status === 400 ? 401 : 502);
    return json({ access_token: data.access_token, expires_in: Number(data.expires_in) || 3600 });
  }
  await db.prepare("CREATE TABLE IF NOT EXISTS gdrive_auth (state_hash TEXT PRIMARY KEY, data TEXT, error TEXT, created INTEGER NOT NULL)").run();
  await db.prepare("DELETE FROM gdrive_auth WHERE created < ?").bind(now - 600).run();
  const state = String(url.searchParams.get("state") || "");
  const okState = /^[A-Za-z0-9_-]{32,128}$/.test(state);
  if (path === "/gdrive/start") {
    if (!ready) return say("Google Drive backup isn't set up on this website yet.", "النسخ إلى Google Drive غير مفعّل في الموقع بعد.", 503);
    if (!okState) return say("This link isn't complete. Start again from the app.", "الرابط ناقص. ابدأ من جديد من البرنامج.", 400);
    const q = new URLSearchParams({ response_type: "code", client_id: env.GOOGLE_CLIENT_ID, redirect_uri: redirect, state,
      scope: "https://www.googleapis.com/auth/drive.file", access_type: "offline", prompt: "consent", include_granted_scopes: "false" });
    return new Response(null, { status: 302, headers: { Location: "https://accounts.google.com/o/oauth2/v2/auth?" + q.toString(), "Cache-Control": "no-store" } });
  }
  if (path === "/gdrive/callback") {
    if (!okState) return say("This link isn't complete. Start again from the app.", "الرابط ناقص. ابدأ من جديد من البرنامج.", 400);
    const h = await sha256hex("gd:" + state);
    const code = url.searchParams.get("code");
    if (!code) {
      await db.prepare("INSERT OR REPLACE INTO gdrive_auth (state_hash, data, error, created) VALUES (?, NULL, ?, ?)").bind(h, "denied", now).run();
      return say("Google Drive wasn't connected. You can close this tab.", "ما انربط Google Drive. تقدر تقفل هذي الصفحة.");
    }
    const r = await fetch("https://oauth2.googleapis.com/token", { method: "POST", headers: { "Content-Type": "application/x-www-form-urlencoded" },
      body: new URLSearchParams({ client_id: env.GOOGLE_CLIENT_ID, client_secret: env.GOOGLE_CLIENT_SECRET, grant_type: "authorization_code", redirect_uri: redirect, code }) });
    const data = r.ok ? await r.json().catch(() => ({})) : {};
    if (!data.access_token || !data.refresh_token) {
      await db.prepare("INSERT OR REPLACE INTO gdrive_auth (state_hash, data, error, created) VALUES (?, NULL, ?, ?)").bind(h, "google " + r.status, now).run();
      return say("Google didn't accept the sign-in. Try again from the app.", "Google ما قبل تسجيل الدخول. حاول مرة ثانية من البرنامج.", 502);
    }
    const keep = JSON.stringify({ access_token: data.access_token, refresh_token: data.refresh_token, expires_in: Number(data.expires_in) || 3600 });
    await db.prepare("INSERT OR REPLACE INTO gdrive_auth (state_hash, data, error, created) VALUES (?, ?, NULL, ?)").bind(h, keep, now).run();
    return say("Google Drive is connected ✓ Go back to the app.", "انربط Google Drive ✓ ارجع للبرنامج.");
  }
  // /api/gdrive/token: the app asks for the keys (once)
  if (req.method !== "GET") return json({ error: "Method not allowed." }, 405, { Allow: "GET" });
  if (!ready) return json({ status: "error", error: "not_setup" });
  if (!okState) return json({ error: "Bad state." }, 400);
  const h = await sha256hex("gd:" + state);
  const row = await db.prepare("SELECT data, error FROM gdrive_auth WHERE state_hash = ?").bind(h).first();
  if (!row) return json({ status: "waiting" });
  await db.prepare("DELETE FROM gdrive_auth WHERE state_hash = ?").bind(h).run();
  return row.data ? json({ status: "ok", ...JSON.parse(row.data) }) : json({ status: "error", error: row.error || "denied" });
}

function json(data, status = 200, headers = {}) {
  return new Response(JSON.stringify(data), {
    status,
    headers: { "Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff", ...headers },
  });
}

function esc(s) {
  return String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

// data placed inside <script type="application/json">: nothing in it can end the script tag
function scriptJson(data) {
  return JSON.stringify(data).replace(/</g, "\\u003c").replace(/>/g, "\\u003e").replace(/&/g, "\\u0026")
    .replace(/\u2028/g, "\\u2028").replace(/\u2029/g, "\\u2029");
}

function page(body, title, status, maxAge, data, script = CLIENT, cspExtra = "") {
  const nonce = btoa(String.fromCharCode(...crypto.getRandomValues(new Uint8Array(16))));
  const html = `<!doctype html>
<html lang="en" dir="ltr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="color-scheme" content="dark light">
<title>${esc(title)}</title>
<link rel="icon" type="image/png" href="/favicon.png">
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Outfit:wght@400;500;600&family=Tajawal:wght@400;500;700&display=swap">
<style nonce="${nonce}">${CSS}${WEB_CSS}${data && HEX_RE.test(String(data.accent || "")) ? ":root{--red2:" + data.accent + ";--glow1:color-mix(in srgb," + data.accent + " 42%,transparent);--glow2:color-mix(in srgb," + data.accent + " 24%,transparent)}" +
  "@media (prefers-color-scheme:light){:root{--glow1:color-mix(in srgb," + data.accent + " 16%,transparent);--glow2:color-mix(in srgb," + data.accent + " 9%,transparent)}}" : ""}</style>
</head>
<body>
<main class="wrap">${body}</main>
${data ? `<script type="application/json" id="data">${scriptJson(data)}</script>` : ""}
<script nonce="${nonce}">${script}</script>
</body>
</html>`;
  return new Response(html, {
    status,
    headers: {
      "Content-Type": "text/html; charset=utf-8",
      "Cache-Control": maxAge ? `public, max-age=${maxAge}` : "no-store",
      "Content-Security-Policy": `default-src 'none'; ${cspExtra}script-src 'nonce-${nonce}'; style-src 'nonce-${nonce}' https://fonts.googleapis.com; ` +
        "font-src https://fonts.gstatic.com; img-src 'self' data: https://static-cdn.jtvnw.net; base-uri 'none'; form-action 'none'; frame-ancestors 'none'",
      "X-Content-Type-Options": "nosniff",
      "Referrer-Policy": "no-referrer",
    },
  });
}

// Every text on the pages exists in English and Arabic; the script swaps them by the data-t keys.
const TEXT = {
  en: {
    commands: "Commands", count: "{n} commands", count1: "1 command", count2: "2 commands", count_few: "{n} commands", search: "Search commands", none: "No commands match your search.",
    empty: "This channel has no public commands yet.", copy: "Click a command to copy it.", copied: "Copied {c}",
    tp_all: "All", tp_pins: "Pinned", tp_link: "Links and codes", tp_stream: "About the stream", tp_you: "About you", tp_count: "Counters", tp_fun: "Fun", tp_chat: "Quick replies", tp_aria: "Show a group",
    g_builtin: "Built-in commands", g_games: "Mini games", bd_commands: "Links to this page with every command.", bd_title: "Shows the stream title. Moderators change it by writing a new title after it.", bd_game: "Shows the game. Moderators change it by writing a game name after it.", bd_app: "Says which app runs this chat bot.", bd_addcom: "Moderators add a new command from chat.", bd_editcom: "Moderators change a command's reply from chat.", bd_delcom: "Moderators delete a command from chat.", gd_letters_start: "Starts a Letters round: be the first to write a word from the category that starts with the given letter.", gd_letters_approve: "Moderators accept a word the bot didn't know, and that viewer wins the round.", gd_scramble_start: "Starts a word scramble: the first to write the word in the right order wins.", gd_shared_wins: "Shows how many rounds you've won.", gd_shared_top: "Sends the link to the games leaderboard.", gd_emoji_start: "Starts «ايموجي»: guess the word from the emojis; the first right answer wins.", gd_reverse_start: "Starts «عكس»: a word written backwards; the first to write it the right way wins.", gd_math_start: "Starts «احسب»: a quick sum; the first right answer wins.", gd_ladder_start: "Starts «سلم»: the fastest to write a few words starting with a letter wins.", gd_trivia_start: "Starts «سؤال»: an easy question; the first viewer to write the right answer wins.", gd_riddle_start: "Starts «لغز»: an easy riddle; the first viewer to write the answer wins.", gd_translate_start: "Starts «ترجم»: a word to translate; the first viewer to write it in the other language wins.", gd_opposite_start: "Starts «ضد»: a word; the first viewer to write its opposite wins.", gd_oddone_start: "Starts «الدخيل»: 4 words; the first viewer to write the one that doesn't belong wins.", gd_capitals_start: "Starts «عواصم»: a country or a capital; the first viewer to write the other one wins.", gd_shared_random: "Starts a round of a random game.", gd_shared_list: "Lists the commands of the games that are on.", bi_who: "Built in to FQPN's Chat Bot · {w} can use it", g_everyone: "Everyone", g_subscriber: "Subscribers", g_vip: "VIPs", g_moderator: "Moderators", g_broadcaster: "Broadcaster",
    updated: "Updated {t}", made: "Made with FQPN's Chat Bot", lang: "العربية",
    home_t: "Public command lists", home_d: "Streamers who use FQPN's Chat Bot can share their chat commands here. Open a link like {u} to see a channel's list.",
    miss_t: "No list here", miss_d: "There is no public command list for {c}. The streamer can switch it on in FQPN's Chat Bot, on the Commands page.",
    lb_tab: "Games leaderboard", lb_all: "All games", lb_p_all: "All time", lb_p_week: "This week", lb_p_month: "This month", wins: "{n} wins", win1: "1 win", lb_empty: "No wins yet.",
    players1: "1 player", players2: "2 players", players_few: "{n} players", players: "{n} players",
    f_tab: "First", f_now: "Streak now", f_hint: "Type «first» when the stream starts to take it!", f_peak: "Longest streak", f_count: "Most firsts",
    f_empty: "Nobody has been first yet.", f_s1: "1 stream", f_s2: "2 streams", f_s_few: "{n} streams", f_s: "{n} streams",
    f_c1: "first once", f_c2: "first 2 times", f_c_few: "first {n} times", f_c: "first {n} times", f_row: "{s} in a row",
    ed_t: "Edit commands", ed_gone_t: "This editor link has ended", ed_gone_d: "It expired, was cancelled, or a new one replaced it. Ask the streamer for a new link and password.",
    ed_in_t: "Sign in to edit", ed_in_d: "The streamer gave you this link and a password. Your name is shown to the streamer next to each change.",
    ed_name: "Your name", ed_pw: "Password", ed_go: "Open the editor", ed_wrong: "Wrong password. {n} tries left.", ed_locked: "Too many wrong passwords: this link is locked. Ask the streamer for a new one.",
    ed_need_name: "Write your name.", ed_net: "The website can't be reached. Try again.",
    ed_left_h: "Link ends in {h} h {m} min", ed_left_m: "Link ends in {m} min", ed_forever: "No end date: works until the streamer cancels it",
    ed_how: "Your changes go to the streamer's app, which checks them and applies them within seconds while it runs (or as soon as it opens).",
    ed_add: "Add command", ed_add_t: "New command", ed_edit_t: "Edit {n}", ed_cmd: "Command", ed_resp: "Reply", ed_who: "Who can use it", ed_cd: "Wait between uses (seconds)",
    ed_al: "Extra names (separate with commas)", ed_on: "Switched on", ed_save: "Send the change", ed_cancel: "Cancel", ed_edit: "Edit", ed_del: "Delete",
    ed_del_q: "Delete {n}?", ed_sent: "Sent: the app applies it in a few seconds", ed_cd_s: "{n} s", ed_offl: "off", ed_locked_cmd: "change it in the app",
    ed_empty: "No commands yet. Add the first one.", ed_recent: "Your changes", ed_no_recent: "Nothing changed yet.",
    ed_st_wait: "waiting for the app", ed_st_ok: "applied", ed_st_bad: "refused", ed_op_set: "saved", ed_op_del: "deleted",
    miss_d0: "This page doesn't exist.",
    // the home page (download)
    h_title: "Twitch moderation chat bot", h_lead: "Commands, timers, greetings, replies to Twitch events, chat moderation and mini games, all set up in an app in English and Arabic. Free.",
    dl: "Download for Windows", dl_users: "streamers use it", dl_meta: "Version {v} · {d} · {s} MB", dl_down: "Get the newest version from GitHub", dl_req: "Windows 10 or 11 · installs for your user, no administrator needed",
    sm_t: "Simple from the first click", sm_dash: "Dashboard", sm_cmds: "Commands", sm_ev: "Events", sm_ov: "Overlays", sm_games: "Mini games", sm_new: "+ New", sm_c_cmds: "Commands", sm_c_bot: "Bot", sm_online: "Online", sm_c_chat: "Chatters today", sm_counters: "Counters", sm_k1: "Deaths", sm_k2: "Wins", sm_k3: "Clutches", sm_k4: "Fails", sm_r1: "Join the Discord!", sm_r2: "Live for 2h 14m", sm_r3: "فقبن was first today 🥇", sm_r4: "All my links: fqpnbot.com/fqpn_", sm_e1: "Follow", sm_e1r: "Thanks for the follow @sara!", sm_e2: "Sub", sm_e2r: "Welcome to the club @ali 💜", sm_e3: "Raid", sm_e3r: "Welcome raiders! 🎉", sm_e4: "Bits", sm_e4r: "Thanks for the 100 bits @nora! ✨", sm_wins: "{n} wins", sm_wins_few: "{n} wins", sm_btn: "Open {n}",
    ck_free: "Free forever", ck_local: "100% local", ck_noacc: "No account required", ck_lang: "Arabic & English", ck_upd: "Auto updates",
    f_t: "What the app does", f_sum: "{n} features, all free. What's new in {v} is marked New.", f_new: "New",
    g1_t: "Replies in chat", g1_d: "The bot answers for you, in your own words.",
    g2_t: "A clean chat", g2_d: "Less work for your mods.",
    g3_t: "Fun for viewers", g3_d: "Things that get chat talking.",
    g4_t: "On stream", g4_d: "Control it while you play.",
    g5_t: "Getting started", g5_d: "Ready in minutes.",
    g6_t: "Sharing", g6_d: "For your viewers and your team.",
    f16_t: "Overlays", f16_d: "One link for OBS: your counters and First in chat with their picture. «Who's first today?» leaves by itself when the time is up. Drag and resize them on a preview, and OBS follows right away.",
    f17_t: "Chat box", f17_d: "Your chat on stream with its own link: 6 styles, 12 fonts, a box or one sideways line, real Twitch badges, and 7TV, BTTV and FFZ emotes. Viewers pick their name color with !color.",
    f1_t: "Commands", f1_d: "Other names, user levels, cooldowns, {n} variables like $(user), $(watchtime) and $(weather\u00a0city), and counters (deaths, wins…) you change in one click.", f1_go: "See all variables",
    f2_t: "Timers", f2_d: "Messages on a schedule while you're live, like a reminder to follow or to join your Discord.",
    f3_t: "Twitch events", f3_d: "Replies for follows, subs, gift subs, raids, hype trains, Bits, watch streaks and donations, with running totals. Replies tag the viewer (@name), and the bot answers the Falkorie bot's levels and streaks. Ready in Arabic, with a welcome for first-time chatters and a follow anniversary.",
    f4_t: "Greetings", f4_d: "A hello for the people you choose, once per stream, in your own words.",
    f5_t: "Blocklist", f5_d: "People the bot ignores: their commands get no answer.",
    f6_t: "Moderation", f6_d: "Filters for bad words in Arabic and English, links, caps, emotes, symbols and spam, and a log of what was done.",
    f7_t: "Mini games", f7_d: "Twelve games, like «\u2068حروف\u2069», «\u2068سؤال\u2069» (easy, medium or hard questions), «\u2068الدخيل\u2069», «\u2068ترجم\u2069» and «\u2068عواصم\u2069», with «\u2068لعبه؟\u2069» for a random one, «\u2068العاب؟\u2069» for the list, and weekly, monthly and all-time leaderboards. You can fix anyone's wins.",
    f8_t: "Test chat", f8_d: "Try every command, game and event reply as any viewer, without Twitch. With ready-made recipes.",
    f9_t: "Giveaways", f9_d: "Draw an active chatter, let viewers join with a keyword, or guess a number. Subscriber luck and rerolls.",
    f10_t: "Public command list", f10_d: "One link to a page with all your commands, an example of what each says, the games leaderboard and the longest First in chat streaks, under your Twitch banner.",
    f18_t: "Twitch panel", f18_d: "A leaderboard right under your stream: watch time, messages, mini games and First in chat, this week, this month and all time. Bring your WizeBot numbers once and they continue.",
    f11_t: "Editor link", f11_d: "Let someone you trust edit your commands from the website, with a link and a one-time password.",
    f12_t: "English and Arabic", f12_d: "The whole app in both languages, right to left in Arabic, in dark and light.",
    f13_t: "Import from Nightbot or StreamElements", f13_d: "Bring your commands and timers over in one click: sign in with Nightbot, paste your StreamElements key, or just type the channel. You choose what comes in, and one click undoes it all.",
    f14_t: "Voice commands", f14_d: "Hold a key and say it, in Arabic, English or both: \"timeout FQPN 10 minutes\", «\u2068ابدأ حروف\u2069», \"say GG exclamation mark\". Runs on your PC, only while you hold the key, and «\u2068كنسل\u2069» or \"cancel\" takes it back.",
    beta: "Beta",
    v_title: "Variables", v_lead: "Put these in any command reply. The bot swaps each one for the real value when someone uses the command.", v_count: "{n} variables",
    v_try: "Try it", v_note: "Sample values, not real data. A variable it doesn't know stays as you typed it.", v_search: "Search variables (follow, weather, طقس…)", v_copy: "Click a variable to copy it.",
    v_none: "No variable matches your search.", v_ex: "Example", v_chat: "In chat", v_new: "New", v_event: "Only in event replies", v_home: "Home",
    v_try_ex: "Welcome $(user)! We've been live for $(uptime). $(weather Riyadh)",
    vg_viewer: "Viewer", vg_stream: "Stream", vg_followers: "Followers", vg_first: "First in chat", vg_stats: "Watch time & messages", vg_world: "World", vg_event: "Event replies", vg_adv: "Advanced",
    v_cta_t: "{n} variables for your commands", v_cta_d: "See what each one does, with an example, and try your own reply before you save it.", v_cta_go: "See all variables",
    f15_t: "Hotkeys", f15_d: "One key, even in the middle of a game: +1 to your deaths counter, send !discord, start a mini game. Combos like Ctrl + Shift + F5 or Mouse 4 + Q work too.",
    lab_t: "Labs", lab_s: "New features you can try before they're finished. Switch them on in the app, under Settings → Labs. They can change, or be removed in a future update.",
    lab_v1: "Works in Arabic and English", lab_v2: "Runs on your PC: your voice never leaves it", lab_v3: "Free speech engine, about 200 MB, downloaded the first time",
    lab_how: "How to try it", lab_s1: "Update to the newest version", lab_s2: "Open Settings → Labs", lab_s3: "Switch on Voice commands or Game Radar",
    lab_gr_t: "Game Radar", lab_gr_d: "The app sees which game you open. $(gameinfo) tells chat what you're playing, and your Twitch category can follow the game.",
    lab_g1: "Knows 84 games, plus Steam, Epic, Battle.net, EA, Ubisoft, Xbox and more", lab_g2: "Twitch category: off, ask me, or automatic", lab_g3: "Write a description once: the other language is translated",
    lab_gst: "Status: in testing since 1.20.0",
    lab_st: "Status: in testing since 1.17.0", lab_soon: "More soon", lab_soon_d: "New beta features show up here and in the app first.",
    s_t: "Install in a minute",
    s1: "Download the installer above.",
    s2: "Run it. If Windows shows “Windows protected your PC”, click More info, then Run anyway.",
    s3: "Open FQPN's Chat Bot and connect Twitch: enter the short code on Twitch and click Authorize.",
    s4: "Done. The app updates itself when a new version comes out, and your settings always stay.",
    w_t: "Why does Windows warn me?", w_d: "The installer isn't digitally signed yet: an application for free code signing is waiting. The app is open source, and every installer is built on GitHub from the public code.",
    q_t: "Questions",
    q1: "Is it free?", a1: "Yes. It's free and open source (MIT license).",
    q2: "Does the bot work when my PC is off?", a2: "No. It runs on your PC, so it's in your chat while the app is open. It can start with Windows and wait in the tray.",
    q3: "Is my Twitch login safe?", a3: "Your login stays on your PC, in %APPDATA%\\TwitchChatBot. It is never uploaded.",
    q4: "What does the app send?", a4: "Once a day, your Twitch channel name and the app version, so the developers know who uses it. Never your replies, chat, viewers, settings or passwords. For the public command list (on from the start, you can switch it off), the names of your commands and who can use them. And whatever you send from the Support page, when you press Send.",
    q5: "Windows says “An Application Control policy has blocked this file”.", a5: "That's Smart App Control, which blocks programs that aren't signed yet. You can turn it off in Windows Security > App & browser control, or wait until the installer is signed.",
    q6: "How do I update?", a6: "The app finds new versions by itself and offers Restart and update. You can also run the newest installer from this page: it updates in place.",
    l_t: "Public command lists",
    c_t: "How it's different", c_lead: "Compared with Nightbot, StreamElements and WizeBot, which run on their companies' servers.",
    c_us: "FQPN's Chat Bot", c_yes: "Yes", c_no: "No",
    c1: "Where it runs", c1a: "On your PC", c1b: "On their servers",
    c2: "Runs 100% locally", c2a: "yes", c2b: "no",
    c10: "No account required", c10a: "yes", c10b: "no",
    c11: "No subscription", c11a: "yes", c11b: "yes", c11b2: "Paid extras",
    c5: "Free", c5a: "yes", c5b: "yes",
    c7: "Talks as you or your own bot", c7a: "yes", c7b: "no",
    c8: "Chat moderation (filters, blocklist)", c8a: "yes", c8b: "yes",
    c9: "Replies in chat to Twitch events (follows, subs, gift subs, raids, bits)", c9a: "yes", c9b: "yes", c9b0: "no",
    c6: "Works while your PC is off", c6a: "no", c6b: "yes",
    c_note: "Those bots stay in your chat when your PC is off; FQPN's Chat Bot runs while the app is open, which is usually the PC you stream from. By default they talk as their own bot account; some offer a custom bot name. Nightbot, StreamElements and WizeBot belong to their owners, and how they work can change.",
    by: "Made by",
  },
  ar: {
    commands: "الأوامر", count: "{n} أمر", count1: "أمر واحد", count2: "أمران", count_few: "{n} أوامر", search: "ابحث في الأوامر", none: "لا توجد أوامر تطابق بحثك.",
    empty: "لا توجد أوامر عامة لهذه القناة بعد.", copy: "اضغط على أمر لنسخه.", copied: "تم نسخ {c}",
    tp_all: "الكل", tp_pins: "مثبتة", tp_link: "روابط وأكواد", tp_stream: "عن البث", tp_you: "عنك", tp_count: "العدادات", tp_fun: "تسلية", tp_chat: "ردود سريعة", tp_aria: "اعرض مجموعة",
    g_builtin: "الأوامر المدمجة", g_games: "الألعاب", bd_commands: "رابط لهذه الصفحة بكل الأوامر.", bd_title: "يعرض عنوان البث. يغيّره المشرفون بكتابة عنوان جديد بعده.", bd_game: "يعرض اللعبة. يغيّرها المشرفون بكتابة اسم لعبة بعده.", bd_app: "يقول أي برنامج يشغّل هذا البوت.", bd_addcom: "يضيف المشرفون أمرًا جديدًا من الدردشة.", bd_editcom: "يغيّر المشرفون رد أمر من الدردشة.", bd_delcom: "يحذف المشرفون أمرًا من الدردشة.", gd_letters_start: "يبدأ جولة «حروف»: أول من يكتب كلمة من الفئة تبدأ بالحرف المعروض يفوز.", gd_letters_approve: "يقبل المشرفون كلمة لم يعرفها البوت، ويفوز ذلك المشاهد بالجولة.", gd_scramble_start: "يبدأ لعبة «رتّب»: أول من يكتب الكلمة بالترتيب الصحيح يفوز.", gd_shared_wins: "يعرض كم جولة فزت بها.", gd_shared_top: "يرسل رابط لوحة أوائل الألعاب.", gd_emoji_start: "يبدأ «ايموجي»: خمّن الكلمة من الإيموجي؛ أول جواب صحيح يفوز.", gd_reverse_start: "يبدأ «عكس»: كلمة مكتوبة بالعكس؛ أول من يكتبها صح يفوز.", gd_math_start: "يبدأ «احسب»: عملية حسابية سريعة؛ أول جواب صحيح يفوز.", gd_ladder_start: "يبدأ «سلم»: أسرع من يكتب عدة كلمات تبدأ بحرف يفوز.", gd_trivia_start: "يبدأ «سؤال»: سؤال سهل؛ أول مشاهد يكتب الجواب الصحيح يفوز.", gd_riddle_start: "يبدأ «لغز»: لغز سهل؛ أول مشاهد يكتب الجواب يفوز.", gd_translate_start: "يبدأ «ترجم»: كلمة للترجمة؛ أول مشاهد يكتبها باللغة الأخرى يفوز.", gd_opposite_start: "يبدأ «ضد»: كلمة؛ أول مشاهد يكتب ضدها يفوز.", gd_oddone_start: "يبدأ «الدخيل»: 4 كلمات؛ أول مشاهد يكتب الكلمة اللي ما تنتمي للباقي يفوز.", gd_capitals_start: "يبدأ «عواصم»: دولة أو عاصمة؛ أول مشاهد يكتب الثانية يفوز.", gd_shared_random: "يبدأ جولة من لعبة عشوائية.", gd_shared_list: "يعرض أوامر الألعاب المفعّلة.", bi_who: "مدمج في FQPN's Chat Bot · يستخدمه: {w}", g_everyone: "الجميع", g_subscriber: "المشتركون", g_vip: "VIP", g_moderator: "المشرفون", g_broadcaster: "صاحب القناة",
    updated: "آخر تحديث {t}", made: "صُنعت باستخدام FQPN's Chat Bot", lang: "English",
    home_t: "قوائم الأوامر العامة", home_d: "يمكن لصنّاع المحتوى الذين يستخدمون FQPN's Chat Bot مشاركة أوامر الشات هنا. افتح رابطًا مثل {u} لرؤية قائمة القناة.",
    miss_t: "لا توجد قائمة هنا", miss_d: "لا توجد قائمة أوامر عامة لـ {c}. يمكن لصاحب القناة تفعيلها في FQPN's Chat Bot من صفحة الأوامر.",
    lb_tab: "لوحة صدارة الألعاب", lb_all: "كل الألعاب", lb_p_all: "من البداية", lb_p_week: "هالأسبوع", lb_p_month: "هالشهر", wins: "{n} فوز", win1: "فوز واحد", lb_empty: "لا توجد انتصارات بعد.",
    players1: "لاعب واحد", players2: "لاعبان", players_few: "{n} لاعبين", players: "{n} لاعبًا",
    f_tab: "أول", f_now: "الستريك الحين", f_hint: "اكتب «اول» أول ما يبدأ البث وخذها منه!", f_peak: "أطول ستريك", f_count: "أكثر أول",
    f_empty: "ما أحد كان أول للحين.", f_s1: "بث", f_s2: "بثين", f_s_few: "{n} بثوث", f_s: "{n} بث",
    f_c1: "أول مرة وحدة", f_c2: "أول مرتين", f_c_few: "أول {n} مرات", f_c: "أول {n} مرة", f_row: "{s} ورا بعض",
    ed_t: "تعديل الأوامر", ed_gone_t: "انتهى رابط التعديل هذا", ed_gone_d: "انتهت مدته، أو أُلغي، أو استُبدل برابط جديد. اطلب من صاحب القناة رابطًا وكلمة مرور جديدين.",
    ed_in_t: "سجّل الدخول للتعديل", ed_in_d: "أعطاك صاحب القناة هذا الرابط وكلمة مرور. يظهر اسمك لصاحب القناة بجانب كل تعديل.",
    ed_name: "اسمك", ed_pw: "كلمة المرور", ed_go: "افتح المحرّر", ed_wrong: "كلمة مرور خاطئة. بقيت {n} محاولات.", ed_locked: "كلمات مرور خاطئة كثيرة: هذا الرابط مقفل. اطلب رابطًا جديدًا من صاحب القناة.",
    ed_need_name: "اكتب اسمك.", ed_net: "لا يمكن الوصول إلى الموقع. حاول مرة أخرى.",
    ed_left_h: "ينتهي الرابط بعد {h} س {m} د", ed_left_m: "ينتهي الرابط بعد {m} د", ed_forever: "بدون تاريخ انتهاء: يشتغل لين يلغيه الستريمر",
    ed_how: "تعديلاتك تذهب إلى تطبيق صاحب القناة، الذي يتحقق منها ويطبّقها خلال ثوانٍ ما دام يعمل (أو حالما يُفتح).",
    ed_add: "إضافة أمر", ed_add_t: "أمر جديد", ed_edit_t: "تعديل {n}", ed_cmd: "الأمر", ed_resp: "الرد", ed_who: "من يستطيع استخدامه", ed_cd: "الانتظار بين الاستخدامات (ثوانٍ)",
    ed_al: "أسماء إضافية (افصل بينها بفواصل)", ed_on: "مفعّل", ed_save: "أرسل التعديل", ed_cancel: "إلغاء", ed_edit: "تعديل", ed_del: "حذف",
    ed_del_q: "حذف {n}؟", ed_sent: "أُرسل: يطبّقه التطبيق خلال ثوانٍ", ed_cd_s: "{n} ث", ed_offl: "متوقف", ed_locked_cmd: "يُعدَّل من التطبيق",
    ed_empty: "لا توجد أوامر بعد. أضف أول أمر.", ed_recent: "تعديلاتك", ed_no_recent: "لم يتغير شيء بعد.",
    ed_st_wait: "بانتظار التطبيق", ed_st_ok: "طُبّق", ed_st_bad: "رُفض", ed_op_set: "حُفظ", ed_op_del: "حُذف",
    miss_d0: "هذه الصفحة غير موجودة.",
    h_title: "بوت شات وإشراف لتويتش", h_lead: "أوامر ومؤقتات وترحيب وردود على أحداث تويتش وإشراف على الشات وألعاب، كلها تُضبط من تطبيق بالعربي والإنجليزي. مجاني.",
    dl: "تحميل لويندوز", dl_users: "ستريمر يستخدمونه", dl_meta: "الإصدار {v} · {d} · {s} ميغابايت", dl_down: "احصل على أحدث إصدار من GitHub", dl_req: "ويندوز 10 أو 11 · يُثبَّت لحسابك فقط، بدون صلاحيات المسؤول",
    sm_t: "سهل من أول ضغطة", sm_dash: "الرئيسية", sm_cmds: "الأوامر", sm_ev: "الأحداث", sm_ov: "الأوفرلاي", sm_games: "الألعاب", sm_new: "+ جديد", sm_c_cmds: "الأوامر", sm_c_bot: "البوت", sm_online: "شغّال", sm_c_chat: "كتبوا اليوم", sm_counters: "العدادات", sm_k1: "الموتات", sm_k2: "الفوز", sm_k3: "الكلتشات", sm_k4: "الفشل", sm_r1: "ادخلوا الديسكورد!", sm_r2: "صار لنا لايف ساعتين و14 دقيقة", sm_r3: "فقبن أول واحد اليوم 🥇", sm_r4: "كل روابطي: \u2066fqpnbot.com/fqpn_\u2069", sm_e1: "متابعة", sm_e1r: "شكرا عالفولو @sara!", sm_e2: "اشتراك", sm_e2r: "حياك في النادي @ali 💜", sm_e3: "ريد", sm_e3r: "حيّ الله الريد! 🎉", sm_e4: "بتس", sm_e4r: "شكرا على الـ100 بتس @nora! ✨", sm_wins: "{n} فوز", sm_wins_few: "{n} فوزات", sm_btn: "افتح {n}",
    ck_free: "مجاني للأبد", ck_local: "يشتغل على جهازك 100%", ck_noacc: "بدون إنشاء حساب", ck_lang: "عربي وإنجليزي", ck_upd: "تحديثات تلقائية",
    f_t: "ماذا يفعل التطبيق", f_sum: "{n} ميزة، كلها مجانية. الجديد في {v} عليه علامة «جديد».", f_new: "جديد",
    g1_t: "ردود في الشات", g1_d: "البوت يرد عنك، بكلماتك أنت.",
    g2_t: "شات نظيف", g2_d: "شغل أقل على المشرفين.",
    g3_t: "متعة للمشاهدين", g3_d: "أشياء تخلّي الشات يتكلم.",
    g4_t: "على البث", g4_d: "تحكّم وأنت تلعب.",
    g5_t: "البداية", g5_d: "جاهز في دقائق.",
    g6_t: "المشاركة", g6_d: "لمشاهديك وفريقك.",
    f16_t: "الأوفرلاي", f16_d: "رابط واحد لـ OBS: عداداتك و«أول واحد في الشات» بصورته. «مين أول واحد اليوم؟» يختفي لحاله لما يخلص الوقت. اسحبها وكبّرها على المعاينة، و\u2066OBS\u2069 يتبعك فورًا.",
    f17_t: "الشات بوكس", f17_d: "شاتك على البث برابط خاص فيه: 6 ستايلات و12 خط، صندوق أو سطر واحد يمشي، شارات تويتش الحقيقية، وإيموجيات \u20667TV\u2069 و\u2066BTTV\u2069 و\u2066FFZ\u2069. والمشاهد يختار لون اسمه بـ \u2066!color\u2069.",
    f1_t: "الأوامر", f1_d: "أسماء بديلة ومستويات للمستخدمين وفترات انتظار، و{n} متغيرًا مثل \u2066$\u2060(user)\u2069 و\u2066$\u2060(watchtime)\u2069 و\u2066$\u2060(weather\u00a0city)\u2069، وعدادات (الموتات، الانتصارات…) تعدّلها بضغطة.", f1_go: "شوف كل المتغيرات",
    f2_t: "المؤقتات", f2_d: "رسائل بجدول زمني أثناء البث، مثل تذكير بالمتابعة أو بالانضمام للديسكورد.",
    f3_t: "أحداث تويتش", f3_d: "ردود على المتابعة والاشتراكات والإهداءات والغارات وقطار الحماس والـ Bits وسلاسل المشاهدة والتبرعات، مع المجموع. الردود تمنشن المشاهد (\u2066@name\u2069)، والبوت يرد على مستويات وسلاسل بوت Falkorie. جاهزة بالعربي، مع ترحيب للي يكتبون أول مرة وذكرى المتابعة.",
    f4_t: "التحيات", f4_d: "ترحيب بمن تختارهم، مرة في كل بث، بكلماتك.",
    f5_t: "قائمة الحظر", f5_d: "أشخاص يتجاهلهم البوت: لا رد على أوامرهم.",
    f6_t: "الإشراف", f6_d: "فلاتر للكلمات السيئة بالعربية والإنجليزية والروابط والأحرف الكبيرة والإيموجي والرموز والسبام، وسجل لما حدث.",
    f7_t: "الألعاب", f7_d: "اثنتا عشرة لعبة مثل «حروف» و«سؤال» (أسئلة سهلة أو متوسطة أو صعبة) و«الدخيل» و«ترجم» و«عواصم»، و«لعبه؟» للعبة عشوائية، و«العاب؟» لقائمتها، مع لوحات الأوائل للأسبوع والشهر ومن البداية. وتقدر تعدّل فوز أي أحد.",
    f8_t: "تجربة الدردشة", f8_d: "جرّب كل أمر ولعبة ورد حدث كأي مشاهد، بدون تويتش. مع وصفات أوامر جاهزة.",
    f9_t: "السحوبات", f9_d: "اسحب أحد المتفاعلين، أو دع المشاهدين يشاركون بكلمة، أو يخمّنون رقمًا. حظ للمشتركين وإعادة السحب.",
    f10_t: "قائمة الأوامر العامة", f10_d: "رابط واحد لصفحة فيها كل أوامرك، ومثال على ما يقوله كل أمر، ولوحة أوائل الألعاب وأطول سلاسل «أول واحد في الشات»، تحت بانر تويتش حقك.",
    f18_t: "بانل تويتش", f18_d: "ترتيب مشاهدينك تحت البث مباشرة: وقت المشاهدة والرسايل والألعاب و«أول واحد»، لهالأسبوع وهالشهر ومن أول. جيب أرقامك من \u2066WizeBot\u2069 مرة وحدة وتكمل.",
    f11_t: "رابط التعديل", f11_d: "اسمح لشخص تثق به بتعديل أوامرك من الموقع، برابط وكلمة مرور لمرة واحدة.",
    f12_t: "العربية والإنجليزية", f12_d: "التطبيق كله باللغتين، من اليمين لليسار بالعربية، بالوضع الداكن والفاتح.",
    f13_t: "استيراد من نايت بوت أو StreamElements", f13_d: "انقل أوامرك ومؤقتاتك بضغطة: سجّل دخول بنايت بوت، أو الصق مفتاح StreamElements، أو اكتب اسم القناة بس. أنت تختار وش ينضاف، وضغطة وحدة تتراجع عن كل شي.",
    f14_t: "أوامر الصوت", f14_d: "اضغط زر وقلها، بالعربي أو الإنجليزي أو خلط: «تايم اوت فقبن عشر دقايق»، «ابدأ حروف»، «قول هلا والله تعجب». يشتغل على جهازك، بس وأنت ضاغط الزر، و«كنسل» يتراجع عنه.",
    beta: "تجريبي",
    v_title: "المتغيرات", v_lead: "حطها في رد أي أمر. البوت يبدّل كل وحدة بالقيمة الحقيقية لما أحد يستخدم الأمر.", v_count: "{n} متغير",
    v_try: "جرّبها", v_note: "قيم للتجربة، مو بيانات حقيقية. المتغير اللي ما يعرفه يبقى مثل ما كتبته.", v_search: "دوّر على متغير (طقس، follow، weather…)", v_copy: "اضغط على المتغير عشان تنسخه.",
    v_none: "ما فيه متغير يطابق بحثك.", v_ex: "مثال", v_chat: "في الشات", v_new: "جديد", v_event: "في ردود الأحداث بس", v_home: "الرئيسية",
    v_try_ex: "هلا $(user)! صار لنا $(uptime) على البث. $(weather الرياض)",
    vg_viewer: "المشاهد", vg_stream: "البث", vg_followers: "المتابعين", vg_first: "أول واحد في الشات", vg_stats: "وقت المشاهدة والرسايل", vg_world: "العالم", vg_event: "ردود الأحداث", vg_adv: "متقدم",
    v_cta_t: "{n} متغير لأوامرك", v_cta_d: "شوف وش تسوي كل وحدة مع مثال، وجرّب ردك قبل ما تحفظه.", v_cta_go: "شوف كل المتغيرات",
    f15_t: "اختصارات الكيبورد", f15_d: "زر واحد، حتى وأنت في نص اللعبة: +1 لعداد الموتات، يرسل !discord، يبدأ لعبة. وتقدر تسوي كومبو مثل \u2066Ctrl + Shift + F5\u2069 أو \u2066Mouse 4 + Q\u2069.",
    lab_t: "المختبر", lab_s: "ميزات جديدة تقدر تجربها قبل ما تكتمل. شغّلها من التطبيق، في الإعدادات ← المختبر. ممكن تتغير، أو تنشال في تحديث جاي.",
    lab_v1: "يفهم عربي وإنجليزي", lab_v2: "يشتغل على جهازك: صوتك ما يطلع منه", lab_v3: "محرك كلام مجاني، حوالي 200 ميقا، ينزل أول مرة",
    lab_how: "كيف تجربه", lab_s1: "حدّث لآخر إصدار", lab_s2: "افتح الإعدادات ← المختبر", lab_s3: "شغّل الأوامر الصوتية أو رادار اللعبة",
    lab_gr_t: "رادار اللعبة", lab_gr_d: "البرنامج يعرف وش اللعبة اللي تفتحها. ⁦$(gameinfo)⁩ يقول للشات وش تلعب، وتصنيف تويتش يقدر يمشي مع اللعبة.",
    lab_g1: "يعرف 84 لعبة، وألعاب ستيم وإيبك وباتل نت وEA ويوبيسوفت وإكس بوكس وغيرها", lab_g2: "تصنيف تويتش: لا، اسألني، أو تلقائي", lab_g3: "تكتب الوصف مرة وحدة: يترجم للغة الثانية",
    lab_gst: "الحالة: تحت التجربة من 1.20.0",
    lab_st: "الحالة: تحت التجربة من 1.17.0", lab_soon: "قريب أكثر", lab_soon_d: "الميزات التجريبية الجديدة تطلع هنا وفي التطبيق أول.",
    s_t: "التثبيت في دقيقة",
    s1: "حمّل المثبّت من الأعلى.",
    s2: "شغّله. إذا ظهرت رسالة «Windows protected your PC» فاضغط More info ثم Run anyway.",
    s3: "افتح FQPN's Chat Bot واربط تويتش: اكتب الرمز القصير في تويتش واضغط Authorize.",
    s4: "انتهيت. التطبيق يحدّث نفسه عند صدور إصدار جديد، وإعداداتك تبقى دائمًا.",
    w_t: "لماذا يحذّرني ويندوز؟", w_d: "المثبّت غير موقّع رقميًا بعد: طلب التوقيع المجاني قيد الانتظار. التطبيق مفتوح المصدر، وكل مثبّت يُبنى على GitHub من الكود العام.",
    q_t: "أسئلة",
    q1: "هل هو مجاني؟", a1: "نعم. مجاني ومفتوح المصدر (رخصة MIT).",
    q2: "هل يعمل البوت وجهازي مطفأ؟", a2: "لا. يعمل على جهازك، فيكون في الشات ما دام التطبيق مفتوحًا. يمكن أن يبدأ مع ويندوز وينتظر في شريط المهام.",
    q3: "هل تسجيل دخولي في تويتش آمن؟", a3: "تسجيل دخولك يبقى على جهازك في \u2066%APPDATA%\\TwitchChatBot\u2069 ولا يُرفع أبدًا.",
    q4: "ماذا يرسل التطبيق؟", a4: "مرة في اليوم: اسم قناتك في تويتش ورقم إصدار التطبيق، ليعرف المطوّرون من يستخدمه. أبدًا ليس ردود أوامرك أو الشات أو المشاهدين أو الإعدادات أو كلمات المرور. ولقائمة الأوامر العامة (مفعّلة من البداية ويمكنك إيقافها): أسماء أوامرك ومن يمكنه استخدامها. وما ترسله من صفحة الدعم عندما تضغط إرسال.",
    q5: "ويندوز يقول «An Application Control policy has blocked this file».", a5: "هذا Smart App Control، ويمنع البرامج غير الموقّعة بعد. يمكنك إيقافه من Windows Security > App & browser control، أو الانتظار حتى يُوقَّع المثبّت.",
    q6: "كيف أحدّث التطبيق؟", a6: "التطبيق يجد الإصدارات الجديدة بنفسه ويعرض «إعادة التشغيل والتحديث». ويمكنك أيضًا تشغيل أحدث مثبّت من هذه الصفحة: يحدّث التطبيق في مكانه.",
    l_t: "قوائم الأوامر العامة",
    c_t: "ما الذي يميّزه", c_lead: "مقارنة بـ Nightbot وStreamElements وWizeBot، وهي تعمل على خوادم شركاتها.",
    c_us: "FQPN's Chat Bot", c_yes: "نعم", c_no: "لا",
    c1: "أين يعمل", c1a: "على جهازك", c1b: "على خوادمهم",
    c2: "يعمل محليًا 100%", c2a: "yes", c2b: "no",
    c10: "بدون إنشاء حساب", c10a: "yes", c10b: "no",
    c11: "بدون اشتراك", c11a: "yes", c11b: "yes", c11b2: "مزايا مدفوعة",
    c5: "مجاني", c5a: "yes", c5b: "yes",
    c7: "يكتب باسمك أو باسم بوتك", c7a: "yes", c7b: "no",
    c8: "الإشراف على الشات (فلاتر، قائمة حظر)", c8a: "yes", c8b: "yes",
    c9: "يرد في الشات على أحداث تويتش (المتابعة، الاشتراكات، الهدايا، الغارات، البيتس)", c9a: "yes", c9b: "yes", c9b0: "no",
    c6: "يعمل وجهازك مطفأ", c6a: "no", c6b: "yes",
    c_note: "تلك البوتات تبقى في الشات وجهازك مطفأ، أما FQPN's Chat Bot فيعمل ما دام التطبيق مفتوحًا، وهو غالبًا الجهاز الذي تبث منه. وهي تكتب افتراضيًا باسم حسابها الخاص، وبعضها يتيح اسم بوت مخصصًا. Nightbot وStreamElements وWizeBot ملك لأصحابها، وطريقة عملها قد تتغير.",
    by: "من صنع",
  },
};

// 1.17.1: the home page's feature groups (card numbers = f<n>_t / f<n>_d), and the cards marked New (empty it, or change
// FEAT_NEW_IN, when the next version comes out). Group sizes 4, 2, 2, 3, 2, 4 keep every row full on a wide screen.
const FEAT_GROUPS = [[1, 2, 3, 4], [6, 5], [7, 9], [17, 16, 15], [13, 8], [10, 18, 11, 12]];
const FEAT_NEW = [17, 18, 3, 10, 16];
const FEAT_NEW_IN = "1.18";
const ICONS = {   // small line icons for the feature cards (inline SVG: nothing extra to load)
  f17: '<path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/><path d="M7 8h8M7 12h5"/>',
  f18: '<path d="M8 21V11H3v10zM15 21V5h-5v16zM21 21v-7h-5v7z"/>',
  f16: '<rect x="3" y="4" width="18" height="13" rx="2"/><path d="M8 21h8M12 17v4"/><rect x="6" y="7" width="5" height="3" rx="1"/>',
  f1: '<path d="M4 17l6-6-6-6M12 19h8"/>', f2: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
  f3: '<path d="M13 2L4 14h7l-1 8 9-12h-7z"/>',
  f4: '<path d="M21 12a8 8 0 0 1-11.6 7.1L4 20l1-4.6A8 8 0 1 1 21 12z"/>',
  f5: '<circle cx="12" cy="12" r="9"/><path d="M5.6 5.6l12.8 12.8"/>',
  f6: '<path d="M12 3l8 3v6c0 4.5-3.4 8.3-8 9-4.6-.7-8-4.5-8-9V6z"/><path d="M9 12l2 2 4-4"/>',
  f7: '<rect x="2.5" y="7" width="19" height="11" rx="5"/><path d="M7.5 10.5v4M5.5 12.5h4M15.5 11.5h.01M17.5 13.5h.01"/>',
  f8: '<path d="M4 5h16v11H9l-5 4z"/><path d="m10 8.5 4 2-4 2z"/>',
  f9: '<rect x="3.5" y="9" width="17" height="11.5" rx="1.5"/><path d="M2.5 9h19v-3h-19zM12 6v14.5"/><path d="M12 6c-1.5-3.5-5.5-3.5-5.5-1S10 6 12 6zM12 6c1.5-3.5 5.5-3.5 5.5-1S14 6 12 6z"/>',      // the same gift (with its bow) as the app's Giveaways
  f10: '<path d="M8 6h12M8 12h12M8 18h12M4 6h.01M4 12h.01M4 18h.01"/>',
  f11: '<path d="M10 14a5 5 0 0 0 7 0l3-3a5 5 0 0 0-7-7l-1 1"/><path d="M14 10a5 5 0 0 0-7 0l-3 3a5 5 0 0 0 7 7l1-1"/>',
  f12: '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c2.5 2.7 3.7 5.7 3.7 9s-1.2 6.3-3.7 9c-2.5-2.7-3.7-5.7-3.7-9S9.5 5.7 12 3z"/>',
  f13: '<path d="M12 3v12M7 10l5 5 5-5M5 21h14"/>',
  f14: '<rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5 11a7 7 0 0 0 14 0M12 18v3"/>',
  f15: '<rect x="2" y="6" width="20" height="12" rx="2"/><path d="M6 10h.01M10 10h.01M14 10h.01M18 10h.01M7 14h10"/>',
  lab: '<path d="M9 3h6M10 3v6L4.5 18.5A2 2 0 0 0 6.2 21.5h11.6a2 2 0 0 0 1.7-3L14 9V3"/><path d="M7 15h10"/>',
  radar: '<path d="M19.1 4.9A10 10 0 1 0 22 12"/><path d="M16.2 7.8A6 6 0 1 0 18 12"/><path d="M12 12l7-7"/><circle cx="12" cy="12" r="1.2" fill="currentColor"/><circle cx="15.5" cy="15" r="1" fill="currentColor"/>',
};
const T = (k) => esc(TEXT.en[k]);
const BOTS = ["Nightbot", "StreamElements", "WizeBot"];     // the comparison's columns (names only: nothing loaded from them)
function cell(v, key, us) {         // "yes" / "no" -> a mark and the word; anything else is a text
  const cls = us ? ' class="us"' : "";
  if (v === "yes" || v === "no") return `<td${cls}><span class="mk ${v}" aria-hidden="true">${v === "yes" ? "✓" : "✗"}</span> <span data-t="c_${v}">${T("c_" + v)}</span></td>`;
  return `<td${cls} data-t="${key}">${T(key)}</td>`;
}

// 1.14.0: how many channels use the app (the ones it has heard from, banned ones left out), next to the Download button
async function userCount(env) {
  try {
    await setup(env.DB);
    const r = await env.DB.prepare("SELECT COUNT(*) AS n FROM seen s WHERE NOT EXISTS (SELECT 1 FROM bans b WHERE b.user_id = s.user_id)").first();
    return Number((r && r.n) || 0);
  } catch (e) {
    return 0;
  }
}

function homeBody(origin, rel, users = 0) {
  const meta = rel ? `<p class="dlmeta" data-t="dl_meta" data-v="${esc(rel.version)}" data-d="${rel.date}" data-s="${(rel.size / 1048576).toFixed(1)}" dir="auto">${
    esc(TEXT.en.dl_meta.replace("{v}", rel.version).replace("{d}", new Date(rel.date * 1000).toISOString().slice(0, 10)).replace("{s}", (rel.size / 1048576).toFixed(1)))}</p>`
    : `<p class="dlmeta" data-t="dl_down">${T("dl_down")}</p>`;
  const icon = (k) => `<svg viewBox="0 0 24 24" aria-hidden="true">${ICONS[k]}</svg>`;
  // 1.17.1: the features in groups (every row full), the ones new in FEAT_NEW_IN marked New.
  const card = (n) => `<div class="feat${FEAT_NEW.includes(n) ? " isnew" : ""}">${icon("f" + n)}${FEAT_NEW.includes(n) ? `<span class="nb" data-t="f_new">${T("f_new")}</span>` : ""}<h3><span data-t="f${n}_t">${T("f" + n + "_t")}</span></h3>${n === 1 ? `<p data-t="f1_d" data-n="${VARS.length}">${esc(TEXT.en.f1_d.replace("{n}", VARS.length))}</p><a class="fl" href="/variables"><span data-t="f1_go">${T("f1_go")}</span> <span class="arr" aria-hidden="true">→</span></a>` : `<p data-t="f${n}_d">${T("f" + n + "_d")}</p>`}</div>`;
  const nFeat = FEAT_GROUPS.reduce((a, g) => a + g.length, 0);
  const feats = `<p class="fsum" data-t="f_sum" data-n="${nFeat}" data-v="${FEAT_NEW_IN}">${esc(TEXT.en.f_sum.replace("{n}", nFeat).replace("{v}", FEAT_NEW_IN))}</p>` + FEAT_GROUPS.map((g, i) =>
    `<div class="fg"><div class="fgh"><h3 data-t="g${i + 1}_t">${T("g" + (i + 1) + "_t")}</h3><span data-t="g${i + 1}_d">${T("g" + (i + 1) + "_d")}</span></div><div class="feats n${g.length}">${g.map(card).join("")}</div></div>`).join("");
  // 1.17.0: Labs: beta features (off in the app until switched on in Settings → Labs). Voice commands, and 1.20.0: Game Radar.
  const labs = `<section id="labs"><h2 class="lbhead">${icon("lab")}<span data-t="lab_t">${T("lab_t")}</span></h2><p class="lead small" data-t="lab_s">${T("lab_s")}</p>
<div class="lbgrid"><div class="lbcol"><div class="lbcard main"><div class="lbtop"><span class="lbic">${icon("f14")}</span><h3><span data-t="f14_t">${T("f14_t")}</span> <span class="beta" data-t="beta">${T("beta")}</span></h3></div>
<p data-t="f14_d">${T("f14_d")}</p><ul class="lbpts">${[1, 2, 3].map((n) => `<li data-t="lab_v${n}">${T("lab_v" + n)}</li>`).join("")}</ul><p class="lbst" data-t="lab_st">${T("lab_st")}</p></div>
<div class="lbcard main"><div class="lbtop"><span class="lbic">${icon("radar")}</span><h3><span data-t="lab_gr_t">${T("lab_gr_t")}</span> <span class="beta" data-t="beta">${T("beta")}</span></h3></div>
<p data-t="lab_gr_d">${T("lab_gr_d")}</p><ul class="lbpts">${[1, 2, 3].map((n) => `<li data-t="lab_g${n}">${T("lab_g" + n)}</li>`).join("")}</ul><p class="lbst" data-t="lab_gst">${T("lab_gst")}</p></div></div>
<div class="lbcard"><h3 data-t="lab_how">${T("lab_how")}</h3><ol class="lbsteps">${[1, 2, 3].map((n) => `<li><span class="num" aria-hidden="true">${n}</span><span data-t="lab_s${n}">${T("lab_s" + n)}</span></li>`).join("")}</ol>
<div class="lbsoon"><b data-t="lab_soon">${T("lab_soon")}</b><p data-t="lab_soon_d">${T("lab_soon_d")}</p></div></div></div></section>`;
  // 1.18.0: a simple drawing of the app that switches between its sections by itself (the squares switch it too)
  const tt = (k, extra = "") => `<span data-t="${k}"${extra}>${T(k)}</span>`;
  const sw = (on) => `<i class="smsw${on ? " on" : ""}"></i>`;
  const row = (a, b, on) => `<div class="smrow">${a}<span class="smtx">${b}</span>${on === null ? "" : sw(on)}</div>`;
  const panes = [
    ["sm_dash", "", `<div class="smtiles">${[["sm_c_cmds", "11"], ["sm_c_bot", `<span class="smdot"></span>${tt("sm_online")}`], ["sm_c_chat", "248"]].map(([k, v]) => `<div class="smtile"><small data-t="${k}">${T(k)}</small><b>${v}</b></div>`).join("")}</div>
<div class="smlbl" data-t="sm_counters">${T("sm_counters")}</div><div class="smctrs">${[["💀", 7], ["🏆", 12], ["🔥", 4], ["😂", 9]].map(([i, v], n) => `<div class="smctr"><span class="smci">${i}</span><small data-t="sm_k${n + 1}">${T("sm_k" + (n + 1))}</small><b>${v}</b><span class="smcb"><i>−</i><i>+</i></span></div>`).join("")}</div>`],
    ["sm_cmds", `<em data-t="sm_new">${T("sm_new")}</em>`, [["!discord", 1, true], ["!uptime", 2, true], ["!first", 3, false], ["!links", 4, true]].map(([c, n, on]) => row(`<code>${c}</code>`, tt("sm_r" + n), on)).join("")],
    ["sm_ev", "", [1, 2, 3, 4].map((n) => row(`<b class="smev" data-t="sm_e${n}">${T("sm_e" + n)}</b>`, tt(`sm_e${n}r`), true)).join("")],
    ["sm_ov", "", `<div class="smov"><div class="smpill">💀 DEATH <b>7</b></div><div class="smchat"><p dir="rtl"><b style="color:#ff6b6b">فقبن</b>: السلام عليكم 👋</p><p dir="ltr"><b style="color:#7cc4ff">sara_gg</b>: gg that clutch 🔥</p><p dir="rtl"><b style="color:#ffd36b">نوره</b>: صار لي سنة أتابعك 🎂</p><p dir="ltr"><b style="color:#c39bff">auk78</b>: !discord</p></div></div>`],
    ["sm_games", "", [["🥇", "1asoom", 26], ["🥈", "فقبن", 19], ["🥉", "auk78", 11], ["4", "نوره", 8]].map(([m, n, w]) => row(`<b class="smrk">${m}</b>`, `<bdi>${n}</bdi>`, null).replace("</div>", `<b class="smwn" data-t="${w % 100 >= 3 && w % 100 <= 10 ? "sm_wins_few" : "sm_wins"}" data-n="${w}">${esc(TEXT.en.sm_wins.replace("{n}", w))}</b></div>`)).join("")],
  ];
  const sample = `<section class="smsec"><h2 data-t="sm_t">${T("sm_t")}</h2><div class="smwin" id="smwin" aria-hidden="true"><div class="smbar"><b></b><b></b><b></b></div><div class="smbody">
<nav class="smnav">${panes.map(([k], i) => `<button type="button" tabindex="-1" class="${i ? "" : "on"}" data-i="${i}"></button>`).join("")}</nav>
<div class="smmain">${panes.map(([k, x, body], i) => `<div class="smpane${i ? "" : " on"}"><div class="smhead"><strong data-t="${k}">${T(k)}</strong>${x}</div>${body}</div>`).join("")}</div></div></div></section>`;
  const steps = [1, 2, 3, 4].map((n) => `<li><span class="num" aria-hidden="true">${n}</span><span data-t="s${n}">${T("s" + n)}</span></li>`).join("");
  const faq = [1, 2, 3, 4, 5, 6].map((n) => `<details><summary data-t="q${n}">${T("q" + n)}</summary><p data-t="a${n}">${T("a" + n)}</p></details>`).join("");
  return `<header class="top big"><div class="who"><img class="logo" src="${LOGO}" alt="" width="84" height="84"><div class="bname"><b class="brand">FQPN's</b><span class="bsub">CHAT BOT</span></div></div><div class="topr"><a class="vbtn" href="/variables"><span class="vbi" aria-hidden="true">$( )</span><span data-t="v_title">${T("v_title")}</span></a>${langBtn()}</div></header>
<section class="hero">
<h1 data-t="h_title">${T("h_title")}</h1>
<p class="lead" data-t="h_lead">${T("h_lead")}</p>
<div class="dlbox"><div class="dlrow"><a class="dl" id="dl" href="/download/windows"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3v12M7 10l5 5 5-5M4 20h16"/></svg><span data-t="dl">${T("dl")}</span></a>${users >= 2 ? `<span class="dlusers"><svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="9" cy="8" r="3.5"/><path d="M2.5 20c.8-3.6 3.4-5.5 6.5-5.5s5.7 1.9 6.5 5.5"/><path d="M15.5 4.8a3.5 3.5 0 0 1 0 6.4M18 14.8c1.9.8 3.1 2.6 3.5 5.2"/></svg><b>${users}</b> <span data-t="dl_users">${T("dl_users")}</span></span>` : ""}</div>
${meta}<p class="req" data-t="dl_req">${T("dl_req")}</p>
<ul class="dlchecks">${["ck_free", "ck_local", "ck_noacc", "ck_lang", "ck_upd"].map((k) => `<li><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12.5l4.5 4.5L19 7.5"/></svg><span data-t="${k}">${T(k)}</span></li>`).join("")}</ul></div>
</section>
${sample}
<section><h2 data-t="f_t">${T("f_t")}</h2>${feats}
<a class="vcta" href="/variables"><span><b data-t="v_cta_t" data-n="${VARS.length}">${esc(TEXT.en.v_cta_t.replace("{n}", VARS.length))}</b><span data-t="v_cta_d">${T("v_cta_d")}</span></span><span class="vgo"><span data-t="v_cta_go">${T("v_cta_go")}</span> <span class="arr" aria-hidden="true">→</span></span></a></section>
${labs}
<section><h2 data-t="c_t">${T("c_t")}</h2><p class="lead small" data-t="c_lead">${T("c_lead")}</p>
<div class="cmpwrap"><table class="cmp"><thead><tr><th></th><th class="us" data-t="c_us">${T("c_us")}</th>${BOTS.map((b) => `<th>${b}</th>`).join("")}</tr></thead><tbody>${
  [1, 2, 10, 11, 7, 9, 8, 5, 6].map((n) => `<tr${n === 6 ? ' class="con"' : ""}><th scope="row" data-t="c${n}">${T("c" + n)}</th>${cell(TEXT.en["c" + n + "a"], "c" + n + "a", true)}${
    BOTS.map((_, i) => { const k = TEXT.en["c" + n + "b" + i] !== undefined ? "c" + n + "b" + i : "c" + n + "b"; return cell(TEXT.en[k], k, false); }).join("")}</tr>`).join("")
}</tbody></table></div>
<p class="cmpnote" data-t="c_note">${T("c_note")}</p></section>
<section><h2 data-t="s_t">${T("s_t")}</h2><ol class="steps">${steps}</ol>
<div class="note"><b data-t="w_t">${T("w_t")}</b><p data-t="w_d">${T("w_d")}</p></div></section>
<section><h2 data-t="q_t">${T("q_t")}</h2><div class="faq">${faq}</div></section>
<section><h2 data-t="l_t">${T("l_t")}</h2><p class="lead small" data-t="home_d" data-u="${esc(origin)}/fqpn_">${esc(TEXT.en.home_d.replace("{u}", origin + "/fqpn_"))}</p></section>
<footer class="foot"><span><span data-t="by">${T("by")}</span> <a href="https://www.twitch.tv/fqpn_" rel="noopener">FQPN_</a> &amp; <a href="https://www.twitch.tv/1asoom" rel="noopener">1asoom</a></span></footer>`;
}

// 1.17.0: the Variables page (/variables): every variable of the app with one line about it, an example command and what
// chat would show (with sample values, never anyone's data), a "Try it" box and a search. The list is the app's (the
// command editor's variable buttons): when a variable is added to the app, add it here too.
const VAR_GROUPS = ["viewer", "stream", "followers", "first", "stats", "world", "event", "adv"];
const VARS = [["$(user)", "viewer", "The name of the viewer who used the command.", "اسم المشاهد اللي استخدم الأمر.", "!hi", "!hi", "Hi $(user)! Welcome to the stream", "هلا $(user)! حيّاك في البث", ""], ["$(touser)", "viewer", "The name written after the command, or the viewer if there isn't one.", "الاسم المكتوب بعد الأمر، أو المشاهد نفسه لو ما فيه.", "!hug @sam_99", "!hug @sam_99", "$(user) hugs $(touser)", "$(user) يحضن $(touser)", ""], ["$(query)", "viewer", "Everything the viewer typed after the command.", "كل اللي كتبه المشاهد بعد الأمر.", "!say hello chat", "!say hello chat", "$(user) says: $(query)", "$(user) يقول: $(query)", ""], ["$(querystring)", "viewer", "The same text, made safe to put inside a link.", "نفس النص، بس آمن تحطه داخل رابط.", "!google twitch bot", "!google twitch bot", "https://google.com/search?q=$(querystring)", "https://google.com/search?q=$(querystring)", ""], ["$(count)", "viewer", "How many times this command has been used.", "كم مرة انستخدم هالأمر.", "!hydrate", "!hydrate", "Drink water! Reminder number $(count)", "اشرب موية! التذكير رقم $(count)", ""], ["$(count name)", "viewer", "Adds 1 to a named counter and shows it.", "يزيد عدّاد له اسم 1 ويعرضه.", "!death", "!death", "FQPN died again: $(count deaths) deaths", "فقبن مات مرة ثانية: $(count deaths) موتة", "new"], ["$(getcount name)", "viewer", "Shows a named counter without adding to it.", "يعرض عدّاد له اسم بدون ما يزيده.", "!deaths", "!deaths", "Deaths so far: $(getcount deaths)", "عدد الموتات لين الحين: $(getcount deaths)", "new"], ["$(accountage)", "viewer", "How old the viewer's Twitch account is.", "عمر حساب المشاهد في تويتش.", "!age", "!age", "$(user)'s account is $(accountage) old", "عمر حساب $(user): $(accountage)", "new"], ["$(random.chatter)", "viewer", "A random viewer who chatted in the last 30 minutes.", "مشاهد عشوائي كتب في الشات آخر 30 دقيقة.", "!pick", "!pick", "The winner is $(random.chatter)!", "الفائز هو $(random.chatter)!", "new"], ["$(channel)", "stream", "Your channel name.", "اسم قناتك.", "!channel", "!channel", "You're watching $(channel)", "أنت تتابع $(channel)", ""], ["$(game)", "stream", "The game or category you're streaming now.", "اللعبة أو التصنيف اللي تبثه الحين.", "!game", "!game", "Now playing: $(game)", "نلعب الحين: $(game)", ""], ["$(title)", "stream", "Your current stream title.", "عنوان بثك الحالي.", "!title", "!title", "Title: $(title)", "العنوان: $(title)", ""], ["$(uptime)", "stream", "How long you've been live.", "كم صار لك وأنت تبث.", "!uptime", "!uptime", "Live for $(uptime)", "صار لنا $(uptime) على البث", ""], ["$(viewers)", "stream", "How many people are watching right now.", "كم واحد يشاهد الحين.", "!viewers", "!viewers", "$(viewers) people are watching", "فيه $(viewers) يشاهدون الحين", ""], ["$(clip)", "stream", "Makes a clip of the last moments and gives its link.", "يسوي كليب لآخر لحظات ويعطي رابطه.", "!clip", "!clip", "Clip saved: $(clip)", "انحفظ الكليب: $(clip)", "new"], ["$(gameinfo)", "stream", "The game open on your PC, with a short description (Game Radar).", "اللعبة المفتوحة على جهازك مع وصف قصير (رادار اللعبة).", "!game", "!لعبة", "$(gameinfo)", "$(gameinfo)", "new"], ["$(gamename)", "stream", "Just the name of the game open on your PC (Game Radar).", "اسم اللعبة المفتوحة على جهازك بس (رادار اللعبة).", "!playing", "!تلعب", "Now playing: $(gamename)", "يلعب الحين: $(gamename)", "new"], ["$(lastgame)", "stream", "The game you played the longest last stream. $(lastgame all) lists every game of that stream.", "اللعبة اللي لعبتها أطول وقت في البث اللي قبل. ⁦$(lastgame all)⁩ يعرض كل ألعاب ذاك البث.", "!lastgame", "!آخرلعبة", "Last stream I played $(lastgame)", "البث اللي قبل لعبت $(lastgame)", "new"], ["$(categorytime)", "stream", "How long you've been in the game you're streaming now, since you switched to it this stream.", "كم صار لك في اللعبة اللي تبثها الحين، من وقت ما غيّرت لها في هالبث.", "!gametime", "!وقتاللعبة", "In $(game) for $(categorytime)", "صار لنا في $(game) $(categorytime)", "new"], ["$(chatters)", "stream", "How many people chatted in the last 10 minutes.", "كم شخص كتب في الشات آخر 10 دقايق.", "!chatters", "!الشات", "$(chatters) people are chatting right now", "فيه $(chatters) يسولفون في الشات الحين", "new"], ["$(streammessages)", "stream", "How many messages the viewer who used the command wrote in chat this stream. Offline, it's the last stream's number. In a timer it's everyone's.", "كم رسالة كتب اللي استخدم الأمر في الشات بهالبث. وإذا البث مقفل، رقم آخر بث. وفي المؤقتات يكون مجموع الكل.", "!messages", "!رسايلي", "$(user) wrote $(streammessages) messages this stream", "$(user) كتب $(streammessages) رسالة في هالبث", "new"], ["$(streammessages touser)", "stream", "How many messages one person wrote this stream: the name typed after the command, or whoever used it. You can also write a name yourself, like $(streammessages sam_99).", "كم رسالة كتب شخص واحد بهالبث: الاسم اللي ينكتب بعد الأمر، أو اللي استخدم الأمر. وتقدر تكتب اسم بنفسك، مثل ⁦$(streammessages sam_99)⁩.", "!mymessages @sam_99", "!رسايله @sam_99", "$(touser) wrote $(streammessages touser) messages this stream", "$(touser) كتب $(streammessages touser) رسالة في هالبث", "new"], ["$(streammessages all)", "stream", "How many messages everyone wrote in chat this stream. Offline, it's the last stream's number.", "كم رسالة كتبها الكل في الشات بهالبث. وإذا البث مقفل، رقم آخر بث.", "!chatmessages", "!الرسايل", "We wrote $(streammessages all) messages this stream", "كتبنا $(streammessages all) رسالة في هالبث", "new"], ["$(followers)", "followers", "How many followers your channel has.", "كم متابع عند قناتك.", "!followers", "!followers", "We're $(followers) followers strong!", "صرنا $(followers) متابع!", "new"], ["$(follow)", "followers", "A sentence saying if the viewer follows you.", "جملة تقول إذا المشاهد يتابعك أو لا.", "!follow", "!follow", "$(user) $(follow)", "$(user) $(follow)", ""], ["$(followdate)", "followers", "The date the viewer started following you.", "تاريخ بداية متابعة المشاهد لك.", "!followdate", "!followdate", "$(user) followed on $(followdate)", "$(user) تابع بتاريخ $(followdate)", ""], ["$(followage)", "followers", "How long the viewer has followed you.", "كم صار للمشاهد وهو يتابعك.", "!followage", "!followage", "$(user) has followed for $(followage)", "$(user) يتابعك من $(followage)", ""], ["$(firststreak)", "first", "How many streams in a row the viewer was first in chat.", "كم بث ورا بعض كان المشاهد أول واحد في الشات.", "!first", "!first", "$(user) was first $(firststreak) streams in a row", "$(user) كان الأول $(firststreak) بثوث ورا بعض", "new"], ["$(firststreakpeak)", "first", "The viewer's best \"first in chat\" streak ever.", "أفضل سلسلة «أول واحد» للمشاهد.", "!best", "!best", "$(user)'s best first streak: $(firststreakpeak)", "أفضل سلسلة لـ $(user): $(firststreakpeak)", "new"], ["$(watchtime)", "stats", "How long the viewer has watched your streams in total. Counted by FQPN's Chat Bot while you're live. Best: import your WizeBot numbers once in the app (Commands › Share › Twitch panel) so the count continues instead of starting from zero.", "كم تابع المشاهد بثوثك من وقت. يحسبه FQPN's Chat Bot وأنت لايف. الأفضل: انقل أرقامك من WizeBot مرة وحدة في البرنامج (الأوامر › مشاركة › بانل تويتش) عشان يكمل العد بدل ما يبدأ من الصفر.", "!watchtime", "!وقتي", "$(user) has watched for $(watchtime)", "$(user) تابعنا $(watchtime)", "new"], ["$(messages)", "stats", "How many messages the viewer has written in your chat in total. Best: import your WizeBot numbers once in the app (Commands › Share › Twitch panel) so the count continues.", "كم رسالة كتب المشاهد في شاتك من أول. الأفضل: انقل أرقامك من WizeBot مرة وحدة في البرنامج (الأوامر › مشاركة › بانل تويتش) عشان يكمل العد.", "!messages", "!رسايلي", "$(user) has written $(messages) messages", "$(user) كتب $(messages) رسالة", "new"], ["$(weather city)", "world", "The weather in a city right now.", "الطقس في مدينة الحين.", "!weather", "!weather", "$(weather Riyadh)", "$(weather Riyadh)", "new"], ["$(time city)", "world", "The time in a city right now.", "الوقت الحين في مدينة.", "!time", "!time", "$(time Riyadh)", "$(time Riyadh)", "new"], ["$(streak)", "event", "How many streams in a row they watched (Twitch watch streak or Falkorie's !streak).", "كم بث ورا بعض شاهدوه (سلسلة المشاهدة في تويتش أو !streak في Falkorie).", "Watch streak reply", "رد سلسلة المشاهدة", "$(user) watched $(streak) streams in a row!", "$(user) شاهد $(streak) بثوث ورا بعض!", "event"], ["$(tier)", "event", "The subscription type: Tier 1, 2, 3 or Prime.", "نوع الاشتراك: Tier 1 أو 2 أو 3 أو Prime.", "Subscription reply", "رد الاشتراك", "Thanks $(user) for the $(tier) sub!", "شكراً $(user) على اشتراك $(tier)!", "event"], ["$(months)", "event", "How many months they've subscribed in total.", "كم شهر اشتركوا بالمجموع.", "Subscription reply", "رد الاشتراك", "$(user) subscribed for $(months) months!", "$(user) مشترك من $(months) أشهر!", "event"], ["$(message)", "event", "The message they wrote with their sub, Bits or donation.", "الرسالة اللي كتبوها مع الاشتراك أو البيتس أو التبرع.", "Subscription reply", "رد الاشتراك", "$(user) says: $(message)", "$(user) يقول: $(message)", "event"], ["$(gifts)", "event", "How many subs were gifted at once.", "كم اشتراك انهدى مرة وحدة.", "Gift subs reply", "رد إهداء الاشتراكات", "$(user) gifted $(gifts) subs!", "$(user) أهدى $(gifts) اشتراكات!", "event"], ["$(raider)", "event", "The streamer who raided you.", "الستريمر اللي سوّى لك رِيد.", "Raid reply", "رد الغارة", "Welcome $(raider) and $(viewers) raiders!", "حيّاك $(raider) ومعه $(viewers) مشاهد!", "event"], ["$(level)", "event", "The Hype Train level, or the new level Falkorie announced.", "مستوى قطار الحماس، أو المستوى الجديد اللي أعلنه Falkorie.", "Hype train reply", "رد قطار الحماس", "Hype Train level $(level)!", "قطار الحماس مستوى $(level)!", "event"], ["$(bits)", "event", "How many Bits were cheered.", "كم بيتس انرسلت.", "Bits reply", "رد البيتس", "Thanks $(user) for $(bits) Bits!", "شكراً $(user) على $(bits) بيتس!", "event"], ["$(amount)", "event", "The donation amount.", "مبلغ التبرع.", "Donation reply", "رد التبرع", "$(user) donated $(amount) $(currency)!", "$(user) تبرّع بـ $(amount) $(currency)!", "event"], ["$(currency)", "event", "The donation currency, like USD or SAR.", "عملة التبرع، مثل USD أو SAR.", "Donation reply", "رد التبرع", "$(amount) $(currency), thank you!", "$(amount) $(currency)، شكراً!", "event"], ["$(total)", "event", "Everything this person gave so far.", "كل اللي قدّمه هالشخص لين الحين.", "Bits reply", "رد البيتس", "$(user) has cheered $(total) Bits in total!", "$(user) أرسل $(total) بيتس بالمجموع!", "event,new"], ["$(eval …)", "adv", "Does a little math, like a random number.", "يسوي عملية حسابية، مثل رقم عشوائي.", "!roll", "!roll", "$(user) rolled $(eval Math.floor(Math.random() * 101))", "$(user) طلع له $(eval Math.floor(Math.random() * 101))", ""], ["$(urlfetch link)", "adv", "Puts the text of a public web page in the reply.", "يحط نص صفحة ويب عامة في الرد.", "!quote", "!quote", "$(urlfetch https://example.com/quote)", "$(urlfetch https://example.com/quote)", ""]];      // [variable, group, English, Arabic, example command EN, AR, reply EN, AR, tags]
const VAR_SAMPLE = {"en": {"user": "FQPN", "touser": "sam_99", "query": "hello chat", "querystring": "twitch%20bot", "count": "42", "count *": "8", "getcount *": "8", "accountage": "2 years, 3 months, 5 days", "random.chatter": "night_owl", "channel": "fqpn_", "game": "Valorant", "title": "Ranked grind!", "uptime": "2h 14m", "viewers": "128", "clip": "https://clips.twitch.tv/…", "gameinfo": "Playing VALORANT — tactical 5v5 hero shooter", "gamename": "VALORANT", "lastgame": "Minecraft", "lastgame *": "Minecraft, Valorant", "categorytime": "1h 12m", "chatters": "23", "streammessages": "57", "streammessages all": "1,284", "streammessages *": "112", "followers": "1234", "follow": "followed fqpn_ on March 3, 2024 (1 year, 2 months ago)", "followdate": "March 3, 2024", "followage": "1 year, 2 months, 3 days", "firststreak": "3", "firststreakpeak": "7", "watchtime": "34 hours, 12 minutes", "messages": "1,250", "weather *": "{0}: 31°C, clear sky", "time *": "{0}: 3:42 PM", "streak": "12", "tier": "Tier 1", "months": "7", "message": "Keep going!", "gifts": "5", "raider": "StreamerXYZ", "level": "3", "bits": "100", "amount": "12.50", "currency": "USD", "total": "1466", "eval *": "57", "urlfetch *": "(text from the page)"}, "ar": {"user": "فقبن", "touser": "sam_99", "query": "هلا بالشات", "querystring": "twitch%20bot", "count": "42", "count *": "8", "getcount *": "8", "accountage": "سنتين و3 أشهر و5 أيام", "random.chatter": "night_owl", "channel": "fqpn_", "game": "Valorant", "title": "رانكد!", "uptime": "ساعتين و14 دقيقة", "viewers": "128", "clip": "https://clips.twitch.tv/…", "gameinfo": "يلعب VALORANT — شوتر تكتيكي خمسة ضد خمسة", "gamename": "VALORANT", "lastgame": "Minecraft", "lastgame *": "Minecraft, Valorant", "categorytime": "ساعة و12 دقيقة", "chatters": "23", "streammessages": "57", "streammessages all": "1,284", "streammessages *": "112", "followers": "1234", "follow": "يتابع fqpn_ من 3 مارس 2024 (سنة وشهرين)", "followdate": "3 مارس 2024", "followage": "سنة وشهرين و3 أيام", "firststreak": "3", "firststreakpeak": "7", "watchtime": "34 ساعة و12 دقيقة", "messages": "1,250", "weather *": "{0}: 31°م، صافي", "time *": "{0}: 3:42 م", "streak": "12", "tier": "Tier 1", "months": "7", "message": "كمّل!", "gifts": "5", "raider": "StreamerXYZ", "level": "3", "bits": "100", "amount": "12.50", "currency": "SAR", "total": "1466", "eval *": "57", "urlfetch *": "(نص من الصفحة)"}};
// $(…) → its sample value, innermost first (like the app); unknown ones stay as typed. Used by the page and its script.
function fillVars(s, S) {
  function one(body) {
    var b = body.trim(), sp = b.indexOf(" "), k = (sp < 0 ? b : b.slice(0, sp)).toLowerCase(), arg = sp < 0 ? "" : b.slice(sp + 1).trim();
    if (arg && S[k + " " + arg] !== undefined) return S[k + " " + arg];
    if (arg && S[k + " *"] !== undefined) return S[k + " *"].split("{0}").join(arg);
    if (S[k] !== undefined) return S[k];
    return null;
  }
  function walk(str, depth) {
    var out = "", i = 0;
    while (i < str.length) {
      var at = str.indexOf("$(", i);
      if (at < 0 || depth > 8) { out += str.slice(i); break; }
      var d = 0, j = at + 1, end = -1;
      for (; j < str.length; j++) { var c = str[j]; if (c === "(") d++; else if (c === ")") { d--; if (!d) { end = j; break; } } }
      if (end < 0) { out += str.slice(i); break; }
      out += str.slice(i, at);
      var inner = str.slice(at + 2, end), k0 = inner.trim().split(" ")[0].toLowerCase();
      var body = k0 === "eval" ? inner : walk(inner, depth + 1), v = one(body);
      out += v === null ? "$(" + body + ")" : v;
      i = end + 1;
    }
    return out;
  }
  return walk(String(s), 0);
}
function varsBody() {
  const L = (en, ar) => `<span class="L-en">${en}</span><span class="L-ar" lang="ar" dir="rtl">${ar}</span>`;
  const hl = (r) => {      // each whole $(…) (brackets inside included) kept in one piece, in the variable color
    let out = "", i = 0;
    while (i < r.length) {
      const at = r.indexOf("$(", i);
      if (at < 0) { out += esc(r.slice(i)); break; }
      let d = 0, end = -1;
      for (let j = at + 1; j < r.length; j++) { if (r[j] === "(") d++; else if (r[j] === ")" && !--d) { end = j; break; } }
      if (end < 0) { out += esc(r.slice(i)); break; }
      out += esc(r.slice(i, at)) + `<bdi dir="ltr" class="vv">${esc(r.slice(at, end + 1))}</bdi>`;
      i = end + 1;
    }
    return out;
  };
  const card = (v) => {
    const tags = (v[8] ? v[8].split(",") : []).map((x) => x === "new" ? `<span class="vtag n" data-t="v_new">${T("v_new")}</span>` : `<span class="vtag e" data-t="v_event">${T("v_event")}</span>`).join("");
    const ex = v[4].startsWith("!") ? `<bdi dir="ltr" class="vcmd">${esc(v[4])}</bdi>` : L(esc(v[4]), esc(v[5]));
    const s = (v[0] + " " + v[2] + " " + v[3]).toLowerCase();
    return `<div class="vcard" data-s="${esc(s)}"><div class="vtop"><button class="vname" type="button" data-copy="${esc(v[0])}" dir="ltr">${esc(v[0])}</button>${tags}</div>
<p class="vdesc">${L(esc(v[2]), esc(v[3]))}</p>
<div class="vex"><div><span class="lbl" data-t="v_ex">${T("v_ex")}</span> ${ex} <span class="arr" aria-hidden="true">→</span> <span class="vr">${L(hl(v[6]), hl(v[7]))}</span></div>
<div><span class="lbl" data-t="v_chat">${T("v_chat")}</span> <span class="vo">${L(esc(fillVars(v[6], VAR_SAMPLE.en)), esc(fillVars(v[7], VAR_SAMPLE.ar)))}</span></div></div></div>`;
  };
  const groups = VAR_GROUPS.map((g) => { const vs = VARS.filter((v) => v[1] === g); return `<section class="group vgroup"><h2><span data-t="vg_${g}">${T("vg_" + g)}</span> <span class="n">(${vs.length})</span></h2><div class="vgrid">${vs.map(card).join("")}</div></section>`; }).join("");
  return `<header class="top"><a class="who home" href="/"><img class="logo" src="${LOGO}" alt="" width="48" height="48"><b class="brand">FQPN's Chat Bot</b></a>${langBtn()}</header>
<h1 class="vh1" data-t="v_title">${T("v_title")}</h1>
<p class="lead" data-t="v_lead">${T("v_lead")}</p>
<p class="vcount" data-t="v_count" data-n="${VARS.length}">${esc(TEXT.en.v_count.replace("{n}", VARS.length))}</p>
<section class="vtry"><h2 data-t="v_try">${T("v_try")}</h2><textarea id="vtin" dir="auto" rows="2" spellcheck="false" aria-label="${T("v_try")}"></textarea>
<div class="vchatline"><b>fqpnbot:</b><span><small data-t="v_chat">${T("v_chat")}</small><span id="vtout" dir="auto"></span></span></div>
<p class="vnote" data-t="v_note">${T("v_note")}</p></section>
<div class="searchbox"><input id="vq" type="search" autocomplete="off" spellcheck="false" dir="auto" data-ph="v_search" aria-label="${T("v_search")}" placeholder="${T("v_search")}"></div>
<p class="hint" data-t="v_copy">${T("v_copy")}</p>
<div id="vgroups">${groups}</div><p class="empty" id="vnone" hidden data-t="v_none">${T("v_none")}</p>
<footer class="foot"><span><span data-t="by">${T("by")}</span> <a href="https://www.twitch.tv/fqpn_" rel="noopener">FQPN_</a> &amp; <a href="https://www.twitch.tv/1asoom" rel="noopener">1asoom</a></span><a href="/" data-t="v_home">${T("v_home")}</a></footer>
<div class="toast" id="toast" role="status" aria-live="polite"></div>`;
}

function missingBody(login) {
  return `<header class="top"><div class="who"><div class="mark" aria-hidden="true"></div><div><h1 data-t="miss_t">${esc(TEXT.en.miss_t)}</h1></div></div>${langBtn()}</header>
<p class="lead" data-t="${login ? "miss_d" : "miss_d0"}" data-c="${esc(login)}">${esc(login ? TEXT.en.miss_d.replace("{c}", login) : TEXT.en.miss_d0)}</p>
<footer class="foot"><span data-t="made">${esc(TEXT.en.made)}</span></footer>`;
}

function listBody(view) {
  const avatar = view.avatar ? `<img class="av" src="${esc(view.avatar)}" alt="" width="56" height="56">` : `<div class="av mark" aria-hidden="true"></div>`;
  const tw = "https://www.twitch.tv/" + esc(view.login);       // 1.12.0: the name and the picture open the channel on Twitch
  const bn = view.banner;                    // 1.18.0: the channel's banner, blending into the page; the language button then moves to the tabs line
  const lb = bn ? "" : langBtn();
  const banner = bn ? `<img class="pbanner p${bn.pos}" src="/${esc(view.login)}/banner?v=${esc(bn.v)}" alt="" aria-hidden="true">` : "";
  return `${banner}<header class="top${bn ? " withbanner" : ""}"><div class="who">${avatar}<div><h1><a class="chname" href="${tw}" target="_blank" rel="noopener"><bdi>${esc(view.display)}</bdi></a></h1><p class="meta" id="count"></p></div></div>${lb}</header>
<div class="hello" id="hello" hidden><p id="hellot" dir="auto"></p><div id="hellol"></div></div>
${view.leaderboard || view.firsts ? `<nav class="tabs" id="tabs"><button type="button" class="tab on" data-tab="cmds" data-t="commands">${esc(TEXT.en.commands)}</button>${view.leaderboard ? `<button type="button" class="tab" data-tab="lb" data-t="lb_tab">${esc(TEXT.en.lb_tab)}</button>` : ""}${view.firsts ? `<button type="button" class="tab" data-tab="first" data-t="f_tab">${esc(TEXT.en.f_tab)}</button>` : ""}${bn ? langBtn() : ""}</nav>` : (bn ? `<div class="tabs nolb">${langBtn()}</div>` : "")}
<div id="pane-cmds"><div class="searchbox"><input id="q" type="search" autocomplete="off" spellcheck="false" dir="auto" data-ph="search" aria-label="${esc(TEXT.en.search)}" placeholder="${esc(TEXT.en.search)}"></div>
<p class="hint" data-t="copy">${esc(TEXT.en.copy)}</p>
<div class="subtabs cats" id="cats" role="group"></div>
<div id="groups"></div>
<p class="empty" id="none" hidden></p></div>
${view.leaderboard ? `<div id="pane-lb" hidden><div class="subtabs pertabs"><button type="button" class="per-tab on" data-per="" data-t="lb_p_all">${esc(TEXT.en.lb_p_all)}</button><button type="button" class="per-tab" data-per="week" data-t="lb_p_week">${esc(TEXT.en.lb_p_week)}</button><button type="button" class="per-tab" data-per="month" data-t="lb_p_month">${esc(TEXT.en.lb_p_month)}</button></div><div class="subtabs"><button type="button" class="sub-tab on" data-sub="all" data-t="lb_all">${esc(TEXT.en.lb_all)}</button><button type="button" class="sub-tab" data-sub="l">حروف</button><button type="button" class="sub-tab" data-sub="u">رتب</button><button type="button" class="sub-tab" data-sub="e">ايموجي</button><button type="button" class="sub-tab" data-sub="r">عكس</button><button type="button" class="sub-tab" data-sub="m">احسب</button><button type="button" class="sub-tab" data-sub="s">سلم</button><button type="button" class="sub-tab" data-sub="q">سؤال</button><button type="button" class="sub-tab" data-sub="g">لغز</button><button type="button" class="sub-tab" data-sub="t">ترجم</button><button type="button" class="sub-tab" data-sub="o">ضد</button><button type="button" class="sub-tab" data-sub="d">الدخيل</button><button type="button" class="sub-tab" data-sub="c">عواصم</button></div><div class="lb" id="lbrows"></div></div>` : ""}
${view.firsts ? `<div id="pane-first" hidden><div class="fnow" id="fnow" hidden><span class="fl" aria-hidden="true">🔥</span><div><small data-t="f_now">${esc(TEXT.en.f_now)}</small><b><bdi id="fnown"></bdi></b><p data-t="f_hint">${esc(TEXT.en.f_hint)}</p></div><div class="v"><b id="fnowv"></b></div></div><div class="subtabs"><button type="button" class="f-tab on" data-f="peak" data-t="f_peak">${esc(TEXT.en.f_peak)}</button><button type="button" class="f-tab" data-f="count" data-t="f_count">${esc(TEXT.en.f_count)}</button></div><div class="lb" id="frows"></div></div>` : ""}
<footer class="foot"><span id="updated"></span><span data-t="made">${esc(TEXT.en.made)}</span></footer>
<div class="toast" id="toast" role="status" aria-live="polite"></div>`;
}

function langBtn() {
  return `<button class="lang" id="lang" type="button" lang="ar">${TEXT.en.lang}</button>`;
}

const CSS = `
:root{--glow1:rgba(200,24,36,.42);--glow2:rgba(163,18,26,.24);--pat:url("data:image/png;base64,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");--red:#7d0b0f;--red2:#a3121a;--bg:#0b0b0c;--panel:#101011;--line:#222224;--text:#f2f2f2;--mute:#9b9ba1;--soft:#cfcfd4;--chip:#161618;--ok:#3fb871}
@media (prefers-color-scheme:light){:root{--glow1:rgba(200,24,36,.16);--glow2:rgba(163,18,26,.09);--pat:url("data:image/png;base64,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");--bg:#f4f4f6;--panel:#fff;--line:#e2e2e7;--text:#17171a;--mute:#6b6b73;--soft:#44444a;--chip:#f7f7f9}}
*{box-sizing:border-box}
html{background:var(--bg);color:var(--text);font:16px/1.5 'Outfit','Tajawal',system-ui,sans-serif;-webkit-text-size-adjust:100%}
body{margin:0;min-height:100vh;background:radial-gradient(1100px 560px at 82% -90px,var(--glow1),transparent 64%),radial-gradient(900px 480px at 8% -110px,var(--glow2),transparent 62%),var(--pat) 0 0/260px 260px repeat,var(--bg)}   /* red glow at the top (1.12.0: stronger, both sides; in px from the top, so a long page shows it too) + the app icon as a faint pattern */
[dir=rtl] body,[dir=rtl] html{font-family:'Tajawal','Outfit',system-ui,sans-serif}
.wrap{max-width:900px;margin:0 auto;padding:max(28px,env(safe-area-inset-top)) 20px max(40px,env(safe-area-inset-bottom))}
.top{display:flex;align-items:center;justify-content:space-between;gap:16px;flex-wrap:wrap;margin-bottom:22px}
.who{display:flex;align-items:center;gap:14px;min-width:0}
.av{width:56px;height:56px;border-radius:50%;flex:none;border:2px solid var(--red2);object-fit:cover;background:var(--panel)}
.mark{width:44px;height:44px;border-radius:12px;flex:none;background:var(--red2);box-shadow:0 0 22px -6px var(--red2)}
.av.mark{border-radius:50%;width:56px;height:56px}
h1{margin:0;font-size:28px;font-weight:600;line-height:1.2;overflow-wrap:anywhere}
h1 .sub{color:var(--mute);font-weight:500}
.meta{margin:2px 0 0;color:var(--mute);font-size:15px}
.lead{color:var(--soft);font-size:17px;max-width:680px;overflow-wrap:anywhere}
.lang{background:none;border:1px solid var(--line);color:var(--soft);padding:8px 14px;border-radius:8px;font:500 15px 'Tajawal','Outfit',sans-serif;cursor:pointer}
.lang:hover,.lang:focus-visible{border-color:var(--red2);color:var(--text)}
.searchbox input{width:100%;border:1px solid var(--line);background:var(--panel);color:var(--text);padding:12px 16px;border-radius:10px;font:16px 'Outfit','Tajawal',sans-serif}
.searchbox input:focus{outline:none;border-color:var(--red2);box-shadow:0 0 0 3px color-mix(in srgb,var(--red2) 25%,transparent)}
.hint{color:var(--mute);font-size:14px;margin:10px 2px 18px}
.group{background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:16px 18px;margin-bottom:14px}
.group h2{margin:0 0 12px;font-size:15px;font-weight:600;color:var(--soft);display:flex;align-items:center;gap:8px}
.group h2 .n{color:var(--mute);font-weight:500}
.group h2::before{content:"";width:8px;height:8px;border-radius:50%;background:var(--red2)}
.chips{display:flex;flex-wrap:wrap;gap:8px}
.chip{border:1px solid var(--line);background:var(--chip);color:var(--text);padding:7px 12px;border-radius:8px;font:500 15px 'Outfit','Tajawal',system-ui,sans-serif;cursor:pointer;max-width:100%;overflow-wrap:anywhere;text-align:start}
.chip:hover,.chip:focus-visible{border-color:var(--red2);outline:none}
.empty{color:var(--mute);text-align:center;padding:30px 0}
.foot{display:flex;justify-content:space-between;gap:12px;flex-wrap:wrap;color:var(--mute);font-size:13px;margin-top:28px;padding-top:14px;border-top:1px solid var(--line)}
.toast{position:fixed;left:50%;bottom:max(24px,env(safe-area-inset-bottom));transform:translate(-50%,20px);background:var(--red2);color:#fff;padding:10px 18px;border-radius:8px;font-size:15px;opacity:0;pointer-events:none;transition:opacity .2s,transform .2s;max-width:calc(100% - 40px);overflow-wrap:anywhere}
.toast.show{opacity:1;transform:translate(-50%,0)}
@media (prefers-reduced-motion:reduce){.toast{transition:none}}
.adm-login{max-width:420px}.adm-login label{display:block;color:var(--soft);margin-bottom:6px}
.adm-row{display:flex;gap:8px}.adm-row input{flex:1;min-width:0;border:1px solid var(--line);background:var(--panel);color:var(--text);padding:10px 14px;border-radius:8px;font:16px 'Outfit',sans-serif}
.adm-totals{display:flex;gap:12px;flex-wrap:wrap;margin-bottom:16px}.adm-totals div{flex:1 1 150px;background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:14px 16px}
.adm-totals b{display:block;font-size:28px;font-weight:600}.adm-totals span{color:var(--mute);font-size:14px}
.adm-wrap{overflow-x:auto;margin-top:14px;border:1px solid var(--line);border-radius:12px;background:var(--panel)}
table.adm{width:100%;border-collapse:collapse;font-size:15px}.adm th,.adm td{text-align:start;padding:10px 14px;border-bottom:1px solid var(--line);white-space:nowrap}
.adm th{color:var(--mute);font-weight:500;font-size:13px}.adm tr:last-child td{border-bottom:0}.adm a{color:var(--text);text-decoration:none;font-weight:600}.adm a:hover{color:var(--red2);text-decoration:underline}
#err{color:#e5484d}
/* the editor page (1.13.0) */
.sub2{font-weight:500;color:var(--mute)}
.edlogin,.edform{background:var(--panel);border:1px solid var(--line);border-radius:14px;padding:20px;display:flex;flex-direction:column;gap:8px;margin:18px 0;max-width:620px}
.edlogin h2,.edform h2,.edh{margin:0 0 4px;font-size:19px}
.edh{margin-top:26px}
.edlogin label,.edform label{font-size:14px;font-weight:600;color:var(--soft);margin-top:6px}
.edlogin input,.edform input,.edform textarea,.edform select,#q{background:var(--bg);border:1px solid var(--line);border-radius:10px;color:var(--text);font:inherit;font-size:15px;padding:10px 12px}
.edform textarea{resize:vertical;line-height:1.5}
.edlogin input:focus,.edform input:focus,.edform textarea:focus,.edform select:focus{outline:none;border-color:var(--red2)}
.edbtn{background:var(--red2);color:#fff;border:0;border-radius:10px;padding:10px 16px;font:inherit;font-weight:600;cursor:pointer;align-self:flex-start}
.edbtn.ghost{background:var(--panel2,var(--panel));color:var(--text);border:1px solid var(--line)}
.edbtn.sm{padding:6px 10px;font-size:13px}
.edbtn.danger{color:#e5484d}
.edbtn:focus-visible{outline:2px solid var(--text);outline-offset:2px}
.ederr{color:#e5484d;margin:4px 0 0;font-size:14px}
.ednote{color:var(--mute);font-size:14px}
.edbar{display:flex;gap:10px;flex-wrap:wrap;margin:14px 0}
.edbar #q{flex:1;min-width:200px}
.edrow{display:flex;gap:12px;flex-wrap:wrap}.edrow>div{display:flex;flex-direction:column;gap:6px;flex:1;min-width:160px}.edrow.end{justify-content:flex-end;margin-top:8px}
.edcount{align-self:flex-end;color:var(--mute);font-size:12px}.edcount.over{color:#e5484d}
.edcheck{display:flex!important;align-items:center;gap:8px;font-weight:500!important}
.edlist{display:flex;flex-direction:column;gap:10px}
.edcmd{background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:12px 14px}
.edcmd.off{opacity:.65}
.edtop{display:flex;align-items:center;gap:10px;flex-wrap:wrap}
.edname{font-weight:600;font-size:16px}
.edmeta{color:var(--mute);font-size:13px;flex:1;min-width:0}
.edbtns{display:flex;gap:6px}
.edlock{font-size:12px;color:var(--mute);border:1px dashed var(--line);border-radius:999px;padding:2px 8px}
.edresp{margin:6px 0 0;color:var(--soft);font-size:14px;white-space:pre-wrap;overflow-wrap:anywhere}
.edrecent{display:flex;flex-direction:column;gap:6px}
.edch{display:flex;align-items:center;gap:8px;font-size:14px;color:var(--soft)}
.edch>span:nth-child(2){flex:1;min-width:0}
.edot{width:8px;height:8px;border-radius:50%;flex:none;background:var(--mute)}.edot.ok{background:#2fbf71}.edot.wait{background:#f5b850}.edot.bad{background:#e5484d}
.edst.ok{color:#2fbf71}.edst.wait{color:#f5b850}.edst.bad{color:#e5484d}
.group.builtin h2{color:var(--soft)}
.chip small{font-size:11px;color:var(--mute);margin-inline-start:6px}
.chip.has-ex{display:inline-flex;flex-direction:column;align-items:flex-start;gap:3px;max-width:min(100%,420px)}
.chip .ct{display:inline-flex;align-items:baseline;gap:0}
.chip .ex{font:400 13px 'Outfit','Tajawal',system-ui,sans-serif;color:var(--mute);line-height:1.4;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;text-align:start;unicode-bidi:plaintext}
.group.games h2{color:var(--soft)}
html:not([lang=ar]) .L-ar,html[lang=ar] .L-en{display:none}
.topr{display:flex;align-items:center;gap:8px}.vbtn{display:inline-flex;align-items:center;gap:7px;border:1px solid var(--line);color:var(--text);padding:8px 14px;border-radius:8px;font:600 15px 'Outfit','Tajawal',sans-serif;text-decoration:none}
.vbtn:hover,.vbtn:focus-visible{border-color:var(--red2);outline:none}.vbi{color:var(--red2);font-family:ui-monospace,Consolas,monospace;font-size:13px;direction:ltr;unicode-bidi:isolate}
.vcta{display:flex;align-items:center;justify-content:space-between;gap:12px 18px;flex-wrap:wrap;margin-top:14px;background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:16px 20px;color:var(--text);text-decoration:none}
.vcta:hover,.vcta:focus-visible{border-color:var(--red2);outline:none}.vcta b{display:block;font-size:17px;margin-bottom:3px}.vcta span span{color:var(--soft);font-size:15px}.vcta .vgo{color:var(--red2);font-weight:600;white-space:nowrap}
html[lang=ar] .arr{display:inline-block;transform:scaleX(-1)}
a.who.home{color:var(--text);text-decoration:none}.vh1{font-size:34px;margin:0}.vcount{color:var(--mute);font-size:14px;margin:-10px 0 18px}
.vtry{background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:16px 18px;margin-bottom:18px}.vtry h2{margin:0 0 10px;font-size:15px;font-weight:600;color:var(--soft)}
.vtry textarea{width:100%;box-sizing:border-box;min-height:56px;background:var(--bg);color:var(--text);border:1px solid var(--line);border-radius:8px;padding:10px 12px;font:15px 'Outfit','Tajawal',system-ui,sans-serif;resize:vertical}
.vtry textarea:focus{outline:none;border-color:var(--red2)}
.vchatline{margin-top:10px;display:flex;gap:10px;align-items:flex-start;background:var(--chip);border:1px solid var(--line);border-radius:8px;padding:10px 12px}.vchatline b{color:#a970ff;white-space:nowrap}
.vchatline small{display:block;color:var(--mute);font-size:11px;margin-bottom:2px}#vtout{overflow-wrap:anywhere;white-space:pre-wrap}.vnote{color:var(--mute);font-size:12px;margin:8px 2px 0}
.vgrid{display:grid;grid-template-columns:repeat(auto-fill,minmax(260px,1fr));gap:8px}@media (max-width:600px){.vgrid{grid-template-columns:1fr}}
.vcard{background:var(--chip);border:1px solid var(--line);border-radius:8px;padding:12px;display:flex;flex-direction:column;gap:7px;min-width:0}
.vtop{display:flex;gap:6px;align-items:center;flex-wrap:wrap}.vname{border:1px solid var(--line);background:var(--bg);color:var(--red2);padding:3px 9px;border-radius:6px;font:600 14px ui-monospace,Consolas,monospace;cursor:pointer;max-width:100%;overflow-wrap:anywhere}
.vname:hover,.vname:focus-visible{border-color:var(--red2);outline:none}
.vtag{font-size:11px;font-weight:700;border-radius:5px;padding:1px 6px;border:1px solid}.vtag.n{color:#e5b74b;border-color:#e5b74b}.vtag.e{color:var(--mute);border-color:var(--line)}
.vdesc{margin:0;color:var(--soft);font-size:14px;line-height:1.45}
.vex{border-top:1px dashed var(--line);padding-top:7px;font-size:13px;color:var(--mute);display:grid;gap:4px;overflow-wrap:anywhere}.vex .lbl{font-size:11px;text-transform:uppercase;letter-spacing:.04em;opacity:.85;margin-inline-end:4px}
.vcmd{color:var(--soft)}.vr,.vo{color:var(--text)}.vv{font-family:ui-monospace,Consolas,monospace;color:var(--red2)}
.gcards{display:grid;grid-template-columns:repeat(auto-fill,minmax(260px,1fr));gap:8px}
/* 1.22.4: the commands in even cards, grouped by what they do, with a row of buttons to show one group */
.hello{margin:0 0 18px}.hello p{margin:0 0 12px;font-size:16px;line-height:1.55;color:var(--text);overflow-wrap:anywhere}.hello p[hidden]{display:none}
.hello div{display:flex;flex-wrap:wrap;gap:8px}.hello a{border:1px solid var(--line);background:var(--chip);color:var(--text);text-decoration:none;padding:9px 14px;border-radius:8px;font:500 14px 'Outfit','Tajawal',sans-serif;max-width:100%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.hello a:hover,.hello a:focus-visible{border-color:var(--red2);outline:none}
.ogrid{display:grid;grid-template-columns:repeat(auto-fill,minmax(230px,1fr));gap:8px}
.ogrid .chip,.ogrid .chip.has-ex{display:flex;flex-direction:column;align-items:stretch;justify-content:flex-start;gap:4px;max-width:none;width:100%;padding:10px 12px}
.ogrid .ct{display:block}.ogrid .ex{text-align:left}[dir=rtl] .ogrid .ex{text-align:right}.ogrid .gcard{grid-column:1/-1}
.cats .cat{border:1px solid var(--line);background:var(--chip);color:var(--soft);padding:7px 13px;border-radius:8px;font:500 14px 'Outfit','Tajawal',sans-serif;cursor:pointer;white-space:nowrap}
.cats .cat small{color:var(--mute);font-size:12px;margin-inline-start:3px}
.cats .cat:hover,.cats .cat:focus-visible{border-color:var(--red2);outline:none}
.cats .cat[aria-pressed=true]{border-color:var(--red2);color:var(--text);background:color-mix(in srgb,var(--red2) 15%,transparent)}
@media (max-width:600px){.ogrid{grid-template-columns:repeat(2,minmax(0,1fr))}.ogrid .chip,.ogrid .chip.has-ex{padding:9px 10px}.cats .cat{min-height:40px}}
@media (max-width:600px){.gcards{grid-template-columns:1fr}}
.gcard{border:1px solid var(--line);background:var(--chip);border-radius:8px;padding:10px 12px;display:flex;flex-direction:column;gap:6px;min-width:0}
.gnames{display:flex;flex-wrap:wrap;gap:6px}
.gname{border:1px solid var(--line);background:var(--bg);color:var(--text);padding:3px 9px;border-radius:6px;font:600 14px 'Outfit','Tajawal',system-ui,sans-serif;cursor:pointer;max-width:100%;overflow-wrap:anywhere}
.gname:hover,.gname:focus-visible{border-color:var(--red2);outline:none}
.gdesc{margin:0;color:var(--mute);font-size:13px;line-height:1.45;overflow-wrap:anywhere}
.gwho{color:var(--mute);font-size:11px;margin-top:auto}
.avlink{display:block;flex:none;border-radius:50%;transition:box-shadow .15s}
.avlink:hover{box-shadow:0 0 0 3px var(--red2)}
a.chname{color:inherit;text-decoration:none;border-bottom:2px solid transparent;transition:border-color .15s}
a.chname:hover,a.chname:focus-visible{border-bottom-color:var(--red2);outline:none}
.logo{width:48px;height:48px;border-radius:14px;background:#141416;padding:6px;flex:none;box-shadow:0 0 24px -8px var(--red2)}
.brand{font-size:19px;font-weight:600}
.top.big{margin-bottom:34px}.top.big .who{gap:18px}
.top.big .logo{width:76px;height:76px;border-radius:0;padding:0;background:none;box-shadow:none;filter:drop-shadow(0 0 14px rgba(226,67,75,.45))}
.bname{display:flex;flex-direction:column;line-height:1}.top.big .brand{font-size:36px;font-weight:700;letter-spacing:-.01em}
.bsub{margin-top:7px;font-size:14px;font-weight:600;letter-spacing:.42em;color:var(--soft)}
@media (max-width:520px){.top.big .logo{width:54px;height:54px}.top.big .brand{font-size:27px}.bsub{font-size:11px;margin-top:5px}}
.hero{padding:26px 0 8px}
.hero h1{font-size:40px;line-height:1.15;max-width:720px}
.hero .lead{margin:14px 0 22px}
.lead.small{font-size:15px}
.dlbox{display:flex;flex-direction:column;align-items:flex-start;gap:6px}
.dl{display:inline-flex;align-items:center;gap:10px;background:var(--red2);color:#fff;text-decoration:none;font-weight:600;font-size:18px;padding:14px 26px;border-radius:12px;box-shadow:0 10px 30px -12px var(--red2)}
.dlrow{display:flex;align-items:center;gap:14px;flex-wrap:wrap}
.dlusers{display:inline-flex;align-items:center;gap:8px;padding:10px 14px;border:1px solid var(--line);border-radius:12px;color:var(--mute);font-size:15px}
.dlusers b{color:var(--text);font-size:17px}.dlusers svg{width:18px;height:18px;fill:none;stroke:currentColor;stroke-width:1.8;stroke-linecap:round;stroke-linejoin:round}
.dl:hover,.dl:focus-visible{filter:brightness(1.15);outline:none}
.dl:focus-visible{box-shadow:0 0 0 3px color-mix(in srgb,var(--red2) 45%,transparent)}
.dl svg,.feat svg{width:22px;height:22px;fill:none;stroke:currentColor;stroke-width:2;stroke-linecap:round;stroke-linejoin:round;flex:none}
.smsec h2{margin-bottom:16px}
.smwin{max-width:760px;border:1px solid var(--line);border-radius:16px;overflow:hidden;background:var(--panel);box-shadow:0 30px 70px -35px rgba(163,18,26,.55)}
.smbar{display:flex;gap:6px;padding:11px 14px;border-bottom:1px solid var(--line)}.smbar b{width:10px;height:10px;border-radius:50%;background:#2c2c30}.smbar b:first-child{background:var(--red2)}
.smbody{display:grid;grid-template-columns:64px 1fr}
.smnav{display:flex;flex-direction:column;align-items:center;gap:12px;padding:18px 0;border-inline-end:1px solid var(--line)}
.smnav button{width:22px;height:22px;border-radius:6px;border:0;padding:0;background:#2a2a2e;cursor:pointer;transition:background .4s,transform .4s,box-shadow .4s}
.smnav button:hover{background:#3a3a40}.smnav button.on{background:var(--red2);transform:scale(1.12);box-shadow:0 0 0 4px rgba(163,18,26,.22)}
.smmain{display:grid;padding:18px 20px}
.smpane{grid-area:1/1;opacity:0;transform:translateY(8px);transition:opacity .55s ease,transform .55s ease;pointer-events:none}.smpane.on{opacity:1;transform:none;pointer-events:auto}
.smhead{display:flex;justify-content:space-between;align-items:center;margin-bottom:12px;min-height:34px}.smhead strong{font-size:20px}
.smhead em{font-style:normal;background:var(--red2);color:#fff;border-radius:9px;padding:6px 12px;font-size:14px;font-weight:600}
.smrow{display:flex;align-items:center;gap:14px;padding:12px 0;border-top:1px solid var(--line);font-size:15px}
.smrow code{background:#1b1b1e;border:1px solid var(--line);border-radius:7px;padding:3px 9px;font-size:13px;direction:ltr;unicode-bidi:isolate}.smtx{flex:1;color:var(--soft);min-width:0}
.smsw{flex:none;width:34px;height:20px;border-radius:99px;background:#333;position:relative}.smsw:after{content:"";position:absolute;top:3px;inset-inline-start:3px;width:14px;height:14px;border-radius:50%;background:#999}
.smsw.on{background:var(--red2)}.smsw.on:after{inset-inline-start:17px;background:#fff}
.smev{flex:none;width:64px;font-size:13px;color:var(--mute);font-weight:600}.smrk{flex:none;width:22px;text-align:center;font-size:18px;color:var(--mute)}.smwn{color:var(--soft);font-weight:600;font-size:14px}
.smtiles{display:grid;grid-template-columns:repeat(3,1fr);gap:10px}.smtile{border:1px solid var(--line);border-radius:12px;padding:12px 14px}.smtile small{display:block;color:var(--mute);font-size:13px}
.smtile b{display:flex;align-items:center;gap:7px;font-size:20px;margin-top:4px}.smdot{width:9px;height:9px;border-radius:50%;background:#4ade80;box-shadow:0 0 8px #4ade80}
.smlbl{margin:14px 0 8px;color:var(--mute);font-size:12px;letter-spacing:.08em;text-transform:uppercase}
.smctrs{display:grid;grid-template-columns:repeat(4,1fr);gap:10px}
.smctr{border:1px solid var(--line);border-radius:12px;padding:10px 12px;display:grid;grid-template-columns:auto 1fr;grid-template-areas:"i n" "v v" "c c";align-items:center;gap:4px 8px}
.smci{grid-area:i;font-size:16px}.smctr small{grid-area:n;color:var(--mute);font-size:13px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.smctr b{grid-area:v;font-size:24px;line-height:1.2;font-variant-numeric:tabular-nums;transition:color .3s}.smctr b.bump{color:var(--red2)}
.smcb{grid-area:c;display:flex;gap:6px}.smcb i{flex:1;text-align:center;font-style:normal;border:1px solid var(--line);border-radius:7px;line-height:22px;color:var(--soft);font-size:15px}.smcb i:last-child{background:var(--red2);border-color:var(--red2);color:#fff}
.smov{position:relative;height:100%;min-height:200px;border-radius:12px;background:repeating-conic-gradient(#1a1a1d 0% 25%,#141416 0% 50%) 0 0/18px 18px;overflow:hidden}
.smpill{position:absolute;top:12px;inset-inline-start:12px;background:rgba(0,0,0,.6);border:1px solid var(--line);border-radius:99px;padding:4px 12px;font-size:12px;color:var(--soft)}.smpill b{color:#fff;margin-inline-start:6px}
.smchat{position:absolute;bottom:10px;inset-inline:14px;font-size:14px;line-height:1.75;text-shadow:0 1px 3px #000}.smchat p{margin:0}.smchat p[dir=ltr]{text-align:left}.smchat p[dir=rtl]{text-align:right}
.smpane:nth-child(4){display:flex;flex-direction:column}.smpane:nth-child(4) .smov{flex:1}
@media (max-width:620px){.smbody{grid-template-columns:1fr}.smnav{flex-direction:row;justify-content:center;border-inline-end:0;border-bottom:1px solid var(--line);padding:12px}
 .smmain{padding:14px 16px}.smtiles{grid-template-columns:1fr 1fr}.smtile:last-child{display:none}.smctrs{grid-template-columns:1fr 1fr}.smrow{gap:10px;font-size:14px}.smev{width:52px}}
@media (prefers-reduced-motion:reduce){.smpane,.smnav button{transition:none}}
.dlchecks{list-style:none;margin:14px 0 0;padding:0;display:grid;grid-template-columns:repeat(2,minmax(0,max-content));gap:12px 40px}
.dlchecks li{display:flex;align-items:center;gap:10px;color:var(--soft);font-size:15px;white-space:nowrap}
.dlchecks svg{flex:none;width:20px;height:20px;padding:3px;box-sizing:border-box;border-radius:6px;background:rgba(74,222,128,.12);fill:none;stroke:#4ade80;stroke-width:2.6;stroke-linecap:round;stroke-linejoin:round}
.dlmeta{margin:6px 0 0;color:var(--soft);font-size:15px}
.req{margin:0;color:var(--mute);font-size:14px}
.req a,.foot a{color:var(--soft)}
.req a:hover,.foot a:hover{color:var(--text)}
section{margin-top:40px}
h2{font-size:22px;font-weight:600;margin:0 0 16px}
.feats{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:14px}.feats.n2{grid-template-columns:repeat(2,1fr)}.feats.n3{grid-template-columns:repeat(3,1fr)}.feats.n4{grid-template-columns:repeat(4,1fr)}
@media (max-width:960px){.feats.n4{grid-template-columns:repeat(2,1fr)}}@media (max-width:720px){.feats.n3{grid-template-columns:1fr}}@media (max-width:540px){.feats.n2,.feats.n4{grid-template-columns:1fr}}
.fsum{color:var(--soft);margin:-6px 0 22px;font-size:15px}.fg{margin:0 0 26px}.fgh{display:flex;align-items:baseline;gap:10px;flex-wrap:wrap;margin:0 0 10px}.fgh h3{margin:0;font-size:13px;letter-spacing:.08em;text-transform:uppercase;color:var(--red2);font-weight:700}html[lang=ar] .fgh h3{letter-spacing:0;font-size:15px}.fgh span{color:var(--soft);font-size:14px}
.feat .nb{position:absolute;top:14px;inset-inline-end:14px;font-size:11px;font-weight:700;padding:2px 8px;border-radius:999px;background:color-mix(in srgb,var(--red2) 18%,transparent);color:var(--red2);border:1px solid color-mix(in srgb,var(--red2) 40%,transparent)}.feat .fl{display:inline-block;margin-top:10px;font-size:14px;color:var(--red2);text-decoration:none}.feat .fl:hover{text-decoration:underline}.feat.isnew{border-color:color-mix(in srgb,var(--red2) 35%,var(--line))}
.feat{position:relative;background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:18px}
.feat svg{color:var(--red2)}
.feat h3{margin:10px 0 6px;font-size:17px;font-weight:600}
.beta{font-size:11px;font-weight:700;color:#d29922;border:1px solid rgba(210,153,34,.55);border-radius:5px;padding:0 6px;margin-inline-start:4px;vertical-align:2px}
.feat p{margin:0;color:var(--soft);font-size:15px;overflow-wrap:anywhere}
.lbhead{display:flex;align-items:center;gap:10px}.lbhead svg{width:24px;height:24px;fill:none;stroke:var(--red2);stroke-width:2;stroke-linecap:round;stroke-linejoin:round}
.lbgrid{display:grid;grid-template-columns:1.6fr 1fr;gap:14px;align-items:start}.lbcol{display:grid;gap:14px;min-width:0}@media (max-width:760px){.lbgrid{grid-template-columns:1fr}}
.lbcard{background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:22px;position:relative;overflow:hidden}
.lbcard.main::before{content:"";position:absolute;inset:-40% auto auto -20%;width:60%;height:120%;background:radial-gradient(var(--glow2),transparent 70%);pointer-events:none}
.lbtop{display:flex;gap:14px;align-items:center}.lbic{width:48px;height:48px;border-radius:12px;display:grid;place-items:center;background:color-mix(in srgb,var(--red2) 16%,transparent);color:var(--red2);flex:none}
.lbic svg{width:24px;height:24px;fill:none;stroke:currentColor;stroke-width:2;stroke-linecap:round;stroke-linejoin:round}
.lbcard h3{margin:0;font-size:19px;font-weight:600}.lbcard p{color:var(--soft);font-size:15px;margin:12px 0}
.lbpts{list-style:none;padding:0;margin:0 0 14px;display:grid;gap:8px;color:var(--soft);font-size:15px}.lbpts li::before{content:"✓";color:var(--ok);margin-inline-end:8px;font-weight:700}
.lbst{border-top:1px solid var(--line);padding-top:12px;margin-bottom:0!important;color:var(--mute)!important;font-size:13px!important}
.lbsteps{list-style:none;padding:0;margin:14px 0 0;display:grid;gap:12px}.lbsteps li{display:flex;gap:12px;align-items:center;color:var(--soft);font-size:15px}
.lbsteps .num{width:28px;height:28px;border-radius:50%;display:grid;place-items:center;background:var(--chip);border:1px solid var(--line);font-weight:700;color:var(--text);flex:none}
.lbsoon{margin-top:16px;padding:14px 16px;border:1px dashed var(--line);border-radius:10px;opacity:.8}.lbsoon p{margin:4px 0 0!important;font-size:14px!important}
.steps{list-style:none;margin:0;padding:0;display:flex;flex-direction:column;gap:12px}
.steps li{display:flex;gap:14px;align-items:flex-start;background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:14px 16px;font-size:16px}
.num{width:28px;height:28px;border-radius:50%;background:var(--red2);color:#fff;display:flex;align-items:center;justify-content:center;font-weight:600;font-size:15px;flex:none}
.note{margin-top:14px;border:1px solid var(--line);border-inline-start:3px solid var(--red2);border-radius:12px;padding:14px 16px;background:var(--panel)}
.note p{margin:6px 0 0;color:var(--soft);font-size:15px}
.faq details{background:var(--panel);border:1px solid var(--line);border-radius:12px;margin-bottom:10px}
.faq summary{cursor:pointer;padding:14px 16px;font-weight:600;list-style-position:inside}
.faq summary:focus-visible{outline:2px solid var(--red2);outline-offset:-2px;border-radius:12px}
.faq p{margin:0;padding:0 16px 14px;color:var(--soft);font-size:15px;overflow-wrap:anywhere}
.cmpwrap{overflow-x:auto;border:1px solid var(--line);border-radius:12px;background:var(--panel)}
table.cmp{width:100%;border-collapse:collapse;font-size:15px;min-width:680px}
.cmp .mk{display:inline-block;width:1.2em;font-weight:700}.cmp .mk.yes{color:var(--ok)}.cmp .mk.no{color:var(--mute)}
.cmp th,.cmp td{text-align:start;padding:12px 16px;border-bottom:1px solid var(--line);vertical-align:top;overflow-wrap:anywhere}
.cmp tbody tr:last-child th,.cmp tbody tr:last-child td{border-bottom:0}
.cmp thead th{font-size:14px;color:var(--mute);font-weight:600}
.cmp thead th.us{color:var(--red2)}
.cmp tbody th{font-weight:600;width:28%}
.cmp td{color:var(--soft)}
.cmp td.us{color:var(--text);background:color-mix(in srgb,var(--red2) 7%,transparent)}
.cmp tr.con td.us{color:var(--soft)}
.cmpnote{color:var(--mute);font-size:14px;margin:10px 2px 0}
@media (max-width:520px){.hero h1{font-size:30px}.dl{width:100%;justify-content:center}.dlbox{align-items:stretch}.dlrow{flex-direction:column;align-items:stretch}.dlusers{justify-content:center}.dlchecks{gap:12px 18px}.dlchecks li{white-space:normal;font-size:14px}}
@media (max-width:520px){h1{font-size:23px}.wrap{padding-left:14px;padding-right:14px}}
[hidden]{display:none!important}
.tabs{display:flex;gap:4px;border-bottom:1px solid var(--line);margin-bottom:18px;overflow-x:auto;overflow-y:hidden;padding-bottom:1px}
.tab{background:none;border:0;border-bottom:2px solid transparent;color:var(--mute);padding:10px 16px;font:600 16px 'Outfit','Tajawal',sans-serif;cursor:pointer;margin-bottom:-1px;white-space:nowrap}
/* 1.18.0: the channel's banner on its public page, blending into the page (no frame) */
.pbanner{position:absolute;left:0;top:0;width:100%;height:clamp(220px,32vw,420px);object-fit:cover;object-position:center 50%;z-index:0;pointer-events:none;opacity:.92;
 -webkit-mask-image:linear-gradient(180deg,#000 35%,transparent 100%),linear-gradient(90deg,transparent 0,#000 18%,#000 82%,transparent 100%);-webkit-mask-composite:source-in;
 mask-image:linear-gradient(180deg,#000 35%,transparent 100%),linear-gradient(90deg,transparent 0,#000 18%,#000 82%,transparent 100%);mask-composite:intersect}
.pbanner.p0{object-position:center 0}.pbanner.p100{object-position:center 100%}
body:has(.pbanner){position:relative;--bnh:clamp(220px,32vw,420px);background:radial-gradient(1100px 560px at 82% -90px,var(--glow1),transparent 64%),radial-gradient(900px 480px at 8% -110px,var(--glow2),transparent 62%),var(--bg)}
body:has(.pbanner)::before{content:"";position:absolute;inset:0;z-index:0;pointer-events:none;background:var(--pat) 0 0/260px 260px repeat;
 -webkit-mask-image:linear-gradient(180deg,transparent 0,transparent calc(var(--bnh) * .8),#000 calc(var(--bnh) + 40px));mask-image:linear-gradient(180deg,transparent 0,transparent calc(var(--bnh) * .8),#000 calc(var(--bnh) + 40px))}   /* 1.18.0: with a banner, the pattern starts under it */.wrap:has(.pbanner)>*:not(.pbanner){position:relative;z-index:1}
.top.withbanner{margin-top:clamp(120px,20vw,260px)}
.top.withbanner .av{width:96px;height:96px;border:4px solid var(--bg);box-shadow:0 8px 30px rgba(0,0,0,.6)}
.top.withbanner h1{text-shadow:0 2px 12px rgba(0,0,0,.8)}
.tabs .lang{margin-inline-start:auto;align-self:center;padding:6px 12px;font-size:14px;flex:none}.tabs.nolb{justify-content:flex-end;border-bottom:0;margin-bottom:8px}
@media (max-width:520px){body:has(.pbanner){--bnh:240px}.pbanner{height:240px;-webkit-mask-image:linear-gradient(180deg,#000 40%,transparent 100%);mask-image:linear-gradient(180deg,#000 40%,transparent 100%)}
 .top.withbanner{margin-top:120px}.top.withbanner .av{width:72px;height:72px}}
@media (prefers-color-scheme:light){.top.withbanner h1{text-shadow:none}}
.tab:hover,.tab:focus-visible{color:var(--text);outline:none}
.tab.on{color:var(--text);border-bottom-color:var(--red2)}
.subtabs{display:flex;gap:8px;flex-wrap:wrap;margin-bottom:14px}
.sub-tab{border:1px solid var(--line);background:var(--chip);color:var(--soft);padding:7px 14px;border-radius:8px;font:500 15px 'Outfit','Tajawal',sans-serif;cursor:pointer}
.sub-tab:hover,.sub-tab:focus-visible{border-color:var(--red2);outline:none}
.sub-tab.on{border-color:var(--red2);color:var(--text);background:color-mix(in srgb,var(--red2) 15%,transparent)}
.per-tab{border:1px solid var(--line);background:transparent;color:var(--soft);padding:8px 18px;border-radius:999px;font:600 15px 'Outfit','Tajawal',sans-serif;cursor:pointer}.per-tab:hover,.per-tab:focus-visible{border-color:var(--red2);outline:none}.per-tab.on{background:var(--red2);border-color:var(--red2);color:#fff}
.f-tab{border:1px solid var(--line);background:transparent;color:var(--soft);padding:8px 18px;border-radius:999px;font:600 15px 'Outfit','Tajawal',sans-serif;cursor:pointer}.f-tab:hover,.f-tab:focus-visible{border-color:var(--red2);outline:none}.f-tab.on{background:var(--red2);border-color:var(--red2);color:#fff}
.lb{background:var(--panel);border:1px solid var(--line);border-radius:12px;overflow:hidden}
.lbrow{display:flex;align-items:center;gap:14px;padding:12px 18px;border-bottom:1px solid var(--line);border-inline-start:3px solid transparent}
/* 1.21.0: what changed since the page was opened glows for a moment (the page updates itself quietly) */
@keyframes fresh{0%,35%{box-shadow:0 0 0 2px var(--red2,#d6141f),0 0 22px var(--glow1);background-color:color-mix(in srgb,var(--red2,#d6141f) 22%,transparent)}100%{box-shadow:0 0 0 0 transparent,0 0 0 transparent}}
.chip.fresh,.gcard.fresh,.lbrow.fresh{animation:fresh 2.6s ease-out 1}
@media (prefers-reduced-motion:reduce){.chip.fresh,.gcard.fresh,.lbrow.fresh{animation:none}}
.lbrow:last-child{border-bottom:0}
.fnow{display:flex;align-items:center;gap:16px;padding:18px 20px;margin-bottom:14px;border:1px solid color-mix(in srgb,var(--red2) 55%,var(--line));border-radius:12px;background:linear-gradient(135deg,color-mix(in srgb,var(--red2) 22%,transparent),transparent 70%),var(--panel)}
.fnow .fl{font-size:34px;filter:drop-shadow(0 0 10px #ff5a3c)}
.fnow small{display:block;color:var(--mute);font-size:12px;text-transform:uppercase;letter-spacing:.05em}
.fnow b{font-size:22px;color:var(--text)}
.fnow .v{margin-inline-start:auto;text-align:end}
.fnow .v b{font-size:20px;color:#ffb36b}
.fnow p{margin:2px 0 0;color:var(--soft);font-size:13px}
.lbrow .nm small{display:block;color:var(--mute);font-size:12px}
@media(max-width:600px){.fnow{flex-wrap:wrap}.fnow .v{margin-inline-start:0;width:100%;text-align:start;padding-inline-start:50px}}
.rk{width:28px;flex:none;text-align:center;font-weight:600;color:var(--mute)}
.nm{flex:1;min-width:0;overflow-wrap:anywhere;font-weight:500;color:var(--soft)}
.nm small{display:block;color:var(--mute);font-size:13px;font-weight:400}
.wn{font-weight:600;white-space:nowrap;color:var(--soft)}
:root{--gold:#e5b74b;--silver:#c5cad3;--bronze:#d18a4a}
@media (prefers-color-scheme:light){:root{--gold:#b8860b;--silver:#7f8792;--bronze:#a35a1f}}
.lbrow:nth-child(1){--c:var(--gold)}.lbrow:nth-child(2){--c:var(--silver)}.lbrow:nth-child(3){--c:var(--bronze)}
.lbrow:nth-child(-n+3){border-inline-start-color:var(--c)}
.lbrow:nth-child(-n+3) .rk,.lbrow:nth-child(-n+3) .nm,.lbrow:nth-child(-n+3) .wn{color:var(--c);font-weight:700}
`;

// The page script: picks the language, draws the groups, search and copy. All text goes in with textContent (never as HTML).
const CLIENT = `(function(){
var T=${JSON.stringify(TEXT)},ORDER=${JSON.stringify(PERMS)},TOPICS=${JSON.stringify(TOPICS)},GROUPS=${JSON.stringify(GROUP_IDS)};
var el=document.getElementById("data"),D=el?JSON.parse(el.textContent):null,lang="en";
try{lang=localStorage.getItem("lang")||""}catch(e){}
if(lang!=="en"&&lang!=="ar")lang=/^ar\\b/i.test(navigator.language||"")?"ar":"en";
function t(k,p){var s=(T[lang]||T.en)[k]||T.en[k]||k;if(p)for(var x in p)s=s.split("{"+x+"}").join(p[x]);return s}
function $(id){return document.getElementById(id)}
function when(sec,day){var d=new Date(sec*1000);try{return day?d.toLocaleDateString(lang==="ar"?"ar":"en",{dateStyle:"medium"}):d.toLocaleString(lang==="ar"?"ar":"en",{dateStyle:"medium",timeStyle:"short"})}catch(e){return d.toISOString().slice(0,day?10:16).replace("T"," ")}}
var toastT=null;
function toast(msg){var b=$("toast");if(!b)return;b.textContent=msg;b.classList.add("show");clearTimeout(toastT);toastT=setTimeout(function(){b.classList.remove("show")},1600)}
function copy(txt){function done(){toast(t("copied",{c:txt}))}
  try{navigator.clipboard.writeText(txt).then(done,function(){fallback()})}catch(e){fallback()}
  function fallback(){var a=document.createElement("textarea");a.value=txt;a.setAttribute("readonly","");a.style.position="fixed";a.style.opacity="0";document.body.appendChild(a);a.select();try{document.execCommand("copy");done()}catch(e){}a.remove()}}
var cur="cmds",shownPlayers=0,sub="all",per=(function(){try{var p=new URLSearchParams(location.search).get("p");return p==="week"||p==="month"?p:""}catch(e){return ""}})();
function ownCount(){return D.commands.filter(function(c){return !c.builtin&&!c.game}).length}
function setCount(){
  if(!$("count")||!D)return;
  var lb=cur==="lb"||cur==="first",k=lb?shownPlayers:ownCount(),p=lb?"players":"count",m=k%100;
  $("count").textContent=k===1?t(p+"1"):k===2?t(p+"2"):(m>=3&&m<=10)?t(p+"_few",{n:k}):t(p,{n:k})}
function drawLb(){
  var box=$("lbrows");if(!box||!D||!D.leaderboard)return;box.textContent="";
  var board=per?(D.leaderboard[per]||{}):D.leaderboard;     // 1.15.0: all time / this week / this month
  var rows=(board[sub]||[]).filter(function(r){return r&&r.w>0}).slice(0,10);
  shownPlayers=rows.length;setCount();
  if(!rows.length){var e=document.createElement("p");e.className="empty";e.textContent=t("lb_empty");box.appendChild(e);return}
  rows.forEach(function(r,i){
    var row=document.createElement("div");row.className="lbrow";
    var rk=document.createElement("span");rk.className="rk";rk.textContent=String(i+1);
    var nm=document.createElement("div");nm.className="nm";var b=document.createElement("bdi");b.textContent=r.n;nm.appendChild(b);
    if(sub==="all"){var s=document.createElement("small");s.textContent=[["l","حروف"],["u","رتب"],["e","ايموجي"],["r","عكس"],["m","احسب"],["s","سلم"],["q","سؤال"],["g","لغز"],["t","ترجم"],["o","ضد"],["d","الدخيل"],["c","عواصم"]].filter(function(g){return r[g[0]]}).map(function(g){return g[1]+" "+r[g[0]]}).join(" · ");nm.appendChild(s)}
    var w=document.createElement("span");w.className="wn";w.textContent=r.w===1?t("win1"):t("wins",{n:r.w});
    if(FR.lb&&FR.lb[r.n]!==r.w)row.classList.add("fresh");
    row.appendChild(rk);row.appendChild(nm);row.appendChild(w);box.appendChild(row)})}
function showTab(tab){
  if(!$("tabs"))return;if(!$("pane-"+tab))tab="cmds";cur=tab;
  document.querySelectorAll(".tab").forEach(function(x){x.classList.toggle("on",x.getAttribute("data-tab")===tab)});
  ["cmds","lb","first"].forEach(function(k){var p=$("pane-"+k);if(p)p.hidden=k!==tab});setCount();
  try{var base=location.pathname.replace(/\\/(leaderboard|first)\\/?$/,"");history.replaceState(null,"",tab==="lb"?base+"/leaderboard":tab==="first"?base+"/first":base)}catch(e){}}
/* 1.18.0: First in chat: who has the streak now, the longest streaks, and who was first the most */
var fsub="peak";
function fcount(k,pre){var m=k%100;return k===1?t(pre+"1"):k===2?t(pre+"2"):(m>=3&&m<=10)?t(pre+"_few",{n:k}):t(pre,{n:k})}
function drawFirst(){var box=$("frows");if(!box||!D||!D.firsts)return;box.textContent="";var F=D.firsts;
  var now=F.now;$("fnow").hidden=!now;if(now){$("fnown").textContent=now.n;$("fnowv").textContent=t("f_row",{s:fcount(now.v,"f_s")})}
  var rows=(F[fsub]||[]).filter(function(r){return r&&r.v>0}).slice(0,10);
  var other={};(F[fsub==="peak"?"count":"peak"]||[]).forEach(function(r){other[r.n]=r.v});
  if(cur==="first"){shownPlayers=rows.length;setCount()}
  if(!rows.length){var e=document.createElement("p");e.className="empty";e.textContent=t("f_empty");box.appendChild(e);return}
  rows.forEach(function(r,i){var row=document.createElement("div");row.className="lbrow";
    var rk=document.createElement("span");rk.className="rk";rk.textContent=String(i+1);
    var nm=document.createElement("div");nm.className="nm";var b=document.createElement("bdi");b.textContent=r.n;nm.appendChild(b);
    var o=other[r.n];if(o){var sm=document.createElement("small");sm.textContent=fsub==="peak"?fcount(o,"f_c"):"🔥 "+fcount(o,"f_s");nm.appendChild(sm)}
    var w=document.createElement("span");w.className="wn";w.textContent=fsub==="peak"?"🔥 "+fcount(r.v,"f_s"):fcount(r.v,"f_c");
    if(FR.f&&FR.f[r.n]!==r.v)row.classList.add("fresh");
    row.appendChild(rk);row.appendChild(nm);row.appendChild(w);box.appendChild(row)})}
function chip(c,sub,small){   // 1.13.0: a command with a short example (or what it does) under its name
  var b=document.createElement("button"),i=document.createElement("bdi");b.type="button";b.className="chip"+(sub?" has-ex":"");i.textContent=c.name;
  var top=document.createElement("span");top.className="ct";top.appendChild(i);
  if(small){var s=document.createElement("small");s.textContent=small;top.appendChild(s)}
  b.appendChild(top);
  if(sub){var e=document.createElement("span");e.className="ex";e.dir="auto";e.textContent=sub;b.appendChild(e);b.title=c.name+"  →  "+sub}
  if(FR.c&&FR.c[c.name]!==(c.ex||"")+"|"+(c.perm||""))b.classList.add("fresh");
  b.addEventListener("click",function(){copy(c.name)});return b}
function group(title,list,cls,make){var g=document.createElement("section");g.className="group"+(cls?" "+cls:"");var h=document.createElement("h2");h.textContent=title+" ";
  var n=document.createElement("span");n.className="n";n.textContent="("+list.length+")";h.appendChild(n);g.appendChild(h);
  var w=document.createElement("div");w.className="chips";list.forEach(function(c){w.appendChild(make(c))});g.appendChild(w);return g}
function biText(c){return c.key?t("bd_"+c.key):""}
function gmText(c){return t("gd_"+c.game+"_"+c.what)}
/* 1.17.0: one card per game action (its "game" + "what", as the app sends them), with all the commands that do it as chips
   on top, in the order they came; each name keeps its own direction (bdi dir=auto). A click on a name copies it. */
function gameCards(cmds){var out=[],at={};cmds.forEach(function(c){if(!c.game)return;var k=c.game+"/"+c.what;
  if(!at[k]){at[k]={game:c.game,what:c.what,perm:c.perm,names:[]};out.push(at[k])}at[k].names.push(c.name)});return out}
function gameCard(g){var d=document.createElement("div");d.className="gcard";var top=document.createElement("div");top.className="gnames";
  g.names.forEach(function(n){var b=document.createElement("button");b.type="button";b.className="gname";var i=document.createElement("bdi");i.dir="auto";i.textContent=n;b.appendChild(i);
    b.title=t("copy");b.addEventListener("click",function(){copy(n)});top.appendChild(b)});
  var p=document.createElement("p");p.className="gdesc";p.dir="auto";p.textContent=(g.text!==undefined?g.text:gmText(g)).replace(/\u00ab([^\u00bb]+)\u00bb/g,"\u00ab\u2068$1\u2069\u00bb");   // a «name» inside keeps its own direction
  var w=document.createElement("small");w.className="gwho";w.textContent=t("g_"+g.perm);
  if(!p.textContent)p.hidden=true;
  if(FR.c&&g.names.some(function(n){return !(n in FR.c)}))d.classList.add("fresh");
  d.appendChild(top);d.appendChild(p);d.appendChild(w);return d}
function hit(c,q,extra){return !q||c.name.toLowerCase().indexOf(q)>=0||(extra||"").toLowerCase().indexOf(q)>=0}
/* 1.22.4: what a command is about. The app says it ("topic"); a list from an older app is guessed from the example reply. */
function topicOf(c){if(c.topic)return c.topic;var x=c.ex||"";
  if(/https?:\\/\\/|#\\d{3,}/.test(x))return "link";
  if(/following|1 year, 2 months|3 years, 4 months|Jan 5, 2025|34 hours|^1,250$|on Twitch for|سنة وشهران|3 سنوات|5 يناير 2025|34 ساعة/.test(x))return "you";
  if(/\\((the game|the stream title|last stream|the follower count|a clip link|the weather|the time|اللعبة|عنوان البث|لعبة البث|عدد المتابعين|رابط كليب|الطقس|الوقت)|2h 15m|2س 15د/.test(x))return "stream";
  if(/\\((a calculated value|text from a website|a random viewer|قيمة محسوبة|نص من موقع|مشاهد عشوائي)\\)/.test(x))return "fun";
  if(/(^|[ :])7$/.test(x))return "count";
  return "chat"}
/* shortcuts that do the same thing (!g !r !v: change the game) share one card */
function ownCards(cs){var out=[],at={};cs.forEach(function(c){var x=c.ex||"";
  if(/^\\((moderators change|يغيّر به المشرفون)/.test(x)){if(at[x]){at[x].names.push(c.name);return}out.push(at[x]={names:[c.name],text:x,perm:c.perm})}else out.push(c)});
  return out.map(function(o){return o.names&&o.names.length===1?{name:o.names[0],ex:o.text,perm:o.perm}:o}).sort(function(a,b){return (a.names?0:1)-(b.names?0:1)})}
var pick="all";
/* 1.22.4: the streamer's welcome text and links. A known site shows its name, any other one its address. */
var SITES=[["Discord",/(^|\\.)discord\\.(gg|com)$/],["YouTube",/(^|\\.)(youtube\\.com|youtu\\.be)$/],["X",/(^|\\.)(x|twitter)\\.com$/],["TikTok",/(^|\\.)tiktok\\.com$/],["Instagram",/(^|\\.)instagram\\.com$/],["Snapchat",/(^|\\.)snapchat\\.com$/],["Twitch",/(^|\\.)twitch\\.tv$/],["Kick",/(^|\\.)kick\\.com$/],["Steam",/(^|\\.)steamcommunity\\.com$/],["Telegram",/^t\\.me$/],["WhatsApp",/(^|\\.)(whatsapp\\.com|wa\\.me)$/]];
function drawHello(p){var h=$("hello");if(!h)return;var tx=$("hellot"),l=$("hellol"),ls=p.links||[];tx.textContent=p.welcome||"";tx.hidden=!p.welcome;l.textContent="";
  ls.forEach(function(u){var x;try{x=new URL(u)}catch(e){return}if(!/^https?:$/.test(x.protocol))return;
    var a=document.createElement("a"),s=SITES.filter(function(q){return q[1].test(x.hostname)})[0];a.href=x.href;a.target="_blank";a.rel="noopener noreferrer nofollow ugc";a.title=x.href;a.textContent=s?s[0]:x.hostname.replace(/^www\\./,"");l.appendChild(a)});
  h.hidden=!p.welcome&&!l.childNodes.length}
function draw(){
  if(!D||!D.commands)return;var q=($("q").value||"").trim().toLowerCase(),box=$("groups"),shown=0,G=[];box.textContent="";
  function own(id,title,cs){if(cs.length)G.push({id:id,title:title,n:cs.length,make:function(){
    var g=group(title,cs,"",function(c){return chip(c,"","")}),w=g.querySelector(".chips");w.className="ogrid";w.textContent="";
    ownCards(cs).forEach(function(o){w.appendChild(o.names?gameCard(o):chip(o,o.ex||"",o.perm!=="everyone"&&o.perm!==id?t("g_"+o.perm):""))});return g}})}
  var mine=D.commands.filter(function(c){return !c.builtin&&!c.game&&hit(c,q,c.ex)});
  var PG=D.page||{},order=(PG.groups||[]).slice(),names={},pins=PG.pins||[];      // the streamer's own arrangement (1.22.4), then whatever it doesn't name
  order.forEach(function(g){names[g.id]=g});GROUPS.forEach(function(id){if(!names[id])order.push(names[id]={id:id})});
  function groupOf(c){return c.topic&&names[c.topic]?c.topic:c.perm==="everyone"?(TOPICS.indexOf(c.topic)<0?topicOf({ex:c.ex}):c.topic):c.perm}
  function titleOf(g){return g.name||t((TOPICS.indexOf(g.id)>=0?"tp_":"g_")+g.id)}
  function cards(id,title,list,cls){if(list.length)G.push({id:id,title:title,n:list.length,make:function(){
    var gg=group(title,list,cls,gameCard);gg.querySelector(".chips").className="gcards";return gg}})}
  own("pins",t("tp_pins"),pins.map(function(n){return mine.filter(function(c){return c.name===n})[0]}).filter(Boolean));
  var rest=mine.filter(function(c){return pins.indexOf(c.name)<0});
  var gm=gameCards(D.commands).filter(function(g){return g.names.some(function(n){return hit({name:n},q,gmText(g))})});      // 1.13.0: the mini games' commands
  var bi=[],at={};D.commands.forEach(function(c){if(!c.builtin)return;var k=c.key||c.name;      // the app's built-in commands (two names of one command share a card)
    if(!at[k]){at[k]={names:[],text:biText(c),perm:c.perm};bi.push(at[k])}at[k].names.push(c.name)});
  bi=bi.filter(function(g){return g.names.some(function(n){return hit({name:n},q,g.text)})});
  order.forEach(function(g){if(g.id==="games")cards(g.id,titleOf(g),gm,"games");else if(g.id==="builtin")cards(g.id,titleOf(g),bi,"builtin");
    else own(g.id,titleOf(g),rest.filter(function(c){return groupOf(c)===g.id}))});
  drawHello(PG);
  if(pick!=="all"&&!G.some(function(g){return g.id===pick}))pick="all";
  G.forEach(function(g){shown+=g.n;if(pick==="all"||pick===g.id)box.appendChild(g.make())});
  var nav=$("cats");if(nav){nav.hidden=G.length<3;nav.setAttribute("aria-label",t("tp_aria"));nav.textContent="";
    [{id:"all",title:t("tp_all"),n:0}].concat(G).forEach(function(g){var b=document.createElement("button");b.type="button";b.className="cat";b.setAttribute("aria-pressed",pick===g.id);b.setAttribute("data-cat",g.id);b.textContent=g.title;
      if(g.n){var s=document.createElement("small");s.textContent=" "+g.n;b.appendChild(s)}
      b.addEventListener("click",function(){pick=g.id;draw();var y=document.querySelector('.cat[data-cat="'+g.id+'"]');if(y)y.focus({preventScroll:true})});nav.appendChild(b)})}
  var none=$("none");none.hidden=shown>0;none.textContent=D.commands.length?t("none"):t("empty");
  setCount();   // Arabic: 2 = dual, 3-10 = plural
  $("updated").textContent=t("updated",{t:when(D.updated)})}
/* 1.17.0: the Variables page: Try it (sample values in the page's language), the search, a click copies a variable */
${fillVars.toString()}
var VS=${JSON.stringify(VAR_SAMPLE)},vTyped=false;
function vTry(){var i=$("vtin");if(!i)return;if(!vTyped)i.value=t("v_try_ex");$("vtout").textContent=fillVars(i.value,VS[lang]||VS.en)}
function vFind(){var q=($("vq").value||"").trim().toLowerCase(),any=false;
  document.querySelectorAll(".vgroup").forEach(function(g){var n=0;g.querySelectorAll(".vcard").forEach(function(c){var on=!q||c.getAttribute("data-s").indexOf(q)>=0;c.hidden=!on;if(on)n++});g.hidden=!n;if(n)any=true});
  $("vnone").hidden=any}
if($("vtin")){$("vtin").addEventListener("input",function(){vTyped=true;vTry()});$("vq").addEventListener("input",vFind)}
document.addEventListener("click",function(e){var b=e.target.closest?e.target.closest("[data-copy]"):null;if(b)copy(b.getAttribute("data-copy"))});
function apply(){
  document.documentElement.lang=lang;document.documentElement.dir=lang==="ar"?"rtl":"ltr";
  document.querySelectorAll("[data-t]").forEach(function(x){var p={};for(var k in x.dataset)p[k]=x.dataset[k];if(p.d)p.d=when(+p.d,true);x.textContent=t(x.getAttribute("data-t"),p)});
  var q=$("q");if(q){q.placeholder=t("search");q.setAttribute("aria-label",t("search"))}
  var vq=$("vq");if(vq){vq.placeholder=t("v_search");vq.setAttribute("aria-label",t("v_search"));vTry()}
  var b=$("lang");if(b){b.textContent=t("lang");b.lang=lang==="ar"?"en":"ar"}draw();drawLb();drawFirst()}
if($("lang"))$("lang").addEventListener("click",function(){lang=lang==="ar"?"en":"ar";try{localStorage.setItem("lang",lang)}catch(e){}apply()});
(function(){var w=document.getElementById("smwin");if(!w)return;   // 1.18.0: the app sample on the home page
  var bs=w.querySelectorAll(".smnav button"),ps=w.querySelectorAll(".smpane"),cur=0,hover=false,timer=null,
    still=window.matchMedia&&matchMedia("(prefers-reduced-motion: reduce)").matches;
  function go(i){cur=(i+ps.length)%ps.length;ps.forEach(function(p,k){p.classList.toggle("on",k===cur)});bs.forEach(function(b,k){b.classList.toggle("on",k===cur)})}
  function start(){clearInterval(timer);if(!still)timer=setInterval(function(){if(!hover&&!document.hidden)go(cur+1)},3500)}
  bs.forEach(function(b,k){b.addEventListener("click",function(){go(k);start()})});
  w.addEventListener("mouseenter",function(){hover=true});w.addEventListener("mouseleave",function(){hover=false});
  var cs=w.querySelectorAll(".smctr b");if(!still)setInterval(function(){if(cur!==0||document.hidden)return;var c=cs[Math.floor(Math.random()*cs.length)];c.textContent=+c.textContent+1;c.classList.add("bump");setTimeout(function(){c.classList.remove("bump")},450)},1100);
  start()})();

if($("q"))$("q").addEventListener("input",function(){FR={};draw()});
/* 1.21.0: the page keeps itself fresh. Every few minutes (and when you come back to the tab) it quietly asks for the
   channel's newest list; only the parts that really changed are drawn again (what you typed, the tab you're on and
   where you scrolled stay), and what's new glows for a moment. No reload, no flash. */
var FR={},lastCheck=Date.now(),EVERY=180000;
function sigLb(){var o={},b=D&&D.leaderboard?(per?(D.leaderboard[per]||{}):D.leaderboard):null;((b&&b[sub])||[]).forEach(function(r){o[r.n]=r.w});return o}
function sigF(){var o={};((D&&D.firsts&&D.firsts[fsub])||[]).forEach(function(r){o[r.n]=r.v});return o}
function sigC(){var o={};((D&&D.commands)||[]).forEach(function(c){o[c.name]=(c.ex||"")+"|"+(c.perm||"")});return o}
async function refresh(){
  if(!D||!D.login||!D.commands)return;lastCheck=Date.now();
  try{var r=await fetch("/api/list/"+encodeURIComponent(D.login),{cache:"no-cache"});if(!r.ok)return;var n=await r.json();
    if(!n||!Array.isArray(n.commands)||n.updated===D.updated)return;
    if(!!n.leaderboard!==!!D.leaderboard||!!n.firsts!==!!D.firsts){if(!($("q")&&$("q").value)){location.reload()}return}   /* a new tab appeared: the page itself changes */
    var j=JSON.stringify,cc=j([n.commands,n.page])!==j([D.commands,D.page]),lc=j(n.leaderboard)!==j(D.leaderboard),fc=j(n.firsts)!==j(D.firsts);
    FR={c:cc?sigC():null,lb:lc?sigLb():null,f:fc?sigF():null};
    D.commands=n.commands;D.page=n.page;D.leaderboard=n.leaderboard;D.firsts=n.firsts;D.updated=n.updated;
    if(cc)draw();else{$("updated").textContent=t("updated",{t:when(D.updated)})}
    if(lc)drawLb();if(fc)drawFirst();
    setTimeout(function(){FR={}},3000)}catch(e){}}
if(D&&D.login&&D.commands){
  setInterval(function(){if(!document.hidden)refresh()},EVERY);
  document.addEventListener("visibilitychange",function(){if(!document.hidden&&Date.now()-lastCheck>60000)refresh()})}
window.__fqpnRefresh=refresh;
document.querySelectorAll("img.av").forEach(function(im){function swap(){var m=document.createElement("div");m.className="av mark";im.replaceWith(m)}if(im.complete&&!im.naturalWidth)swap();else im.addEventListener("error",swap)});   // no picture: the red mark instead
if($("tabs")){
  document.querySelectorAll(".tab").forEach(function(x){x.addEventListener("click",function(){showTab(x.getAttribute("data-tab"))})});
  document.querySelectorAll(".sub-tab").forEach(function(x){x.addEventListener("click",function(){sub=x.getAttribute("data-sub");document.querySelectorAll(".sub-tab").forEach(function(y){y.classList.toggle("on",y===x)});drawLb()})});
  document.querySelectorAll(".per-tab").forEach(function(x){x.classList.toggle("on",x.getAttribute("data-per")===per);x.addEventListener("click",function(){per=x.getAttribute("data-per");document.querySelectorAll(".per-tab").forEach(function(y){y.classList.toggle("on",y===x)});drawLb()})});
  document.querySelectorAll(".f-tab").forEach(function(x){x.addEventListener("click",function(){fsub=x.getAttribute("data-f");document.querySelectorAll(".f-tab").forEach(function(y){y.classList.toggle("on",y===x)});drawFirst()})});
  if(D&&(D.tab==="lb"||D.tab==="first"))showTab(D.tab);
}
apply();
})();`;

// ---------- 1.22.0: the web version, step 2: "Sign in with Twitch" on the website ----------
// The streamer signs in with Twitch's device login (the same Twitch app as the PC app, no secret needed anywhere):
// a Twitch tab opens with the code already filled in, they press Authorize, and this site gets their login.
// The login is kept here only until the server picks it up (at most 1 hour), then deleted. The site itself only keeps
// a sign-in cookie (a random id; only its hash is saved). WEB_SIGNIN in Cloudflare: "on" = everyone sees "Sign in",
// "test" = only with ?try=1 (for trying it on your own channel), anything else = off.
// SERVER_KEY in Cloudflare (and on the server only) lets the server pick the logins up.
const WEB_SCOPES = ["user:read:chat", "user:write:chat", "moderator:manage:announcements", "channel:manage:broadcast",   // the app's own list (the same login)
  "moderator:read:followers", "channel:read:hype_train", "moderator:manage:chat_messages", "moderator:manage:banned_users",
  "moderator:read:blocked_terms", "moderator:read:chat_settings", "moderator:read:unban_requests", "moderator:read:warnings",
  "moderator:read:moderators", "moderator:read:vips", "channel:manage:vips", "channel:manage:moderators", "moderator:read:chatters",
  "channel:manage:redemptions"];
const WEB_DAYS = 30;
const WEB_COOKIE = "fqpn_s";

function webMode(env) { const m = String((env && env.WEB_SIGNIN) || "").trim().toLowerCase(); return m === "on" || m === "test" ? m : ""; }

async function webTables(db) {
  await db.batch([
    db.prepare("CREATE TABLE IF NOT EXISTS web_signin (id_hash TEXT PRIMARY KEY, device_code TEXT NOT NULL, every INTEGER NOT NULL, last_poll INTEGER NOT NULL, expires INTEGER NOT NULL)"),
    db.prepare("CREATE TABLE IF NOT EXISTS web_sessions (id_hash TEXT PRIMARY KEY, user_id TEXT NOT NULL, login TEXT NOT NULL, created INTEGER NOT NULL, expires INTEGER NOT NULL)"),
    db.prepare("CREATE TABLE IF NOT EXISTS web_handoff (user_id TEXT PRIMARY KEY, login TEXT NOT NULL, token TEXT NOT NULL, at INTEGER NOT NULL)"),
    db.prepare("CREATE TABLE IF NOT EXISTS web_users (user_id TEXT PRIMARY KEY, login TEXT NOT NULL, first INTEGER NOT NULL, last INTEGER NOT NULL)"),
    db.prepare("CREATE TABLE IF NOT EXISTS web_allow (user_id TEXT PRIMARY KEY, login TEXT NOT NULL, display TEXT, added INTEGER NOT NULL, by TEXT)"),     // 1.22.1: channels the developers let in
    db.prepare("CREATE TABLE IF NOT EXISTS web_cfg (k TEXT PRIMARY KEY, v TEXT NOT NULL)"),
  ]);
}

function webCookie(req) {
  const m = /(?:^|;\s*)fqpn_s=([a-f0-9]{64})(?:;|$)/.exec(req.headers.get("Cookie") || "");
  return m ? m[1] : "";
}

async function webWho(req, env) {          // the signed-in streamer ({user_id, login}) or null
  const sid = webCookie(req);
  if (!sid) return null;
  const now = Math.floor(Date.now() / 1000);
  const row = await env.DB.prepare("SELECT user_id, login FROM web_sessions WHERE id_hash = ? AND expires > ?").bind(await sha256hex(sid), now).first();
  return row || null;
}

function sameOrigin(req, url) {            // a POST must come from this site's own page
  const o = req.headers.get("Origin");
  return !o || o === url.origin;
}

async function twitchForm(path, form) {
  const r = await fetch("https://id.twitch.tv/oauth2/" + path, { method: "POST", headers: { "Content-Type": "application/x-www-form-urlencoded" }, body: new URLSearchParams(form).toString() });
  let d = {};
  try { d = await r.json(); } catch (e) {}
  return [r.status, d];
}

function timingSafeEq(a, b) {
  a = String(a || ""); b = String(b || "");
  if (!a || a.length !== b.length) return false;
  let x = 0;
  for (let i = 0; i < a.length; i++) x |= a.charCodeAt(i) ^ b.charCodeAt(i);
  return x === 0;
}

async function web(req, env, url) {
  const path = url.pathname;
  const now = Math.floor(Date.now() / 1000);
  if (path === "/api/server/pickup") {      // the server (and only the server) takes the new logins
    if (!env.SERVER_KEY || String(env.SERVER_KEY).length < 32) return json({ error: "not set up" }, 503);
    if (!timingSafeEq(req.headers.get("X-Server-Key"), env.SERVER_KEY)) return json({ error: "no" }, 403);
    if (req.method !== "POST") return json({ error: "Method not allowed." }, 405, { Allow: "POST" });
    await webTables(env.DB);
    const rows = (await env.DB.prepare("SELECT user_id, login, token, at FROM web_handoff WHERE at > ? LIMIT 50").bind(now - 3600).all()).results || [];
    if (rows.length) await env.DB.batch(rows.map((r) => env.DB.prepare("DELETE FROM web_handoff WHERE user_id = ? AND at = ?").bind(r.user_id, r.at)));
    await env.DB.prepare("DELETE FROM web_handoff WHERE at <= ?").bind(now - 3600).run();
    // 1.22.1: with the list on, the channels that used the website but aren't on it: the server stops their bots (their data stays)
    let blocked = [];
    if (await webLimited(env.DB)) {
      blocked = ((await env.DB.prepare("SELECT u.user_id FROM web_users u LEFT JOIN web_allow a ON a.user_id = u.user_id WHERE a.user_id IS NULL").all()).results || [])
        .map((r) => String(r.user_id)).filter((id) => !DEVELOPERS.has(id));
    }
    return json({ logins: rows.map((r) => ({ user_id: r.user_id, login: r.login, token: JSON.parse(r.token), at: r.at })), blocked });
  }
  if (!webMode(env)) return json({ error: "Not found." }, 404);
  await webTables(env.DB);
  if (path === "/api/web/me") {
    let who = await webWho(req, env);
    if (who && !(await webAllowed(env.DB, String(who.user_id)))) {        // 1.22.1: not on the list (any more): signed out
      await env.DB.prepare("DELETE FROM web_sessions WHERE user_id = ?").bind(String(who.user_id)).run();
      who = null;
    }
    return who ? json({ user_id: who.user_id, login: who.login }) : json({ error: "signed out" }, 401);
  }
  if (req.method !== "POST") return json({ error: "Method not allowed." }, 405, { Allow: "POST" });
  if (!sameOrigin(req, url)) return json({ error: "no" }, 403);
  if (path === "/api/web/signin/start") {
    if (!env.TWITCH_CLIENT_ID) return json({ error: "not set up" }, 503);
    const [st, d] = await twitchForm("device", { client_id: env.TWITCH_CLIENT_ID, scopes: WEB_SCOPES.join(" ") });
    if (st !== 200 || !d.device_code) return json({ error: "twitch" }, 502);
    const id = randHex(32);
    const every = Math.max(2, Math.min(30, +d.interval || 5));
    await env.DB.prepare("DELETE FROM web_signin WHERE expires < ?").bind(now).run();
    await env.DB.prepare("INSERT INTO web_signin (id_hash, device_code, every, last_poll, expires) VALUES (?, ?, ?, 0, ?)")
      .bind(await sha256hex(id), d.device_code, every, now + Math.min(1800, +d.expires_in || 1800)).run();
    return json({ id, uri: String(d.verification_uri || "https://www.twitch.tv/activate"), code: String(d.user_code || ""), every });
  }
  if (path === "/api/web/signin/poll") {
    let body = {};
    try { body = await req.json(); } catch (e) {}
    const id = /^[a-f0-9]{64}$/.test(String(body.id || "")) ? body.id : "";
    if (!id) return json({ state: "expired" });
    const h = await sha256hex(id);
    const row = await env.DB.prepare("SELECT device_code, every, last_poll, expires FROM web_signin WHERE id_hash = ?").bind(h).first();
    if (!row || row.expires < now) return json({ state: "expired" });
    if (now - row.last_poll < row.every) return json({ state: "pending" });           // never faster than Twitch allows
    await env.DB.prepare("UPDATE web_signin SET last_poll = ? WHERE id_hash = ?").bind(now, h).run();
    const [st, tok] = await twitchForm("token", { client_id: env.TWITCH_CLIENT_ID, scopes: WEB_SCOPES.join(" "), device_code: row.device_code,
      grant_type: "urn:ietf:params:oauth:grant-type:device_code" });
    if (st !== 200 || !tok.access_token) {
      const m = String(tok.message || "");
      if (/pending/i.test(m)) return json({ state: "pending" });
      if (/slow_down/i.test(m)) { await env.DB.prepare("UPDATE web_signin SET every = every + 5 WHERE id_hash = ?").bind(h).run(); return json({ state: "pending" }); }
      await env.DB.prepare("DELETE FROM web_signin WHERE id_hash = ?").bind(h).run();
      return json({ state: /denied/i.test(m) ? "denied" : "expired" });
    }
    await env.DB.prepare("DELETE FROM web_signin WHERE id_hash = ?").bind(h).run();
    const v = await fetch("https://id.twitch.tv/oauth2/validate", { headers: { Authorization: "OAuth " + tok.access_token } });
    const who = v.ok ? await v.json() : null;
    if (!who || !/^\d+$/.test(String(who.user_id || "")) || who.client_id !== env.TWITCH_CLIENT_ID) return json({ state: "expired" });
    const uid = String(who.user_id), login = cleanLogin(who.login);
    const banned = await env.DB.prepare("SELECT 1 FROM bans WHERE user_id = ?").bind(uid).first().catch(() => null);
    if (banned) return json({ state: "denied" });
    if (!(await webAllowed(env.DB, uid))) return json({ state: "limited" });          // 1.22.1: the website is invite-only: this channel is not on the list
    const token = { access_token: tok.access_token, refresh_token: tok.refresh_token || "", expires_at: now + (+tok.expires_in || 0),
      scopes: Array.isArray(tok.scope) ? tok.scope : String(tok.scope || "").split(" ").filter(Boolean), login, user_id: uid };
    const sid = randHex(32);
    await env.DB.batch([
      env.DB.prepare("INSERT OR REPLACE INTO web_handoff (user_id, login, token, at) VALUES (?, ?, ?, ?)").bind(uid, login, JSON.stringify(token), now),
      env.DB.prepare("INSERT INTO web_sessions (id_hash, user_id, login, created, expires) VALUES (?, ?, ?, ?, ?)").bind(await sha256hex(sid), uid, login, now, now + WEB_DAYS * 86400),
      env.DB.prepare("INSERT INTO web_users (user_id, login, first, last) VALUES (?, ?, ?, ?) ON CONFLICT(user_id) DO UPDATE SET login = excluded.login, last = excluded.last").bind(uid, login, now, now),
      env.DB.prepare("DELETE FROM web_sessions WHERE expires < ?").bind(now),
    ]);
    return json({ state: "done", login }, 200, { "Set-Cookie": `${WEB_COOKIE}=${sid}; Path=/; Max-Age=${WEB_DAYS * 86400}; HttpOnly; Secure; SameSite=Lax` });
  }
  if (path === "/api/web/signout") {
    const sid = webCookie(req);
    if (sid) await env.DB.prepare("DELETE FROM web_sessions WHERE id_hash = ?").bind(await sha256hex(sid)).run();
    return json({ ok: true }, 200, { "Set-Cookie": `${WEB_COOKIE}=; Path=/; Max-Age=0; HttpOnly; Secure; SameSite=Lax` });
  }
  return json({ error: "Not found." }, 404);
}

// 1.22.0 step 3: the real dashboard. The page and every one of its requests come from the streamer's OWN bot on the
// server: this site checks the sign-in, then passes them to the server's gateway (GATEWAY_URL, through Cloudflare's
// tunnel) with SERVER_KEY and the signed-in streamer's id. Nobody can reach another streamer's bot: the id comes from
// the sign-in, never from the page. Until the server is ready, /dashboard shows "being set up".
async function webDash(req, env, url) {
  const who = await (async () => { await webTables(env.DB); return webWho(req, env); })();
  const api = url.pathname.startsWith("/dashboard/b/");
  if (!who) return api ? json({ error: "signed out" }, 401) : new Response(null, { status: 302, headers: { Location: "/", "Cache-Control": "no-store" } });
  if (!(await webAllowed(env.DB, String(who.user_id)))) {          // 1.22.1: not on the list (any more): signed out, no way in
    await env.DB.prepare("DELETE FROM web_sessions WHERE user_id = ?").bind(String(who.user_id)).run();
    return api ? json({ error: "limited" }, 403) : new Response(null, { status: 302, headers: { Location: "/", "Cache-Control": "no-store" } });
  }
  const gw = String(env.GATEWAY_URL || "").replace(/\/+$/, "");
  const ready = /^https:\/\//.test(gw) && env.SERVER_KEY && String(env.SERVER_KEY).length >= 32;
  const soon = () => page(webDashBody(), "Dashboard · FQPN's Chat Bot", 200, 0, null, CLIENT + WEB_JS, "connect-src 'self'; ");
  if (!ready) return api ? json({ error: "starting" }, 503) : soon();
  const rest = api ? url.pathname.slice("/dashboard/b".length) : "/";
  if (api && req.method !== "GET" && req.method !== "HEAD" && !sameOrigin(req, url)) return json({ error: "no" }, 403);
  const h = { "X-Server-Key": env.SERVER_KEY };
  for (const k of ["Content-Type", "X-Channel", "Accept"]) { const v = req.headers.get(k); if (v) h[k] = v; }
  let body;
  if (req.method !== "GET" && req.method !== "HEAD") {
    body = await req.arrayBuffer();
    if (body.byteLength > 16 * 1024 * 1024) return json({ error: "too big" }, 413);
  }
  let r;
  try {
    r = await fetch(gw + "/u/" + who.user_id + rest + (api ? url.search : ""), { method: req.method, headers: h, body, redirect: "manual" });
  } catch (e) {
    return api ? json({ error: "starting" }, 503) : soon();
  }
  if (!api) {
    if (r.status !== 200) return soon();
    let html = await r.text();
    html = html.replace(/<head>/i, '<head><script>window.FQPN_BASE="/dashboard/b";</script>');
    return new Response(html, { status: 200, headers: { "Content-Type": "text/html; charset=utf-8", "Cache-Control": "no-store",
      "Content-Security-Policy": "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; " +
        "font-src https://fonts.gstatic.com data:; img-src 'self' data: blob: https:; media-src 'self' data: blob:; connect-src 'self'; frame-src 'self'; " +
        "base-uri 'none'; form-action 'none'; frame-ancestors 'none'",
      "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer" } });
  }
  const out = { "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff" };
  for (const k of ["Content-Type", "Content-Disposition"]) { const v = r.headers.get(k); if (v) out[k] = v; }
  return new Response(r.body, { status: r.status, headers: out });
}

function webDashBody() {                  // step 3 puts the real dashboard here
  return `<header class="top"><a class="who home" href="/"><img class="logo" src="${LOGO}" alt="" width="48" height="48"><b class="brand">FQPN's Chat Bot</b></a>${langBtn()}</header>
<section class="hero"><h1 data-w="wd_t"></h1><p class="lead" id="wdwho"></p><p class="lead" data-w="wd_soon"></p>
<div class="dlrow"><a class="dl" href="/" data-w="wd_home"></a><button class="wout" id="wout" type="button" data-w="w_out"></button></div></section>`;
}

const WEB_TEXT = {
  en: { w_in: "Sign in", w_dash: "Dashboard", w_web: "Use it in your browser", w_beta: "BETA", w_note_b: "No download needed:",
    w_note: "sign in with Twitch and your bot runs from fqpnbot.com, 24/7.", w_t: "Sign in to FQPN's Chat Bot",
    w_sub: "Run your bot from the website. No download, nothing to keep open.", w_go: "Continue with Twitch",
    w_perm: "WHAT THE BOT WILL BE ABLE TO DO", w_p1: "Read and send messages in your chat", w_p2: "See follows, subs and raids to reply to them",
    w_p3: "Time out or delete messages, only with your Moderation rules", w_p4: "It never sees your password, and never posts anywhere else",
    w_foot: "You can disconnect any time in Twitch › Settings › Connections.", w_agree: "By signing in you agree to the", w_terms: "Terms",
    w_and: "and", w_priv: "Privacy policy", w_alt: "Prefer the app?", w_dl: "Download for Windows",
    w_wait: "Press Authorize on the Twitch tab that just opened.", w_code: "Your code:", w_again: "Open Twitch again",
    w_waiting: "Waiting for Twitch…", w_err: "Twitch didn't answer. Try again.", w_expired: "That took too long. Try again.",
    w_denied: "Sign-in was cancelled.", w_limited: "The website version is invite-only for now. You can keep using the app, or ask to be added.", w_out: "Sign out", w_close: "Close", wd_t: "Your web dashboard", wd_who: "Signed in as {n}",
    wd_soon: "Your bot is being set up on the server. The full dashboard opens here soon.", wd_home: "Home" },
  ar: { w_in: "تسجيل الدخول", w_dash: "لوحة التحكم", w_web: "استخدمه من المتصفح", w_beta: "تجريبي", w_note_b: "بدون تحميل:",
    w_note: "سجّل دخولك بتويتش والبوت يشتغل من fqpnbot.com على مدار الساعة.", w_t: "سجّل دخولك في FQPN's Chat Bot",
    w_sub: "شغّل البوت من الموقع. بدون تحميل، وما تحتاج تخلي شي مفتوح.", w_go: "كمّل مع تويتش",
    w_perm: "وش يقدر البوت يسوي", w_p1: "يقرأ ويرسل رسايل في شاتك", w_p2: "يشوف الفولو والسب والرايد عشان يرد عليها",
    w_p3: "يعطي تايم أوت أو يحذف رسايل، بس حسب قواعد الإشراف حقتك", w_p4: "ما يشوف كلمة المرور حقتك أبد، وما ينشر بأي مكان ثاني",
    w_foot: "تقدر تفصله أي وقت من تويتش › الإعدادات › الاتصالات.", w_agree: "بتسجيل دخولك أنت توافق على", w_terms: "الشروط",
    w_and: "و", w_priv: "سياسة الخصوصية", w_alt: "تفضّل التطبيق؟", w_dl: "حمّله للويندوز",
    w_wait: "اضغط Authorize في صفحة تويتش اللي انفتحت.", w_code: "الكود حقك:", w_again: "افتح تويتش مرة ثانية",
    w_waiting: "ننتظر تويتش…", w_err: "تويتش ما رد. جرّب مرة ثانية.", w_expired: "طوّلت شوي. جرّب مرة ثانية.",
    w_denied: "تم إلغاء تسجيل الدخول.", w_limited: "نسخة الموقع بالدعوة فقط حالياً. تقدر تكمل مع التطبيق، أو اطلب إضافتك.", w_out: "تسجيل الخروج", w_close: "إغلاق", wd_t: "لوحة التحكم على الويب", wd_who: "مسجّل دخول باسم {n}",
    wd_soon: "البوت حقك يتجهز على السيرفر. لوحة التحكم الكاملة بتفتح هنا قريب.", wd_home: "الرئيسية" },
};

const WEB_CSS = `.wsign,.wdash{display:inline-flex;align-items:center;gap:8px;border-radius:8px;padding:8px 14px;font:600 15px 'Outfit','Tajawal',sans-serif;text-decoration:none;color:#fff;border:0;cursor:pointer}
.wsign{background:#9147ff}.wsign svg,.wweb svg,.wtw svg{width:18px;height:18px;fill:currentColor;stroke:none}
.wdash{background:var(--red2)}
.wweb{display:inline-flex;align-items:center;gap:10px;border:1px solid rgba(145,71,255,.6);background:rgba(145,71,255,.12);color:inherit;font:600 18px 'Outfit','Tajawal',sans-serif;padding:13px 22px;border-radius:12px;cursor:pointer}
.wweb .bp{font:700 11px 'Outfit','Tajawal',sans-serif;color:#d29922;border:1px solid rgba(210,153,34,.6);border-radius:5px;padding:1px 5px}
.wnote{color:var(--soft);font-size:14px;margin:10px 0 0}.wnote b{color:#c7a6ff;font-weight:600}
@media(max-width:700px){.wweb{width:100%;justify-content:center;box-sizing:border-box}.wsign span{display:none}}
.wlov{position:fixed;inset:0;background:rgba(5,5,8,.72);backdrop-filter:blur(6px);display:grid;place-items:center;z-index:50;padding:16px}
.wlov[hidden]{display:none}
.wbox{width:100%;max-width:440px;background:#141416;border:1px solid #2a2a30;border-radius:18px;padding:28px 28px 22px;box-shadow:0 30px 80px -20px rgba(0,0,0,.8);position:relative;box-sizing:border-box;color:#e8e8ec;max-height:calc(100vh - 32px);overflow:auto}
.wbox .wx{position:absolute;top:14px;inset-inline-end:14px;width:32px;height:32px;border-radius:8px;border:1px solid #2a2a30;background:none;color:#9a9aa5;cursor:pointer;font-size:15px}
.wbox .wlg{width:64px;height:64px;margin:0 auto 14px;display:block}
.wbox h2{text-align:center;margin:0 0 6px;font:700 24px 'Outfit','Tajawal',sans-serif;color:#fff}
.wbox .wsub{text-align:center;color:#a9a9b3;font-size:15px;margin:0 0 20px;line-height:1.5}
.wtw{display:flex;align-items:center;justify-content:center;gap:10px;width:100%;background:#9147ff;color:#fff;border:0;border-radius:12px;padding:14px;font:600 17px 'Outfit','Tajawal',sans-serif;cursor:pointer}
.wtw{text-decoration:none;box-sizing:border-box}.wtw[aria-disabled=true]{opacity:.6;cursor:default}
.wperm{margin:20px 0 0;padding:14px 16px;border-radius:12px;background:#1b1b1f;border:1px solid #26262b}
.wperm b{display:block;color:#e6e6ea;font-size:13px;margin-bottom:8px;letter-spacing:.02em}
.wperm ul{list-style:none;margin:0;padding:0;display:grid;gap:7px}.wperm li{display:flex;gap:9px;color:#b7b7c1;font-size:14px;line-height:1.45}
.wperm li i{flex:none;width:18px;height:18px;border-radius:50%;background:rgba(63,185,80,.15);color:#3fb950;display:grid;place-items:center;font-style:normal;font-size:11px;margin-top:1px}
.wperm li.no i{background:rgba(220,60,60,.14);color:#ff6b6b}
.wfoot{text-align:center;color:#7d7d88;font-size:12.5px;margin:16px 0 0;line-height:1.6}.wfoot a{color:#b9b9c4}
.walt{text-align:center;margin:14px 0 0;font-size:13.5px;color:#9a9aa5}.walt a{color:#ff6b6b;text-decoration:none;font-weight:600}
.wwait{margin:18px 0 0;padding:14px;border-radius:12px;background:#1b1b1f;border:1px solid #26262b;text-align:center}
.wwait .wcode{display:block;font:700 26px ui-monospace,Consolas,monospace;letter-spacing:.12em;color:#fff;margin:6px 0 10px;direction:ltr}
.wwait p{margin:0;color:#b7b7c1;font-size:14px}.wwait a{color:#c7a6ff;font-weight:600;font-size:14px}
.werr{color:#ff6b6b;text-align:center;font-size:14px;margin:12px 0 0}
.wout{background:none;border:1px solid #3a3a42;color:inherit;border-radius:10px;padding:12px 18px;font:600 16px 'Outfit','Tajawal',sans-serif;cursor:pointer}`;

const WEB_JS = `(function(){
var W=${JSON.stringify(WEB_TEXT)};
function L(){var l="en";try{l=localStorage.getItem("lang")||""}catch(e){}if(l!=="en"&&l!=="ar")l=/^ar\\b/i.test(navigator.language||"")?"ar":"en";return l}
function w(k,p){var s=(W[L()]||W.en)[k]||W.en[k]||k;if(p)for(var x in p)s=s.split("{"+x+"}").join(p[x]);return s}
function $(id){return document.getElementById(id)}
function draw(){document.querySelectorAll("[data-w]").forEach(function(x){x.textContent=w(x.getAttribute("data-w"))});var n=$("wdwho");if(n&&ME)n.textContent=w("wd_who",{n:"\u2068"+ME.login+"\u2069"})}
var lb=$("lang");if(lb)lb.addEventListener("click",function(){setTimeout(draw,0)});
var ME=null,mark=$("webon");
var TW='<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4.3 3 3 6.4v13.1h4.5V22h2.6l2.4-2.5h3.6l4.9-4.9V3zm15 10.8-2.8 2.8H12l-2.4 2.4v-2.4H5.9V4.6h13.4zM16.5 7.6h-1.6v4.9h1.6zm-4.5 0h-1.6v4.9H12z"/></svg>';
async function post(u,b){var r=await fetch(u,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(b||{}),credentials:"same-origin"});var d={};try{d=await r.json()}catch(e){}if(!r.ok)throw new Error(d.error||"net");return d}
async function me(){try{var r=await fetch("/api/web/me",{credentials:"same-origin"});return r.ok?await r.json():null}catch(e){return null}}
var out=$("wout");if(out)out.addEventListener("click",async function(){try{await post("/api/web/signout")}catch(e){}location.href="/"});
if(!mark){me().then(function(m){ME=m;if(!m&&$("wdwho"))location.replace("/");draw()});draw();return}
var mode=mark.getAttribute("data-mode");
if(mode==="test"){var tr=/[?&]try=1/.test(location.search);try{if(tr)localStorage.setItem("webtry","1");else tr=localStorage.getItem("webtry")==="1"}catch(e){}if(!tr)return}
var logo=document.querySelector("header img.logo"),src=logo?logo.getAttribute("src"):"";
var top=document.querySelector(".topr"),row=document.querySelector(".dlrow"),req=document.querySelector(".req");
me().then(function(m){ME=m;
  if(m){top.insertAdjacentHTML("beforeend",'<a class="wdash" href="/dashboard">'+'<span data-w="w_dash"></span></a>');draw();return}
  top.insertAdjacentHTML("beforeend",'<button class="wsign" type="button" id="wsign">'+TW+'<span data-w="w_in"></span></button>');
  row.insertAdjacentHTML("beforeend",'<button class="wweb" type="button" id="wweb">'+TW+'<span data-w="w_web"></span> <span class="bp" data-w="w_beta"></span></button>');
  (req||row).insertAdjacentHTML("afterend",'<p class="wnote"><b data-w="w_note_b"></b> <span data-w="w_note"></span></p>');
  document.body.insertAdjacentHTML("beforeend",'<div class="wlov" id="wlov" hidden role="dialog" aria-modal="true" aria-labelledby="wt"><div class="wbox"><button class="wx" type="button" id="wx" aria-label="Close">✕</button>'+(src?'<img class="wlg" src="'+src+'" alt="">':"")+
    '<h2 id="wt" data-w="w_t"></h2><p class="wsub" data-w="w_sub"></p><a class="wtw" id="wgo" href="#" target="_blank" rel="noopener" aria-disabled="true">'+TW+'<span data-w="w_go"></span></a>'+
    '<div class="wwait" id="wwait" hidden><p data-w="w_wait"></p><p><span data-w="w_code"></span></p><b class="wcode" id="wcode"></b><a href="#" id="wagain" target="_blank" rel="noopener" data-w="w_again"></a></div><p class="werr" id="werr" hidden></p>'+
    '<div class="wperm"><b data-w="w_perm"></b><ul><li><i>✓</i><span data-w="w_p1"></span></li><li><i>✓</i><span data-w="w_p2"></span></li><li><i>✓</i><span data-w="w_p3"></span></li><li class="no"><i>✕</i><span data-w="w_p4"></span></li></ul></div>'+
    '<p class="wfoot"><span data-w="w_foot"></span><br><span data-w="w_agree"></span> <a href="/terms" data-w="w_terms"></a> <span data-w="w_and"></span> <a href="/privacy" data-w="w_priv"></a>.</p>'+
    '<p class="walt"><span data-w="w_alt"></span> <a href="/download/windows" data-w="w_dl"></a></p></div></div>');
  draw();
  // 1.22.0: the Twitch address is fetched when the window opens, so "Continue with Twitch" is a real link: phones
  // (Safari, in-app browsers) only open a new tab straight from a tap, never one filled in a moment later.
  var ov=$("wlov"),S=null,timer=null,going=false,gen=0,go=$("wgo");
  function ready(on){go.setAttribute("aria-disabled",on?"false":"true")}
  async function prep(){var g=++gen;S=null;going=false;ready(false);go.href="#";
    try{var s=await post("/api/web/signin/start");if(g!==gen||ov.hidden)return;S=s;go.href=s.uri;$("wagain").href=s.uri;$("wcode").textContent=s.code;ready(true)}
    catch(e){if(g===gen)err("w_err")}}
  function open(){ov.hidden=false;err("");$("wwait").hidden=true;prep();go.focus()}
  function close(){ov.hidden=true;clearTimeout(timer);gen++;S=null;going=false;$("wwait").hidden=true}
  function err(k){var e=$("werr");e.textContent=k?w(k):"";e.hidden=!k}
  async function poll(){clearTimeout(timer);if(ov.hidden||!S)return;var s=S,d;
    try{d=await post("/api/web/signin/poll",{id:s.id})}catch(e){d={state:"pending"}}
    if(S!==s)return;
    if(d.state==="done"){location.href="/dashboard";return}
    if(d.state==="pending"){timer=setTimeout(poll,(s.every||5)*1000);return}
    $("wwait").hidden=true;err(d.state==="denied"?"w_denied":d.state==="limited"?"w_limited":"w_expired");prep()}
  $("wsign").addEventListener("click",open);$("wweb").addEventListener("click",open);$("wx").addEventListener("click",close);
  ov.addEventListener("click",function(e){if(e.target===ov)close()});document.addEventListener("keydown",function(e){if(e.key==="Escape"&&!ov.hidden)close()});
  go.addEventListener("click",function(e){if(!S){e.preventDefault();if(!gen||go.getAttribute("aria-disabled")==="true")prep();return}
    err("");$("wwait").hidden=false;if(!going){going=true;timer=setTimeout(poll,(S.every||5)*1000)}});
  document.addEventListener("visibilitychange",function(){if(!document.hidden&&going&&!ov.hidden)poll()});   // back from the Twitch tab: check at once
});
})();`;


// ---------- 1.22.0: Move your setup (the app <-> the website version) ----------
// One side sends its whole setup (the same backup as "Save a backup": no logins or tokens in it) for the other side;
// the other side picks it up when the streamer presses "Get it". Only the channel's own Twitch login can send or get
// its setup. Kept packed (gzip) for 7 days at most, one per direction; it's deleted once it was used.
const MOVE_DAYS = 7, MOVE_MAX = 1800000;

// ---------- 1.22.0: one bot per channel ----------
// The PC app says "I'm running" (POST, about every 45 s). The website version asks (GET ?side=web, about every 30 s) and
// stays quiet while the app was heard from in the last ALIVE_FOR seconds. Only channels that signed in on the website
// are written down; for everyone else the app is told { web: false } and asks rarely (no D1 write).
const ALIVE_FOR = 100;
let aliveReady = false;
async function alive(req, env, url) {
  const who = await whoIs(req, env);
  if (who.error) return json({ error: who.error }, who.status);
  if (!aliveReady) {
    await env.DB.prepare("CREATE TABLE IF NOT EXISTS web_alive (user_id TEXT PRIMARY KEY, at INTEGER NOT NULL)").run();
    aliveReady = true;
  }
  const now = Math.floor(Date.now() / 1000);
  if (req.method === "POST") {
    const web = await env.DB.prepare("SELECT 1 AS x FROM web_users WHERE user_id = ?").bind(who.userId).first();
    if (!web) return json({ ok: true, web: false }, 200, { "Cache-Control": "no-store" });
    await env.DB.prepare("INSERT OR REPLACE INTO web_alive (user_id, at) VALUES (?, ?)").bind(who.userId, now).run();
    return json({ ok: true, web: true }, 200, { "Cache-Control": "no-store" });
  }
  if (req.method === "DELETE") {
    await env.DB.prepare("DELETE FROM web_alive WHERE user_id = ?").bind(who.userId).run();
    return json({ ok: true });
  }
  if (req.method !== "GET") return json({ error: "Method not allowed." }, 405, { Allow: "GET, POST, DELETE" });
  const row = await env.DB.prepare("SELECT at FROM web_alive WHERE user_id = ?").bind(who.userId).first();
  return json({ app: !!row && row.at > now - ALIVE_FOR }, 200, { "Cache-Control": "no-store" });
}

// ---------- 1.22.2: Sync between the app and the website version ----------
// The app on the PC and the channel's bot on the server each send what changed (one part at a time: commands, timers,
// events...) and get what the other side changed. Every part has the time the website got it ("at", ms). A side sends
// the "at" it last saw ("base"): if nobody changed the part since, it's simply saved. If both changed it, the newest
// change wins: the sender says how long ago its change was made ("age", s), so no PC clock is trusted. The other one is
// answered with the winning copy, and keeps its own as a "kept copy" on its side, so nothing is ever lost.
// Only channels that may use the website version sync (the list, when it's on); the others get { off: true }.
const SYNC_PARTS = new Set(["commands", "timers", "counters", "counter_meta", "events", "greetings", "latest", "moderation", "blocklist",
  "game_wins", "viewer_stats", "first_state", "hunt_points", "bomb_points"]);
const SYNC_MAX = 900000;          // one part, packed (D1 keeps up to 2 MB a row)

async function syncTable(db) {
  await db.prepare("CREATE TABLE IF NOT EXISTS web_sync (user_id TEXT NOT NULL, part TEXT NOT NULL, data TEXT NOT NULL, hash TEXT NOT NULL, at INTEGER NOT NULL, side TEXT NOT NULL, PRIMARY KEY (user_id, part))").run();
  // a copy that a newer change from the OTHER side replaced before its own side saw it: handed back once to that side,
  // which keeps it as a "kept copy" (so a change made at the same time on both sides is never lost)
  await db.prepare("CREATE TABLE IF NOT EXISTS web_sync_kept (user_id TEXT NOT NULL, part TEXT NOT NULL, side TEXT NOT NULL, data TEXT NOT NULL, at INTEGER NOT NULL, PRIMARY KEY (user_id, part, side))").run();
}

async function syncApi(req, env) {
  if (req.method !== "POST") return json({ error: "Method not allowed." }, 405, { Allow: "POST" });
  const who = await whoIs(req, env);
  if (who.error) return json({ error: who.error }, who.status);
  await webTables(env.DB);
  const used = await env.DB.prepare("SELECT 1 FROM web_users WHERE user_id = ?").bind(who.userId).first().catch(() => null);
  if (!used || !(await webAllowed(env.DB, who.userId))) return json({ off: true }, 200, { "Cache-Control": "no-store" });
  let body;
  try { body = await req.json(); } catch (e) { return json({ error: "bad" }, 400); }
  const side = body && body.side === "web" ? "web" : "app";
  const have = body && typeof body.have === "object" && body.have ? body.have : {};
  const push = Array.isArray(body && body.push) ? body.push.slice(0, 20) : [];
  await syncTable(env.DB);
  const now = Date.now();
  const rows = {};
  for (const r of ((await env.DB.prepare("SELECT part, hash, at FROM web_sync WHERE user_id = ?").bind(who.userId).all()).results || [])) rows[r.part] = r;
  const results = {}, pushed = new Set();
  for (const p of push) {
    const part = String(p && p.part || "");
    if (!SYNC_PARTS.has(part) || pushed.has(part) || p.data === undefined) continue;
    pushed.add(part);
    const hash = String(p.hash || "").slice(0, 80), base = Number(p.base) || 0, age = Math.max(0, Math.min(86400 * 365, Number(p.age) || 0));
    const cur = rows[part];
    if (cur && cur.hash === hash) { results[part] = { ok: true, at: cur.at }; continue; }       // the same already: nothing to write
    let win = !cur || cur.at === base;
    if (!win) win = now - age * 1000 >= cur.at;                 // both changed it: the newest change wins
    if (win) {
      const packed = await gz(JSON.stringify(p.data));
      if (packed.length > SYNC_MAX) { results[part] = { ok: false, big: true }; continue; }
      if (cur && cur.at !== base) {             // made at the same time as ours: give the replaced copy back to its side
        const old = await env.DB.prepare("SELECT data, side, at FROM web_sync WHERE user_id = ? AND part = ?").bind(who.userId, part).first();
        if (old && old.side !== side) await env.DB.prepare("INSERT OR REPLACE INTO web_sync_kept (user_id, part, side, data, at) VALUES (?, ?, ?, ?, ?)").bind(who.userId, part, old.side, old.data, old.at).run();
      }
      await env.DB.prepare("INSERT OR REPLACE INTO web_sync (user_id, part, data, hash, at, side) VALUES (?, ?, ?, ?, ?, ?)").bind(who.userId, part, packed, hash, now, side).run();
      rows[part] = { part, hash, at: now };
      results[part] = { ok: true, at: now, over: !!cur && cur.at !== base };
    } else {
      const row = await env.DB.prepare("SELECT data, side FROM web_sync WHERE user_id = ? AND part = ?").bind(who.userId, part).first();
      results[part] = { ok: false, at: cur.at, hash: cur.hash, from: row.side, data: JSON.parse(await ungz(row.data)) };
    }
  }
  const pull = {};
  let size = 0;
  for (const part of Object.keys(rows)) {
    if (pushed.has(part) || Number(have[part] || 0) === rows[part].at) continue;
    if (size > 4000000) break;                                  // the rest next time
    const row = await env.DB.prepare("SELECT data, side FROM web_sync WHERE user_id = ? AND part = ?").bind(who.userId, part).first();
    const text = await ungz(row.data);
    size += text.length;
    pull[part] = { at: rows[part].at, hash: rows[part].hash, from: row.side, data: JSON.parse(text) };
  }
  const kept = {};
  for (const r of ((await env.DB.prepare("SELECT part, data, at FROM web_sync_kept WHERE user_id = ? AND side = ?").bind(who.userId, side).all()).results || [])) {
    kept[r.part] = { at: r.at, data: JSON.parse(await ungz(r.data)) };
  }
  if (Object.keys(kept).length) await env.DB.prepare("DELETE FROM web_sync_kept WHERE user_id = ? AND side = ?").bind(who.userId, side).run();
  return json({ ok: true, now, results, pull, kept }, 200, { "Cache-Control": "no-store" });
}

async function moveTable(db) {
  await db.prepare("CREATE TABLE IF NOT EXISTS web_move (user_id TEXT NOT NULL, side TEXT NOT NULL, data TEXT NOT NULL, summary TEXT NOT NULL, at INTEGER NOT NULL, PRIMARY KEY (user_id, side))").run();
}

async function gz(text) {
  const st = new Blob([text]).stream().pipeThrough(new CompressionStream("gzip"));
  const buf = new Uint8Array(await new Response(st).arrayBuffer());
  let bin = "";
  for (let i = 0; i < buf.length; i += 0x8000) bin += String.fromCharCode.apply(null, buf.subarray(i, i + 0x8000));
  return btoa(bin);
}

async function ungz(b64) {
  const bin = atob(b64), buf = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) buf[i] = bin.charCodeAt(i);
  return await new Response(new Blob([buf]).stream().pipeThrough(new DecompressionStream("gzip"))).text();
}

async function move(req, env, url) {
  const who = await whoIs(req, env);
  if (who.error) return json({ error: who.error }, who.status);
  await moveTable(env.DB);
  const now = Math.floor(Date.now() / 1000);
  await env.DB.prepare("DELETE FROM web_move WHERE at < ?").bind(now - MOVE_DAYS * 86400).run();
  const side = (url.searchParams.get("for") || "").toLowerCase();
  if (req.method === "PUT") {
    let body;
    try { body = await req.json(); } catch (e) { return json({ error: "bad" }, 400); }
    const to = body && (body.to === "web" || body.to === "app") ? body.to : "";
    if (!to || !body.backup || typeof body.backup !== "object" || body.backup.app !== "FQPN's Chat Bot") return json({ error: "bad" }, 400);
    const text = JSON.stringify(body.backup);
    if (text.length > 6000000) return json({ error: "big" }, 413);
    const packed = await gz(text);
    if (packed.length > MOVE_MAX) return json({ error: "big" }, 413);
    const summary = JSON.stringify(body.summary && typeof body.summary === "object" ? body.summary : {}).slice(0, 4000);
    await env.DB.prepare("INSERT OR REPLACE INTO web_move (user_id, side, data, summary, at) VALUES (?, ?, ?, ?, ?)").bind(who.userId, to, packed, summary, now).run();
    return json({ ok: true, at: now });
  }
  if (side !== "web" && side !== "app") return json({ error: "bad" }, 400);
  if (req.method === "DELETE") {
    await env.DB.prepare("DELETE FROM web_move WHERE user_id = ? AND side = ?").bind(who.userId, side).run();
    return json({ ok: true });
  }
  if (req.method !== "GET") return json({ error: "Method not allowed." }, 405, { Allow: "GET, PUT, DELETE" });
  const row = await env.DB.prepare("SELECT data, summary, at FROM web_move WHERE user_id = ? AND side = ?").bind(who.userId, side).first();
  if (!row) return json({ none: true }, 200, { "Cache-Control": "no-store" });
  let summary = {};
  try { summary = JSON.parse(row.summary); } catch (e) {}
  if (url.searchParams.get("peek") === "1") return json({ at: row.at, summary }, 200, { "Cache-Control": "no-store" });
  return json({ at: row.at, summary, backup: JSON.parse(await ungz(row.data)) }, 200, { "Cache-Control": "no-store" });
}
