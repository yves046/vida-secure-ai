import unittest
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

from vida_edge.detector import CameraDetector


class FakeClock:
    def __init__(self, value=100.0):
        self.value = value

    def monotonic(self):
        return self.value


class FakeBox:
    def __init__(self, track_id=1, inside=True):
        self.cls = np.array([0])
        self.conf = np.array([0.95])
        self.id = np.array([track_id])

        if inside:
            self.xyxy = np.array([[100, 100, 200, 300]])
        else:
            # Le point inférieur central est hors de la zone.
            self.xyxy = np.array([[700, 100, 800, 300]])


class FakeYOLO:
    def __init__(self):
        self.inside = True
        self.track_id = 1

    def track(self, *args, **kwargs):
        box = FakeBox(self.track_id, self.inside)
        result = SimpleNamespace(boxes=[box])
        return [result]


class TestCameraDetectorPresence(unittest.TestCase):

    def setUp(self):
        self.clock = FakeClock(100.0)
        self.model = FakeYOLO()
        self.alerts = []

        self.zone = {
            "type": "rectangle",
            "name": "Zone interdite",
            "x": 0.0,
            "y": 0.0,
            "width": 1.0,
            "height": 1.0,
        }

        self.detector = CameraDetector(
            camera_id=1,
            zones=[self.zone],
            model=self.model,
            cooldown=30,
            on_detection=self.alerts.append,
        )

        self.monotonic_patch = patch(
            "vida_edge.detector.time.monotonic",
            side_effect=self.clock.monotonic,
        )
        self.monotonic_patch.start()
        self.addCleanup(self.monotonic_patch.stop)

        self.frame = np.zeros((360, 640, 3), dtype=np.uint8)

    def process_at(self, timestamp, inside=True):
        self.clock.value = timestamp
        self.model.inside = inside
        return self.detector.process_frame(self.frame)

    def test_presence_under_two_seconds_does_not_alert(self):
        first = self.process_at(100.0)
        second = self.process_at(101.0)

        self.assertFalse(first["intrusion_confirmed"])
        self.assertFalse(second["intrusion_confirmed"])
        self.assertEqual(len(self.alerts), 0)

    def test_presence_over_two_seconds_triggers_alert(self):
        self.process_at(100.0)
        result = self.process_at(102.1)

        self.assertTrue(result["intrusion_confirmed"])
        self.assertEqual(result["confirmed_persons"], 1)
        self.assertEqual(len(self.alerts), 1)

    def test_short_exit_preserves_original_presence_timer(self):
        self.process_at(100.0, inside=True)
        self.process_at(101.0, inside=False)

        returned = self.process_at(101.5, inside=True)

        self.assertFalse(returned["intrusion_confirmed"])

        confirmed = self.process_at(102.1, inside=True)

        self.assertTrue(confirmed["intrusion_confirmed"])
        self.assertEqual(len(self.alerts), 1)

    def test_exit_over_one_second_resets_presence_timer(self):
        self.process_at(100.0, inside=True)
        self.process_at(101.0, inside=False)
        self.process_at(102.1, inside=False)

        restarted = self.process_at(102.2, inside=True)

        self.assertFalse(restarted["intrusion_confirmed"])

        still_not_confirmed = self.process_at(104.1, inside=True)

        self.assertFalse(still_not_confirmed["intrusion_confirmed"])

        confirmed = self.process_at(104.3, inside=True)

        self.assertTrue(confirmed["intrusion_confirmed"])
        self.assertEqual(len(self.alerts), 1)

    def test_cooldown_prevents_repeated_alerts(self):
        self.process_at(100.0)
        self.process_at(102.0)

        self.assertEqual(len(self.alerts), 1)

        self.process_at(131.9)

        self.assertEqual(len(self.alerts), 1)

        self.process_at(132.1)

        self.assertEqual(len(self.alerts), 2)

    def test_failed_callback_allows_immediate_retry(self):
        callback_results = iter([False, True])
        callback_calls = []

        def callback(detection):
            callback_calls.append(detection)
            return next(callback_results)

        self.detector.on_detection = callback

        # Première confirmation : échec de sauvegarde.
        self.process_at(100.0)
        self.process_at(102.1)

        self.assertEqual(len(callback_calls), 1)
        self.assertIsNone(self.detector.last_alert_at)

        # Nouvelle frame : nouvelle tentative immédiate.
        self.process_at(102.2)

        self.assertEqual(len(callback_calls), 2)
        self.assertEqual(self.detector.last_alert_at, 102.2)

        # Le cooldown doit maintenant empêcher une troisième alerte.
        self.process_at(103.0)

        self.assertEqual(len(callback_calls), 2)

if __name__ == "__main__":
    unittest.main(verbosity=2)
