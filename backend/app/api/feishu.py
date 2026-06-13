"""Feishu bot webhook: event callback receiver.
Receives im.message.receive_v1 events via Cloudflare Tunnel, classifies
and stores text/image content. Vault-classified content is rejected with
a hint to use the Web UI. Idempotent via source_events table.
"""
from __future__ import annotations
import json, os, re, time
from datetime import datetime
from typing import Optional
import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session
from .. import vault as vault_mod
from ..classifier import classify
from ..config import settings
from ..database import get_db
from ..models import Item, ItemAsset, Session as SessionModel, SourceEvent
from ..schemas import AssetOut, CaptureOut, ItemOut
from ..storage import save_upload
from ..worker import enqueue_for_item

router = APIRouter()
FEISHU_BASE = "https://open.feishu.cn/open-apis"

def _tenant_token() -> Optional[str]:
    if not settings.feishu_app_id or not settings.feishu_app_secret:
        return None
    try:
        r = httpx.post(
            f"{FEISHU_BASE}/auth/v3/tenant_access_token/internal",
            json={"app_id": settings.feishu_app_id, "app_secret": settings.feishu_app_secret},
            timeout=10,
        )
        r.raise_for_status()
        data = r.json()
        if data.get("code") != 0:
            return None
        return data.get("tenant_access_token")
    except Exception:
        return None

def _reply_message(token: str, message_id: str, content: dict, msg_type: str = "interactive"):
    try:
        r = httpx.post(
            f"{FEISHU_BASE}/im/v1/messages/{message_id}/reply",
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
            json={"msg_type": msg_type, "content": json.dumps(content, ensure_ascii=False)},
            timeout=10,
        )
        r.raise_for_status()
    except Exception:
        pass

def _build_card(title: str, note: str, category: str = "", text_preview: str = "") -> dict:
    elements = []
    if text_preview:
        truncated = (text_preview[:100] + "...") if len(text_preview) > 100 else text_preview
        elements.append({"tag": "markdown", "content": truncated})
    url = settings.inbox_domain or settings.inbox_base_url
    elements.append({
        "tag": "action",
        "actions": [{
            "tag": "button",
            "text": {"tag": "plain_text", "content": "Open Inbox"},
            "type": "default",
            "multi_url": {"url": url, "android_url": url, "ios_url": url},
        }],
    })
    hdr = title
    if category:
        hdr += f" [{category}]"
    return {
        "config": {"wide_screen_mode": True},
        "header": {"title": {"tag": "plain_text", "content": hdr}, "template": "blue"},
        "elements": elements,
        "note": {"content": [{"tag": "plain_text", "content": note}]},
    }

def _download_feishu_image(token: str, image_key: str) -> Optional[bytes]:
    try:
        r = httpx.get(
            f"{FEISHU_BASE}/im/v1/images/{image_key}",
            headers={"Authorization": f"Bearer {token}"},
            timeout=10,
        )
        r.raise_for_status()
        return r.content
    except Exception:
        return None

@router.post("/webhook", include_in_schema=False)
async def feishu_webhook(request: Request, db: Session = Depends(get_db)):
    body = await request.json()
    # url_verification
    if body.get("type") == "url_verification":
        token = body.get("token", "")
        if settings.feishu_verify_token and token != settings.feishu_verify_token:
            raise HTTPException(403, "verify token mismatch")
        return {"challenge": body.get("challenge", "")}
    # event callback
    header = body.get("header") or body.get("event", {})
    event_type = header.get("event_type", "")
    if event_type != "im.message.receive_v1":
        return {"ok": True}
    event = body.get("event", body)
    message = event.get("message", {})
    message_id = message.get("message_id", "")
    chat_type = message.get("chat_type", "")
    msg_type = message.get("msg_type", "")
    content_str = message.get("content", "{}")
    if chat_type != "p2p":
        return {"ok": True}
    if not message_id:
        return {"ok": True}
    # dedup
    dup = db.query(SourceEvent).filter(
        SourceEvent.source == "feishu",
        SourceEvent.external_id == message_id,
    ).first()
    if dup is not None:
        return {"ok": True, "dedup": True}
    try:
        content = json.loads(content_str) if isinstance(content_str, str) else {}
    except Exception:
        content = {}
    text = ""
    image_key = ""
    has_image = False
    if msg_type == "text":
        text = content.get("text", "")
    elif msg_type == "image":
        image_key = content.get("image_key", "")
        has_image = bool(image_key)
        text = content.get("text", "") or "[image]"
    elif msg_type == "file":
        text = content.get("text", "") or "[file]"
    category, tags, confidence = classify(text)
    is_vault = 1 if category == "vault" else 0
    # reject vault from Feishu
    if is_vault:
        _reply_vault_reject(db, message_id, text)
        return {"ok": True, "rejected": "vault"}
    text_content = text
    item = Item(
        content_type="mixed" if has_image else "text",
        text_content=text_content,
        text_encrypted=None,
        category=category,
        tags=json.dumps(tags, ensure_ascii=False) if tags else None,
        confidence=confidence,
        is_vault=is_vault,
        source="feishu",
        source_meta=json.dumps({"message_id": message_id, "msg_type": msg_type}, ensure_ascii=False),
    )
    db.add(item)
    db.flush()
    if has_image and image_key:
        token = _tenant_token()
        img_bytes = _download_feishu_image(token, image_key) if token else None
        if img_bytes:
            rel, size, w, h, thumb = save_upload(
                img_bytes, f"feishu_{message_id}.webp", "image/webp",
            )
            asset = ItemAsset(
                item_id=item.id, kind="image", file_path=rel, thumb_path=thumb,
                mime_type="image/webp", size_bytes=size, width=w, height=h, role="main",
            )
            db.add(asset)
    se = SourceEvent(source="feishu", external_id=message_id, item_id=item.id)
    db.add(se)
    db.commit()
    db.refresh(item)

    # M4: 异步 LLM 复审。feishu 入口写过 vault 的已经在前面拒收。
    enqueue_for_item(db, item)
    if item.llm_status == "pending":
        db.commit()

    _try_reply(item, message_id)
    return {"ok": True, "item_id": item.id}

def _reply_vault_reject(db, message_id, text):
    token = _tenant_token()
    if not token:
        return
    card = _build_card(
        title="Vault content not allowed via Feishu",
        note="Vault items (credentials, keys) must be saved through the Web UI after unlocking. Feishu is read-only for vault content.",
        category="vault",
        text_preview=text,
    )
    _reply_message(token, message_id, card)

def _try_reply(item, message_id):
    token = _tenant_token()
    if not token:
        return
    category_label = item.category or "misc"
    preview = (item.text_content or "")[:80]
    card = _build_card(
        title=f"Saved to {category_label}",
        note=f"Source: Feishu @ {datetime.utcnow().strftime('%H:%M')}",
        category=category_label,
        text_preview=preview,
    )
    _reply_message(token, message_id, card)
