# Inbox deployment

Single-host deploy for the Inbox app on a fresh Ubuntu/Aliyun Linux box.
Designed for the 2C2G Aliyun ECS we run in M1.

## One-shot install

```
cd /path/to/inbox
sudo bash deploy/install.sh
```

What it does:
- creates a system user `inbox`
- syncs backend/frontend/scripts/docs to /opt/inbox/
- builds a venv at /opt/inbox/backend/.venv
- generates /opt/inbox/backend/.env with random secret + site password if missing (first run only; prints the password)
- installs three systemd units:
  - inbox.service (uvicorn on 127.0.0.1:8000)
  - inbox-backup.service (one-shot backup.sh)
  - inbox-backup.timer (every night at 03:30)

After install, hit http://<server>:8000 and set your site password.

## M1 manual checks

scripts/verify.py covers these at the API level. Browser equivalents:

1. setup screen appears
2. plain text -> card under Misc
3. https://example.com -> card under Link
4. sk-abc... -> card under Vault with lock icon
5. paste image + caption -> card with thumbnail
6. search bar -> list filters
7. tab switch -> list filters by category
8. card edit icon -> change category -> card moves
9. card trash icon -> confirm -> card gone
10. restart uvicorn -> all data still there
11. bash deploy/backup.sh -> data/backups/inbox-<stamp>.zip exists

## Backup

deploy/backup.sh uses sqlite3 .backup to take a consistent snapshot
even while the app is running, then zips it together with uploads/.
Keeps the last 14 days, prunes older.

Manual run:

```
sudo -u inbox /opt/inbox/deploy/backup.sh
```

The systemd timer runs it nightly; you can also wire it into cron.

## What is NOT in M1

- No HTTPS termination. Either drop deploy/nginx.conf in
  /etc/nginx/sites-available/ and get a Lets Encrypt cert with
  certbot --nginx -d your.domain, or wait for M3 and use a Cloudflare
  Tunnel (no public port needed).
- No LLM classification. Categories are rule-based only.
- No Feishu bot. M3 will add a webhook receiver.

## Files

- install.sh - single-shot installer (idempotent on re-runs)
- inbox.service - uvicorn unit
- inbox-backup.{service,timer} - nightly backup
- backup.sh - the actual backup script
- nginx.conf - sample reverse proxy (optional)
- README.md - this file
