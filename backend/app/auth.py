"""Site-password auth for M1. Single user, one password, Argon2id-hashed."""
import secrets
from datetime import datetime, timedelta
from typing import Optional

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from .database import get_db
from .models import Session as SessionModel, Setting

SESSION_COOKIE = "inbox_session"
SESSION_LIFETIME = timedelta(days=30)

_ph = PasswordHasher()
SETTING_SITE_PASSWORD_HASH = "site_password_hash"


def is_setup_done(db: Session) -> bool:
    row = db.query(Setting).filter(Setting.key == SETTING_SITE_PASSWORD_HASH).first()
    return row is not None


def setup_password(db: Session, password: str) -> None:
    if is_setup_done(db):
        raise HTTPException(status_code=400, detail="already set up")
    hashed = _ph.hash(password)
    db.add(Setting(key=SETTING_SITE_PASSWORD_HASH, value=hashed.encode("utf-8")))
    db.commit()


def verify_password(db: Session, password: str) -> bool:
    row = db.query(Setting).filter(Setting.key == SETTING_SITE_PASSWORD_HASH).first()
    if row is None:
        return False
    stored = bytes(row.value).decode("utf-8")
    try:
        _ph.verify(stored, password)
        return True
    except VerifyMismatchError:
        return False
    except Exception:
        return False


def create_session(db: Session, request: Request) -> str:
    sid = secrets.token_urlsafe(32)
    now = datetime.utcnow()
    sess = SessionModel(
        id=sid,
        has_vault=0,
        created_at=now,
        expires_at=now + SESSION_LIFETIME,
        user_agent=(request.headers.get("user-agent") or "")[:500],
        ip=(request.client.host if request.client else "")[:64],
    )
    db.add(sess)
    db.commit()
    return sid


def get_session(db: Session, sid: Optional[str]) -> Optional[SessionModel]:
    if not sid:
        return None
    sess = db.query(SessionModel).filter(SessionModel.id == sid).first()
    if sess is None:
        return None
    if sess.expires_at < datetime.utcnow():
        db.delete(sess)
        db.commit()
        return None
    return sess


def delete_session(db: Session, sid: str) -> None:
    db.query(SessionModel).filter(SessionModel.id == sid).delete()
    db.commit()


def require_session(
    request: Request,
    db: Session = Depends(get_db),
) -> SessionModel:
    sid = request.cookies.get(SESSION_COOKIE)
    sess = get_session(db, sid)
    if sess is None:
        raise HTTPException(status_code=401, detail="not authenticated")
    return sess
