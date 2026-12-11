import logging
import math
import threading
import time

import cv2
import numpy as np


logger = logging.getLogger("vida_edge.detector")


def zone_to_points(zone, frame_width, frame_height):
    """Convertit les zones normalisées ou pixel en polygones OpenCV."""
    if not isinstance(zone, dict) or frame_width <= 0 or frame_height <= 0:
        return []

    try:
        if zone.get("type") == "rectangle":
            x = float(zone["x"])
            y = float(zone["y"])
            width = float(zone["width"])
            height = float(zone["height"])

            values = [x, y, width, height]
            if not all(math.isfinite(v) for v in values):
                return []
            if width <= 0 or height <= 0:
                return []

            return [
                [round(x * frame_width), round(y * frame_height)],
                [round((x + width) * frame_width), round(y * frame_height)],
                [round((x + width) * frame_width), round((y + height) * frame_height)],
                [round(x * frame_width), round((y + height) * frame_height)],
            ]

        points = zone.get("points", [])
        if not isinstance(points, list) or len(points) < 3:
            return []

        converted = []
        for point in points:
            if not isinstance(point, (list, tuple)) or len(point) < 2:
                return []

            x, y = float(point[0]), float(point[1])
            if not math.isfinite(x) or not math.isfinite(y):
                return []

            if zone.get("coordinate_system") == "normalized":
                x *= frame_width
                y *= frame_height

            converted.append([round(x), round(y)])

        return converted

    except (KeyError, TypeError, ValueError, OverflowError):
        return []


