import os
from pathlib import Path

from sqlmodel import Session, SQLModel, create_engine

DB_URL = os.environ.get("DATABASE_URL", f"sqlite:///{Path(__file__).resolve().parent.parent / 'data.db'}")
engine = create_engine(DB_URL, connect_args={"check_same_thread": False} if DB_URL.startswith("sqlite") else {})


def init_db() -> None:
    from . import models  # noqa: F401  регистрирует таблицы

    SQLModel.metadata.create_all(engine)


def get_session():
    with Session(engine) as session:
        yield session
