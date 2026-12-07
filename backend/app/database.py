import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import (
    JSON,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
    create_engine,
    event,
    select,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env", override=False)
DATA = Path(os.environ.get("FLIPFINDER_DATA") or ROOT / "data/runtime").resolve()
DATA.mkdir(parents=True, exist_ok=True)
engine = create_engine(
    "sqlite:///" + (DATA / "workspace.sqlite3").as_posix(),
    connect_args={"check_same_thread": False, "timeout": 20},
)


@event.listens_for(engine, "connect")
def configure(connection, _):
    connection.execute("PRAGMA foreign_keys=ON")
    connection.execute("PRAGMA journal_mode=WAL")
    connection.execute("PRAGMA busy_timeout=20000")


class Base(DeclarativeBase):
    pass


class Record(Base):
    __tablename__ = "records"
    __table_args__ = (UniqueConstraint("space", "kind", "key"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    space: Mapped[str] = mapped_column(String(16), index=True)
    kind: Mapped[str] = mapped_column(String(30), index=True)
    key: Mapped[str] = mapped_column(String(128))
    payload: Mapped[dict] = mapped_column(JSON)


class PriceObservation(Base):
    __tablename__ = "listing_price_history"
    id: Mapped[int] = mapped_column(primary_key=True)
    listing_id: Mapped[int] = mapped_column(
        ForeignKey("records.id", ondelete="CASCADE"), index=True
    )
    observed: Mapped[str] = mapped_column(String(48))
    changes: Mapped[dict] = mapped_column(JSON)


Session = sessionmaker(engine, expire_on_commit=False)


def now():
    return datetime.now(timezone.utc).isoformat()


def digest(*values):
    return hashlib.sha256(
        json.dumps(values, sort_keys=True, default=str).encode()
    ).hexdigest()


def records(db, space, kind):
    return list(
        db.scalars(
            select(Record)
            .where(Record.space == space, Record.kind == kind)
            .order_by(Record.id)
        )
    )


def lookup(db, space, kind, key):
    return db.scalar(
        select(Record).where(
            Record.space == space, Record.kind == kind, Record.key == str(key)
        )
    )


def put(db, space, kind, key, data):
    row = lookup(db, space, kind, key)
    if row is None:
        row = Record(space=space, kind=kind, key=str(key), payload=data)
        db.add(row)
    else:
        row.payload = data
    db.flush()
    return row


def public(row):
    return {
        **{k: v for k, v in row.payload.items() if k != "visual_embedding"},
        "id": row.id,
        "workspace": row.space,
    }
