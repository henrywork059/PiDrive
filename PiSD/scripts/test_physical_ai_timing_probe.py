"""Sampler-only unit tests; no physical device, model or runtime is started."""
import unittest
from measure_physical_ai_timing import collect_samples


class Camera:
    backend = "picamera2"
    running = True

    def wait_for_jpeg_frame(self, last_seq, timeout):
        return b"jpeg", last_seq + 1, "", 4


class AI:
    def _predict_from_jpeg(self, frame):
        return (0.0, 0.0)


class SamplerTests(unittest.TestCase):
    def test_fresh_order_and_timing(self):
        rows = []
        collect_samples(Camera(), AI(), 60, 3, rows)
        self.assertEqual([r["frame_seq"] for r in rows], [1, 2, 3])
        for row in rows:
            self.assertTrue(row["complete"])
            self.assertLessEqual(row["started_ns"], row["frame_observed_ns"])
            self.assertLessEqual(row["frame_observed_ns"], row["inference_started_ns"])
            self.assertLessEqual(row["inference_started_ns"], row["inference_finished_ns"])

    def test_stale_frame_retained_as_failure(self):
        camera = Camera()
        camera.wait_for_jpeg_frame = lambda last_seq, timeout: (b"jpeg", last_seq, "", 4)
        rows = []
        with self.assertRaisesRegex(RuntimeError, "Fresh physical"):
            collect_samples(camera, AI(), 60, 1, rows)
        self.assertEqual(len(rows), 1)
        self.assertNotIn("complete", rows[0])

    def test_simulation_refused(self):
        camera = Camera()
        camera.backend = "simulation"
        rows = []
        with self.assertRaisesRegex(RuntimeError, "Physical camera unavailable"):
            collect_samples(camera, AI(), 60, 1, rows)
        self.assertEqual(rows, [])

    def test_nonfinite_prediction_refused(self):
        ai = AI()
        ai._predict_from_jpeg = lambda frame: (float("nan"), 0.0)
        rows = []
        with self.assertRaisesRegex(RuntimeError, "Nonfinite"):
            collect_samples(Camera(), ai, 60, 1, rows)
        self.assertNotIn("complete", rows[0])

    def test_invalid_measurement_bounds(self):
        for rate, count in ((0, 1), (61, 1), (60, 0), (60, 601), (float("nan"), 1)):
            with self.subTest(rate=rate, count=count), self.assertRaises(ValueError):
                collect_samples(Camera(), AI(), rate, count, [])


if __name__ == "__main__":
    unittest.main()
