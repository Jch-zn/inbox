import json
from typing import List, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from .. import vault as vault_mod
from ..auth import require_session
from ..classifier import classify
from ..database import get_db
from ..models import Item, ItemAsset, Session as SessionModel
from ..schemas import AssetOut, CaptureOut, ItemOut
from ..storage import save_upload
from ..worker import enqueue_for_item

router = APIRouter()


def _serialize(item):
    # M2: capture response must never echo vault plaintext, even when the
    # session is unlocked. We intentionally do NOT pass a DEK here; vault
    # items get text_content=None, locked=True, preview=10 bullets so the
    # caller sees a sealed envelope. The list/get endpoints use the
    # session DEK to decrypt when appropriate.
    assets = []
    for a in item.assets:
        thumb_url = ("/api/assets/" + str(a.id) + "/thumb") if a.thumb_path else None
        assets.append(AssetOut(
            id=a.id, kind=a.kind, mime_type=a.mime_type,
            size_bytes=a.size_bytes, width=a.width, height=a.height,
            role=a.role, url="/api/assets/" + str(a.id), thumb_url=thumb_url,
        ))
    locked = False
    preview = None
    if item.is_vault:
        locked = True
        preview = "\u2022" * 10
    return ItemOut(
        id=item.id, content_type=item.content_type,
        text_content=item.text_content, locked=locked, preview=preview,
        category=item.category, tags=item.tags, confidence=item.confidence,
        is_vault=item.is_vault, source=item.source,
        created_at=item.created_at, updated_at=item.updated_at,
        assets=assets,
        # M4: echo LLM status so the UI can show "AI \u5206\u7c7b\u4e2d" right away
        llm_status=item.llm_status,
        llm_category=item.llm_category,
        llm_tags=None,
        llm_summary=item.llm_summary,
        llm_processed_at=item.llm_processed_at,
    )


@router.post("/capture", response_model=CaptureOut)
async def capture(
    text: Optional[str] = Form(None),
    source: str = Form("pwa"),
    source_meta: Optional[str] = Form(None),
    files: List[UploadFile] = File(default=[]),
    db: Session = Depends(get_db),
    _sess: SessionModel = Depends(require_session),
):
    if not text and not files:
        raise HTTPException(400, "text or files required")

    has_image = any(((f.content_type or "").startswith("image/")) for f in files)
    if has_image and text:
        ctype = "mixed"
    elif has_image:
        ctype = "image"
    else:
        ctype = "text"

    category, tags, confidence = classify(text)
    is_vault = 1 if category == "vault" else 0

    text_content = text
    text_encrypted = None
    if is_vault:
        # M2: vault content must be stored as ciphertext. Require both that
        # the vault is initialised and that this session is unlocked.
        if not vault_mod.is_vault_setup(db):
            raise HTTPException(
                status_code=400,
                detail="vault not set up; POST /api/vault/setup first",
            )
        dek = vault_mod.get_dek(_sess.id)
        if dek is None:
            raise HTTPException(
                status_code=423,
                detail="vault locked; POST /api/vault/unlock first",
            )
        text_encrypted = vault_mod.encrypt_text(dek, text)
        text_content = None

    item = Item(
        content_type=ctype,
        text_content=text_content,
        text_encrypted=text_encrypted,
        category=category,
        tags=json.dumps(tags, ensure_ascii=False) if tags else None,
        confidence=confidence,
        is_vault=is_vault,
        source=source,
        source_meta=source_meta,
    )
    db.add(item)
    db.flush()

    for f in files:
        content = await f.read()
        rel, size, w, h, thumb = save_upload(
            content, f.filename, f.content_type or "application/octet-stream",
        )
        is_image_file = (f.content_type or "").startswith("image/")
        asset = ItemAsset(
            item_id=item.id,
            kind="image" if is_image_file else "file",
            file_path=rel,
            thumb_path=thumb,
            mime_type=f.content_type,
            size_bytes=size,
            width=w,
            height=h,
            role="main",
        )
        db.add(asset)

    db.commit()
    db.refresh(item)

    # M4: 异步 LLM 复审。worker 进程会消费 classification_jobs。
    enqueue_for_item(db, item)
    if item.llm_status == "pending":
        db.commit()

    return CaptureOut(item=_serialize(item), classification_source="rule")
