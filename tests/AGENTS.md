# Tests

The packages are compiled for Linux (ESPHome `host` platform) and talk to a simulated inverter over a virtual serial port. The test plays Home Assistant over the ESPHome API.

Run: `uvx --with pytest --from esphome python -m pytest tests`. Needs `g++`.

- `*.yaml` in this folder: configurations compiled for ESP32 by `build-ci.yaml`.
- `host/`: the same families for Linux. `base.yaml` removes only what Linux does not have.
- `sim/inverter.py`: registers, recorded reads and writes, faults (`silent`, `broken_crc`, `rejected`).
- `conftest.py`: `run(family, registers)` starts both sides and returns `(firmware, inverter)`.
- `snapshots/`: every entity for one fixed set of registers.

## What the build changes

The copy that is compiled has no `board_diagnostic.yaml` (it needs WiFi) and refreshes template entities every second. Safe mode starts after 3 s. Everything else is the shipped code.

## Rules

- **A passing test does not show what a register means.** The simulator returns what we typed in. A scale or address still needs evidence from an inverter.
- A bug fix comes with a test that fails without the fix.
- A known bug is `xfail(strict=True)` with the issue number or cause. Remove the mark in the PR that fixes it.
- Do not delete or skip a test to make a change pass.
- Assert on `inverter.writes` for anything that writes: the exact registers, nothing more.
- Update snapshots only for an intended change (`UPDATE_SNAPSHOTS=1`) and list the changed entities in the PR.
- Undefined C++ conversions, memory, WiFi, timing and RS485 differ from a real ESP32 and are not covered.
