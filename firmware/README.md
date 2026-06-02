# ESP32-S3 firmware — C37.118 Gateway

The on-device port of the desktop gateway. The ESP32-S3 connects to a PMU over
TCP (via the RS485/Ethernet adapter), parses the C37.118 stream with a **C port
of the same decoder** validated on the desktop, and serves the live phasor
dashboard itself — HTTP page + WebSocket push from one device.

```
            ┌──────────────────────── ESP32-S3 ────────────────────────┐
  PMU ──────│  pmu_client (TCP + handshake) → c37118 decoder (C core)   │
  (TCP)     │        │                                                  │
            │        └→ json_build → web_server (HTTP + WebSocket :80)  │──▶ browser
            └───────────────────────────────────────────────────────────┘
```

On the desktop the gateway and the web service were separate processes; here
they merge into one firmware, which is exactly why the desktop kept the
gateway↔web boundary thin.

## Layout

```
firmware/
├── CMakeLists.txt              top-level ESP-IDF project
├── sdkconfig.defaults          enables HTTP-server WebSocket support
├── components/c37118/          PORTABLE CORE — pure C99, no ESP deps
│   ├── include/                constants, frames, crc, framing, decoder, bytes
│   └── src/                    crc.c, framing.c, decoder.c
├── main/
│   ├── app_main.c              netif up → web server → PMU client task
│   ├── pmu_client.c            TCP client + handshake (twin of client.py)
│   ├── web_server.c            esp_http_server: serve UI + WS push
│   ├── json_build.c            decoded frame → browser JSON (twin of measurements.py)
│   └── Kconfig.projbuild       PMU host / port / IDCODE settings
└── host_test/                  proves the C core on your laptop (no hardware)
    ├── test_decoder.c          decodes a Python-generated frame, asserts values
    └── Makefile
```

## Prove the C core without hardware

The protocol core compiles with plain gcc. The test feeds it a frame produced by
the Python encoder and checks every decoded value — a cross-language regression
oracle:

```bash
cd host_test
make            # compiles components/c37118 + the test, then runs it
# -> ALL C TESTS PASSED
```

## Build, flash, monitor (ESP-IDF v5.x)

```bash
. $IDF_PATH/export.sh
idf.py set-target esp32s3
idf.py menuconfig      # set PMU host/port/IDCODE under "C37.118 Gateway";
                       # set the network under "Example Connection Configuration"
idf.py build flash monitor
```

On boot the device brings up its link (Ethernet for the RS485/Ethernet adapter,
or Wi-Fi for bench testing), connects to the PMU, and starts serving. Browse to
the device's IP address — the **same `webapp/index.html`** the desktop demo uses
is embedded in flash and served from `/`, and it opens a WebSocket to `/ws` on
the device automatically.

## Notes

- **Single UI source of truth.** `main/CMakeLists.txt` embeds
  `../../webapp/index.html` directly, so the firmware and the desktop always show
  the identical dashboard. The page detects its deployment: `:8765` on the
  desktop, same-origin `/ws` on the device.
- **Default PMU port 4712.** A common C37.118 default. The desktop simulator uses
  9009; point `CONFIG_C37118_PMU_HOST/PORT` at whichever source you test against
  (you can even run the Python simulator and connect the ESP32 to your laptop).
- **Frequency/ROCOF scaling** follows the convention documented in the Python
  `encoder.py`; verify it against your specific PMU when moving to real hardware.
- **Static buffers.** The decoder and framer use fixed-size buffers (no heap);
  raise the limits in `c37118_frames.h` / `c37118_framing.h` for very large
  streams.
