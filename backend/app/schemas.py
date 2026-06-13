from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field


class CategoryOut(BaseModel):
    id: int
    name: str
    label: str
    color: Optional[str] = None
    is_vault: int
    sort_order: int

    model_config = {"from_attributes": True}


class AssetOut(BaseModel):
    id: int
    kind: str
    mime_type: Optional[str] = None
    size_bytes: Optional[int] = None
    width: Optional[int] = None
    height: Optional[int] = None
    role: Optional[str] = None
    url: str
    thumb_url: Optional[str] = None

    model_config = {"from_attributes": True}


class ItemOut(BaseModel):
    id: int
    content_type: str
    text_content: Optional[str] = None
    # M2: vault redaction. When locked, text_content is None and
    # preview is a fixed placeholder so the API never leaks the
    # ciphertext-as-text or anything the client can decode.
    locked: bool = False
    preview: Optional[str] = None
    category: str
    tags: Optional[str] = None
    confidence: Optional[float] = None
    is_vault: int
    source: str
    # M4: LLM 异步复审结果。始终在序列化层返回；非 vault 条目才可能有值。
    llm_status: Optional[str] = None
    llm_category: Optional[str] = None
    llm_tags: Optional[List[str]] = None
    llm_summary: Optional[str] = None
    llm_processed_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime
    assets: List[AssetOut] = Field(default_factory=list)

    model_config = {"from_attributes": True}


class ItemUpdate(BaseModel):
    category: Optional[str] = None
    tags: Optional[List[str]] = None


class CaptureOut(BaseModel):
    item: ItemOut
    classification_source: str  # 'rule' | 'llm' (M1 always 'rule')


class LoginIn(BaseModel):
    password: str


class SetupIn(BaseModel):
    password: str = Field(min_length=4)


class AuthStatus(BaseModel):
    needs_setup: bool
    authenticated: bool
    vault_unlocked: bool = False
