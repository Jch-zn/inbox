"""Inbox FastAPI app entry point.

Lifespan: create tables, seed default categories, init FTS5 triggers.
Mounts: /api routers, frontend static files at /.
"""
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import Session

from .api import assets, auth, capture, categories, feishu, items, vault
from .config import settings
from .database import Base, SessionLocal, engine, init_fts_and_triggers
from .models import Category

DEFAULT_CATEGORIES = [
    ("vault",  "凭据",  "密钥、密码、API token 等需要保护的凭据",  "#d94545", 1, 0),
    ("idea",   "想法",  "随手闪念、可能会用上的灵感",              "#d68f2c", 0, 1),
    ("quote",  "佳句",  "看到的好句子、值得记下来的引用",          "#6b8e9b", 0, 2),
    ("guide",  "攻略",  "长文、攻略、教程、资源汇总",              "#3a8c5c", 0, 3),
    ("link",   "链接",  "需要收藏的网址",                          "#4a7fb8", 0, 4),
    ("code",   "代码",  "代码片段、命令、配置",                    "#5c5c5c", 0, 5),
    ("misc",   "其他",  "其他还不确定的碎片",                      "#888888", 0, 6),
]


def seed_default_categories(db: Session) -> None:
    """Insert the 7 default categories if missing. Idempotent."""
    existing = {c.name for c in db.query(Category).all()}
    added = 0
    for name, label, desc, color, is_vault, sort_order in DEFAULT_CATEGORIES:
        if name in existing:
            continue
        db.add(Category(
            name=name,
            label=label,
            description=desc,
            color=color,
            is_vault=is_vault,
            sort_order=sort_order,
        ))
        added += 1
    if added:
        db.commit()


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    upload_dir = Path(settings.inbox_upload_dir)
    upload_dir.mkdir(parents=True, exist_ok=True)
    (upload_dir / "images").mkdir(parents=True, exist_ok=True)
    (upload_dir / "thumbs").mkdir(parents=True, exist_ok=True)
    (upload_dir / "files").mkdir(parents=True, exist_ok=True)
    db = SessionLocal()
    try:
        seed_default_categories(db)
        init_fts_and_triggers(db)
    finally:
        db.close()
    yield


app = FastAPI(
    title="Inbox",
    version="0.1.0",
    description="Personal inbox: drop things in, find them later.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router, prefix="/api/auth", tags=["auth"])
app.include_router(categories.router, prefix="/api", tags=["categories"])
app.include_router(items.router, prefix="/api", tags=["items"])
app.include_router(capture.router, prefix="/api", tags=["capture"])
app.include_router(assets.router, prefix="/api", tags=["assets"])
app.include_router(vault.router, prefix="/api", tags=["vault"])
app.include_router(feishu.router, prefix="/api/feishu", tags=["feishu"])


_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
_FRONTEND_DIR = _PROJECT_ROOT / "frontend"

if _FRONTEND_DIR.is_dir():
    app.mount(
        "/static",
        StaticFiles(directory=str(_FRONTEND_DIR)),
        name="static",
    )

    @app.get("/manifest.json", include_in_schema=False)
    def _manifest():
        return FileResponse(str(_FRONTEND_DIR / "manifest.json"))

    @app.get("/sw.js", include_in_schema=False)
    def _sw():
        return FileResponse(
            str(_FRONTEND_DIR / "sw.js"),
            media_type="application/javascript",
        )

    @app.get("/", include_in_schema=False)
    def _index():
        return FileResponse(str(_FRONTEND_DIR / "index.html"))

    @app.get("/api/health", include_in_schema=False)
    def _health():
        return {"ok": True, "version": "0.1.0"}

    @app.get("/{path:path}", include_in_schema=False)
    def _spa(path: str):
        # Never swallow /api/* into the SPA; let it 404 as JSON.
        if path.startswith("api/"):
            from fastapi import HTTPException
            raise HTTPException(status_code=404, detail="not found")
        full = _FRONTEND_DIR / path
        if full.is_file():
            return FileResponse(str(full))
        return FileResponse(str(_FRONTEND_DIR / "index.html"))
