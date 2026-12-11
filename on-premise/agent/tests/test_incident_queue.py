import sys
import uuid
from pathlib import Path

import pytest

EDGE_DIR = Path(__file__).resolve().parents[1] / "vida_edge"
sys.path.insert(0, str(EDGE_DIR))

from incident_queue import PersistentIncidentQueue


@pytest.fixture
def queue(tmp_path):
    return PersistentIncidentQueue(tmp_path / "incidents.db")


def sample_incident():
    event_id = str(uuid.uuid4())
    metadata = {
        "edge_event_id": event_id,
        "camera_id": 1,
        "timestamp": 1796760000,
        "persons_count": 1,
    }
    images = [
        ("evidence_1.jpg", b"\xff\xd8\xffimage-test-1"),
        ("evidence_2.jpg", b"\xff\xd8\xffimage-test-2"),
    ]
    return event_id, metadata, images


def test_enqueue_and_retrieve_incident(queue):
    event_id, metadata, images = sample_incident()

    assert queue.enqueue(metadata, images) is True

    item = queue.get_next()

    assert item is not None
    assert item["edge_event_id"] == event_id
    assert item["metadata"] == metadata
    assert item["image_files"] == images
    assert item["attempts"] == 0


def test_duplicate_event_is_not_inserted(queue):
    _, metadata, images = sample_incident()

    assert queue.enqueue(metadata, images) is True
    assert queue.enqueue(metadata, images) is False
    assert queue.count_pending() == 1


def test_retry_preserves_event_id_and_images(queue):
    event_id, metadata, images = sample_incident()
    queue.enqueue(metadata, images)

    item = queue.get_next()
    assert item["edge_event_id"] == event_id

    assert queue.mark_retry(event_id, "Cloud indisponible", 0) is True

    retried = queue.get_next()
    assert retried["edge_event_id"] == event_id
    assert retried["metadata"]["edge_event_id"] == event_id
    assert retried["image_files"] == images
    assert retried["attempts"] == 1


def test_retry_respects_next_attempt_time(queue):
    event_id, metadata, images = sample_incident()
    queue.enqueue(metadata, images)
    queue.get_next()

    queue.mark_retry(event_id, "Erreur réseau", 60)

    assert queue.get_next(now=0) is None


def test_acknowledge_removes_incident_and_images(queue):
    event_id, metadata, images = sample_incident()
    queue.enqueue(metadata, images)
    queue.get_next()

    assert queue.acknowledge(event_id) is True
    assert queue.acknowledge(event_id) is False
    assert queue.count_pending() == 0
    assert queue.get_status(event_id) is None


def test_recover_inflight_after_restart(queue, tmp_path):
    event_id, metadata, images = sample_incident()
    queue.enqueue(metadata, images)
    queue.get_next()

    restarted_queue = PersistentIncidentQueue(tmp_path / "incidents.db")

    assert restarted_queue.recover_inflight() == 1

    recovered = restarted_queue.get_next()
    assert recovered is not None
    assert recovered["edge_event_id"] == event_id
    assert recovered["image_files"] == images


def test_invalid_event_id_is_rejected(queue):
    metadata = {"edge_event_id": "not-a-uuid"}

    with pytest.raises(ValueError):
        queue.enqueue(metadata, [("image.jpg", b"image")])


def test_empty_image_is_rejected(queue):
    _, metadata, _ = sample_incident()

    with pytest.raises(ValueError):
        queue.enqueue(metadata, [])


def test_database_persists_after_reopening(tmp_path):
    db_path = tmp_path / "incidents.db"
    event_id, metadata, images = sample_incident()

    first_queue = PersistentIncidentQueue(db_path)
    first_queue.enqueue(metadata, images)

    second_queue = PersistentIncidentQueue(db_path)
    item = second_queue.get_next()

    assert item["edge_event_id"] == event_id
    assert item["image_files"] == images
