import os
from pathlib import Path

from sqlmodel import Session, SQLModel, create_engine

DB_URL = os.environ.get("DATABASE_URL", f"sqlite:///{Path(__file__).resolve().parent.parent / 'data.db'}")
engine = create_engine(DB_URL, connect_args={"check_same_thread": False} if DB_URL.startswith("sqlite") else {})


def init_db() -> None:
    from . import models  # noqa: F401  регистрирует таблицы

    SQLModel.metadata.create_all(engine)
    if engine.dialect.name == "sqlite":
        with engine.begin() as connection:
            columns = {row[1] for row in connection.exec_driver_sql("PRAGMA table_info('hive')")}
            additions = {
                "frame_count": "INTEGER NOT NULL DEFAULT 10",
                "colony_strength": "FLOAT NOT NULL DEFAULT 7",
                "brood_frames": "INTEGER NOT NULL DEFAULT 5",
                "inspection_tags": "JSON NOT NULL DEFAULT '[]'",
                "queen_year": "INTEGER",
                "queen_mark": "VARCHAR",
                "queen_breed": "VARCHAR",
            }
            for name, declaration in additions.items():
                if name not in columns:
                    connection.exec_driver_sql(f'ALTER TABLE "hive" ADD COLUMN "{name}" {declaration}')


def get_session():
    with Session(engine) as session:
        yield session
