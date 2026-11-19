import os
from pathlib import Path

from sqlmodel import Session, SQLModel, create_engine, select

DB_URL = os.environ.get("DATABASE_URL", f"sqlite:///{Path(__file__).resolve().parent.parent / 'data.db'}")
engine = create_engine(DB_URL, connect_args={"check_same_thread": False} if DB_URL.startswith("sqlite") else {})


def init_db() -> None:
    from . import models  # noqa: F401  регистрирует таблицы

    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        for email, name, role in (
            ("user@digital-hive.local", "Пользователь", "user"),
            ("admin@digital-hive.local", "Администратор", "admin"),
        ):
            if not session.exec(select(models.User).where(models.User.email == email)).first():
                session.add(models.User(email=email, full_name=name, role=role))
        session.commit()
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
            apiary_columns = {row[1] for row in connection.exec_driver_sql("PRAGMA table_info('apiary')")}
            apiary_additions = {
                "owner_id": 'INTEGER REFERENCES "user" (id)',
                "address": "VARCHAR",
                "description": "VARCHAR",
                "honey_plants": "JSON NOT NULL DEFAULT '[]'",
                "contacts": "JSON NOT NULL DEFAULT '{}'",
                "created_at": "DATETIME",
            }
            for name, declaration in apiary_additions.items():
                if apiary_columns and name not in apiary_columns:
                    connection.exec_driver_sql(f'ALTER TABLE "apiary" ADD COLUMN "{name}" {declaration}')
            if apiary_columns and "created_at" not in apiary_columns:
                connection.exec_driver_sql('UPDATE "apiary" SET "created_at" = CURRENT_TIMESTAMP WHERE "created_at" IS NULL')
            if apiary_columns:
                connection.exec_driver_sql(
                    'UPDATE "apiary" SET "owner_id" = '
                    '(SELECT id FROM "user" WHERE email = \'user@digital-hive.local\') '
                    'WHERE "owner_id" IS NULL'
                )
            listing_columns = {row[1] for row in connection.exec_driver_sql("PRAGMA table_info('rentallisting')")}
            if listing_columns and "owner_id" not in listing_columns:
                connection.exec_driver_sql('ALTER TABLE "rentallisting" ADD COLUMN "owner_id" INTEGER REFERENCES "user" (id)')
            listing_additions = {
                "terms": "VARCHAR", "address": "VARCHAR", "price_info": "VARCHAR", "price_per_day": "FLOAT",
                "hives_available": "INTEGER NOT NULL DEFAULT 1", "moderation_comment": "VARCHAR",
                "rating_avg": "FLOAT NOT NULL DEFAULT 0", "reviews_count": "INTEGER NOT NULL DEFAULT 0",
                "created_at": "DATETIME",
            }
            for name, declaration in listing_additions.items():
                if listing_columns and name not in listing_columns:
                    connection.exec_driver_sql(f'ALTER TABLE "rentallisting" ADD COLUMN "{name}" {declaration}')
            if listing_columns and "created_at" not in listing_columns:
                connection.exec_driver_sql('UPDATE "rentallisting" SET "created_at" = CURRENT_TIMESTAMP WHERE "created_at" IS NULL')


def get_session():
    with Session(engine) as session:
        yield session
