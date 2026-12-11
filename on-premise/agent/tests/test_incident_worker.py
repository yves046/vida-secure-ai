import threading
import time
import uuid

from vida_edge.incident_queue import PersistentIncidentQueue
from vida_edge.main import VidaEdgeRuntime


class FakeCloud:
    def __init__(self, stop_event, response=None, error=None):
        self.stop_event = stop_event
        self.response = response
        self.error = error
        self.calls = []

    def upload_incident(self, metadata, image_files):
        self.calls.append((metadata, image_files))
        self.stop_event.set()

        if self.error:
            raise self.error

        return self.response


def build_runtime(tmp_path, cloud):

    runtime = VidaEdgeRuntime.__new__(VidaEdgeRuntime)

    runtime.stop_event = threading.Event()
    runtime._stop_lock = threading.Lock()
    runtime._stopped = False

    # Le faux client Cloud et le worker partagent le même événement.
    cloud.stop_event = runtime.stop_event

    runtime.incident_queue = PersistentIncidentQueue(
        tmp_path / "incidents.db"
    )

    runtime.cloud = cloud

    return runtime


def enqueue_sample(runtime):
    event_id = str(uuid.uuid4())

    metadata = {
        "edge_event_id": event_id,
        "camera_id": 1,
        "timestamp": 1796760000,
        "persons_count": 1,
        "incident_test": True,
    }

    images = [
        ("evidence.jpg", b"\xff\xd8\xffimage-test\xff\xd9")
    ]

    assert runtime.incident_queue.enqueue(metadata, images)

    return event_id, metadata, images


def test_worker_acknowledges_successful_upload(tmp_path):
    stop_event = threading.Event()

    cloud = FakeCloud(
        stop_event,
        response={
            "incident_id": "VIDA-TEST-001",
            "database_id": 123,
            "camera_id": 1,
            "images_count": 1,
        },
    )

    runtime = build_runtime(tmp_path, cloud)
    event_id, metadata, images = enqueue_sample(runtime)

    runtime._incident_worker()

    assert len(cloud.calls) == 1
    assert cloud.calls[0] == (metadata, images)
    assert runtime.incident_queue.get_status(event_id) is None
    assert runtime.incident_queue.count_pending() == 0


def test_worker_preserves_incident_after_network_error(tmp_path):
    stop_event = threading.Event()

    cloud = FakeCloud(
        stop_event,
        error=ConnectionError("Cloud indisponible"),
    )

    runtime = build_runtime(tmp_path, cloud)
    event_id, metadata, images = enqueue_sample(runtime)

    runtime._incident_worker()

    assert len(cloud.calls) == 1
    assert runtime.incident_queue.count_pending() == 1

    # Vérifier que l'incident reste récupérable avec le même UUID.
    item = runtime.incident_queue.get_next(
        now=time.time() + 10
    )

    assert item is not None
    assert item["edge_event_id"] == event_id
    assert item["metadata"] == metadata
    assert item["image_files"] == images
    assert item["attempts"] == 1


def test_worker_preserves_incident_after_invalid_ack(tmp_path):
    stop_event = threading.Event()

    cloud = FakeCloud(
        stop_event,
        response={
            "message": "Réponse incomplète",
        },
    )

    runtime = build_runtime(tmp_path, cloud)
    event_id, metadata, images = enqueue_sample(runtime)

    runtime._incident_worker()

    assert len(cloud.calls) == 1
    assert runtime.incident_queue.count_pending() == 1

    item = runtime.incident_queue.get_next(
        now=time.time() + 10
    )

    assert item is not None
    assert item["edge_event_id"] == event_id
    assert item["metadata"] == metadata
    assert item["image_files"] == images
    assert item["attempts"] == 1


