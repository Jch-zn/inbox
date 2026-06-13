from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy.orm import Session

from .. import vault as vault_mod
from ..auth import (
    SESSION_COOKIE, create_session, delete_session, get_session,
    is_setup_done, require_session, setup_password, verify_password,
)
from ..database import get_db
from ..models import Session as SessionModel
from ..schemas import AuthStatus, LoginIn, SetupIn

router = APIRouter()


@router.get("/status", response_model=AuthStatus)
def status(
    request: Request,
    db: Session = Depends(get_db),
):
    sid = request.cookies.get(SESSION_COOKIE)
    sess = get_session(db, sid) if sid else None
    return AuthStatus(
        needs_setup=not is_setup_done(db),
        authenticated=sess is not None,
        vault_unlocked=bool(sess and sess.has_vault),
    )


@router.post("/setup", response_model=AuthStatus)
def setup(
    body: SetupIn,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    if is_setup_done(db):
        raise HTTPException(status_code=400, detail="already set up")
    setup_password(db, body.password)
    sid = create_session(db, request)
    response.set_cookie(
        SESSION_COOKIE, sid,
        httponly=True, samesite="lax", max_age=30 * 24 * 3600,
    )
    return AuthStatus(needs_setup=False, authenticated=True, vault_unlocked=False)


@router.post("/login", response_model=AuthStatus)
def login(
    body: LoginIn,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    if not is_setup_done(db):
        raise HTTPException(status_code=400, detail="not set up")
    if not verify_password(db, body.password):
        raise HTTPException(status_code=401, detail="wrong password")
    sid = create_session(db, request)
    response.set_cookie(
        SESSION_COOKIE, sid,
        httponly=True, samesite="lax", max_age=30 * 24 * 3600,
    )
    return AuthStatus(needs_setup=False, authenticated=True, vault_unlocked=False)


@router.post("/logout")
def logout(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    sid = request.cookies.get(SESSION_COOKIE)
    if sid:
        delete_session(db, sid)
        # M2: also drop any DEK cached for this session so the unlocked
        # state cannot outlive the site session.
        vault_mod.lock_vault(sid)
    response.delete_cookie(SESSION_COOKIE)
    return {"ok": True}


@router.get("/me")
def me(_sess: SessionModel = Depends(require_session)):
    return {"authenticated": True, "vault_unlocked": False}
