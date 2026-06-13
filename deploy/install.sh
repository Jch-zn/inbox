#!/usr/bin/env bash
# One-shot installer for the Inbox server on Alibaba Cloud Linux / CentOS / RHEL.
# Run as root:
#   bash deploy/install.sh
set -euo pipefail

APP_DIR="/opt/inbox"
APP_USER="inbox"
SERVICE_NAME="inbox"

if [[ $EUID -ne 0 ]]; then
  echo "[inbox] please run as root: sudo bash $0" >&2
  exit 1
fi

echo "[inbox] installing system deps"
if command -v yum &>/dev/null; then
  yum install -y python3 python3-pip python3-devel gcc libffi-devel openssl-devel libjpeg-turbo-devel zlib-devel curl ca-certificates rsync sqlite3 zip
  PYTHON_BIN=$(command -v python3)
elif command -v apt-get &>/dev/null; then
  apt-get update -y
  apt-get install -y python3 python3-venv python3-dev build-essential libffi-dev libssl-dev libjpeg-dev zlib1g-dev curl ca-certificates rsync sqlite3 zip
  PYTHON_BIN=$(command -v python3)
else
  echo "[inbox] unsupported package manager" >&2
  exit 1
fi

echo "[inbox] using python: $PYTHON_BIN"

if ! id "$APP_USER" &>/dev/null; then
  echo "[inbox] creating service user: $APP_USER"
  useradd --system --shell /usr/sbin/nologin --home "$APP_DIR" "$APP_USER"
fi

echo "[inbox] preparing $APP_DIR"
install -d -m 0755 -o "$APP_USER" -g "$APP_USER" "$APP_DIR"
install -d -m 0755 -o "$APP_USER" -g "$APP_USER" "$APP_DIR/data"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

echo "[inbox] syncing project to $APP_DIR"
rsync -a --delete \
  --exclude ".git" --exclude ".venv" --exclude "uploads" --exclude "*.db" \
  --exclude "data" --exclude "node_modules" --exclude "__pycache__" \
  "$PROJECT_ROOT/backend" "$PROJECT_ROOT/frontend" "$PROJECT_ROOT/scripts" \
  "$PROJECT_ROOT/docs" "$PROJECT_ROOT/deploy" "$APP_DIR/"

echo "[inbox] building venv"
sudo -u "$APP_USER" "$PYTHON_BIN" -m venv "$APP_DIR/backend/.venv"
sudo -u "$APP_USER" "$APP_DIR/backend/.venv/bin/pip" install --upgrade pip
sudo -u "$APP_USER" "$APP_DIR/backend/.venv/bin/pip" install -r "$APP_DIR/backend/requirements.txt"

if [[ ! -f "$APP_DIR/backend/.env" ]]; then
  echo "[inbox] generating .env (please review and edit)"
  SECRET=$(head -c 32 /dev/urandom | base64 | tr -d "/+=" | head -c 48)
  PW=$(head -c 16 /dev/urandom | base64 | tr -d "/+=" | head -c 24)
  cat > "$APP_DIR/backend/.env" <<EOF
INBOX_HOST=127.0.0.1
INBOX_PORT=8000
INBOX_BASE_URL=http://127.0.0.1:8000
INBOX_SECRET_KEY=$SECRET
INBOX_SITE_PASSWORD=$PW
INBOX_DB_PATH=$APP_DIR/data/dev.db
INBOX_UPLOAD_DIR=$APP_DIR/data/uploads
INBOX_DOMAIN=https://your-inbox-domain.example.com
MINIMAX_API_KEY=
MINIMAX_BASE_URL=https://api.minimaxi.com/anthropic/v1
MINIMAX_MODEL=MiniMax-M3
FEISHU_APP_ID=
FEISHU_APP_SECRET=
FEISHU_VERIFY_TOKEN=
FEISHU_ENCRYPT_KEY=
EOF
  chmod 600 "$APP_DIR/backend/.env"
  chown "$APP_USER":"$APP_USER" "$APP_DIR/backend/.env"
  echo "[inbox] generated site password: $PW"
  echo "[inbox] (you can change it after first login)"
fi

echo "[inbox] installing systemd units"
install -m 0644 "$APP_DIR/deploy/inbox.service" "/etc/systemd/system/inbox.service"
if [[ -f "$APP_DIR/deploy/inbox-worker.service" ]]; then
  install -m 0644 "$APP_DIR/deploy/inbox-worker.service" "/etc/systemd/system/inbox-worker.service"
  systemctl enable inbox-worker.service
  systemctl restart inbox-worker.service
  echo "[inbox] M4 worker service installed and started"
fi

systemctl daemon-reload
systemctl enable "$SERVICE_NAME.service"
systemctl restart "$SERVICE_NAME.service"

sleep 2
if systemctl is-active --quiet "$SERVICE_NAME.service"; then
  echo "[inbox] service is up on http://127.0.0.1:8000"
else
  echo "[inbox] service failed to start; check: journalctl -u $SERVICE_NAME -n 50" >&2
  exit 1
fi

echo "[inbox] done."
echo "[inbox] Next steps:"
echo "[inbox]   1. sudo bash deploy/cloudflared/setup-ecs.sh   (set up tunnel)"
echo "[inbox]   2. Edit /opt/inbox/backend/.env and fill in FEISHU_* and MINIMAX_API_KEY"
echo "[inbox]   3. systemctl restart inbox inbox-worker"
