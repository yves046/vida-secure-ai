from contextlib import closing
import json
import sqlite3
import time
import uuid
from pathlib import Path
from typing import Any


class PersistentIncidentQueue:
    """File d'attente SQLite durable pour les incidents VIDA EDGE."""

    def __init__(self, db_path: str | Path):
        self.db_path = Path(db_path).expanduser().resolve()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self):
        connection = sqlite3.connect(
            str(self.db_path),
            timeout=10,
            isolation_level=None,
        )
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA busy_timeout = 10000")
        return connection

    def _initialize(self):
        with closing(self._connect()) as connection:
            connection.execute("PRAGMA journal_mode = WAL")
            connection.executescript("""
                CREATE TABLE IF NOT EXISTS incident_queue (
                    edge_event_id TEXT PRIMARY KEY,
                    metadata_json TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'pending'
                        CHECK(status IN ('pending', 'inflight')),
                    attempts INTEGER NOT NULL DEFAULT 0,
                    next_attempt_at REAL NOT NULL,
                    created_at REAL NOT NULL,
                    last_error TEXT
                );

                CREATE TABLE IF NOT EXISTS incident_queue_images (
                    edge_event_id TEXT NOT NULL,
                    position INTEGER NOT NULL,
                    filename TEXT NOT NULL,
                    content BLOB NOT NULL,
                    PRIMARY KEY (edge_event_id, position),
                    FOREIGN KEY (edge_event_id)
                        REFERENCES incident_queue(edge_event_id)
                        ON DELETE CASCADE
                );

                CREATE INDEX IF NOT EXISTS idx_incident_queue_due
                ON incident_queue(status, next_attempt_at, created_at);
            """)

    @staticmethod
    def _validate_event_id(value: Any) -> str:
        if not isinstance(value, str):
            raise ValueError("edge_event_id doit être une chaîne UUID.")
        try:
            return str(uuid.UUID(value))
        except (ValueError, AttributeError) as exc:
            raise ValueError("edge_event_id doit être un UUID valide.") from exc

    def enqueue(self, metadata: dict, image_files: list[tuple[str, bytes]]) -> bool:
        """
        Enregistre un incident et ses images atomiquement.
        Retourne False si cet identifiant existe déjà.
        """
        if not isinstance(metadata, dict):
            raise ValueError("metadata doit être un dictionnaire.")

        event_id = self._validate_event_id(metadata.get("edge_event_id"))

        if not isinstance(image_files, list) or not 1 <= len(image_files) <= 5:
            raise ValueError("Un incident doit contenir entre 1 et 5 images.")

        validated_images = []
        for item in image_files:
            if not isinstance(item, (tuple, list)) or len(item) != 2:
                raise ValueError("Chaque image doit être un tuple (filename, bytes).")
            filename, content = item
            if not isinstance(filename, str) or not filename:
                raise ValueError("Nom de fichier image invalide.")
            if not isinstance(content, bytes) or not content:
                raise ValueError("Contenu image invalide.")
            validated_images.append((filename, content))

        metadata_json = json.dumps(metadata, ensure_ascii=False)
        now = time.time()

        connection = self._connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            cursor = connection.execute(
                """
                INSERT OR IGNORE INTO incident_queue
                (edge_event_id, metadata_json, status, attempts,
                 next_attempt_at, created_at)
                VALUES (?, ?, 'pending', 0, ?, ?)
                """,
                (event_id, metadata_json, now, now),
            )

            if cursor.rowcount == 0:
                connection.commit()
                return False

            connection.executemany(
                """
                INSERT INTO incident_queue_images
                (edge_event_id, position, filename, content)
                VALUES (?, ?, ?, ?)
                """,
                [
                    (event_id, index, filename, content)
                    for index, (filename, content) in enumerate(validated_images)
                ],
            )
            connection.commit()
            return True
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def get_next(self, now: float | None = None) -> dict | None:
        """Réserve le prochain incident dont la prochaine tentative est échue."""
        current_time = time.time() if now is None else now
        connection = self._connect()

        try:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                """
                SELECT edge_event_id, metadata_json, attempts
                FROM incident_queue
                WHERE status = 'pending' AND next_attempt_at <= ?
                ORDER BY created_at ASC
                LIMIT 1
                """,
                (current_time,),
            ).fetchone()

            if row is None:
                connection.commit()
                return None

            connection.execute(
                "UPDATE incident_queue SET status = 'inflight' WHERE edge_event_id = ?",
                (row["edge_event_id"],),
            )

            images = connection.execute(
                """
                SELECT filename, content
                FROM incident_queue_images
                WHERE edge_event_id = ?
                ORDER BY position ASC
                """,
                (row["edge_event_id"],),
            ).fetchall()

            connection.commit()

            return {
                "edge_event_id": row["edge_event_id"],
                "metadata": json.loads(row["metadata_json"]),
                "image_files": [
                    (image["filename"], bytes(image["content"]))
                    for image in images
                ],
                "attempts": row["attempts"],
            }
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def mark_retry(
        self,
        edge_event_id: str,
        error: str,
        delay_seconds: float,
    ) -> bool:
        """Replace un incident en attente après un échec réseau."""
        event_id = self._validate_event_id(edge_event_id)
        if delay_seconds < 0:
            raise ValueError("delay_seconds ne peut pas être négatif.")

        with closing(self._connect()) as connection:
            cursor = connection.execute(
                """
                UPDATE incident_queue
                SET status = 'pending',
                    attempts = attempts + 1,
                    next_attempt_at = ?,
                    last_error = ?
                WHERE edge_event_id = ?
                """,
                (
                    time.time() + delay_seconds,
                    str(error)[:2000],
                    event_id,
                ),
            )
            return cursor.rowcount == 1

    def acknowledge(self, edge_event_id: str) -> bool:
        """Supprime l'incident et ses images après ACK confirmé du Cloud."""
        event_id = self._validate_event_id(edge_event_id)
        with closing(self._connect()) as connection:
            cursor = connection.execute(
                "DELETE FROM incident_queue WHERE edge_event_id = ?",
                (event_id,),
            )
            return cursor.rowcount == 1

    def recover_inflight(self) -> int:
        """Rend à nouveau disponibles les incidents interrompus par un arrêt."""
        with closing(self._connect()) as connection:
            cursor = connection.execute(
                """
                UPDATE incident_queue
                SET status = 'pending', next_attempt_at = ?
                WHERE status = 'inflight'
                """,
                (time.time(),),
            )
            return cursor.rowcount

    def count_pending(self) -> int:
        with closing(self._connect()) as connection:
            row = connection.execute(
                "SELECT COUNT(*) AS total FROM incident_queue"
            ).fetchone()
            return row["total"]

    def get_status(self, edge_event_id: str) -> dict | None:
        event_id = self._validate_event_id(edge_event_id)
        with closing(self._connect()) as connection:
            row = connection.execute(
                """
                SELECT edge_event_id, status, attempts,
                       next_attempt_at, created_at, last_error
                FROM incident_queue
                WHERE edge_event_id = ?
                """,
                (event_id,),
            ).fetchone()
            return dict(row) if row else None
