from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..auth import require_session
from ..database import get_db
from ..models import Category, Session as SessionModel
from ..schemas import CategoryOut

router = APIRouter()


@router.get("/categories", response_model=list[CategoryOut])
def list_categories(
    db: Session = Depends(get_db),
    _sess: SessionModel = Depends(require_session),
):
    cats = db.query(Category).order_by(Category.sort_order, Category.id).all()
    return [CategoryOut.model_validate(c) for c in cats]
