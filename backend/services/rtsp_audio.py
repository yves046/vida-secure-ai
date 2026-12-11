import logging
import shutil
import subprocess
import threading
import time

from collections import deque
from dataclasses import dataclass


logger = logging.getLogger("VIDA.RTSP_AUDIO")

SAMPLE_RATE = 8000
CHANNELS = 1
SAMPLE_WIDTH = 2
CHUNK_SECONDS = 0.25
MAX_BUFFER_SECONDS = 20


@dataclass(frozen=True)
class AudioChunk:
    start_monotonic: float
    end_monotonic: float
    pcm_s16le: bytes


class RTSPAudioBuffer:

    def __init__(
        self,
        rtsp_url,
        enabled_check,
        camera_id=None,
        max_seconds=MAX_BUFFER_SECONDS,
    ):
        self.rtsp_url = rtsp_url
        self.enabled_check = enabled_check
        self.camera_id = camera_id
        self.max_seconds = max_seconds

        self.chunks = deque()
        self.lock = threading.Lock()

        self._stop_event = threading.Event()
        self._process_lock = threading.Lock()
        self._process = None
        self._thread = None

        self.chunk_bytes = int(
            SAMPLE_RATE * CHANNELS * SAMPLE_WIDTH * CHUNK_SECONDS
        )

    def start(self):
        if self._thread and self._thread.is_alive():
            return False

        self._stop_event.clear()

        self._thread = threading.Thread(
            target=self._run,
            name=f"vida-audio-{self.camera_id}",
            daemon=True,
        )

        self._thread.start()

        logger.info(
            "Capture audio préparée pour caméra %s",
            self.camera_id,
        )

        return True

    def snapshot(self):
        with self.lock:
            return list(self.chunks)

    def clear(self):
        with self.lock:
            self.chunks.clear()

    def stop(self):
        self._stop_event.set()
        self._terminate_process()

        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=3)

        self.clear()

        logger.info(
            "Capture audio arrêtée pour caméra %s",
            self.camera_id,
        )

    def _get_process(self):
        with self._process_lock:
            return self._process

    def _terminate_process(self):
        with self._process_lock:
            process = self._process
            self._process = None

        if process is None:
            return

        try:
            if process.poll() is None:
                process.terminate()

                try:
                    process.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=2)

        except Exception:
            logger.exception(
                "Erreur arrêt FFmpeg caméra %s",
                self.camera_id,
            )

        finally:
            if process.stdout:
                try:
                    process.stdout.close()
                except Exception:
                    pass

    def _start_process(self, ffmpeg):
        command = [
            ffmpeg,
            "-hide_banner",
            "-loglevel", "error",
            "-nostdin",
            "-rtsp_transport", "tcp",
            "-timeout", "5000000",
            "-i", self.rtsp_url,
            "-map", "0:a:0",
            "-vn",
            "-acodec", "pcm_s16le",
            "-ar", str(SAMPLE_RATE),
            "-ac", str(CHANNELS),
            "-f", "s16le",
            "pipe:1",
        ]

        process = subprocess.Popen(
            command,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            bufsize=0,
        )

        with self._process_lock:
            if self._stop_event.is_set():
                process.terminate()
                return False

            self._process = process

        logger.info(
            "Flux audio FFmpeg démarré pour caméra %s",
            self.camera_id,
        )

        return True

    def _run(self):
        ffmpeg = shutil.which("ffmpeg")

        if not ffmpeg:
            logger.error("FFmpeg introuvable.")
            return

        was_enabled = False

        try:
            while not self._stop_event.is_set():

                try:
                    enabled = bool(self.enabled_check())
                except Exception:
                    logger.exception(
                        "Lecture état surveillance impossible caméra %s",
                        self.camera_id,
                    )
                    enabled = False

                if not enabled:
                    if was_enabled or self._get_process() is not None:
                        self._terminate_process()
                        self.clear()

                        logger.info(
                            "Surveillance suspendue : buffer audio vidé "
                            "pour caméra %s",
                            self.camera_id,
                        )

                    was_enabled = False
                    self._stop_event.wait(0.2)
                    continue

                was_enabled = True

                if self._get_process() is None:
                    try:
                        self._start_process(ffmpeg)
                    except Exception:
                        logger.exception(
                            "Démarrage FFmpeg impossible caméra %s",
                            self.camera_id,
                        )
                        self._stop_event.wait(2)
                        continue

                process = self._get_process()

                if process is None or process.stdout is None:
                    self._stop_event.wait(0.2)
                    continue

                try:
                    data = process.stdout.read(self.chunk_bytes)
                except (ValueError, OSError):
                    data = b""

                if not data:
                    if self._stop_event.is_set():
                        break

                    logger.warning(
                        "Flux audio interrompu caméra %s",
                        self.camera_id,
                    )

                    self._terminate_process()
                    self.clear()
                    self._stop_event.wait(2)
                    continue

                # Ne pas conserver de son après une suspension.
                try:
                    still_enabled = bool(self.enabled_check())
                except Exception:
                    still_enabled = False

                if not still_enabled:
                    self._terminate_process()
                    self.clear()
                    was_enabled = False
                    continue

                # Un échantillon PCM 16 bits = deux octets.
                data = data[:len(data) - (len(data) % SAMPLE_WIDTH)]

                if not data:
                    continue

                end_time = time.monotonic()
                duration = len(data) / (
                    SAMPLE_RATE * CHANNELS * SAMPLE_WIDTH
                )

                chunk = AudioChunk(
                    start_monotonic=end_time - duration,
                    end_monotonic=end_time,
                    pcm_s16le=data,
                )

                with self.lock:
                    self.chunks.append(chunk)

                    cutoff = end_time - self.max_seconds

                    while (
                        self.chunks
                        and self.chunks[0].end_monotonic < cutoff
                    ):
                        self.chunks.popleft()

        finally:
            self._terminate_process()
            self.clear()

            logger.info(
                "Worker audio terminé pour caméra %s",
                self.camera_id,
            )
