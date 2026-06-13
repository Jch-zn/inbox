import secrets
from datetime import datetime
from pathlib import Path
from typing import Optional, Tuple

from PIL import Image

from .config import settings

ALLOWED_IMAGE_MIMES = {
    "image/jpeg": "jpg",
    "image/png": "png",
    "image/gif": "gif",
    "image/webp": "webp",
}


def _ext_from_filename(name: Optional[str], fallback: str) -> str:
    if not name:
        return fallback
    if "." in name:
        ext = name.rsplit(".", 1)[-1].lower()
        if ext.isalnum() and 1 <= len(ext) <= 5:
            return ext
    return fallback


def save_upload(
    content: bytes,
    original_name: Optional[str],
    mime: str,
) -> Tuple[str, int, Optional[int], Optional[int], Optional[str]]:
    """Save an uploaded file. Returns (rel_path, size, width, height, thumb_rel).

    Images: stored under uploads/images/YYYY/MM/DD/, thumb at uploads/thumbs/...
    Files:  stored under uploads/files/YYYY/MM/DD/
    """
    upload_dir = Path(settings.inbox_upload_dir)
    now = datetime.utcnow()
    is_image = mime in ALLOWED_IMAGE_MIMES

    if is_image:
        ext = ALLOWED_IMAGE_MIMES[mime]
        sub = upload_dir / "images" / f"{now.year:04d}" / f"{now.month:02d}" / f"{now.day:02d}"
    else:
        ext = _ext_from_filename(original_name, "bin")
        sub = upload_dir / "files" / f"{now.year:04d}" / f"{now.month:02d}" / f"{now.day:02d}"

    sub.mkdir(parents=True, exist_ok=True)
    fname = f"{now.strftime('%H%M%S')}-{secrets.token_hex(8)}.{ext}"
    full = sub / fname
    full.write_bytes(content)

    rel_path = str(full.relative_to(upload_dir)).replace("\\", "/")

    width: Optional[int] = None
    height: Optional[int] = None
    thumb_rel: Optional[str] = None

    if is_image:
        try:
            with Image.open(full) as im:
                width, height = im.size
                thumb_dir = upload_dir / "thumbs" / f"{now.year:04d}" / f"{now.month:02d}" / f"{now.day:02d}"
                thumb_dir.mkdir(parents=True, exist_ok=True)
                thumb_full = thumb_dir / fname
                im2 = im.copy()
                im2.thumbnail((320, 320))
                if im2.mode in ("RGBA", "P") and mime != "image/gif":
                    im2 = im2.convert("RGB")
                im2.save(thumb_full, "JPEG", quality=80)
                thumb_rel = str(thumb_full.relative_to(upload_dir)).replace("\\", "/")
        except Exception:
            pass

    return rel_path, len(content), width, height, thumb_rel
