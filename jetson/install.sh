#!/usr/bin/env bash
# Runs the app on the Jetson (or any Linux machine that stays on), so your phone can use it.
#
#   bash jetson/install.sh              # install, and again after every `git pull`
#   bash jetson/install.sh --remove     # stop it and take it off Tailscale
#
# The app has no login, so it is never public: it listens on this machine only, and Tailscale
# Serve gives it an https address that only your own devices can open. (The MCP server's public
# address, on Tailscale Funnel, is a separate one and stays as it is.)
set -euo pipefail

PORT="${PA_PORT:-8770}"              # where the app listens, on this machine
HTTPS_PORT="${PA_HTTPS_PORT:-8443}"  # its private Tailscale address: https://<machine>:8443
REPO="$(cd "$(dirname "$0")/.." && pwd)"
UNIT=personal-agent-app
SERVER_DIR="${PA_SERVER_DIR:-$HOME/personal-agent}"
TOOLS="$HOME/.local/share/personal-agent-app"

say() { printf '• %s\n' "$*"; }
die() { printf '\n✗ %s\n' "$*" >&2; exit 1; }

[[ $EUID -ne 0 ]] || die "Run this as your own user, without sudo (it asks for sudo when it needs it)."
command -v tailscale >/dev/null || die "Tailscale isn't installed here: https://tailscale.com/download"

if [[ "${1:-}" == "--remove" ]]; then
  sudo systemctl disable --now "$UNIT" 2>/dev/null || true
  sudo rm -f "/etc/systemd/system/$UNIT.service"
  sudo systemctl daemon-reload
  sudo tailscale serve --https="$HTTPS_PORT" off 2>/dev/null || true
  say "Removed. The folder $REPO is still there."
  exit 0
fi

# -- what it needs ---------------------------------------------------------------------------
export PATH="$HOME/.local/bin:$PATH"
UV="$(command -v uv || true)"
[[ -n "$UV" ]] || die "uv isn't installed: curl -LsSf https://astral.sh/uv/install.sh | sh"

NODE_MIN=22.22.0
node_ok() { command -v node >/dev/null && [[ "$(printf '%s\n' "$NODE_MIN" "$(node -v | tr -d v)" | sort -V | head -1)" == "$NODE_MIN" ]]; }
export PATH="$TOOLS/node/bin:$PATH"
if ! node_ok; then                    # its own copy, beside the system's: nothing else changes
  case "$(uname -m)" in aarch64|arm64) arch=arm64 ;; x86_64) arch=x64 ;; *) die "Unknown processor $(uname -m)" ;; esac
  say "Downloading Node.js (builds the page), into $TOOLS"
  base=https://nodejs.org/dist/latest-v22.x
  tmp="$(mktemp -d)"; trap 'rm -rf "$tmp"' EXIT
  curl -fsSL "$base/SHASUMS256.txt" -o "$tmp/sums"
  file="$(awk '{print $2}' "$tmp/sums" | grep -E "^node-v[0-9.]+-linux-$arch\.tar\.gz$")"
  curl -fL --progress-bar "$base/$file" -o "$tmp/$file"
  (cd "$tmp" && grep " $file\$" sums | sha256sum -c --quiet -) || die "The Node.js download is damaged: run this again."
  rm -rf "$TOOLS/node"; mkdir -p "$TOOLS/node"
  tar -xzf "$tmp/$file" -C "$TOOLS/node" --strip-components=1
  hash -r
  node_ok || die "Node.js didn't start."
fi

# -- its settings: the server is on this machine, so talk to it directly -----------------------
if [[ ! -f "$REPO/.env" ]]; then
  [[ -f "$SERVER_DIR/.env" ]] || die "No $SERVER_DIR/.env: copy .env.example to .env here and fill it in."
  token="$(grep -E '^PERSONAL_AGENT_TOKEN=.+' "$SERVER_DIR/.env" | tail -1 || true)"
  [[ -n "$token" ]] || die "No PERSONAL_AGENT_TOKEN in $SERVER_DIR/.env: fill in $REPO/.env by hand (see .env.example)."
  server_port="$(sed -nE 's/^PERSONAL_AGENT_PORT=([0-9]+).*/\1/p' "$SERVER_DIR/.env" | tail -1)"
  (umask 077; printf 'PA_SERVER_URL=http://127.0.0.1:%s/mcp\n%s\n' "${server_port:-8765}" "$token" > "$REPO/.env")
  say "Wrote .env (the server's address here, and its token)"
fi

NAME="$(tailscale status --json | python3 -c 'import json,sys; print((json.load(sys.stdin).get("Self") or {}).get("DNSName","").rstrip("."))')"
[[ -n "$NAME" ]] || die "Tailscale isn't connected: run  sudo tailscale up"
URL="https://$NAME:$HTTPS_PORT"

# Never on a port that is open to the internet
if tailscale serve status --json 2>/dev/null | HP="$HTTPS_PORT" python3 -c '
import json, os, sys
try: d = json.load(sys.stdin)
except ValueError: d = {}
sys.exit(0 if any(on and k.endswith(":" + os.environ["HP"]) for k, on in (d.get("AllowFunnel") or {}).items()) else 1)'; then
  die "Port $HTTPS_PORT is public (Tailscale Funnel). Pick another: PA_HTTPS_PORT=10443 bash jetson/install.sh"
fi

# -- install ---------------------------------------------------------------------------------
say "Preparing the Python environment"
(cd "$REPO" && "$UV" sync --quiet)

say "Setting up the service ($UNIT)"
sudo tee "/etc/systemd/system/$UNIT.service" >/dev/null <<UNIT_FILE
[Unit]
Description=Personal Agent: the app
After=network-online.target personal-agent.service
Wants=network-online.target

[Service]
User=$(id -un)
WorkingDirectory=$REPO
Environment=PATH=$TOOLS/node/bin:$HOME/.local/bin:/usr/local/bin:/usr/bin:/bin
Environment=PA_PORT=$PORT
Environment=PA_PUBLIC_URL=$URL
ExecStart=$REPO/.venv/bin/python -m personal_agent_app.launch
Restart=on-failure
RestartSec=10

[Install]
WantedBy=multi-user.target
UNIT_FILE
sudo systemctl daemon-reload
sudo systemctl enable --quiet "$UNIT"
sudo systemctl restart "$UNIT"

say "Giving it its private address"
sudo tailscale serve --bg --https="$HTTPS_PORT" "http://127.0.0.1:$PORT" >/dev/null

say "Building the page (the first time takes a few minutes)"
for _ in $(seq 1 300); do
  curl -fs -o /dev/null --max-time 3 "http://127.0.0.1:$PORT/" && { ok=1; break; }
  systemctl is-active --quiet "$UNIT" || break
  sleep 3
done
[[ "${ok:-}" ]] || die "It didn't start. What it said:  journalctl -u $UNIT -n 40 --no-pager"

printf '\n✓ On your phone (with Tailscale on), open:\n\n    %s\n\n' "$URL"
