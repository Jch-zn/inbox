from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from ..auth import require_session
from ..config import settings
from ..database import get_db
from ..models import ItemAsset, Session as SessionModel

router = APIRouter()


@router.get("/assets/{asset_id}")
def get_asset(
    asset_id: int,
    db: Session = Depends(get_db),
    _sess: SessionModel = Depends(require_session),
):
    asset = db.query(ItemAsset).filter(ItemAsset.id == asset_id).first()
    if asset is None:
        raise HTTPException(404, "not found")
    full = Path(settings.inbox_upload_dir) / asset.file_path
    if not full.exists():
        raise HTTPException(404, "file missing")
    return FileResponse(str(full), media_type=asset.mime_type or "application/octet-stream")


@router.get("/assets/{asset_id}/thumb")
def get_thumb(
    asset_id: int,
    db: Session = Depends(get_db),
    _sess: SessionModel = Depends(require_session),
):
    asset = db.query(ItemAsset).filter(ItemAsset.id == asset_id).first()
    if asset is None or not asset.thumb_path:
        raise HTTPException(404, "no thumb")
    full = Path(settings.inbox_upload_dir) / asset.thumb_path
    if not full.exists():
        raise HTTPException(404, "thumb missing")
    return FileResponse(str(full), media_type="image/jpeg")
