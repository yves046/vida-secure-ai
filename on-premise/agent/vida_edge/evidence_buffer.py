import threading
import time
from collections import defaultdict, deque

import cv2


class EvidenceBuffer:
    def __init__(
        self,
        retention_seconds=30,
        jpeg_quality=80,
    ):
        if retention_seconds <= 0:
            raise ValueError("La durée de conservation doit être positive.")

        if not 1 <= jpeg_quality <= 100:
            raise ValueError("La qualité JPEG doit être comprise entre 1 et 100.")

        self.retention_seconds = retention_seconds
        self.jpeg_quality = jpeg_quality
        self.frames = defaultdict(deque)
        self.lock = threading.RLock()

    def add_frame(self, camera_id, frame, timestamp=None):
        if frame is None:
            return False

        timestamp = (
            time.monotonic() if timestamp is None else timestamp
        )

        success, encoded = cv2.imencode(
            ".jpg",
            frame,
            [cv2.IMWRITE_JPEG_QUALITY, self.jpeg_quality],
        )

        if not success:
            return False

        with self.lock:
            buffer = self.frames[camera_id]
            buffer.append((timestamp, encoded.tobytes()))

            cutoff = timestamp - self.retention_seconds

            while buffer and buffer[0][0] < cutoff:
                buffer.popleft()

        return True

    def get_frames(self, camera_id, start_time, end_time):
        with self.lock:
            buffer = list(self.frames.get(camera_id, ()))

        selected = [
            (timestamp, data)
            for timestamp, data in buffer
            if start_time <= timestamp <= end_time
        ]

        result = []

        for timestamp, data in selected:
            frame = cv2.imdecode(
                __import__("numpy").frombuffer(
                    data,
                    dtype=__import__("numpy").uint8,
                ),
                cv2.IMREAD_COLOR,
            )

            if frame is not None:
                result.append((timestamp, frame))

        return result

    def get_encoded_frames(self, camera_id, start_time, end_time):
        """
        Retourne les images JPEG originales d'une caméra
        comprises dans l'intervalle demandé.
        """
        with self.lock:
            buffer = list(self.frames.get(camera_id, ()))

        return [
            (timestamp, data)
            for timestamp, data in buffer
            if start_time <= timestamp <= end_time
        ]

    def remove_camera(self, camera_id):
        with self.lock:
            self.frames.pop(camera_id, None)

    def clear(self):
        with self.lock:
            self.frames.clear()
