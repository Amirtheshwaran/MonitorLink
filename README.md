# MonitorLink

Secondary display streaming between Windows machines over a local network, using DXGI Desktop Duplication (`bettercam`) with a GDI fallback, OpenCV CPU JPEG encoding, asynchronous WebSockets, and a PyQt6 receiver window.

[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Platform](https://img.shields.io/badge/platform-Windows%2010%20%7C%2011-blue.svg)](#requirements-and-prerequisites)
[![Latest Release](https://img.shields.io/github/v/release/Amirtheshwaran/MonitorLink)](https://github.com/Amirtheshwaran/MonitorLink/releases)

Portable Windows builds are available on [Releases](https://github.com/Amirtheshwaran/MonitorLink/releases) (`MonitorLink-v1.1.0-portable.zip`).

<p align="center">
  <img src="assets/preview_ready.png" width="45%" alt="MonitorLink Ready State" />
  &nbsp;&nbsp;
  <img src="assets/preview_connected.png" width="45%" alt="MonitorLink Connected State" />
</p>

*Note: Screenshots are from an earlier `v1.0` UI capture before the display selector dropdown and updated telemetry labels were added.*

## How it works

```mermaid
flowchart LR
  subgraph Host["Host (PC)"]
    A["bettercam DXGI capture<br/>(Win32 GDI BitBlt fallback)"] --> B["cv2.resize +<br/>cv2.imencode JPEG (CPU)"]
    B --> C["WebSocket server :8765<br/>/stream (raw JPEG) & /control (JSON)"]
  end
  D["UDP broadcast :8766<br/>(role + IP beacon)"] -. discovery .-> E["WebSocket client<br/>(PyQt6 or browser fallback)"]
  C -- "LAN / Wi-Fi / direct Ethernet" --> E
  E --> F["QImage.loadFromData (CPU)<br/>QPainter aspect-fit widget"]
```

| Component | Actual implementation | Notes |
| --- | --- | --- |
| Screen capture | `bettercam` (`output_color="BGR"`, `max_buffer_len=2`) with Win32 GDI `BitBlt` fallback (`core/capture.py`) | Copies frames to CPU numpy arrays. Re-sends cached last frame once per second when idle. |
| Compression | CPU OpenCV `cv2.imencode('.jpg', ...)` (`core/capture.py`) | No TurboJPEG or hardware H.264/H.265 encoder. Default quality is `75` in UI defaults (`85` fallback in host start); target rate is 60 FPS cap (not guaranteed). |
| Transport | `websockets` server on `0.0.0.0:8765` (`core/streamer.py`) | `/stream` sends raw binary JPEG messages with no frame header; `/control` carries JSON messages (`ping`, `pong`, `link_request`, `delink`, `delink_ack`, `mouse_*`). No TLS or authentication. |
| Buffering & pacing | Capture loop runs on the asyncio event loop thread (`core/streamer.py`) | Sleeps `target_interval - elapsed` between frames. No bounded send queue, send timeout, or frame-drop backpressure logic is currently implemented; slow clients can stall frame and control handling. |
| Discovery | UDP broadcast on port `8766` every `1.0s` (`core/discovery.py`) | No mDNS (`zeroconf` and `pillow` remain listed in `requirements.txt` but are unused). Sends to `<broadcast>`, subnet broadcast, and a `/24` `.255` fallback. |
| Receiver & display | PyQt6 `QWidget` + `QPainter.drawImage` (`ui/monitor_window.py`) | Decodes JPEG on CPU via `QImage.loadFromData`. Borderless stay-on-top window with aspect-ratio letterboxing, auto-hiding cursor (1.5 s), and floating HUD (2.2 s). A browser fallback is served from `static/`. |
| Power management | Win32 `SetThreadExecutionState` (`core/power_manager.py`) | Sets `ES_CONTINUOUS | ES_SYSTEM_REQUIRED | ES_DISPLAY_REQUIRED` while the receiver window is open and resets on close. Does not create a separate OS standby power state or prevent lid-close sleep. |
| Input passthrough | Host handles `mouse_move`, `mouse_button`, `mouse_wheel` (`core/streamer.py`, `core/input_handler.py`) | Mapped to primary monitor metrics (`monitor_rect` is not passed by `streamer.py`). Keyboard `send_key` is not wired in `streamer.py`, and the desktop receiver UI does not emit mouse events (only `static/receiver.js` sends `mouse_move`). |

## Latency measurement and limits

MonitorLink does **not** currently measure glass-to-glass display latency and makes no guaranteed latency claims.

In `core/receiver.py` and `core/metrics.py`, the receiver sends a JSON `{"type": "ping", "time": <sequence>}` message over the `/control` WebSocket once per second and records the send timestamp locally with `time.monotonic()`. When `core/streamer.py` echoes `{"type": "pong", "time": ...}`, the receiver computes `(time.monotonic() - sent_monotonic) * 1000.0` (preserving compatibility with the existing sender protocol). That figure is **control-channel network round-trip time (RTT)**, not glass-to-glass display latency. It is affected by event-loop blocking from synchronous capture/encode (sender) and JPEG decode (receiver), and excludes:

- DXGI or GDI capture wait
- Resize and CPU JPEG encoding time
- Binary frame transmission over `/stream`
- CPU JPEG decoding, Qt signal queueing, and `QPainter` repaint scheduling
- GPU/DWM composition and panel scanout

Both the desktop HUD and the browser receiver show `Measuring...` until real measurements arrive, label ping/pong values as `RTT`, expire stale measurements after 3.5 seconds, and reset displayed values on disconnect.

### JPEG encoding at 1080p

At quality 75, a synthetic text frame took 4.46 ms to encode at the median. A seeded noise frame took 11.23 ms, with a p95 above the 16.67 ms budget for 60 FPS. Scene detail can consume that budget before a frame reaches the network.

| Synthetic input | Quality | Median ms | p95 ms | Bytes/frame | Projected Mbps at 60 FPS |
|---|---:|---:|---:|---:|---:|
| text | 75 | 4.462 | 5.883 | 150195 | 72.09 |
| text | 85 | 4.247 | 6.657 | 183230 | 87.95 |
| noise | 75 | 11.227 | 17.969 | 1248134 | 599.1 |
| noise | 85 | 12.373 | 19.061 | 1569776 | 753.49 |

[Sample run](benchmarks/jpeg-linux.json) on a shared Linux x86-64 host reporting AMD EPYC 9V74. Each case uses one OpenCV thread, 10 warmups and 100 timed encodes with the JPEG options from [capture.py](core/capture.py). Noise is a stress case. The bandwidth column multiplies frame bytes by 8 × 60 and excludes protocol overhead. Capture, resizing, network transit, decoding and display time are outside this measurement.

To reproduce in a separate Python 3.12 environment:

```bash
python -m pip install numpy==2.3.5 opencv-python-headless==5.1.0.95
python benchmarks/jpeg.py --samples 100
```

### Repeatable benchmarking methodology

To evaluate actual performance honestly on your hardware:

1. **Control RTT**: record `/control` ping/pong RTT across 60+ samples (report median, p95, p99, max) with static vs. high-motion content.
2. **Capture + encode time**: instrument `capture_compressed_jpeg()` on the sender with `time.perf_counter()` and log frame byte sizes and encode duration.
3. **Decode time**: instrument `QImage.loadFromData()` on the receiver with `time.perf_counter()`.
4. **Delivered frame rate**: count decoded frames per second over a fixed window under sustained motion (for example, 60 s video playback).
5. **Glass-to-glass display latency**: display a high-contrast millisecond counter or flashing marker on the host, film both host and receiver panels side by side with a high-frame-rate camera (120–240 fps), and measure the frame-timestamp delta across at least 30 samples.

Note the environment, GPU, Wi-Fi band or Ethernet link speed, resolution, JPEG quality, and power state for every test run. No independent benchmark dataset is committed in this repository yet.

## Requirements and prerequisites

- **OS**: Windows 10 (1903+) or Windows 11 (x64 for the bundled Virtual Display Driver).
- **Python**: Python 3.10 to 3.13 (note: `core/streamer.py` uses the `websockets>=14.0` `process_request(connection, request)` API, even though `requirements.txt` currently declares `websockets>=12.0`).
- **Network**: Local Wi-Fi (client isolation disabled) or Ethernet. Allow UDP port `8766` (discovery) and TCP port `8765` (WebSocket `/stream` and `/control`) in Windows Defender Firewall.
- **Permissions**: Standard user rights for streaming and receiving. Administrator rights are required only if installing the optional Virtual Display Driver.

### Optional Virtual Display Driver

Mirroring works out of the box on `\\.\DISPLAY1`. For an extended desktop on a single-monitor PC, the repository bundles third-party IddCx binaries under `driver/VirtualDisplayDriver/` (`MttVDD.inf`, `NTamd64`, MikeTheTech Virtual Display Driver) and `driver/nefcon/` (Nefarius `nefcon` v1.14.0.0).

**Security note:** `install_driver.bat` installs a **self-signed** certificate (`Virtual_Display_Driver.cer`) into Windows `Root` and `TrustedPublisher` stores. Review the script and certificate before installing it on a machine you care about.

To run the batch installer from an elevated PowerShell prompt (do not use `powershell -File` with `.bat` scripts):

```powershell
Start-Process -FilePath .\install_driver.bat -Verb RunAs
```

Or from an elevated Command Prompt:

```cmd
install_driver.bat
```

Arrange the virtual monitor in Windows Display Settings (`ms-settings:display`).

### Physical cabling notes

- Direct PC-to-laptop HDMI cables do not work because laptop HDMI ports are outputs only.
- A direct Cat5e/Cat6 Ethernet cable between PC and laptop creates a link-local APIPA network (`169.254.x.x`), though note that `ui/main_window.py` currently deprioritizes `169.254.x.x` when multiple adapters are active.
- USB-C requires phone tethering, a USB bridge adapter, or USB4/Thunderbolt IP networking (plain USB-C data cables do not bridge two Windows PCs directly).
- A USB UVC HDMI capture dongle is an alternative if you need hardware HDMI input.

## Quick start and setup

### Helper scripts

- `setup_laptop.bat`: creates `.venv` and installs `requirements.txt`.
- `run_pc.bat`: launches sender mode (`--mode pc`), preferring `MonitorLink.exe`, then `.venv\Scripts\pythonw.exe`, then `pythonw`.
- `run_laptop.bat`: launches receiver mode (`--mode laptop`).
- `run.bat`: default launcher script.

### Manual setup (sender and receiver)

```powershell
python -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
```

```powershell
# Host (PC)
.\.venv\Scripts\python.exe MonitorLink.py --mode pc

# Client (Laptop)
.\.venv\Scripts\python.exe MonitorLink.py --mode laptop
```

Press `Esc` on the receiver or click **Disconnect Display** on the host to close the fullscreen receiver window.

### Packaging a portable build

```powershell
.\build_exe.bat
```

Outputs `dist\MonitorLink\MonitorLink.exe` via PyInstaller (note: `pyinstaller` is not listed in `requirements.txt`, and `build_exe.bat` currently omits `--add-data "assets;assets"`, `--icon`, and copying the `.bat` launchers into `dist\MonitorLink\`).

## Known limitations

- **Unencrypted, unauthenticated LAN transport**: WebSocket `/stream` and `/control` bind to `0.0.0.0:8765` with `Access-Control-Allow-Origin: *` and no auth token. Use only on trusted local networks; `allow_input_passthrough` is currently hardcoded to `True` on the host.
- **No frame-drop queue or worker threads**: Capture, JPEG encode, and decode run synchronously on the asyncio event loop thread.
- **Import-time side effect**: Importing `core/virtual_display.py` calls `VirtualDisplayManager.create_install_script()`, overwriting `install_driver.bat` with hardcoded `BASE_DIR` paths.
- **Discovery edge cases**: `"lan" in iface.lower()` in `core/discovery.py` matches `"wlan"`, misclassifying Wi-Fi interfaces as wired; `is_opposite_role` omits `"both"`; opening `/stream` on discovery starts streaming before clicking Connect.
- **UI version drift**: Window label displays `v1.0` while git tag is `v1.1.0`.
- **Windows-specific runtime**: DXGI capture, GDI fallback, Win32 input injection, and `SetThreadExecutionState` require Windows. No automated Windows CI workflow exists yet.

## Project layout

```text
MonitorLink/
├── core/
│   ├── capture.py          # bettercam DXGI capture, GDI fallback, CPU JPEG encode
│   ├── streamer.py         # WebSocket server (/stream, /control) + static HTTP fallback
│   ├── receiver.py         # WebSocket client, QImage decode, /control ping/pong RTT
│   ├── metrics.py          # Monotonic RTT, FPS window, staleness/reset, label formatting
│   ├── virtual_display.py  # Windows display topology sorting + VDD installer helper
│   ├── discovery.py        # UDP broadcast beacon discovery (port 8766)
│   ├── input_handler.py    # Win32 SendInput / SetCursorPos wrapper
│   └── power_manager.py    # SetThreadExecutionState sleep suppression
├── ui/
│   ├── main_window.py      # Sender / receiver dashboard
│   ├── monitor_window.py   # Borderless PyQt6 QPainter canvas + HUD
│   ├── components.py       # Cards, indicators, SVG icons
│   └── styles.py           # QSS theme
├── driver/                 # Bundled third-party VDD (MikeTheTech) and nefcon binaries
├── static/                 # Browser receiver fallback (HTML/JS/CSS)
├── assets/                 # Icons and UI screenshots
├── tests/                  # Unit tests for pure / mockable helper logic
├── MonitorLink.py          # CLI entry point (--mode pc | laptop)
├── install_driver.bat      # Elevated Virtual Display Driver installer
├── setup_laptop.bat        # Creates .venv and installs requirements.txt
├── run.bat / run_pc.bat / run_laptop.bat
├── build_exe.bat           # PyInstaller packaging script
├── requirements.txt
├── ROADMAP.md
└── LICENSE
```

## Testing

Pure-Python unit tests for role matching, interface enumeration fallback, and input coordinate mapping (using `unittest.mock` so no Windows input or display drivers are invoked):

```powershell
python -m unittest discover -s tests -v
```

These tests do **not** exercise DXGI Desktop Duplication, GDI capture, real `SendInput` events, WebSocket streaming, or Virtual Display Driver installation; those require manual testing across compatible Windows machines.

## Contributing

Bug reports and pull requests are welcome via [Issues](https://github.com/Amirtheshwaran/MonitorLink/issues) and [Discussions](https://github.com/Amirtheshwaran/MonitorLink/discussions). See [ROADMAP.md](ROADMAP.md) for planned items.

## License and third-party notices

MonitorLink source code is licensed under [MIT](LICENSE).

Bundled third-party binaries under `driver/` are separate upstream projects and are **not** authored as part of MonitorLink:

- **Virtual Display Driver** (`driver/VirtualDisplayDriver/`, `MttVDD.inf` / `MttVDD.dll`, `ManufacturerName="MikeTheTech"`): based on Microsoft IddCx indirect display driver samples.
- **nefcon** (`driver/nefcon/`, v1.14.0.0): Copyright (C) 2022-2025 Nefarius Software Solutions e.U.