class CameraDetector:
    def __init__(
        self,
        camera_id,
        zones=None,
        model_path="yolov8n.pt",
        model=None,
        confidence=0.60,
        cooldown=30,
        on_detection=None,
    ):
        self.camera_id = camera_id
        self.zones = zones if isinstance(zones, list) else []
        self.confidence = confidence
        self.cooldown = cooldown
        self.on_detection = on_detection
        self.last_alert_at = None

        # Suivi temporel des personnes dans les zones interdites.
        self.tracked_persons = {}
        self.tracking_lock = threading.Lock()

        self.MIN_PRESENCE = 2.0
        self.ZONE_EXIT_TOLERANCE = 1.0

        self.lock = threading.Lock()

        if model is None:
            from ultralytics import YOLO
            model = YOLO(model_path)

        self.model = model

    def update_zones(self, zones):
        if not isinstance(zones, list):
            raise ValueError("La configuration des zones doit être une liste.")
        with self.lock:
            self.zones = zones



    def process_frame(self, frame, ai_enabled=True):
        if not ai_enabled:
            with self.tracking_lock:
                self.tracked_persons.clear()

            return {
                "camera_id": self.camera_id,
                "detected": False,
                "persons": 0,
                "confirmed_persons": 0,
                "intrusion_confirmed": False,
                "boxes": [],
                "zones_triggered": [],
            }

        if frame is None or not hasattr(frame, "shape") or len(frame.shape) < 2:
            raise ValueError("Image caméra invalide.")

        height, width = frame.shape[:2]
        small_frame = cv2.resize(frame, (640, 360))

        results = self.model.track(
            small_frame,
            persist=True,
            verbose=False,
            classes=[0],
            conf=self.confidence,
            imgsz=416,
            stream=False,
        )

        with self.lock:
            zones = list(self.zones)

        boxes = []
        best_confidence = 0.0

        scale_x = width / 640
        scale_y = height / 360

        for result in results:
            if result.boxes is None:
                continue

            for box in result.boxes:
                class_id = int(box.cls[0])
                confidence = float(box.conf[0])

                if class_id != 0 or confidence < self.confidence:
                    continue

                x1, y1, x2, y2 = map(int, box.xyxy[0])

                x1 = int(x1 * scale_x)
                y1 = int(y1 * scale_y)
                x2 = int(x2 * scale_x)
                y2 = int(y2 * scale_y)

                person_box = {
                    "track_id": (
                        int(box.id[0]) if box.id is not None else None
                    ),
                    "x1": x1,
                    "y1": y1,
                    "x2": x2,
                    "y2": y2,
                    "confidence": confidence,
                    "inside_zone": False,
                    "zone_name": None,
                    "zone_duration": 0.0,
                    "intrusion_confirmed": False,
                }

                # Point inférieur central de la personne.
                center_x = int((x1 + x2) / 2)
                bottom_y = int(y2)

                for zone in zones:
                    points = zone_to_points(zone, width, height)

                    if len(points) < 3:
                        continue

                    polygon = np.array(points, dtype=np.int32)

                    inside = cv2.pointPolygonTest(
                        polygon,
                        (center_x, bottom_y),
                        False,
                    )

                    if inside >= 0:
                        person_box["inside_zone"] = True
                        person_box["zone_name"] = zone.get(
                            "name", "Zone interdite"
                        )
                        break

                boxes.append(person_box)
                best_confidence = max(best_confidence, confidence)

        now = time.monotonic()
        confirmed_intruders = []

        with self.tracking_lock:

            # Actualisation du suivi des personnes détectées.
            for person in boxes:
                track_id = person["track_id"]

                # Sans identifiant de suivi, impossible de confirmer
                # une durée de présence de manière fiable.
                if track_id is None:
                    continue

                tracked = self.tracked_persons.get(track_id)

                if person["inside_zone"]:
                    current_zone = person["zone_name"]

                    # Première apparition ou changement de zone.
                    if (
                        tracked is None
                        or tracked["zone_name"] != current_zone
                        or (
                            tracked["outside_zone_since"] is not None
                            and now - tracked["outside_zone_since"]
                            > self.ZONE_EXIT_TOLERANCE
                        )
                    ):
                        tracked = {
                            "zone_name": current_zone,
                            "zone_entered_at": now,
                            "last_seen": now,
                            "outside_zone_since": None,
                        }

                        self.tracked_persons[track_id] = tracked

                    else:
                        tracked["last_seen"] = now
                        tracked["outside_zone_since"] = None

                    duration = now - tracked["zone_entered_at"]

                    person["zone_duration"] = duration
                    person["intrusion_confirmed"] = (
                        duration >= self.MIN_PRESENCE
                    )

                    if person["intrusion_confirmed"]:
                        confirmed_intruders.append(person)

                elif tracked is not None:
                    # La personne est toujours suivie, mais hors de la zone.
                    tracked["last_seen"] = now

                    if tracked["outside_zone_since"] is None:
                        tracked["outside_zone_since"] = now

                    if (
                        now - tracked["outside_zone_since"]
                        > self.ZONE_EXIT_TOLERANCE
                    ):
                        self.tracked_persons.pop(track_id, None)

            # Nettoyage des personnes qui ne sont plus suivies.
            for track_id, tracked in list(self.tracked_persons.items()):
                if (
                    now - tracked["last_seen"]
                    > self.ZONE_EXIT_TOLERANCE
                ):
                    self.tracked_persons.pop(track_id, None)

        intruders = [
            person for person in boxes
            if person["inside_zone"]
        ]

        confirmed_zones = list({
            person["zone_name"]
            for person in confirmed_intruders
        })

        detection = {
            "camera_id": self.camera_id,
            "timestamp": time.time(),
            "detected": bool(intruders),
            "persons": len(intruders),
            "confirmed_persons": len(confirmed_intruders),
            "intrusion_confirmed": bool(confirmed_intruders),
            "best_confidence": best_confidence,
            "boxes": boxes,
            "confirmed_boxes": confirmed_intruders,
            "zones_triggered": confirmed_zones,
        }

        # Déclenchement uniquement après confirmation temporelle.
        if confirmed_intruders and self.on_detection is not None:
            with self.tracking_lock:
                should_alert = (
                    self.last_alert_at is None
                    or time.monotonic() - self.last_alert_at >= self.cooldown
                )

            if should_alert:
                try:
                    callback_result = self.on_detection(detection)

                    # False signifie que la sauvegarde a échoué.
                    # None reste accepté pour les anciens callbacks.
                    if callback_result is not False:
                        with self.tracking_lock:
                            self.last_alert_at = time.monotonic()

                except Exception:
                    logger.exception(
                        "Erreur du callback de détection caméra %s.",
                        self.camera_id,
                    )
        return detection    


class DetectorManager:
    def __init__(
        self,
        model_path="yolov8n.pt",
        on_detection=None,
        model_factory=None,
    ):
        self.model_path = model_path
        self.on_detection = on_detection
        self.model_factory = model_factory
        self.detectors = {}
        self.lock = threading.Lock()

    def add_camera(self, camera_id, zones=None):
        with self.lock:
            if camera_id in self.detectors:
                self.detectors[camera_id].update_zones(zones or [])
                return self.detectors[camera_id]

            model = (
                self.model_factory()
                if self.model_factory is not None
                else None
            )

            detector = CameraDetector(
                camera_id=camera_id,
                zones=zones or [],
                model_path=self.model_path,
                model=model,
                on_detection=self.on_detection,
            )

            self.detectors[camera_id] = detector
            return detector

    def process_frame(self, camera_id, frame, ai_enabled=True):
        with self.lock:
            detector = self.detectors.get(camera_id)

        if detector is None:
            raise KeyError(
                f"Aucun détecteur configuré pour la caméra {camera_id}."
            )

        return detector.process_frame(frame, ai_enabled=ai_enabled)

    def remove_camera(self, camera_id):
        with self.lock:
            self.detectors.pop(camera_id, None)
