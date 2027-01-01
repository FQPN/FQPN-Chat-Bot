#!/usr/bin/env bash
# FQPN's Chat Bot: server setup (1.22.0, step 4). Run once on a fresh Ubuntu server:
#     curl -fsSL https://raw.githubusercontent.com/FQPN/FQPN-Chat-Bot/main/server/setup.sh | sudo bash
# Running it again is safe: it only fills in what's missing, never deletes streamers' data, and keeps the server key.
#
# What it sets up:
#   /opt/fqpn/app        the app from GitHub (the latest release)
#   /opt/fqpn/venv       its Python
#   /srv/fqpn            every streamer's data (only the "fqpn" user can read it)
#   /etc/fqpn/server.env the server key (only root can read it; it goes into Cloudflare as SERVER_KEY, nowhere else)
#   fqpn.service         keeps every bot running, starts again after a crash or a restart
#   fqpn-backup.timer    a copy of all data every night at 04:30, the last 14 kept in /var/backups/fqpn
#   fqpn-update.timer    every day at 06:00: if there's a new release, it's installed (bots are back within seconds)
#   security updates     installed by themselves
#   cloudflared          installed; you connect it to Cloudflare yourself (its token never leaves your hands)
set -euo pipefail

REPO="https://github.com/FQPN/FQPN-Chat-Bot.git"
APP=/opt/fqpn/app
VENV=/opt/fqpn/venv
DATA=/srv/fqpn
ENVF=/etc/fqpn/server.env
BK=/var/backups/fqpn

say() { printf '\n\033[1;31m==>\033[0m \033[1m%s\033[0m\n' "$*"; }
[ "$(id -u)" -eq 0 ] || { echo "Run it with sudo."; exit 1; }

say "1/8  Updating the server and installing what's needed"
export DEBIAN_FRONTEND=noninteractive
rm -f /etc/apt/sources.list.d/cloudflared.list /etc/apt/sources.list.d/cloudflare-main.list     # (an older setup added Cloudflare's apt list; its signing key changed and it would stop the update below)
apt-get update -q
apt-get install -y -q python3 python3-venv python3-pip git curl ca-certificates unattended-upgrades tzdata
timedatectl set-timezone Asia/Riyadh || true
cat > /etc/apt/apt.conf.d/20auto-upgrades <<'EOF'
APT::Periodic::Update-Package-Lists "1";
APT::Periodic::Unattended-Upgrade "1";
EOF

say "2/8  Making the 'fqpn' user and the data folder"
id fqpn >/dev/null 2>&1 || useradd --system --home-dir "$DATA" --shell /usr/sbin/nologin fqpn
mkdir -p "$DATA" /opt/fqpn /etc/fqpn "$BK"
chown fqpn:fqpn "$DATA" && chmod 700 "$DATA"
chmod 700 /etc/fqpn "$BK"

say "3/8  Getting the app from GitHub"
if [ ! -d "$APP/.git" ]; then
  git clone -q "$REPO" "$APP"
fi
git config --global --add safe.directory "$APP" || true
git -C "$APP" fetch -q --tags --force
TAG="$(git -C "$APP" tag --list 'v*' --sort=-v:refname | head -n1)"
if [ -n "$TAG" ] && git -C "$APP" rev-parse -q --verify HEAD >/dev/null && git -C "$APP" merge-base --is-ancestor "$TAG" HEAD; then
  echo "Kept the copy you have (it already has $TAG or newer)."         # never go back to an older release
elif [ -n "$TAG" ]; then git -C "$APP" checkout -q --force "$TAG"; else git -C "$APP" checkout -q --force origin/main; fi
echo "Version: $(git -C "$APP" describe --tags --always 2>/dev/null || echo main)"
for f in main.py core/auth.py core/servermode.py server/supervisor.py server/gateway.py; do
  [ -f "$APP/$f" ] || { echo "Missing $f in the GitHub copy. Release a version that has it, then run this again."; exit 1; }
done

say "4/8  Installing Python packages"
[ -x "$VENV/bin/python" ] || python3 -m venv "$VENV"
"$VENV/bin/pip" install -q --upgrade pip
# Only what the server needs (no window, tray icon or microphone on a server)
"$VENV/bin/pip" install -q "twitchio>=3.3.0" "aiohttp>=3.9" "truststore>=0.9" "psutil>=5.9" Pillow "arabic-reshaper>=3.0"

say "5/8  The server key"
if [ ! -s "$ENVF" ]; then
  KEY="$(head -c 48 /dev/urandom | od -An -tx1 | tr -d ' \n')"
  umask 077
  printf 'FQPN_SERVER_KEY=%s\nFQPN_ROOT=%s\nFQPN_SITE=https://fqpnbot.com\n' "$KEY" "$DATA" > "$ENVF"
  unset KEY
  echo "Made a new key."
else
  echo "Kept the key you already have."
fi
chown root:root "$ENVF" && chmod 600 "$ENVF"

say "6/8  Keeping the bots running (fqpn.service)"
cat > /etc/systemd/system/fqpn.service <<EOF
[Unit]
Description=FQPN's Chat Bot (every streamer's bot)
After=network-online.target
Wants=network-online.target

