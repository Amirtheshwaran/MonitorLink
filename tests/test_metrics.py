"""Unit tests for MonitorLink stream telemetry helpers and formatting."""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.metrics import (
    MAX_PENDING_PINGS,
    UNAVAILABLE_METRIC,
    StreamMetrics,
    format_stats_text,
    normalize_metric,
)


class FakeClock:
    def __init__(self, start: float = 100.0):
        self.now = start

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> float:
        self.now += seconds
        return self.now


class StreamMetricsTests(unittest.TestCase):
    def test_initial_state_is_unavailable_and_displays_measuring(self):
        clock = FakeClock()
        metrics = StreamMetrics(clock=clock)
        self.assertEqual(metrics.snapshot(), (None, None))
        self.assertEqual(metrics.signal_values(), (UNAVAILABLE_METRIC, UNAVAILABLE_METRIC))
        self.assertEqual(format_stats_text(None, None), "Measuring...")

    def test_format_stats_labels_network_rtt_and_partial_values(self):
        self.assertEqual(format_stats_text(59.6, 4.2), "60 FPS • RTT 4ms")
        self.assertEqual(format_stats_text(30.0, None), "30 FPS • RTT --")
        self.assertEqual(format_stats_text(None, 12.4), "-- FPS • RTT 12ms")
        self.assertEqual(format_stats_text(-1.0, -1.0), "Measuring...")
        self.assertIsNone(normalize_metric(float("nan")))
        self.assertIsNone(normalize_metric(UNAVAILABLE_METRIC))

    def test_fps_reflects_measured_frames_over_elapsed_window(self):
        clock = FakeClock(10.0)
        metrics = StreamMetrics(clock=clock, fps_window_s=1.0)
        metrics.begin_stream()
        for _ in range(29):
            self.assertFalse(metrics.record_frame())
            clock.advance(0.025)
        self.assertEqual(metrics.snapshot()[0], None)
        clock.advance(0.3)  # total elapsed ~1.025s
        self.assertTrue(metrics.record_frame())
        fps, rtt = metrics.snapshot()
        self.assertIsNotNone(fps)
        self.assertAlmostEqual(fps, 30 / 1.025, places=3)
        self.assertIsNone(rtt)

    def test_monotonic_ping_pong_ignores_unknown_and_duplicate_tokens(self):
        clock = FakeClock(50.0)
        metrics = StreamMetrics(clock=clock)
        metrics.record_ping("tok-1")
        clock.advance(0.0175)
        rtt = metrics.record_pong("tok-1")
        self.assertAlmostEqual(rtt, 17.5, places=3)
        self.assertIsNone(metrics.record_pong("tok-1"))
        self.assertIsNone(metrics.record_pong("unknown"))

    def test_stale_measurements_expire_to_unavailable(self):
        clock = FakeClock(0.0)
        metrics = StreamMetrics(clock=clock, stale_after_s=3.5, fps_window_s=1.0)
        metrics.begin_stream()
        metrics.record_ping("p1")
        clock.advance(0.01)
        metrics.record_pong("p1")
        clock.advance(1.0)
        metrics.record_frame()
        self.assertIsNotNone(metrics.snapshot()[0])
        self.assertIsNotNone(metrics.snapshot()[1])
        clock.advance(4.0)
        self.assertEqual(metrics.snapshot(), (None, None))
        self.assertEqual(metrics.signal_values(), (UNAVAILABLE_METRIC, UNAVAILABLE_METRIC))

    def test_refreshing_a_pending_ping_does_not_evict_another_token(self):
        metrics = StreamMetrics()
        for i in range(MAX_PENDING_PINGS):
            metrics.record_ping(i, now=0.0)
        metrics.record_ping(1, now=0.02)
        self.assertAlmostEqual(metrics.record_pong(0, now=0.03), 30.0)
        self.assertAlmostEqual(metrics.record_pong(1, now=0.03), 10.0)

    def test_overflow_evicts_the_oldest_unrefreshed_ping(self):
        metrics = StreamMetrics()
        for i in range(MAX_PENDING_PINGS):
            metrics.record_ping(i, now=0.0)
        metrics.record_ping(0, now=0.02)
        metrics.record_ping(MAX_PENDING_PINGS, now=0.03)
        self.assertIsNone(metrics.record_pong(1, now=0.04))
        self.assertAlmostEqual(metrics.record_pong(0, now=0.04), 20.0)

    def test_reset_clears_measurements_and_pending_pings(self):
        clock = FakeClock(10.0)
        metrics = StreamMetrics(clock=clock, fps_window_s=1.0)
        metrics.begin_stream()
        metrics.record_ping("p2")
        clock.advance(0.02)
        self.assertIsNotNone(metrics.record_pong("p2"))
        metrics.record_ping("in-flight")
        metrics.reset()
        self.assertEqual(metrics.snapshot(), (None, None))
        self.assertIsNone(metrics.record_pong("in-flight"))


if __name__ == "__main__":
    unittest.main()
