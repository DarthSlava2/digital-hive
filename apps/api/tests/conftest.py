import os
import sys
from pathlib import Path

import pytest

os.environ["DATABASE_URL"] = "sqlite://"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402
from sqlmodel import Session, SQLModel, create_engine  # noqa: E402

from app import db  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture()
def client():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    db.engine = engine
    SQLModel.metadata.create_all(engine)

    def _session():
        with Session(engine) as s:
            yield s

    app.dependency_overrides[db.get_session] = _session
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture()
def hive(client):
    a = client.post("/api/apiaries", json={"name": "Горная долина", "region": "Башкортостан", "lat": 54.7, "lon": 55.9}).json()
    return client.post("/api/hives", json={"apiary_id": a["id"], "number": 12}).json()


def make_reading(hive_id: int, ts: str, **kw) -> dict:
    base = dict(hive_id=hive_id, ts=ts, temp_in=34.8, temp_out=15.0, humidity=60, co2_ppm=4000, weight_kg=48.0,
                sound_db=47, sound_freq_hz=240, tilt_deg=1.0, lid_open=False)
    return base | kw
