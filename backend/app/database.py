from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from .config import settings


class Base(DeclarativeBase):
    pass


db_url = f"sqlite:///{settings.inbox_db_path}"
engine = create_engine(
    db_url,
    connect_args={"check_same_thread": False, "timeout": 30},
    pool_pre_ping=True,
)


@event.listens_for(engine, "connect")
def _set_sqlite_pragma(dbapi_connection, _record):
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA journal_mode=WAL")
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.execute("PRAGMA busy_timeout=5000")
    cursor.close()


SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_fts_and_triggers(db) -> None:
    """Create FTS5 virtual table and the triggers that keep it in sync.
    Idempotent: re-running is safe."""
    db.execute(text("""
        CREATE VIRTUAL TABLE IF NOT EXISTS items_fts USING fts5(
            text_content, tags, category,
            content='items', content_rowid='id', tokenize='unicode61'
        )
    """))
    db.execute(text("""
        CREATE TRIGGER IF NOT EXISTS items_ai AFTER INSERT ON items BEGIN
          INSERT INTO items_fts(rowid, text_content, tags, category)
          VALUES (new.id, new.text_content, new.tags, new.category);
        END
    """))
    db.execute(text("""
        CREATE TRIGGER IF NOT EXISTS items_ad AFTER DELETE ON items BEGIN
          INSERT INTO items_fts(items_fts, rowid, text_content, tags, category)
          VALUES ('delete', old.id, old.text_content, old.tags, old.category);
        END
    """))
    db.execute(text("""
        CREATE TRIGGER IF NOT EXISTS items_au AFTER UPDATE ON items BEGIN
          INSERT INTO items_fts(items_fts, rowid, text_content, tags, category)
          VALUES ('delete', old.id, old.text_content, old.tags, old.category);
          INSERT INTO items_fts(rowid, text_content, tags, category)
          VALUES (new.id, new.text_content, new.tags, new.category);
        END
    """))
    db.commit()
