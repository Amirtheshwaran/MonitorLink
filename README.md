# MonitorLink

Turns a spare Windows laptop into a second screen over your local network.

[![CI](https://github.com/Amirtheshwaran/MonitorLink/actions/workflows/ci.yml/badge.svg)](https://github.com/Amirtheshwaran/MonitorLink/actions/workflows/ci.yml) [![Release](https://img.shields.io/github/v/release/Amirtheshwaran/MonitorLink)](https://github.com/Amirtheshwaran/MonitorLink/releases) [![Downloads](https://img.shields.io/github/downloads/Amirtheshwaran/MonitorLink/total)](https://github.com/Amirtheshwaran/MonitorLink/releases) [![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

<img src="assets/preview.png" width="480" alt="MonitorLink on the PC, choosing which display to send">

## How it works

```mermaid
flowchart LR
  A["PC<br/>DXGI screen capture"] --> B["JPEG encode<br/>OpenCV, on the CPU"]
  B -->|"WebSocket over LAN"| C["Laptop<br/>fullscreen PyQt window"]
  D["UDP beacon"] -.->|"finds the other machine"| C
```

- **Capture** uses DXGI Desktop Duplication and falls back to GDI when the graphics driver refuses.
- **Extended desktop** works through a bundled virtual display driver, so the laptop can be a real extra screen and not just a mirror.
- **No laptop app? Use a browser.** Open `http://<pc address>:8765` on any device.

## Where the time goes

At 1080p and quality 75, encoding took 4.5 ms for a text-heavy frame and 11.2 ms for pure noise (median, one thread). Noise went over the 16.7 ms budget for 60 FPS at the 95th percentile, so busy scenes can drop below 60 before the network is involved. [Full numbers](benchmarks/jpeg-linux.json), and `python benchmarks/jpeg.py` to run your own.

The figure shown in the app is network round-trip time. Total screen-to-screen delay has not been measured.

## Run it

You need Windows 10 (1903) or newer on both machines, on the same network.

1. Download the portable build from [Releases](https://github.com/Amirtheshwaran/MonitorLink/releases), or run `setup_laptop.bat` in a clone to install from source.
2. Start `run_pc.bat` on the PC and `run_laptop.bat` on the laptop.
3. Press **Connect Display**. Press `Esc` on the laptop to leave.

For an extended desktop on a one-monitor PC, run `install_driver.bat` as administrator. It adds a self-signed certificate to the Windows trust store, so read the script first.

## Security

There is no password or encryption. Anyone on the same network can view the stream while MonitorLink is open, so use it on a network you trust. Remote mouse control is off unless you start with `--allow-input`.

> Version 1.1.0 and older also let any website open on the PC read the stream. Update to [1.1.1](https://github.com/Amirtheshwaran/MonitorLink/releases/latest).

## Limits

- JPEG over the CPU only. Hardware H.264 and H.265 are on the [roadmap](ROADMAP.md).
- A slow receiver holds up the sender, because frames are not dropped yet.
- Keyboard input is not forwarded.

## Credits

The driver folder contains the [Virtual Display Driver](https://github.com/VirtualDrivers/Virtual-Display-Driver) by MikeTheTech and [nefcon](https://github.com/nefarius/nefcon) by Nefarius Software Solutions. Both are separate projects with their own licenses.
