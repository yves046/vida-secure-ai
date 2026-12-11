import uuid
import logging
import os
import queue
import signal
import threading
import time

from .config import get_settings
from .cloud_client import CloudClient, CloudAPIError
from .camera_manager import CameraManager
from .detector import DetectorManager
from .evidence_buffer import EvidenceBuffer

from pathlib import Path

from .incident_queue import PersistentIncidentQueue


logger = logging.getLogger("vida_edge")


class VidaEdgeRuntime:
    def __init__(
        self,
        cloud=None,
        camera_manager=None,
        detector_manager=None,
    ):
        self.settings = get_settings()
        self.cloud = cloud or CloudClient(self.settings)

        self.detectors = detector_manager or DetectorManager(
            model_path=os.getenv("VIDA_MODEL_PATH", "yolov8n.pt"),
            on_detection=self._on_detection,
        )

        self.camera_manager = camera_manager

        self._stop_lock = threading.Lock()
        self.stop_event = threading.Event()
        self._stopped = False
        self.config_lock = threading.RLock()
        self.camera_configs = {}
        self.evidence_buffer = EvidenceBuffer(
            retention_seconds=30,
            jpeg_quality=80,
        )
        self.frame_queues = {}
        self.frame_threads = []

       # File SQLite persistante des incidents à transmettre au Cloud.
        default_data_dir = Path(__file__).resolve().parents[2] / "data"
        data_dir = Path(
            os.getenv("VIDA_DATA_DIR", str(default_data_dir))
        ).expanduser()

        self.incident_queue = PersistentIncidentQueue(
            data_dir / "incidents.db"
        )

        recovered = self.incident_queue.recover_inflight()

        if recovered:
            logger.warning(
                "%s incident(s) récupéré(s) après un arrêt précédent.",
                recovered,
            )

        logger.info(
            "File persistante initialisée. Incidents en attente : %s",
            self.incident_queue.count_pending(),
        )

        self.incident_thread = None

        self.cloud_was_unavailable = False

    def _on_detection(self, detection):
        camera_id = detection["camera_id"]

        logger.warning(
            "INTRUSION CONFIRMÉE | Caméra %s | "
            "Personnes : %s | Zones : %s | Confiance : %.2f",
            camera_id,
            detection["confirmed_persons"],
            ", ".join(detection["zones_triggered"]),
            detection["best_confidence"],
        )

        if not detection.get("intrusion_confirmed"):
            return

        # Valider les données avant toute sauvegarde persistante.
        timestamp = detection.get("timestamp")
        persons_count = detection.get("confirmed_persons")
        zones = detection.get("zones_triggered")
        confidence = detection.get("best_confidence")

        if (
            not isinstance(camera_id, int)
            or isinstance(camera_id, bool)
            or camera_id <= 0
        ):
            logger.error("Incident rejeté : camera_id invalide.")
            return

        if (
            not isinstance(timestamp, (int, float))
            or isinstance(timestamp, bool)
        ):
            logger.error("Incident rejeté : timestamp invalide.")
            return

        if (
            not isinstance(persons_count, int)
            or isinstance(persons_count, bool)
            or not 1 <= persons_count <= 100
        ):
            logger.error("Incident rejeté : nombre de personnes invalide.")
            return

        if (
            not isinstance(zones, list)
            or not zones
            or len(zones) > 20
            or any(
                not isinstance(zone, str)
                or not zone.strip()
                or len(zone) > 120
                for zone in zones
            )
        ):
            logger.error("Incident rejeté : zones invalides.")
            return

        if (
            not isinstance(confidence, (int, float))
            or isinstance(confidence, bool)
            or not 0 <= confidence <= 1
        ):
            logger.error("Incident rejeté : confiance invalide.")
            return

        # Récupérer les preuves des 5 dernières secondes.
        now = time.monotonic()

        frames = self.evidence_buffer.get_encoded_frames(
            camera_id,
            now - 5.0,
            now,
        )

        if not frames:
            logger.error(
                "Aucune preuve image disponible pour la caméra %s.",
                camera_id,
            )
            return

        # Limiter l'envoi à 5 images réparties dans la période.
        if len(frames) > 5:
            indexes = [
                round(i * (len(frames) - 1) / 4)
                for i in range(5)
            ]
            frames = [frames[i] for i in indexes]

        image_files = [
            (
                f"vida_camera_{camera_id}_{index}.jpg",
                image_bytes,
            )
            for index, (_, image_bytes) in enumerate(frames, start=1)
        ]

        edge_event_id = str(uuid.uuid4())

        metadata = {
            "edge_event_id": edge_event_id,
            "camera_id": camera_id,
            "timestamp": timestamp,
            "persons_count": persons_count,
            "zones_triggered": zones,
            "best_confidence": confidence,
            "alert_level": "HIGH",
        }

        try:
            inserted = self.incident_queue.enqueue(
                metadata,
                image_files,
            )

            if inserted:
                logger.info(
                    "Incident sauvegardé durablement : %s | "
                    "Caméra %s | %s image(s).",
                    edge_event_id,
                    camera_id,
                    len(image_files),
                )
            else:
                logger.warning(
                    "Incident déjà présent dans la file : %s",
                    edge_event_id,
                )

            return True

        except Exception:
            logger.exception(
                "ÉCHEC CRITIQUE : impossible de sauvegarder "
                "l'incident de la caméra %s.",
                camera_id,
            )
            return False    

    def _incident_worker(self):
        """Transmet durablement les incidents à VIDA Cloud."""

        logger.info("Worker persistant de transmission démarré.")

        while not self.stop_event.is_set():

            try:
                incident = self.incident_queue.get_next()

            except Exception:
                logger.exception(
                    "Erreur de lecture de la file persistante."
                )
                self.stop_event.wait(2)
                continue

            if incident is None:
                self.stop_event.wait(1)
                continue

            event_id = incident["edge_event_id"]
            metadata = incident["metadata"]
            image_files = incident["image_files"]

            try:
                response = self.cloud.upload_incident(
                    metadata,
                    image_files,
                )

                if (
                    not isinstance(response, dict)
                    or not response.get("incident_id")
                    or not isinstance(response.get("database_id"), int)
                    or response.get("camera_id") != metadata.get("camera_id")
                ):
                    raise ValueError(
                        "Accusé de réception Cloud invalide ou incohérent."
                    )

                deleted = self.incident_queue.acknowledge(event_id)

                if not deleted:
                    raise RuntimeError(
                        "Accusé Cloud reçu, mais suppression locale impossible "
                        f"pour l'incident {event_id}."
                    )

                logger.info(
                    "Incident transmis et retiré de la file : %s",
                    event_id,
                )

            except Exception as exc:
                attempts = incident["attempts"] + 1

                status_code = (
                    exc.status_code
                    if isinstance(exc, CloudAPIError)
                    else None
                )

                if status_code in (401, 403):
                    delay = 300
                    logger.error(
                        "Erreur d'authentification Cloud pour "
                        "l'incident %s : HTTP %s. "
                        "Vérifier le jeton EDGE. "
                        "Nouvelle tentative dans %s secondes.",
                        event_id,
                        status_code,
                        delay,
                    )

                elif status_code in (400, 422):
                    delay = 3600
                    logger.error(
                        "Erreur de données Cloud pour l'incident %s : "
                        "HTTP %s. Incident conservé. "
                        "Nouvelle tentative dans %s secondes.",
                        event_id,
                        status_code,
                        delay,
                    )

                else:
                    delay = min(2 ** min(attempts, 8), 300)
                    logger.warning(
                        "Échec temporaire de transmission de l'incident "
                        "%s (tentative %s, HTTP %s). "
                        "Nouvelle tentative dans %s secondes.",
                        event_id,
                        attempts,
                        status_code,
                        delay,
                        exc_info=True,
                    )

                try:
                    updated = self.incident_queue.mark_retry(
                        event_id,
                        str(exc),
                        delay,
                    )

                    if not updated:
                        logger.error(
                            "Incident %s introuvable lors de "
                            "sa remise en attente.",
                            event_id,
                        )

                except Exception:
                    logger.exception(
                        "Impossible de replacer l'incident %s "
                        "dans la file persistante.",
                        event_id,
                    )

        logger.info("Worker persistant de transmission arrêté.")

    def _on_frame(self, camera_id, frame):
        try:
            self.evidence_buffer.add_frame(camera_id, frame)
        except Exception:
            logger.exception(
                "Erreur de stockage image caméra %s.",
                camera_id,
            )
        with self.config_lock:
            frame_queue = self.frame_queues.get(camera_id)

        if frame_queue is None:
            return

        try:
            frame_queue.put_nowait(frame)
        except queue.Full:
            try:
                frame_queue.get_nowait()
            except queue.Empty:
                pass

            try:
                frame_queue.put_nowait(frame)
            except queue.Full:
                pass

    def _frame_worker(self, camera_id, frame_queue):
        while not self.stop_event.is_set():
            try:
                frame = frame_queue.get(timeout=1)
            except queue.Empty:
                continue

            with self.config_lock:
                config = self.camera_configs.get(camera_id)

            if frame is None:
                return

            if not config or not config.get("ai_enabled", False):
                continue

            try:
                self.detectors.process_frame(
                    camera_id,
                    frame,
                    ai_enabled=True,
                )
            except Exception:
                logger.exception(
                    "Erreur de traitement YOLO caméra %s.",
                    camera_id,
                )

    def _apply_config(self, config_data, initial=False):
        if not isinstance(config_data, dict):
            raise ValueError("Configuration Cloud invalide.")

        if "cameras" not in config_data:
            raise ValueError("Clé cameras absente de la configuration Cloud.")

        cameras = config_data["cameras"]

        if not isinstance(cameras, list):
            raise ValueError("Liste des caméras invalide.")

        valid_cameras = {}
        seen_ids = set()

        for camera in cameras:
            if not isinstance(camera, dict):
                raise ValueError("Entrée caméra invalide.")

            camera_id = camera.get("id")

            if type(camera_id) is not int or camera_id <= 0:
                raise ValueError("Identifiant caméra invalide.")

            if camera_id in seen_ids:
                raise ValueError(
                    f"Identifiant caméra dupliqué : {camera_id}"
                )

            seen_ids.add(camera_id)

            is_enabled = camera.get("is_enabled", True)

            if not isinstance(is_enabled, bool):
                raise ValueError(
                    f"État is_enabled invalide pour la caméra {camera_id}."
                )

            if not is_enabled:
                continue

            rtsp_url = camera.get("rtsp_url")

            if not isinstance(rtsp_url, str) or not rtsp_url.strip():
                raise ValueError(
                    f"URL RTSP invalide pour la caméra {camera_id}."
                )

            zones = camera.get("zones", [])

            if not isinstance(zones, list):
                raise ValueError(
                    f"Zones invalides pour la caméra {camera_id}."
                )

            camera = dict(camera)
            camera["zones"] = zones
            valid_cameras[camera_id] = camera

        with self.config_lock:
            # Éliminer les références aux workers YOLO déjà terminés.
            self.frame_threads = [
                worker for worker in self.frame_threads
                if worker.is_alive()
            ]

            old_ids = set(self.camera_configs)
            new_ids = set(valid_cameras)
            removed_ids = old_ids - new_ids

            for camera_id in removed_ids:
                self.camera_configs.pop(camera_id, None)
                frame_queue = self.frame_queues.pop(camera_id, None)

                if frame_queue is not None:
                    try:
                        frame_queue.put_nowait(None)
                    except queue.Full:
                        try:
                            frame_queue.get_nowait()
                            frame_queue.put_nowait(None)
                        except queue.Empty:
                            pass

                self.detectors.remove_camera(camera_id)
                self.evidence_buffer.remove_camera(camera_id)

            for camera_id, camera in valid_cameras.items():
                self.camera_configs[camera_id] = camera

                if camera_id not in self.frame_queues:
                    frame_queue = queue.Queue(maxsize=1)
                    self.frame_queues[camera_id] = frame_queue

                    worker = threading.Thread(
                        target=self._frame_worker,
                        args=(camera_id, frame_queue),
                        name=f"vida-edge-yolo-{camera_id}",
                        daemon=True,
                    )
                    self.frame_threads.append(worker)
                    worker.start()

                self.detectors.add_camera(
                    camera_id,
                    camera["zones"],
                )

        if self.camera_manager is None:
            self.camera_manager = CameraManager(
                cloud_client=self.cloud,
                frame_callback=self._on_frame,
            )

        if initial:
            self.camera_manager.start(list(valid_cameras.values()))
        else:
            self.camera_manager.sync(list(valid_cameras.values()))

        logger.info(
            "Configuration appliquée : %s caméra(s) active(s), "
            "%s caméra(s) retirée(s).",
            len(valid_cameras),
            len(removed_ids),
        )

    def _refresh_config(self):
        try:
            config = self.cloud.get_config()
            self._apply_config(config)
            return True
        except (CloudAPIError, ValueError):
            logger.exception(
                "Impossible de récupérer/appliquer la configuration Cloud."
            )
            return False

    def run(self):
        logger.info("Démarrage de VIDA EDGE.")

        # Attend le Cloud sans empêcher un démarrage ultérieur.
        config_loaded = False

        while not self.stop_event.is_set() and not config_loaded:
            try:
                config = self.cloud.get_config()
                self._apply_config(config, initial=True)
                config_loaded = True
            except Exception:
                logger.exception(
                    "Configuration Cloud indisponible. "
                    "Nouvelle tentative dans 10 secondes."
                )
                self.stop_event.wait(10)

        if not config_loaded:
            return

        # Démarrer le worker indépendant de transmission des incidents.
        if (
            self.incident_thread is None
            or not self.incident_thread.is_alive()
        ):
            self.incident_thread = threading.Thread(
                target=self._incident_worker,
                name="vida-edge-incidents",
                daemon=True,
            )
            self.incident_thread.start()

            logger.info(
                "Worker de transmission des incidents démarré."
            )

        next_heartbeat = 0
        next_config_refresh = (
            time.monotonic() + self.settings.config_refresh_interval
        )

        while not self.stop_event.is_set():
            now = time.monotonic()

            if now >= next_heartbeat:
                try:
                    heartbeat_response = self.cloud.heartbeat()
                    logger.info("Heartbeat envoyé au Cloud.")

                    resync_required = (
                        isinstance(heartbeat_response, dict)
                        and heartbeat_response.get("resync_required") is True
                    )

                    if self.cloud_was_unavailable or resync_required:
                        if self.camera_manager is not None:
                            count = self.camera_manager.resync_statuses()
                            logger.info(
                                "Resynchronisation des statuts demandée pour %s caméra(s).",
                                count,
                            )

                        self.cloud_was_unavailable = False

                except CloudAPIError:
                    self.cloud_was_unavailable = True
                    logger.warning(
                        "Heartbeat impossible : Cloud temporairement indisponible."
                    )

                next_heartbeat = (
                    time.monotonic() + self.settings.heartbeat_interval
                )

            if now >= next_config_refresh:
                self._refresh_config()
                next_config_refresh = (
                    time.monotonic() + self.settings.config_refresh_interval
                )

            self.stop_event.wait(1)

    def stop(self):
        with self._stop_lock:
            if self._stopped:
                logger.info("VIDA EDGE est déjà arrêté.")
                return

            self._stopped = True

        logger.info("Arrêt de VIDA EDGE.")
        self.stop_event.set()

        if self.camera_manager is not None:
            self.camera_manager.stop_all()

        workers = list(self.frame_threads)

        for worker in workers:
            worker.join(timeout=3)

        alive_workers = [
            worker.name for worker in workers
            if worker.is_alive()
        ]

        self.frame_threads = [
            worker for worker in workers
            if worker.is_alive()
        ]
        
        # Attendre l'arrêt du worker de transmission des incidents.
        if self.incident_thread is not None:
            self.incident_thread.join(timeout=10)

            if self.incident_thread.is_alive():
                logger.error(
                    "Le worker de transmission des incidents "
                    "est toujours actif après 10 secondes."
                )
            else:
                logger.info(
                    "Worker de transmission des incidents arrêté."
                )

        self.evidence_buffer.clear()

        if alive_workers:
            logger.error(
                "Arrêt incomplet : %s worker(s) YOLO encore actif(s) : %s",
                len(alive_workers),
                ", ".join(alive_workers),
            )
        else:
            logger.info("Tous les workers YOLO sont arrêtés.")
            logger.info("VIDA EDGE arrêté.")


def main():
    logging.basicConfig(
        level=os.getenv("VIDA_LOG_LEVEL", "INFO").upper(),
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )

    runtime = VidaEdgeRuntime()

    def shutdown_handler(signum, frame):
        logger.info("Signal d'arrêt reçu.")
        runtime.stop()

    signal.signal(signal.SIGINT, shutdown_handler)
    signal.signal(signal.SIGTERM, shutdown_handler)

    try:
        runtime.run()
    finally:
        runtime.stop()


if __name__ == "__main__":
    main()
