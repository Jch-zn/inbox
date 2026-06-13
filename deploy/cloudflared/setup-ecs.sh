#!/usr/bin/env bash
# Inbox Cloudflare Tunnel setup for ECS (Alibaba Cloud Linux / CentOS).
# Run as root:
#   bash deploy/cloudflared/setup-ecs.sh
# Pre-req: you must have the Tunnel Token from Cloudflare Dashboard ready.
set -euo pipefail
RED='\033[0;31m'; GREEN='\033[0;32m'; NC='\033[0m'
info() { echo -e "[+] $*"; }
err()  { echo -e "${RED}[!] $*${NC}"; }

# 1. Install cloudflared
if command -v cloudflared &>/dev/null; then
    info "cloudflared already installed"
else
    info "Installing cloudflared..."
    curl -fsSL https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64.rpm -o /tmp/cloudflared.rpm
    rpm -i /tmp/cloudflared.rpm 2>/dev/null || yum install -y /tmp/cloudflared.rpm
    rm -f /tmp/cloudflared.rpm
    if ! command -v cloudflared &>/dev/null; then
        err "cloudflared install failed."
        err "Try manual: https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/downloads/"
        exit 1
    fi
    info "cloudflared installed: $(cloudflared --version)"
fi

# 2. Prompt for Tunnel Token
CLOUDFLARE_TUNNEL_TOKEN="${CLOUDFLARE_TUNNEL_TOKEN:-}"
if [ -z "$CLOUDFLARE_TUNNEL_TOKEN" ]; then
    echo ""
    read -r -s -p "Enter Cloudflare Tunnel Token: " CLOUDFLARE_TUNNEL_TOKEN
    echo ""
    if [ -z "$CLOUDFLARE_TUNNEL_TOKEN" ]; then
        err "No token provided. Aborting."
        exit 1
    fi
fi

# 3. Write systemd service
SERVICE_FILE="/etc/systemd/system/cloudflared-tunnel.service"
cat > "$SERVICE_FILE" <<SERVICEEOF
[Unit]
Description=Cloudflare Tunnel (Inbox)
After=network.target

[Service]
Type=simple
User=root
ExecStart=/usr/local/bin/cloudflared tunnel run --token ${CLOUDFLARE_TUNNEL_TOKEN}
Restart=on-failure
RestartSec=5

[Install]
WantedBy=multi-user.target
SERVICEEOF
info "Wrote $SERVICE_FILE"

# 4. Reload and start
systemctl daemon-reload
systemctl enable cloudflared-tunnel.service
systemctl restart cloudflared-tunnel.service
sleep 2
systemctl status cloudflared-tunnel.service --no-pager -l || true

info "Tunnel service configured. Check status above."
info "If OK, set your domain's CNAME to the tunnel endpoint in Cloudflare Dashboard."
