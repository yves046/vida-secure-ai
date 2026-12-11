import os
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

from dotenv import load_dotenv


CONFIG_DIR = Path(__file__).resolve().parents[2] / "config"
ENV_FILE = CONFIG_DIR / ".env"

load_dotenv(ENV_FILE)


@dataclass(frozen=True)
class Settings:
    cloud_url: str
    edge_token: str
    request_connect_timeout: int = 5
    request_read_timeout: int = 20
    heartbeat_interval: int = 30
    config_refresh_interval: int = 60


def get_settings() -> Settings:
    cloud_url = os.getenv(
        "VIDA_CLOUD_URL",
        "https://vida-secure-ai-3.onrender.com",
    ).strip().rstrip("/")

    edge_token = os.getenv("VIDA_EDGE_TOKEN", "").strip()

    parsed = urlparse(cloud_url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError("VIDA_CLOUD_URL est invalide.")

    if not edge_token:
        raise ValueError(
            "VIDA_EDGE_TOKEN absent. Configurez le token dans "
            "on-premise/config/.env."
        )

    return Settings(
        cloud_url=cloud_url,
        edge_token=edge_token,
        request_connect_timeout=int(
            os.getenv("VIDA_CONNECT_TIMEOUT", "5")
        ),
        request_read_timeout=int(
            os.getenv("VIDA_READ_TIMEOUT", "20")
        ),
        heartbeat_interval=int(
            os.getenv("VIDA_HEARTBEAT_INTERVAL", "30")
        ),
        config_refresh_interval=int(
            os.getenv("VIDA_CONFIG_REFRESH_INTERVAL", "60")
        ),
    )
