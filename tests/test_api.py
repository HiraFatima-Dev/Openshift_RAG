from fastapi.testclient import TestClient

from app import main
from app.config import settings

# NOTE: not used as a context manager -> lifespan (DB init) is not run.
client = TestClient(main.app)


def test_health():
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


def test_auth_required_when_api_key_set(monkeypatch):
    monkeypatch.setattr(settings, "api_key", "secret")
    assert client.get("/documents").status_code == 401
    assert client.get("/documents", headers={"X-API-Key": "wrong"}).status_code == 401


def test_query_validates_input(monkeypatch):
    monkeypatch.setattr(settings, "api_key", "")
    assert client.post("/query", json={"question": ""}).status_code == 422


def test_query_returns_answer(monkeypatch):
    monkeypatch.setattr(settings, "api_key", "secret")
    monkeypatch.setattr(
        main.rag,
        "answer",
        lambda q, k=None: {
            "answer": "42",
            "sources": [{"filename": "a.md", "chunk_index": 0, "score": 0.9, "content": "x"}],
        },
    )
    r = client.post("/query", json={"question": "meaning?"}, headers={"X-API-Key": "secret"})
    assert r.status_code == 200
    assert r.json()["answer"] == "42"


def test_unsupported_upload_type(monkeypatch):
    monkeypatch.setattr(settings, "api_key", "")
    r = client.post("/documents", files={"file": ("x.exe", b"abc")})
    assert r.status_code == 400
