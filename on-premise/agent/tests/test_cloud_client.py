import json

import pytest
import requests

from vida_edge.cloud_client import CloudClient, CloudAPIError
from vida_edge.config import Settings


class FakeResponse:
    def __init__(self, status_code=200, payload=None, content=b"{}"):
        self.status_code = status_code
        self.payload = payload
        self.content = content

    def raise_for_status(self):
        if self.status_code >= 400:
            error = requests.HTTPError(
                f"HTTP {self.status_code}"
            )
            error.response = self
            raise error

    def json(self):
        if self.payload is None:
            raise ValueError("JSON invalide")
        return self.payload


class FakeSession:
    def __init__(self, response=None, error=None):
        self.headers = {}
        self.response = response or FakeResponse(
            payload={"incident_id": "VIDA-001"}
        )
        self.error = error
        self.calls = []

    def request(self, **kwargs):
        self.calls.append(kwargs)
        if self.error:
            raise self.error
        return self.response

    def post(self, *args, **kwargs):
        self.calls.append((args, kwargs))
        if self.error:
            raise self.error
        return self.response


@pytest.fixture
def settings():
    return Settings(
        cloud_url="https://cloud.test",
        edge_token="test-token",
        request_connect_timeout=5,
        request_read_timeout=20,
    )


def test_upload_incident_sends_multipart(settings):
    session = FakeSession()
    client = CloudClient(settings, session)

    metadata = {"camera_id": 1, "edge_event_id": "test-event"}
    images = [("evidence.jpg", b"\xff\xd8\xffimage\xff\xd9")]

    result = client.upload_incident(metadata, images)

    assert result == {"incident_id": "VIDA-001"}
    args, kwargs = session.calls[0]

    assert args[0] == "https://cloud.test/edge/incidents"
    assert kwargs["data"]["metadata"] == json.dumps(metadata)
    assert kwargs["files"][0][0] == "images"
    assert kwargs["timeout"] == (5, 20)
    assert kwargs["headers"]["Content-Type"] is None


@pytest.mark.parametrize("status_code", [401, 403, 429, 500, 502, 503])
def test_upload_incident_http_error(settings, status_code):
    session = FakeSession(
        response=FakeResponse(status_code=status_code)
    )
    client = CloudClient(settings, session)

    with pytest.raises(CloudAPIError) as exc:
        client.upload_incident(
            {"camera_id": 1},
            [("evidence.jpg", b"image")],
        )

    assert exc.value.status_code == status_code


def test_upload_incident_network_error(settings):
    session = FakeSession(
        error=requests.ConnectionError("Network unavailable")
    )
    client = CloudClient(settings, session)

    with pytest.raises(CloudAPIError):
        client.upload_incident(
            {"camera_id": 1},
            [("evidence.jpg", b"image")],
        )


def test_upload_incident_invalid_json(settings):
    session = FakeSession(
        response=FakeResponse(
            payload=None,
            content=b"not-json",
        )
    )
    client = CloudClient(settings, session)

    with pytest.raises(
        CloudAPIError,
        match="JSON invalide",
    ) as exc:
        client.upload_incident(
            {"camera_id": 1},
            [("evidence.jpg", b"image")],
        )

    assert exc.value.status_code is None


def test_client_uses_configured_timeouts(settings):
    session = FakeSession()
    client = CloudClient(settings, session)

    assert client.timeout == (5, 20)

@pytest.mark.parametrize("status_code", [401, 503])
def test_request_http_error_preserves_status_code(settings, status_code):
    session = FakeSession(
        response=FakeResponse(status_code=status_code)
    )
    client = CloudClient(settings, session)

    with pytest.raises(CloudAPIError) as exc:
        client._request("GET", "/edge/config")

    assert exc.value.status_code == status_code