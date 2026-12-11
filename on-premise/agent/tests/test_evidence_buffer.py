import unittest

import numpy as np

from vida_edge.evidence_buffer import EvidenceBuffer


class TestEvidenceBuffer(unittest.TestCase):

    def setUp(self):
        self.buffer = EvidenceBuffer(
            retention_seconds=30,
            jpeg_quality=80,
        )
        self.frame = np.zeros((360, 640, 3), dtype=np.uint8)

    def test_add_and_retrieve_frame(self):
        success = self.buffer.add_frame(
            camera_id=1,
            frame=self.frame,
            timestamp=100.0,
        )

        self.assertTrue(success)

        frames = self.buffer.get_frames(1, 100.0, 100.0)

        self.assertEqual(len(frames), 1)
        self.assertEqual(frames[0][0], 100.0)
        self.assertEqual(frames[0][1].shape, (360, 640, 3))

    def test_multiple_frames_keep_order(self):
        for timestamp in [100.0, 101.0, 102.0]:
            self.buffer.add_frame(1, self.frame, timestamp)

        frames = self.buffer.get_frames(1, 100.0, 102.0)

        self.assertEqual(
            [item[0] for item in frames],
            [100.0, 101.0, 102.0],
        )

    def test_retention_removes_old_frames(self):
        self.buffer.add_frame(1, self.frame, 100.0)
        self.buffer.add_frame(1, self.frame, 120.0)
        self.buffer.add_frame(1, self.frame, 131.0)

        frames = self.buffer.get_frames(1, 0.0, 200.0)

        self.assertEqual(
            [item[0] for item in frames],
            [120.0, 131.0],
        )

    def test_camera_buffers_are_independent(self):
        self.buffer.add_frame(1, self.frame, 100.0)
        self.buffer.add_frame(2, self.frame, 101.0)

        self.assertEqual(
            len(self.buffer.get_frames(1, 0.0, 200.0)),
            1,
        )
        self.assertEqual(
            len(self.buffer.get_frames(2, 0.0, 200.0)),
            1,
        )

    def test_remove_camera_clears_its_frames(self):
        self.buffer.add_frame(1, self.frame, 100.0)
        self.buffer.add_frame(2, self.frame, 101.0)

        self.buffer.remove_camera(1)

        self.assertEqual(
            len(self.buffer.get_frames(1, 0.0, 200.0)),
            0,
        )
        self.assertEqual(
            len(self.buffer.get_frames(2, 0.0, 200.0)),
            1,
        )

    def test_clear_removes_all_frames(self):
        self.buffer.add_frame(1, self.frame, 100.0)
        self.buffer.add_frame(2, self.frame, 101.0)

        self.buffer.clear()

        self.assertEqual(
            len(self.buffer.get_frames(1, 0.0, 200.0)),
            0,
        )
        self.assertEqual(
            len(self.buffer.get_frames(2, 0.0, 200.0)),
            0,
        )

    def test_invalid_frame_is_rejected(self):
        self.assertFalse(
            self.buffer.add_frame(1, None, 100.0)
        )

    def test_invalid_configuration_is_rejected(self):
        with self.assertRaises(ValueError):
            EvidenceBuffer(retention_seconds=0)

        with self.assertRaises(ValueError):
            EvidenceBuffer(jpeg_quality=101)


if __name__ == "__main__":
    unittest.main(verbosity=2)