def test_worker_recovered_incident_is_transmitted_after_restart(tmp_path):
    db_path = tmp_path / "incidents.db"

    first_queue = PersistentIncidentQueue(db_path)

    event_id = str(uuid.uuid4())
    metadata = {
        "edge_event_id": event_id,
        "camera_id": 1,
        "timestamp": 1796760000,
        "persons_count": 1,
    }
    images = [
        ("evidence.jpg", b"\xff\xd8\xffimage-test\xff\xd9")
    ]

    assert first_queue.enqueue(metadata, images)

    # Simuler un arrêt après réservation, avant transmission.
    assert first_queue.get_next() is not None

    # Simuler le redémarrage du processus.
    restarted_queue = PersistentIncidentQueue(db_path)
    assert restarted_queue.recover_inflight() == 1

    stop_event = threading.Event()
    cloud = FakeCloud(
        stop_event,
        response={
            "incident_id": "VIDA-TEST-002",
            "database_id": 124,
            "camera_id": 1,
            "images_count": 1,
        },
    )

    runtime = VidaEdgeRuntime.__new__(VidaEdgeRuntime)
    runtime.stop_event = stop_event
    runtime.incident_queue = restarted_queue
    runtime.cloud = cloud

    runtime._incident_worker()

    assert len(cloud.calls) == 1
    assert cloud.calls[0] == (metadata, images)
    assert restarted_queue.get_status(event_id) is None

def test_worker_preserves_incident_when_acknowledge_fails(
    tmp_path,
    monkeypatch,
):
    stop_event = threading.Event()

    cloud = FakeCloud(
        stop_event,
        response={
            "incident_id": "VIDA-TEST-003",
            "database_id": 125,
            "camera_id": 1,
            "images_count": 1,
        },
    )

    runtime = build_runtime(tmp_path, cloud)

    event_id, metadata, images = enqueue_sample(runtime)

    monkeypatch.setattr(
        runtime.incident_queue,
        "acknowledge",
        lambda event_id: False,
    )

    runtime._incident_worker()

    status = runtime.incident_queue.get_status(event_id)

    assert len(cloud.calls) == 1
    assert status is not None
    assert status["status"] == "pending"

    item = runtime.incident_queue.get_next(
        now=time.time() + 10
    )

    assert item is not None
    assert item["edge_event_id"] == event_id
    assert item["metadata"] == metadata
    assert item["image_files"] == images


def test_worker_keeps_incident_recoverable_when_retry_fails(
    tmp_path,
    monkeypatch,
):
    stop_event = threading.Event()

    cloud = FakeCloud(
        stop_event,
        error=ConnectionError("Cloud indisponible"),
    )

    runtime = build_runtime(tmp_path, cloud)

    event_id, metadata, images = enqueue_sample(runtime)

    def fail_mark_retry(*args, **kwargs):
        raise RuntimeError("SQLite indisponible")

    monkeypatch.setattr(
        runtime.incident_queue,
        "mark_retry",
        fail_mark_retry,
    )

    runtime._incident_worker()

    status = runtime.incident_queue.get_status(event_id)

    assert len(cloud.calls) == 1
    assert status is not None
    assert status["status"] == "inflight"

    recovered = runtime.incident_queue.recover_inflight()

    assert recovered == 1

    item = runtime.incident_queue.get_next()

    assert item is not None
    assert item["edge_event_id"] == event_id
    assert item["metadata"] == metadata
    assert item["image_files"] == images

def test_runtime_stop_is_idempotent():

    runtime = VidaEdgeRuntime.__new__(VidaEdgeRuntime)

    runtime.stop_event = threading.Event()
    runtime._stop_lock = threading.Lock()
    runtime._stopped = False
    runtime.camera_manager = None
    runtime.frame_threads = []
    runtime.incident_thread = None

    class FakeEvidenceBuffer:
        def __init__(self):
            self.clear_calls = 0

        def clear(self):
            self.clear_calls += 1

    runtime.evidence_buffer = FakeEvidenceBuffer()

    runtime.stop()
    runtime.stop()

    assert runtime.stop_event.is_set()
    assert runtime.evidence_buffer.clear_calls == 1

