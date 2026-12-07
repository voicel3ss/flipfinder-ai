import os
import tempfile

os.environ["FLIPFINDER_DATA"] = tempfile.mkdtemp(prefix="flipfinder-pytest-")
os.environ["FLIPFINDER_NO_WORKERS"] = "1"
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete

from backend.app.database import Record, Session
from backend.app.main import app


@pytest.fixture(scope="session")
def client():
    with TestClient(app, base_url="http://localhost") as local:
        yield local


@pytest.fixture(autouse=True)
def clean_personal(request):
    if "client" in request.fixturenames:
        request.getfixturevalue("client")
        with Session.begin() as db:
            db.execute(
                delete(Record).where(
                    Record.space == "personal",
                    Record.kind.not_in(["settings", "brand", "watchlist"]),
                )
            )
