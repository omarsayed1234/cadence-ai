import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.services.session import SESSIONS


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture
def session(client):
    token = client.post("/api/sessions").json()["session_id"]
    return client, {"X-Session-ID": token}, SESSIONS[token]


@pytest.fixture
def anyio_backend():
    return "asyncio"
