"""Measure MonitorLink's OpenCV JPEG settings on deterministic 1080p frames."""
import argparse
import json
import platform
import time

import cv2
import numpy as np


def frames():
    desktop = np.full((1080, 1920, 3), (30, 25, 22), dtype=np.uint8)
    for y in range(45, 1060, 32):
        cv2.putText(desktop, f"MonitorLink   line {y:04d}   1920 x 1080",
                    (40, y), cv2.FONT_HERSHEY_SIMPLEX, 0.8,
                    (210, 220, 230), 1, cv2.LINE_AA)
    yield "text", desktop
    rng = np.random.default_rng(42)
    yield "noise", rng.integers(0, 256, desktop.shape, dtype=np.uint8)


def measure(frame, quality, samples):
    params = [cv2.IMWRITE_JPEG_QUALITY, quality, cv2.IMWRITE_JPEG_OPTIMIZE, 0]
    elapsed = []
    for i in range(samples + 10):
        start = time.perf_counter_ns()
        ok, encoded = cv2.imencode(".jpg", frame, params)
        duration = time.perf_counter_ns() - start
        if not ok:
            raise RuntimeError("JPEG encoding failed")
        if i >= 10:
            elapsed.append(duration / 1e6)
    if cv2.imdecode(encoded, cv2.IMREAD_COLOR).shape != frame.shape:
        raise RuntimeError("Unexpected dimensions after decoding")
    return {
        "quality": quality,
        "median_ms": round(float(np.median(elapsed)), 3),
        "p95_ms": round(float(np.percentile(elapsed, 95)), 3),
        "bytes_per_frame": encoded.nbytes,
        "payload_mbps_at_60fps": round(encoded.nbytes * 8 * 60 / 1e6, 2),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--samples", type=int, default=100)
    args = parser.parse_args()
    if args.samples < 20:
        parser.error("Use at least 20 timed samples")
    cv2.setNumThreads(1)
    print(json.dumps({
        "system": platform.system(), "architecture": platform.machine(),
        "python": platform.python_version(), "opencv": cv2.__version__,
        "numpy": np.__version__, "samples_per_case": args.samples,
        "results": [
            {"scene": name, **measure(frame, quality, args.samples)}
            for name, frame in frames() for quality in (75, 85)
        ],
    }, indent=2))