def test_worker_finishes_upload_after_stop_signal(tmp_path):

    upload_started = threading.Event()
    release_upload = threading.Event()

    class SlowCloud:
        def upload_incident(self, metadata, image_files):
            upload_started.set()

            if not release_upload.wait(timeout=5):
                raise TimeoutError("Transmission de test expirée")

            return {
                "incident_id": "VIDA-TEST-SLOW",
                "database_id": 126,
                "camera_id": 1,
                "images_count": 1,
            }

    runtime = VidaEdgeRuntime.__new__(VidaEdgeRuntime)
    runtime.stop_event = threading.Event()
    runtime.incident_queue = PersistentIncidentQueue(
        tmp_path / "incidents.db"
    )
    runtime.cloud = SlowCloud()

    event_id, metadata, images = enqueue_sample(runtime)

    worker = threading.Thread(
        target=runtime._incident_worker,
        daemon=True,
    )

    worker.start()

    assert upload_started.wait(timeout=2)

    runtime.stop_event.set()
    release_upload.set()

    worker.join(timeout=3)

    assert not worker.is_alive()
    assert runtime.incident_queue.get_status(event_id) is None

def test_incident_recovers_when_worker_outlives_shutdown(tmp_path):

    upload_started = threading.Event()
    release_upload = threading.Event()

    class SlowCloud:
        def upload_incident(self, metadata, image_files):
            upload_started.set()
            release_upload.wait(timeout=15)
            raise ConnectionError("Transmission interrompue")

    db_path = tmp_path / "incidents.db"

    runtime = VidaEdgeRuntime.__new__(VidaEdgeRuntime)
    runtime.stop_event = threading.Event()
    runtime.incident_queue = PersistentIncidentQueue(db_path)
    runtime.cloud = SlowCloud()

    event_id, metadata, images = enqueue_sample(runtime)

    worker = threading.Thread(
        target=runtime._incident_worker,
        daemon=True,
    )

    worker.start()

    assert upload_started.wait(timeout=2)

    runtime.stop_event.set()

    worker.join(timeout=0.2)

    assert worker.is_alive()
    assert runtime.incident_queue.get_status(event_id)["status"] == "inflight"

    release_upload.set()
    worker.join(timeout=3)

    restarted_queue = PersistentIncidentQueue(db_path)

    status = restarted_queue.get_status(event_id)

    assert status is not None
    assert status["status"] == "pending"

    recovered = restarted_queue.get_next(
        now=time.time() + 10
    )

    assert recovered is not None
    assert recovered["edge_event_id"] == event_id
    assert recovered["metadata"] == metadata
    assert recovered["image_files"] == images

    assert recovered is not None
    assert recovered["edge_event_id"] == event_id
    assert recovered["metadata"] == metadata
    assert recovered["image_files"] == images

import pytest

from vida_edge.cloud_client import CloudAPIError


@pytest.mark.parametrize(
    ("status_code", "expected_delay"),
    [
        (401, 300),
        (403, 300),
        (400, 3600),
        (422, 3600),
        (429, 2),
        (500, 2),
        (502, 2),
        (503, 2),
    ],
)
def test_worker_classifies_http_errors(
    tmp_path,
    monkeypatch,
    status_code,
    expected_delay,
):
    stop_event = threading.Event()
    cloud = FakeCloud(
        stop_event,
        error=CloudAPIError(
            f"HTTP {status_code}",
            status_code=status_code,
        ),
    )

    runtime = build_runtime(tmp_path, cloud)
    event_id, metadata, images = enqueue_sample(runtime)

    recorded = {}
    original_mark_retry = runtime.incident_queue.mark_retry

    def capture_retry(event_id_arg, error, delay):
        recorded["delay"] = delay
        return original_mark_retry(event_id_arg, error, delay)

    monkeypatch.setattr(
        runtime.incident_queue,
        "mark_retry",
        capture_retry,
    )

    runtime._incident_worker()

    assert len(cloud.calls) == 1
    assert recorded["delay"] == expected_delay

    status = runtime.incident_queue.get_status(event_id)
    assert status is not None
    assert status["status"] == "pending"
    assert status["attempts"] == 1

    item = runtime.incident_queue.get_next(
        now=time.time() + expected_delay + 1
    )
    assert item is not None
    assert item["edge_event_id"] == event_id
    assert item["metadata"] == metadata
    assert item["image_files"] == images