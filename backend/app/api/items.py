import json
from datetime import datetime
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import or_, text
from sqlalchemy.orm import Session, selectinload

from .. import vault as vault_mod
from ..auth import require_session
from ..database import get_db
from ..models import Category, ClassificationJob, Item, ItemAsset, Session as SessionModel
from ..schemas import AssetOut, ItemOut, ItemUpdate

router = APIRouter()

VAULT_PREVIEW = "\u2022\u2022\u2022\u2022\u2022\u2022\u2022\u2022\u2022\u2022"  # 10 bullets


def serialize_item(item, dek=None):
    assets = []
    for a in item.assets:
        assets.append(AssetOut(
            id=a.id, kind=a.kind, mime_type=a.mime_type,
            size_bytes=a.size_bytes, width=a.width, height=a.height,
            role=a.role, url="/api/assets/" + str(a.id),
            thumb_url=("/api/assets/" + str(a.id) + "/thumb") if a.thumb_path else None,
        ))
    text_content = item.text_content
    locked = False
    preview = None
    if item.is_vault:
        if dek is not None and item.text_encrypted:
            try:
                text_content = vault_mod.decrypt_text(dek, bytes(item.text_encrypted))
            except Exception:
                # Cipher corruption (should never happen). Redact instead of 500.
                text_content = None
                locked = True
                preview = VAULT_PREVIEW
        else:
            text_content = None
            locked = True
            preview = VAULT_PREVIEW
    return ItemOut(
        id=item.id, content_type=item.content_type,
        text_content=text_content,
        locked=locked, preview=preview,
        category=item.category, tags=item.tags, confidence=item.confidence,
        is_vault=item.is_vault, source=item.source,
        created_at=item.created_at, updated_at=item.updated_at,
        assets=assets,
        llm_status=item.llm_status,
        llm_category=item.llm_category,
        llm_tags=_parse_tags(item.llm_tags),
        llm_summary=item.llm_summary,
        llm_processed_at=item.llm_processed_at,
    )




def _parse_tags(raw):
    if not raw:
        return None
    try:
        v = json.loads(raw)
        if isinstance(v, list):
            return [str(x) for x in v if x]
    except Exception:
        return None
    return None


@router.get("/items/{item_id}/ai-status")
def ai_status(
    item_id: int,
    db: Session = Depends(get_db),
    _sess: SessionModel = Depends(require_session),
):
    item = db.query(Item).filter(Item.id == item_id).first()
    if item is None:
        raise HTTPException(404, "not found")
    return {
        "id": item.id,
        "llm_status": item.llm_status,
        "llm_category": item.llm_category,
        "llm_tags": _parse_tags(item.llm_tags),
        "llm_summary": item.llm_summary,
        "llm_processed_at": item.llm_processed_at.isoformat() if item.llm_processed_at else None,
    }


@router.post("/items/{item_id}/ai-retry")
def ai_retry(
    item_id: int,
    db: Session = Depends(get_db),
    _sess: SessionModel = Depends(require_session),
):
    item = db.query(Item).filter(Item.id == item_id).first()
    if item is None:
        raise HTTPException(404, "not found")
    if item.is_vault:
        raise HTTPException(400, "vault items are never re-classified by AI")
    # 清空旧结果
    item.llm_status = "pending"
    item.llm_category = None
    item.llm_tags = None
    item.llm_summary = None
    item.llm_processed_at = None
    db.add(ClassificationJob(item_id=item.id, status="pending", reason="manual"))
    db.commit()
    return {"ok": True, "id": item.id, "llm_status": "pending"}


def _dek_for(sess: SessionModel):
    """Get the DEK for this session, ignoring stale cache entries."""
    dek = vault_mod.get_dek(sess.id)
    if dek is None:
        return None
    return dek


@router.get("/items", response_model=List[ItemOut])
def list_items(
    q: Optional[str] = Query(None),
    category: Optional[str] = Query(None),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    sess: SessionModel = Depends(require_session),
):
    query = db.query(Item).options(selectinload(Item.assets))
    if category and category != "all":
        query = query.filter(Item.category == category)
    if q:
        like_q = "%" + q + "%"
        fts_ids = db.execute(
            text("SELECT rowid FROM items_fts WHERE items_fts MATCH :q LIMIT 500"),
            {"q": q.replace(chr(34), chr(34) + chr(34))},
        ).scalars().all()
        if fts_ids:
            query = query.filter(Item.id.in_(fts_ids))
        else:
            query = query.filter(or_(
                Item.text_content.ilike(like_q),
                Item.tags.ilike(like_q),
            ))
    items = query.order_by(Item.created_at.desc()).limit(limit).offset(offset).all()
    dek = _dek_for(sess)
    return [serialize_item(i, dek) for i in items]


@router.get("/items/{item_id}", response_model=ItemOut)
def get_item(
    item_id: int,
    db: Session = Depends(get_db),
    sess: SessionModel = Depends(require_session),
):
    item = db.query(Item).options(selectinload(Item.assets)).filter(Item.id == item_id).first()
    if item is None:
        raise HTTPException(404, "not found")
    return serialize_item(item, _dek_for(sess))


@router.patch("/items/{item_id}", response_model=ItemOut)
def update_item(
    item_id: int,
    body: ItemUpdate,
    db: Session = Depends(get_db),
    sess: SessionModel = Depends(require_session),
):
    item = db.query(Item).options(selectinload(Item.assets)).filter(Item.id == item_id).first()
    if item is None:
        raise HTTPException(404, "not found")
    if body.category is not None:
        cat = db.query(Category).filter(Category.name == body.category).first()
        if cat is None:
            raise HTTPException(400, "unknown category: " + body.category)
        # M2: forbid moving items between vault and non-vault.
        # The DB holds ciphertext for vault items, so conversion would
        # require re-encryption or cleartext round-trip. Delete + recapture.
        if bool(cat.is_vault) != bool(item.is_vault):
            raise HTTPException(
                status_code=400,
                detail="M2: cannot move between vault and non-vault; delete + recapture",
            )
        item.category = body.category
        item.is_vault = cat.is_vault
    if body.tags is not None:
        item.tags = json.dumps(body.tags, ensure_ascii=False)
    item.updated_at = datetime.utcnow()
    db.commit()
    db.refresh(item)
    return serialize_item(item, _dek_for(sess))


@router.delete("/items/{item_id}")
def delete_item(
    item_id: int,
    db: Session = Depends(get_db),
    _sess: SessionModel = Depends(require_session),
):
    item = db.query(Item).filter(Item.id == item_id).first()
    if item is None:
        raise HTTPException(404, "not found")
    db.delete(item)
    db.commit()
    return {"ok": True, "id": item_id}

