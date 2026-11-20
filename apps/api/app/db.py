import os
from pathlib import Path

from sqlmodel import Session, SQLModel, create_engine, select

DB_URL = os.environ.get("DATABASE_URL", f"sqlite:///{Path(__file__).resolve().parent.parent / 'data.db'}")
engine = create_engine(DB_URL, connect_args={"check_same_thread": False} if DB_URL.startswith("sqlite") else {})


def init_db() -> None:
    from . import models  # noqa: F401

    SQLModel.metadata.create_all(engine)
    if engine.dialect.name == "sqlite":
        with engine.begin() as connection:
            hive_columns = {row[1] for row in connection.exec_driver_sql("PRAGMA table_info('hive')")}
            for name, declaration in {
                "frame_count": "INTEGER NOT NULL DEFAULT 10", "colony_strength": "FLOAT NOT NULL DEFAULT 7",
                "brood_frames": "INTEGER NOT NULL DEFAULT 5", "inspection_tags": "JSON NOT NULL DEFAULT '[]'",
                "queen_year": "INTEGER", "queen_mark": "VARCHAR", "queen_breed": "VARCHAR",
            }.items():
                if hive_columns and name not in hive_columns:
                    connection.exec_driver_sql(f'ALTER TABLE "hive" ADD COLUMN "{name}" {declaration}')

            apiary_columns = {row[1] for row in connection.exec_driver_sql("PRAGMA table_info('apiary')")}
            for name, declaration in {
                "owner_id": 'INTEGER REFERENCES "user" (id)', "address": "VARCHAR", "description": "VARCHAR",
                "honey_plants": "JSON NOT NULL DEFAULT '[]'", "contacts": "JSON NOT NULL DEFAULT '{}'",
                "created_at": "DATETIME",
            }.items():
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

            user_columns = {row[1] for row in connection.exec_driver_sql("PRAGMA table_info('user')")}
            for name, declaration in {
                "bio": "VARCHAR", "phone": "VARCHAR", "telegram": "VARCHAR", "avatar_url": "VARCHAR",
                "role": "VARCHAR NOT NULL DEFAULT 'user'", "is_blocked": "BOOLEAN NOT NULL DEFAULT 0",
                "block_reason": "VARCHAR", "created_at": "DATETIME", "age": "INTEGER",
                "password_hash": "VARCHAR", "privacy_accepted_at": "DATETIME",
            }.items():
                if user_columns and name not in user_columns:
                    connection.exec_driver_sql(f'ALTER TABLE "user" ADD COLUMN "{name}" {declaration}')

            otp_columns = {row[1] for row in connection.exec_driver_sql("PRAGMA table_info('authotpcode')")}
            for name, declaration in {
                "purpose": "VARCHAR NOT NULL DEFAULT 'legacy'", "registration_full_name": "VARCHAR",
                "registration_age": "INTEGER", "registration_password_hash": "VARCHAR",
                "registration_privacy_accepted_at": "DATETIME",
            }.items():
                if otp_columns and name not in otp_columns:
                    connection.exec_driver_sql(f'ALTER TABLE "authotpcode" ADD COLUMN "{name}" {declaration}')

            listing_columns = {row[1] for row in connection.exec_driver_sql("PRAGMA table_info('rentallisting')")}
            if listing_columns and "owner_id" not in listing_columns:
                connection.exec_driver_sql('ALTER TABLE "rentallisting" ADD COLUMN "owner_id" INTEGER REFERENCES "user" (id)')
            for name, declaration in {
                "terms": "VARCHAR", "address": "VARCHAR", "price_info": "VARCHAR", "price_per_day": "FLOAT",
                "hives_available": "INTEGER NOT NULL DEFAULT 1", "moderation_comment": "VARCHAR",
                "rating_avg": "FLOAT NOT NULL DEFAULT 0", "reviews_count": "INTEGER NOT NULL DEFAULT 0",
                "created_at": "DATETIME",
            }.items():
                if listing_columns and name not in listing_columns:
                    connection.exec_driver_sql(f'ALTER TABLE "rentallisting" ADD COLUMN "{name}" {declaration}')
            if listing_columns and "created_at" not in listing_columns:
                connection.exec_driver_sql('UPDATE "rentallisting" SET "created_at" = CURRENT_TIMESTAMP WHERE "created_at" IS NULL')

            task_columns = {row[1] for row in connection.exec_driver_sql("PRAGMA table_info('task')")}
            for name, declaration in {
                "worker_id": 'INTEGER REFERENCES "worker" (id)', "description": "VARCHAR NOT NULL DEFAULT ''",
                "status": "VARCHAR NOT NULL DEFAULT 'new'", "completed_at": "DATETIME",
                "completion_note": "VARCHAR NOT NULL DEFAULT ''",
                "photo_report_url": "VARCHAR",
            }.items():
                if task_columns and name not in task_columns:
                    connection.exec_driver_sql(f'ALTER TABLE "task" ADD COLUMN "{name}" {declaration}')

            worker_columns = {row[1] for row in connection.exec_driver_sql("PRAGMA table_info('worker')")}
            for name, declaration in {
                "owner_id": 'INTEGER REFERENCES "user" (id)', "apiary_id": 'INTEGER REFERENCES "apiary" (id)',
                "position": "VARCHAR NOT NULL DEFAULT ''", "invite_code": "VARCHAR",
                "salary_per_shift": "FLOAT NOT NULL DEFAULT 0", "active": "BOOLEAN NOT NULL DEFAULT 1",
                "created_at": "DATETIME",
            }.items():
                if worker_columns and name not in worker_columns:
                    connection.exec_driver_sql(f'ALTER TABLE "worker" ADD COLUMN "{name}" {declaration}')
            shift_columns = {row[1] for row in connection.exec_driver_sql("PRAGMA table_info('workshift')")}
            for name, declaration in {
                "worked_at": "DATETIME", "ended_at": "DATETIME", "amount": "FLOAT NOT NULL DEFAULT 0",
                "status": "VARCHAR NOT NULL DEFAULT 'open'", "note": "VARCHAR NOT NULL DEFAULT ''",
            }.items():
                if shift_columns and name not in shift_columns:
                    connection.exec_driver_sql(f'ALTER TABLE "workshift" ADD COLUMN "{name}" {declaration}')

    with Session(engine) as session:
        for email, name, role in (
            ("user@digital-hive.local", "Пользователь", "user"),
            ("admin@digital-hive.local", "Администратор", "admin"),
        ):
            if not session.exec(select(models.User).where(models.User.email == email)).first():
                session.add(models.User(email=email, full_name=name, role=role))
        session.commit()


def get_session():
    with Session(engine) as session:
        yield session
