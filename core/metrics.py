"""Pure-Python stream telemetry helpers (no Qt/Windows dependencies)."""

import math
import time
from typing import Callable, Optional

UNAVAILABLE_METRIC = -1.0
DEFAULT_STALE_AFTER_S = 3.5
MAX_PENDING_PINGS = 16


def format_stats_text(
    fps: Optional[float],
    rtt_ms: Optional[float],
    *,
    measuring_label: str = "Measuring...",
) -> str:
    """Format measured FPS and control-channel network RTT for display."""
    has_fps = fps is not None and math.isfinite(fps) and fps >= 0.0
    has_rtt = rtt_ms is not None and math.isfinite(rtt_ms) and rtt_ms >= 0.0
    if not has_fps and not has_rtt:
        return measuring_label
    fps_part = f"{fps:.0f} FPS" if has_fps else "-- FPS"
    rtt_part = f"RTT {rtt_ms:.0f}ms" if has_rtt else "RTT --"
    return f"{fps_part} • {rtt_part}"


def normalize_metric(value: Optional[float]) -> Optional[float]:
    """Convert sentinel negative or non-finite values to None."""
    if value is None or not math.isfinite(value) or value < 0.0:
        return None
    return float(value)


class StreamMetrics:
    """Tracks measured receiver FPS and control-channel ping/pong RTT.

    Uses a monotonic clock locally so elapsed-time calculations are immune to
    wall-clock adjustments while preserving the existing {"type": "ping", "time": token}
    wire format echoed by the sender.
    """

    def __init__(
        self,
        clock: Callable[[], float] = time.monotonic,
        stale_after_s: float = DEFAULT_STALE_AFTER_S,
        fps_window_s: float = 1.0,
    ):
        self._clock = clock
        self._stale_after_s = max(0.5, float(stale_after_s))
        self._fps_window_s = max(0.1, float(fps_window_s))
        self._pending_pings: dict[str, float] = {}
        self._fps_count = 0
        self._fps_window_start: Optional[float] = None
        self._fps: Optional[float] = None
        self._last_fps_at: Optional[float] = None
        self._rtt_ms: Optional[float] = None
        self._last_rtt_at: Optional[float] = None

    def reset(self) -> None:
        """Clear all measured values and in-flight ping tokens."""
        self._pending_pings.clear()
        self._fps_count = 0
        self._fps_window_start = None
        self._fps = None
        self._last_fps_at = None
        self._rtt_ms = None
        self._last_rtt_at = None

    def begin_stream(self, now: Optional[float] = None) -> None:
        """Start a fresh FPS measurement window on connect."""
        t = self._clock() if now is None else now
        self._fps_count = 0
        self._fps_window_start = t

    def record_frame(self, now: Optional[float] = None) -> bool:
        """Record one decoded frame and return True if the FPS window rolled over."""
        t = self._clock() if now is None else now
        if self._fps_window_start is None:
            self._fps_window_start = t
        self._fps_count += 1
        return self.tick_fps(now=t)

    def tick_fps(self, now: Optional[float] = None) -> bool:
        """Finalize FPS if the measurement window has elapsed."""
        t = self._clock() if now is None else now
        if self._fps_window_start is None:
            return False
        elapsed = t - self._fps_window_start
        if elapsed < self._fps_window_s:
            return False
        self._fps = self._fps_count / elapsed if elapsed > 0 else 0.0
        self._last_fps_at = t
        self._fps_count = 0
        self._fps_window_start = t
        return True

    def record_ping(self, token: object, now: Optional[float] = None) -> None:
        """Store monotonic send timestamp keyed by the wire ping token."""
        key = str(token)
        if not key:
            return
        t = self._clock() if now is None else now
        # Reinsert a refreshed token at the newest end before checking capacity.
        self._pending_pings.pop(key, None)
        if len(self._pending_pings) >= MAX_PENDING_PINGS:
            oldest_key = next(iter(self._pending_pings))
            self._pending_pings.pop(oldest_key, None)
        self._pending_pings[key] = t

    def record_pong(self, token: object, now: Optional[float] = None) -> Optional[float]:
        """Compute network RTT in ms from the stored monotonic send time."""
        key = str(token)
        sent_at = self._pending_pings.pop(key, None)
        if sent_at is None:
            return None
        t = self._clock() if now is None else now
        elapsed_ms = (t - sent_at) * 1000.0
        if not math.isfinite(elapsed_ms) or elapsed_ms < 0.0:
            return None
        self._rtt_ms = elapsed_ms
        self._last_rtt_at = t
        return elapsed_ms

    def snapshot(self, now: Optional[float] = None) -> tuple[Optional[float], Optional[float]]:
        """Return (fps, network_rtt_ms), replacing stale or unmeasured values with None."""
        t = self._clock() if now is None else now
        fps = self._fps
        if fps is not None and self._last_fps_at is not None:
            if (t - self._last_fps_at) > self._stale_after_s:
                fps = None
        rtt = self._rtt_ms
        if rtt is not None and self._last_rtt_at is not None:
            if (t - self._last_rtt_at) > self._stale_after_s:
                rtt = None
        return fps, rtt

    def signal_values(self, now: Optional[float] = None) -> tuple[float, float]:
        """Return (fps, rtt_ms) encoded with UNAVAILABLE_METRIC for Qt float signals."""
        fps, rtt = self.snapshot(now=now)
        return (
            UNAVAILABLE_METRIC if fps is None else fps,
            UNAVAILABLE_METRIC if rtt is None else rtt,
        )
