import json
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from models import Base, User, Camera, EdgeAgent, EdgeAgentCamera
from models import Incident, IncidentImage
from routers import edge


@pytest.fixture
def test_environment(tmp_path, monkeypatch):
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    tables = [
        User.__table__,
        Camera.__table__,
        EdgeAgent.__table__,
        EdgeAgentCamera.__table__,
        Incident.__table__,
        IncidentImage.__table__,
    ]
    Base.metadata.create_all(engine, tables=tables)

    TestingSession = sessionmaker(
        bind=engine,
        expire_on_commit=False,
    )

    db = TestingSession()

    user = User(
        email="test@example.com",
        password_hash="test-hash",
        role="client",
    )
    db.add(user)
    db.flush()

    camera1 = Camera(
        user_id=user.id,
        name="Caméra test 1",
        rtsp_url="rtsp://localhost/test1",
        site_name="Site test",
    )
    camera2 = Camera(
        user_id=user.id,
        name="Caméra test 2",
        rtsp_url="rtsp://localhost/test2",
        site_name="Site test",
    )
    db.add_all([camera1, camera2])
    db.flush()

    agent = EdgeAgent(
        user_id=user.id,
        name="Agent de test",
        token_hash="a" * 64,
        status="ACTIVE",
    )
    db.add(agent)
    db.flush()

    db.add_all([
        EdgeAgentCamera(
            agent_id=agent.id,
            camera_id=camera1.id,
            user_id=user.id,
        ),
        EdgeAgentCamera(
            agent_id=agent.id,
            camera_id=camera2.id,
            user_id=user.id,
        ),
    ])
    db.commit()

    agent_identity = SimpleNamespace(
        id=agent.id,
        user_id=user.id,
    )

    def override_db():
        session = TestingSession()
        try:
            yield session
        finally:
            session.close()

    app = FastAPI()
    app.include_router(edge.router)
    app.dependency_overrides[edge.get_db] = override_db
    app.dependency_overrides[edge.get_authenticated_agent] = (
        lambda: agent_identity
    )

    storage_root = tmp_path / "storage"
    storage_root.mkdir()

    def fake_storage_path(category, filename):
        return storage_root / category / filename

    monkeypatch.setattr(edge, "get_storage_path", fake_storage_path)

    client = TestClient(app)

    yield {
        "client": client,
        "session_factory": TestingSession,
        "camera1": camera1,
        "camera2": camera2,
        "storage_root": storage_root,
    }

    client.close()
    db.close()
    engine.dispose()


def send_incident(client, camera_id, event_id, image_bytes):
    metadata = {
        "camera_id": camera_id,
        "edge_event_id": event_id,
        "timestamp": 1796810000,
        "persons_count": 1,
        "zones_triggered": ["Entrée"],
        "best_confidence": 0.95,
    }

    return client.post(
        "/edge/incidents",
        data={"metadata": json.dumps(metadata)},
        files=[
            ("images", ("preuve.jpg", image_bytes, "image/jpeg"))
        ],
    )


def test_first_event_creates_incident_and_image(test_environment):
    env = test_environment
    valid_jpeg = b"\xff\xd8\xff\xe0test-image\xff\xd9"

    response = send_incident(
        env["client"],
        env["camera1"].id,
        "11111111-1111-4111-8111-111111111111",
        valid_jpeg,
    )

    assert response.status_code == 201, response.text
    assert response.json()["images_count"] == 1

    db = env["session_factory"]()
    try:
        assert db.query(Incident).count() == 1
        assert db.query(IncidentImage).count() == 1
    finally:
        db.close()

    files = list(
        (env["storage_root"] / "images").glob("vida_*.jpg")
    )
    assert len(files) == 1


def test_duplicate_event_does_not_create_second_incident_or_image(
    test_environment,
):
    env = test_environment
    event_id = "22222222-2222-4222-8222-222222222222"
    valid_jpeg = b"\xff\xd8\xff\xe0test-image\xff\xd9"

    first = send_incident(
        env["client"], env["camera1"].id, event_id, valid_jpeg
    )
    assert first.status_code == 201, first.text

    # Même UUID, mais preuve invalide : elle ne doit pas être relue.
    second = send_incident(
        env["client"], env["camera1"].id, event_id, b"invalid"
    )

    assert second.status_code == 201, second.text
    assert second.json()["database_id"] == first.json()["database_id"]
    assert second.json()["incident_id"] == first.json()["incident_id"]

    db = env["session_factory"]()
    try:
        assert db.query(Incident).count() == 1
        assert db.query(IncidentImage).count() == 1
    finally:
        db.close()

    files = list(
        (env["storage_root"] / "images").glob("vida_*.jpg")
    )
    assert len(files) == 1


def test_same_event_id_on_another_camera_is_rejected(test_environment):
    env = test_environment
    event_id = "33333333-3333-4333-8333-333333333333"
    valid_jpeg = b"\xff\xd8\xff\xe0test-image\xff\xd9"

    first = send_incident(
        env["client"], env["camera1"].id, event_id, valid_jpeg
    )
    assert first.status_code == 201, first.text

    second = send_incident(
        env["client"], env["camera2"].id, event_id, b"invalid"
    )

    assert second.status_code == 409, second.text

    db = env["session_factory"]()
    try:
        assert db.query(Incident).count() == 1
        assert db.query(IncidentImage).count() == 1
    finally:
        db.close()


def test_invalid_event_id_is_rejected(test_environment):
    response = send_incident(
        test_environment["client"],
        test_environment["camera1"].id,
        "not-a-uuid",
        b"\xff\xd8\xff\xe0test-image\xff\xd9",
    )

    assert response.status_code == 422
