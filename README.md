<p align="center">
  <img src="frontend/icon.svg" width="80" alt="Inbox" />
</p>

<h1 align="center">Inbox · 收件箱</h1>

<p align="center">
  <strong>Zero-friction personal content capture system.</strong><br>
  Save text, links, images, code snippets, and secrets — from anywhere, instantly.
</p>

<p align="center">
  <a href="#features">Features</a> •
  <a href="#quick-start">Quick Start</a> •
  <a href="#architecture">Architecture</a> •
  <a href="#deployment">Deployment</a> •
  <a href="#docs">Docs</a>
</p>

---

## Why Inbox?

Most note-taking and bookmarking tools are **great at organizing** but **slow at capturing**. You open the app, navigate to the right folder, type a title, maybe tag it — the thought is gone by then.

Inbox inverts the workflow: **capture first, organize later**.

The homepage is just an input box. Hit Enter — it's saved. Come back later to classify, tag, and search. Zero friction, zero ceremony.

## Features

| Feature | Description |
|---------|-------------|
| **One-click capture** | Web UI, PWA share sheet, or browser bookmarklet |
| **Vault** | AES-256-GCM encrypted storage for credentials and secrets |
| **Full-text search** | SQLite FTS5 — fast, offline-capable |
| **Rule-based classification** | Auto-tags items as link/code/quote/idea/vault/misc |
| **LLM classification (optional)** | Async MiniMax-M3 re-classification via background worker |
| **Feishu/Lark bot** | Forward messages from Feishu to your inbox |
| **Offline-capable PWA** | Service worker for app-shell caching |
| **Self-hosted** | Single binary, SQLite — no external dependencies |
| **Encrypted at rest** | Argon2id + AES-256-GCM for vault items |
| **Image capture** | Upload with auto-thumbnail generation |
| **Production-ready** | systemd units, nginx config, Cloudflare Tunnel, automated backups |

## Architecture

```
┌─────────────────────────────────────────────┐
│                  Entry Points                │
│  Web App  │  PWA Share  │  Feishu Bot  │  JS │
│  (Mobile/Desktop)        │  Bookmarklet      │
└──────────┬──────────────────────┬────────────┘
           │ HTTP                 │ Webhook
           ▼                      ▼
┌──────────────────────────────────────────────┐
│           FastAPI Backend (Python)            │
│  ┌──────────┐ ┌────────┐ ┌───────────────┐  │
│  │  Auth    │ │Capture │ │  Classifier   │  │
│  │  (Argon) │ │  API   │ │  (rule + LLM) │  │
│  └──────────┘ └────────┘ └───────────────┘  │
│  ┌──────────┐ ┌────────┐ ┌───────────────┐  │
│  │  Vault   │ │Storage │ │  Background   │  │
│  │(AES-GCM) │ │(Images)│ │   Worker      │  │
│  └──────────┘ └────────┘ └───────────────┘  │
└──────────────────┬───────────────────────────┘
                   │ SQLite
                   ▼
┌──────────────────────────────────────────────┐
│         SQLite (WAL + FTS5)                   │
│  items │ assets │ categories │ sessions      │
│  classification_jobs │ source_events          │
└──────────────────────────────────────────────┘
```

## Tech Stack

**Backend:** Python 3.11+, FastAPI, SQLAlchemy 2.0, SQLite (FTS5), Argon2id, AES-256-GCM (cryptography), Pillow

**Frontend:** Vanilla JS, PWA (Service Worker + manifest + Web Share Target), CSS custom properties, dark mode

**Infrastructure:** uvicorn, systemd, nginx, Cloudflare Tunnel

## Quick Start

```bash
# Clone
git clone https://github.com/YOUR_USER/inbox.git
cd inbox

# Backend
cd backend
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # edit your settings
uvicorn app.main:app --reload

# Frontend
cd ../frontend
# Serve with any HTTP server, or via uvicorn (already mounted in main.py)
# Open http://localhost:8000 in your browser
```

## Deployment

See [deploy/README.md](deploy/README.md) for production deployment options:

- **Standalone server:** systemd + Cloudflare Tunnel — deploy on any Linux VPS
- **One-shot install:** `sudo bash deploy/install.sh`
- **Nightly backups:** Automated SQLite backup with 14-day retention

## Screenshots

> *(Add screenshots here)*

## Why Open Source?

Inbox was built to solve a real personal pain point — the gap between "I want to save this" and "it's actually saved." By open-sourcing it, I hope others can:

1. **Self-host their own capture system** without relying on third-party services
2. **Extend and customize** the capture pipeline with new entry points
3. **Trust their data** — no cloud dependency, no vendor lock-in, full encryption at rest

## License

MIT
