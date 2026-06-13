from sqlalchemy import (
    Column, DateTime, Float, ForeignKey, Index, Integer,
    LargeBinary, PrimaryKeyConstraint, String, Text, func,
)
from sqlalchemy.orm import relationship

from .database import Base


class Item(Base):
    __tablename__ = "items"

    id = Column(Integer, primary_key=True, autoincrement=True)
    content_type = Column(String, nullable=False)
    text_content = Column(Text, nullable=True)
    text_encrypted = Column(LargeBinary, nullable=True)  # M2
    category = Column(String, nullable=False, default="misc")
    tags = Column(Text, nullable=True)  # JSON-encoded list
    confidence = Column(Float, nullable=True)
    is_vault = Column(Integer, nullable=False, default=0)
    source = Column(String, nullable=False)
    # M4: 异步 LLM 复审字段。规则分类同步填，worker 后台补。
    llm_status = Column(String, nullable=True)         # pending / running / done / failed / skipped
    llm_category = Column(String, nullable=True)
    llm_tags = Column(Text, nullable=True)              # JSON list
    llm_summary = Column(Text, nullable=True)
    llm_processed_at = Column(DateTime, nullable=True)
    source_meta = Column(Text, nullable=True)  # JSON
    created_at = Column(DateTime, nullable=False, server_default=func.now())
    updated_at = Column(
        DateTime,
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    assets = relationship(
        "ItemAsset",
        back_populates="item",
        cascade="all, delete-orphan",
    )

    __table_args__ = (
        Index("idx_items_category", "category"),
        Index("idx_items_created", "created_at"),
        Index("idx_items_vault", "is_vault"),
    )


class ItemAsset(Base):
    __tablename__ = "item_assets"

    id = Column(Integer, primary_key=True, autoincrement=True)
    item_id = Column(
        Integer,
        ForeignKey("items.id", ondelete="CASCADE"),
        nullable=False,
    )
    kind = Column(String, nullable=False)  # 'image' | 'file'
    file_path = Column(String, nullable=False)
    thumb_path = Column(String, nullable=True)
    mime_type = Column(String, nullable=True)
    size_bytes = Column(Integer, nullable=True)
    width = Column(Integer, nullable=True)
    height = Column(Integer, nullable=True)
    role = Column(String, nullable=True)  # 'main' | 'attachment' | 'thumbnail'
    created_at = Column(DateTime, nullable=False, server_default=func.now())

    item = relationship("Item", back_populates="assets")

    __table_args__ = (Index("idx_item_assets_item", "item_id"),)


class Category(Base):
    __tablename__ = "categories"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String, nullable=False, unique=True)
    label = Column(String, nullable=False)
    description = Column(Text, nullable=True)
    color = Column(String, nullable=True)
    is_vault = Column(Integer, nullable=False, default=0)
    sort_order = Column(Integer, default=0)


class Session(Base):
    __tablename__ = "sessions"

    id = Column(String, primary_key=True)
    has_vault = Column(Integer, nullable=False, default=0)
    created_at = Column(DateTime, nullable=False, server_default=func.now())
    expires_at = Column(DateTime, nullable=False)
    user_agent = Column(String, nullable=True)
    ip = Column(String, nullable=True)


class Setting(Base):
    __tablename__ = "settings"

    key = Column(String, primary_key=True)
    value = Column(LargeBinary, nullable=False)
    updated_at = Column(
        DateTime,
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )


class SourceEvent(Base):
    __tablename__ = 'source_events'

    source = Column(String, nullable=False)
    external_id = Column(String, nullable=False)
    item_id = Column(Integer, ForeignKey('items.id', ondelete='SET NULL'), nullable=True)
    created_at = Column(DateTime, nullable=False, server_default=func.now())

    __table_args__ = (
        PrimaryKeyConstraint('source', 'external_id', name='pk_source_events'),
    )


class ClassificationJob(Base):
    __tablename__ = "classification_jobs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    item_id = Column(Integer, ForeignKey("items.id", ondelete="CASCADE"), nullable=False)
    status = Column(String, nullable=False, default="pending")  # pending/running/done/failed/skipped
    attempt = Column(Integer, nullable=False, default=0)
    reason = Column(String, nullable=True)  # image / rule_low_confidence / manual
    last_error = Column(Text, nullable=True)
    created_at = Column(DateTime, nullable=False, server_default=func.now())
    updated_at = Column(
        DateTime,
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    item = relationship("Item")

    __table_args__ = (
        Index("idx_jobs_status_created", "status", "created_at"),
        Index("idx_jobs_item", "item_id"),
    )