[Service]
User=fqpn
Group=fqpn
EnvironmentFile=$ENVF
WorkingDirectory=$APP
ExecStart=$VENV/bin/python $APP/server/supervisor.py
Restart=always
RestartSec=5
TimeoutStopSec=30
NoNewPrivileges=true
ProtectSystem=strict
ProtectHome=true
PrivateTmp=true
ReadWritePaths=$DATA

[Install]
WantedBy=multi-user.target
EOF

say "7/8  Nightly backups and daily updates"
cat > /usr/local/bin/fqpn-backup <<EOF
#!/usr/bin/env bash
# A copy of every streamer's data (not the logs); the last 14 are kept.
set -euo pipefail
umask 077
OUT="$BK/fqpn-\$(date +%Y-%m-%d).tar.gz"
tar --exclude='*/server.log*' --exclude='*.tmp' -czf "\$OUT.part" -C "$DATA" .
mv -f "\$OUT.part" "\$OUT"
ls -1t $BK/fqpn-*.tar.gz | tail -n +15 | xargs -r rm -f --
EOF
cat > /usr/local/bin/fqpn-update <<EOF
#!/usr/bin/env bash
# A new release on GitHub? Install it, then restart the bots (they're back within seconds). Nothing else changes.
set -euo pipefail
API=https://api.github.com/repos/FQPN/FQPN-Chat-Bot/releases
CUR="\$(git -C "$APP" config fqpn.version || git -C "$APP" describe --tags --exact-match 2>/dev/null || true)"
NEW="\$(curl -fsS --max-time 30 "\$API/latest" | sed -n 's/.*"tag_name": *"\(v[0-9.]*\)".*/\1/p' | head -n1)"
[ -n "\$NEW" ] || exit 0
git -C "$APP" fetch -q --tags --force
[ "\$(git -C "$APP" rev-parse "\$NEW^{commit}")" != "\$(git -C "$APP" rev-parse HEAD)" ] || exit 0
if git -C "$APP" merge-base --is-ancestor "\$NEW" HEAD; then
  # This copy already has that release, or a newer one. Only go back when its own release was cancelled (deleted: 404).
  [ -n "\$CUR" ] && [ "\$CUR" != "\$NEW" ] || exit 0
  [ "\$(curl -s -o /dev/null --max-time 30 -w '%{http_code}' "\$API/tags/\$CUR")" = 404 ] || exit 0
fi
/usr/local/bin/fqpn-backup
git -C "$APP" checkout -q --force "\$NEW"
git -C "$APP" config fqpn.version "\$NEW"
"$VENV/bin/pip" install -q "twitchio>=3.3.0" "aiohttp>=3.9" "truststore>=0.9" "psutil>=5.9" Pillow "arabic-reshaper>=3.0"
systemctl restart fqpn
echo "Updated to \$NEW"
EOF
chmod 755 /usr/local/bin/fqpn-backup /usr/local/bin/fqpn-update
for t in backup:04:30 update:06:00; do
  n="${t%%:*}"; at="${t#*:}"
  cat > "/etc/systemd/system/fqpn-$n.service" <<EOF
[Unit]
Description=FQPN's Chat Bot $n
[Service]
Type=oneshot
ExecStart=/usr/local/bin/fqpn-$n
EOF
  cat > "/etc/systemd/system/fqpn-$n.timer" <<EOF
[Unit]
Description=FQPN's Chat Bot $n every day
[Timer]
OnCalendar=*-*-* $at:00
Persistent=true
[Install]
WantedBy=timers.target
EOF
done

say "8/8  Installing cloudflared (the private connection to Cloudflare)"
rm -f /etc/apt/sources.list.d/cloudflared.list       # (an older setup added Cloudflare's apt list; its signing key changed)
if ! command -v cloudflared >/dev/null 2>&1; then
  case "$(dpkg --print-architecture)" in arm64) CFA=arm64 ;; amd64) CFA=amd64 ;; *) CFA="" ;; esac
  if [ -n "$CFA" ]; then
    curl -fsSL -o /tmp/cloudflared.deb "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-$CFA.deb"
    dpkg -i /tmp/cloudflared.deb && rm -f /tmp/cloudflared.deb
  else
    echo "Install cloudflared by hand for this kind of server."
  fi
fi

systemctl daemon-reload
systemctl enable -q --now fqpn.service fqpn-backup.timer fqpn-update.timer
sleep 3
if systemctl is-active -q fqpn && curl -fs http://127.0.0.1:8080/health >/dev/null; then
  say "Done. The bot server is running."
else
  say "Installed, but the bot server isn't answering yet. Send FQPN this: sudo journalctl -u fqpn -n 40 --no-pager"
fi
cat <<'EOF'

Next:
  1. Connect Cloudflare: Cloudflare > Zero Trust > Networks > Tunnels > Create a tunnel (Cloudflared).
     Copy the install command it shows (it starts with "sudo cloudflared service install") and run it here.
     Its token is private: don't send it to anyone.
     Then add a public hostname:  gw.fqpnbot.com  ->  HTTP  ->  127.0.0.1:8080
  2. See the server key (private, only for Cloudflare):   sudo cat /etc/fqpn/server.env
     Copy the long code after FQPN_SERVER_KEY= into Cloudflare as a Secret named SERVER_KEY.
EOF
