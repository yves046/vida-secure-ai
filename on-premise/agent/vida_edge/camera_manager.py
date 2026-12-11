import logging
import threading
import time

import cv2

logger = logging.getLogger("vida_edge.camera_manager")


class CameraManager:
    def __init__(
        self,
        cloud_client,
        retry_delay=5,
        failure_threshold=3,
        status_retry_interval=10,
        frame_callback=None,
    ):
        self.cloud = cloud_client
        self.retry_delay = retry_delay
        self.failure_threshold = failure_threshold
        self.status_retry_interval = status_retry_interval
        self.frame_callback = frame_callback

        self.stop_event = threading.Event()
        self.threads = {}
        self.camera_events = {}
        self.camera_configs = {}
        self.states = {}
        self.lock = threading.RLock()

    def _validate_cameras(self, cameras):
        if not isinstance(cameras, list):
            raise ValueError("La liste des caméras est invalide.")

        valid = {}

        for camera in cameras:
            if not isinstance(camera, dict):
                logger.warning("Configuration caméra ignorée : format invalide.")
                continue

            camera_id = camera.get("id")
            rtsp_url = camera.get("rtsp_url")

            if not isinstance(camera_id, int) or camera_id <= 0:
                logger.warning("Caméra ignorée : identifiant invalide.")
                continue

            if not camera.get("is_enabled", True):
                continue

            if not isinstance(rtsp_url, str) or not rtsp_url.strip():
                logger.warning("Caméra %s ignorée : URL RTSP absente.", camera_id)
                continue

            if camera_id in valid:
                raise ValueError(f"Identifiant caméra dupliqué : {camera_id}")

            valid[camera_id] = camera

        return valid

    def start(self, cameras):
        return self.sync(cameras)

    def sync(self, cameras):
        desired = self._validate_cameras(cameras)

        with self.lock:
            if self.stop_event.is_set():
                raise RuntimeError("Le gestionnaire de caméras est arrêté.")

            current_ids = set(self.threads)
            desired_ids = set(desired)
            to_stop = current_ids - desired_ids

            for camera_id in current_ids & desired_ids:
                old_url = self.camera_configs[camera_id].get("rtsp_url")
                new_url = desired[camera_id].get("rtsp_url")

                if old_url != new_url:
                    to_stop.add(camera_id)

        failed_stops = set()

        for camera_id in to_stop:
            if not self.stop_camera(camera_id):
                failed_stops.add(camera_id)
                logger.error(
                    "Caméra %s : synchronisation reportée, "
                    "ancien worker toujours actif.",
                    camera_id,
                )

        with self.lock:
            for camera_id, camera in desired.items():
                if camera_id in failed_stops:
                    # Conserver l'ancienne configuration.
                    continue

                if camera_id in self.threads:
                    self.camera_configs[camera_id] = camera
                    continue

                self._start_camera_locked(camera_id, camera)

        logger.info(
            "Synchronisation terminée : %s caméra(s) demandée(s), "
            "%s arrêt(s) reporté(s).",
            len(desired),
            len(failed_stops),
        )

    def _start_camera_locked(self, camera_id, camera):
        camera_event = threading.Event()

        self.camera_configs[camera_id] = camera
        self.camera_events[camera_id] = camera_event
        self.states[camera_id] = {
            "status": None,
            "reported_status": None,
            "last_status_attempt": 0,
        }

        thread = threading.Thread(
            target=self._camera_worker,
            args=(camera_id, camera["rtsp_url"], camera_event),
            name=f"vida-edge-camera-{camera_id}",
            daemon=True,
        )

        self.threads[camera_id] = thread
        thread.start()

        logger.info("Surveillance démarrée pour caméra %s.", camera_id)

    def stop_camera(self, camera_id, timeout=8):
        with self.lock:
            thread = self.threads.get(camera_id)
            camera_event = self.camera_events.get(camera_id)

            if thread is None:
                return True

            camera_event.set()

        thread.join(timeout=timeout)

        if thread.is_alive():
            logger.error(
                "Caméra %s : arrêt non confirmé. Redémarrage différé.",
                camera_id,
            )
            return False

        with self.lock:
            if self.threads.get(camera_id) is thread:
                self.threads.pop(camera_id, None)
                self.camera_events.pop(camera_id, None)
                self.camera_configs.pop(camera_id, None)
                self.states.pop(camera_id, None)

        logger.info("Worker caméra %s arrêté.", camera_id)
        return True

    def _report_status(self, camera_id, status):
        now = time.monotonic()

        with self.lock:
            state = self.states.get(camera_id)
            if state is None:
                return

            state["status"] = status

            if state["reported_status"] == status:
                return

            if now - state["last_status_attempt"] < self.status_retry_interval:
                return

            state["last_status_attempt"] = now

        try:
            self.cloud.update_camera_status(camera_id, status)

            with self.lock:
                state = self.states.get(camera_id)
                if state is not None:
                    state["reported_status"] = status

            logger.info(
                "Caméra %s : statut %s transmis au Cloud.",
                camera_id,
                status,
            )

        except Exception as exc:
            logger.warning(
                "Caméra %s : transmission du statut %s impossible (%s).",
                camera_id,
                status,
                type(exc).__name__,
            )

    def _open_stream(self, rtsp_url):
        params = [
            cv2.CAP_PROP_OPEN_TIMEOUT_MSEC, 5000,
            cv2.CAP_PROP_READ_TIMEOUT_MSEC, 5000,
        ]

        cap = cv2.VideoCapture()

        try:
            opened = cap.open(rtsp_url, cv2.CAP_FFMPEG, params)
        except (TypeError, cv2.error):
            cap.release()
            cap = cv2.VideoCapture(rtsp_url, cv2.CAP_FFMPEG)
            opened = cap.isOpened()

        if not opened or not cap.isOpened():
            cap.release()
            return None

        return cap

    def _camera_worker(self, camera_id, rtsp_url, camera_event):
        consecutive_failures = 0
        offline = False
        cap = None

        try:
            while not self.stop_event.is_set() and not camera_event.is_set():
                if cap is None:
                    try:
                        cap = self._open_stream(rtsp_url)
                    except Exception as exc:
                        logger.warning(
                            "Caméra %s : ouverture RTSP impossible (%s).",
                            camera_id,
                            type(exc).__name__,
                        )
                        cap = None

                    if cap is None:
                        if not offline:
                            offline = True
                        self._report_status(camera_id, "OFFLINE")

                        camera_event.wait(self.retry_delay)
                        continue

                try:
                    success, frame = cap.read()
                except Exception:
                    success, frame = False, None

                if not success or frame is None:
                    consecutive_failures += 1

                    if consecutive_failures >= self.failure_threshold:
                        cap.release()
                        cap = None
                        consecutive_failures = 0

                        if not offline:
                            offline = True
                            logger.warning(
                                "Caméra %s : flux interrompu.",
                                camera_id,
                            )
                        self._report_status(camera_id, "OFFLINE")

                        camera_event.wait(self.retry_delay)

                    continue

                consecutive_failures = 0

                if offline:
                    offline = False
                    logger.info("Caméra %s : flux rétabli.", camera_id)

                self._report_status(camera_id, "ACTIVE")

                if self.frame_callback is not None:
                    try:
                        self.frame_callback(camera_id, frame)
                    except Exception:
                        logger.exception(
                            "Erreur de transmission image caméra %s.",
                            camera_id,
                        )

        finally:
            if cap is not None:
                cap.release()

            logger.info("Caméra %s : worker arrêté.", camera_id)

    def resync_statuses(self):
        """Retransmet au Cloud les derniers états réellement observés."""
        now = time.monotonic()
        count = 0

        with self.lock:
            for state in self.states.values():
                if state.get("status") not in ("ACTIVE", "OFFLINE"):
                    continue

                state["reported_status"] = None
                state["last_status_attempt"] = (
                    now - self.status_retry_interval
                )
                count += 1

        logger.info(
            "Resynchronisation Cloud demandée pour %s caméra(s).",
            count,
        )
        return count

    def get_status(self):
        with self.lock:
            return {
                camera_id: dict(state)
                for camera_id, state in self.states.items()
            }

    def stop_all(self, timeout=8):
        self.stop_event.set()

        with self.lock:
            for event in self.camera_events.values():
                event.set()

            camera_ids = list(self.threads)

        for camera_id in camera_ids:
            self.stop_camera(camera_id, timeout=timeout)

        logger.info("Arrêt du gestionnaire de caméras terminé.")
