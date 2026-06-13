"""Vault endpoints. M2: setup / unlock / lock per session."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from .. import vault as vault_mod
from ..auth import require_session
from ..database import get_db
from ..models import Session as SessionModel

router = APIRouter()


class VaultSetupIn(BaseModel):
    password: str = Field(min_length=vault_mod.MIN_MASTER_PASSWORD)


class VaultUnlockIn(BaseModel):
    password: str


@router.get("/vault/status")
def status(
    db: Session = Depends(get_db),
    sess: SessionModel = Depends(require_session),
):
    return {
        "setup": vault_mod.is_vault_setup(db),
        "unlocked": vault_mod.get_dek(sess.id) is not None,
    }


@router.post("/vault/setup")
def setup(
    body: VaultSetupIn,
    db: Session = Depends(get_db),
    sess: SessionModel = Depends(require_session),
):
    if vault_mod.is_vault_setup(db):
        raise HTTPException(status_code=400, detail="vault already set up")
    try:
        vault_mod.setup_vault(db, body.password)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    # Auto-unlock on the session that just set it up.
    if not vault_mod.unlock_vault(db, sess.id, body.password):
        raise HTTPException(status_code=500, detail="setup ok but unlock failed")
    return {"setup": True, "unlocked": True}


@router.post("/vault/unlock")
def unlock(
    body: VaultUnlockIn,
    db: Session = Depends(get_db),
    sess: SessionModel = Depends(require_session),
):
    if not vault_mod.is_vault_setup(db):
        raise HTTPException(status_code=400, detail="vault not set up")
    if vault_mod.unlock_vault(db, sess.id, body.password):
        return {"unlocked": True}
    raise HTTPException(status_code=401, detail="wrong master password")


@router.post("/vault/lock")
def lock(sess: SessionModel = Depends(require_session)):
    vault_mod.lock_vault(sess.id)
    return {"unlocked": False}

