# Portable IEEE C37.118 Gateway (PDC)

[![License: Apache 2.0](https://img.shields.io/badge/License-Apache_2.0-blue.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)](https://www.python.org/)
[![Tests](https://img.shields.io/badge/tests-18%20passing-brightgreen.svg)](tests/)
[![Dependencies](https://img.shields.io/badge/runtime%20deps-none-brightgreen.svg)](pyproject.toml)

A desktop prototype of a **phasor data concentrator**: it connects to a PMU
(Phasor Measurement Unit), parses the raw **IEEE C37.118.2-2011** binary stream
in real time, and turns it into a live **phasor diagram** in the browser.

Built desktop-first (Python + vanilla-JS Canvas) so the protocol logic can be
validated with byte-exact tests, then ported to **ESP32-S3 + RS485/Ethernet**
firmware. The decoder is deliberately I/O-free and dependency-free precisely so
it can be transliterated to C for the microcontroller.

> **Zero dependencies.** Everything runs on a stock Python 3.11+ interpreter —
> no `pip install`, no Node, no CDN. The WebSocket server is hand-rolled in
> stdlib for the same reason the ESP32 will need its own.

---

## Features

- **Full C37.118.2-2011 codec** — Configuration (CFG-2), Data, and Command
  frames; integer **and** float phasors; polar **and** rectangular; CRC-CCITT
  validation; multi-PMU streams.
- **Realistic command handshake** — request CFG-2 → turn data on → stream, the
  way a real PDC drives a PMU (PMU is the TCP server, gateway is the client).
- **PMU simulator** — a configurable fake PMU (`--pmus N`, `--int`, `--rect`,
  `--rate`) so the whole system runs with no hardware.
- **Live web dashboard** — animated phasor diagram, per-PMU station tabs,
  scrolling frequency/voltage trend charts, and high-precision (sub-second)
  timestamps. One self-contained HTML file, vanilla JS + Canvas.
- **ESP32-S3 firmware** — a C99 port of the codec plus an ESP-IDF application,
  with a host-side test that proves the C decoder matches the Python reference
  byte-for-byte.
- **Zero runtime dependencies** — standard library only, on both ends.
- **18 automated tests** — CRC vectors, encode/decode round-trips, stream
  framing, and end-to-end over real sockets (binary + WebSocket paths).

---

## Architecture

Three small services, each with one job, plus the browser:

```
┌──────────────────┐   C37.118 binary    ┌─────────────────────┐   JSON / WebSocket   ┌─────────┐
│  PMU Simulator   │   over TCP          │   Gateway / PDC     │   (data plane)       │ Browser │
│  (fake PMU)      │ ───────────────────▶│   • TCP client      │ ────────────────────▶│ phasor  │
│  TCP server      │   CFG-2 + Data      │   • handshake       │                      │ diagram │
│  answers cmds    │ ◀───────────────────│   • binary parser   │                      └────▲────┘
└──────────────────┘   command frames    │   • WS publisher    │                           │
                                         └─────────────────────┘   static HTML ── HTTP ─────┘
                                         ┌─────────────────────┐
                                         │   Web service       │  serves one self-contained
                                         │   (static files)    │  index.html (vanilla JS + Canvas)
                                         └─────────────────────┘
```

The PMU is the TCP **server**; the gateway is the **client** that connects in
and drives the exchange — the same role split a real PDC↔PMU link uses.

On the ESP32 the **gateway** and **web service** merge into one firmware (it
parses *and* serves the page *and* runs the WebSocket); the simulator never
ships — it exists only to feed the gateway during development.

---

## Quick start

```bash
python run_all.py
# then open http://localhost:8088/ in your browser
```

That launches all three services and shuts them down on Ctrl-C. You should see a
rotating three-phase phasor star with live frequency, ROCOF, and a
high-precision timestamp.

### Run the services individually

```bash
python -m simulator.pmu_sim   --port 9009 --rate 50 --pmus 2   # fake PMU(s)
python -m gateway.server      --pmu-port 9009 --ws-port 8765
python -m webapp.static_server --port 8088
```

### Try the other wire formats

The parser handles every FORMAT-word combination; the simulator can emit them:

```bash
python -m simulator.pmu_sim --int        # 16-bit integer phasors instead of float
python -m simulator.pmu_sim --rect       # rectangular instead of polar
python -m simulator.pmu_sim --int --rect # integer rectangular
```

---

## How the protocol works (the short version)

Every frame shares a common header and a CRC-CCITT trailer:

```
SYNC(2)  FRAMESIZE(2)  IDCODE(2)  SOC(4)  FRACSEC(4)  … payload …  CHK(2)
 └ 0xAA + type/version          └ UNIX sec  └ sub-second + time-quality
```

**The stateful part — and the heart of the project:** a data frame cannot be
parsed on its own. The gateway must first complete a handshake:

```
connect ─▶ send "SEND CFG-2" ─▶ receive CFG-2 ─▶ send "DATA ON" ─▶ stream data
```

The **CFG-2** frame is the schema. Its per-PMU **FORMAT** word decides how every
later data frame is laid out:

| FORMAT bit | 0 | 1 |
|-----------:|---|---|
| 3 | phasors rectangular | phasors **polar** |
| 2 | phasors 16-bit int | phasors **float32** |
| 1 | analogs 16-bit int | analogs float32 |
| 0 | FREQ/DFREQ 16-bit int | FREQ/DFREQ float32 |

The **FRACSEC** word carries the sub-second timestamp: the low 24 bits are a
raw count, divided by **TIME_BASE** (here 1 000 000) to get the fraction of a
second — microsecond resolution.

`c37118/constants.py` documents every magic number; the decoder reads like the
standard's frame tables.

---

## Repository layout

```
c37118/                  shared protocol codec — the PORTABLE CORE
├── constants.py         every bitmask / code from the standard
├── crc.py               CRC-CCITT (encode + verify)
├── frames.py            typed frame dataclasses
├── encoder.py           dataclasses → bytes  (used by the simulator)
├── decoder.py           bytes → dataclasses  (→ becomes ESP32 C)
├── framing.py           split a TCP byte stream into whole frames
└── measurements.py      decoded frame → browser JSON contract
simulator/
├── grid_model.py        synthetic three-phase source (animated)
└── pmu_sim.py           fake PMU: TCP server + command handshake
gateway/
├── ws.py                minimal stdlib WebSocket server
├── client.py            C37.118 client + handshake state machine
└── server.py            orchestrator: client + WS publisher + broadcast
webapp/
├── index.html           single-file UI: phasor diagram, PMU tabs, trend charts
└── static_server.py     trivial HTTP host
firmware/                ESP32-S3 port (C core + ESP-IDF app + host test)
tests/                   18 tests: CRC, round-trip, framing, E2E, WebSocket
run_all.py               launch everything
```

The web UI supports **multiple PMUs** (a station selector) and **live trend
charts** (scrolling frequency and voltage-magnitude strips). The simulator emits
two PMUs by default; use `--pmus N` to change that.

---

## Testing

```bash
python -m unittest discover -s tests
```

The strategy is **round-trip + end-to-end**:

- The encoder and decoder are inverses, so `decode(encode(x)) == x` validates
  both at once — across float/int and polar/rectangular layouts.
- `test_integration.py` runs the **real** gateway client against the **real**
  simulator over a TCP socket (handshake, framing, CRC, decode).
- `test_websocket.py` drives the full chain through the hand-rolled WebSocket
  layer with a minimal browser stand-in.

---

## ESP32-S3 firmware

The port lives in [`firmware/`](firmware/) and is already written:

- `firmware/components/c37118/` — a **C99 port** of `decoder.py`, `crc.py`,
  `framing.py`, and `constants.py`: pure, allocation-free, no ESP dependencies.
- `firmware/main/` — the ESP-IDF app: TCP client + handshake (`pmu_client.c`),
  embedded HTTP + WebSocket server (`web_server.c`), and a JSON builder
  (`json_build.c`) that reproduces the exact `measurements.py` contract.
- `firmware/host_test/` — compiles the C core with plain gcc and decodes a
  **Python-generated frame**, asserting identical values. Run `make` there to
  prove the C and Python codecs agree, no hardware required.

The same `webapp/index.html` is embedded into flash and served from the device,
so the firmware and the desktop show an identical dashboard. See
[`firmware/README.md`](firmware/README.md) for build/flash instructions.

---

## Author

**Vlad Bordei** · <bordeivlad@gmail.com> · https://github.com/p-vbordei

## License

Licensed under the **Apache License, Version 2.0**. See [LICENSE](LICENSE) and
[NOTICE](NOTICE). You may use, modify, and distribute this software, including
for commercial purposes, under the terms of that license.
