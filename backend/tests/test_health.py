from fastapi.testclient import TestClient  # load TestClient from a fake client for testing the server

from app.main import app  # load app from our own "main" file


def test_health() -> None:  # test: health
    assert TestClient(app).get("/health").json() == {"status": "ok"}  # check that TestClient(app).get("/health").json() equals {"status": "ok"}
