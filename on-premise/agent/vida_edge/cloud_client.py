import json
import requests

from .config import Settings, get_settings


class CloudAPIError(RuntimeError):

    """Erreur de communication avec VIDA Cloud."""

    def __init__(self, message, status_code=None):
        super().__init__(message)
        self.status_code = status_code


class CloudClient:
    def __init__(self, settings=None, session=None):
        self.settings = settings or get_settings()
        self.session = session or requests.Session()

        self.session.headers.update({
            "Authorization": f"Bearer {self.settings.edge_token}",
            "Accept": "application/json",
            "Content-Type": "application/json",
            "User-Agent": "VIDA-EDGE/1.0",
        })

        self.timeout = (
            self.settings.request_connect_timeout,
            self.settings.request_read_timeout,
        )

    def _request(self, method, path, payload=None):
        url = f"{self.settings.cloud_url}{path}"

        try:
            response = self.session.request(
                method=method,
                url=url,
                json=payload,
                timeout=self.timeout,
            )
            response.raise_for_status()

            if not response.content:
                return {}

            try:
                return response.json()
            except ValueError as exc:
                raise CloudAPIError(
                    "VIDA Cloud a retourné une réponse JSON invalide."
                ) from exc

        except requests.RequestException as exc:
            status_code = getattr(
                getattr(exc, "response", None),
                "status_code",
                None,
            )
            if status_code is not None:
                raise CloudAPIError(
                    f"VIDA Cloud a répondu avec HTTP {status_code}.",
                    status_code=status_code,
                ) from exc

            raise CloudAPIError(
                "Connexion à VIDA Cloud impossible."
            ) from exc

    def get_config(self):
        data = self._request("GET", "/edge/config")

        if not isinstance(data, dict):
            raise CloudAPIError("Format de configuration invalide.")

        if not isinstance(data.get("cameras"), list):
            raise CloudAPIError(
                "La configuration Cloud ne contient pas de liste de caméras."
            )

        return data

    def heartbeat(self):
        return self._request("POST", "/edge/heartbeat")

    def update_camera_status(self, camera_id, status):
        if status not in ("ACTIVE", "OFFLINE"):
            raise ValueError("Statut caméra non autorisé.")

        if not isinstance(camera_id, int) or camera_id <= 0:
            raise ValueError("Identifiant de caméra invalide.")

        return self._request(
            "POST",
            f"/edge/cameras/{camera_id}/status",
            payload={"status": status},
        )

    def upload_incident(self, metadata, image_files):
        """
        Transmet un incident et ses images JPEG à VIDA Cloud.
        image_files : liste de tuples (filename, jpeg_bytes).
        """
        url = f"{self.settings.cloud_url}/edge/incidents"

        files = [
            (
                "images",
                (
                    filename,
                    image_bytes,
                    "image/jpeg",
                ),
            )
            for filename, image_bytes in image_files
        ]

        headers = {
            "Authorization": (
                f"Bearer {self.settings.edge_token}"
            ),
            "Accept": "application/json",
            "User-Agent": "VIDA-EDGE/1.0",
            "Content-Type": None,
        }

        try:
            response = self.session.post(
                url,
                data={"metadata": json.dumps(metadata)},
                files=files,
                headers=headers,
                timeout=self.timeout,
            )

            response.raise_for_status()
            return response.json()

        except requests.HTTPError as exc:
            status_code = getattr(
                getattr(exc, "response", None),
                "status_code",
                None,
            )
            raise CloudAPIError(
                f"VIDA Cloud a répondu avec HTTP {status_code}.",
                status_code=status_code,
            ) from exc

        except requests.RequestException as exc:
            raise CloudAPIError(
                "Connexion à VIDA Cloud impossible."
            ) from exc

        except ValueError as exc:
            raise CloudAPIError(
                "VIDA Cloud a retourné une réponse JSON invalide."
            ) from exc
