# Tests

The packages are compiled for Linux (ESPHome `host` platform) and talk to a simulated inverter over a virtual serial port. The test plays Home Assistant over the ESPHome API.

Run: `uvx --with pytest --from esphome python -m pytest tests`. Needs `g++`. Add `-k 1p_lv`, `-k 3p_lv` or `-k 3p_hv` for one family; the three can run in parallel.

- `*.yaml` in this folder: configurations compiled for ESP32 by `build-ci.yaml`.
- `host/`: the same families for Linux. `base.yaml` removes only what Linux does not have.
- `sim/inverter.py`: registers, recorded reads and writes, faults (`silent`, `broken_crc`, `rejected`).
- `sim/inverter.py` takes `fill` for registers that are not set; `writes` also holds rejected ones. `on_read[register]` runs once while the answer to a read is on its way.
- `conftest.py`: `run(family, registers)` starts both sides and returns `(firmware, inverter)`. A crash of the firmware fails the test with its log.
- `snapshots/`: every entity for one fixed set of registers.

## What the build changes

- No `board_diagnostic.yaml`, because it needs WiFi.
- Template entities refresh every second instead of every minute, grid settings every 5 s instead of 60 s, and safe mode starts after 3 s. The inverter itself is polled every 5 s, as shipped.
- One full read takes about 4 s, so `settle()` waits for 6 quiet seconds. Do not shorten it.
- A lock per family lets several runs share one computer; they wait for each other.
- Out-of-range access to strings and containers stops the program (`_GLIBCXX_ASSERTIONS`), and `char` is unsigned as on the ESP32.

## Rules

- **A passing test does not show what a register means.** The simulator returns what we typed in. A scale or address still needs evidence from an inverter.
- A bug fix comes with a test that fails without the fix.
- A known bug is `xfail(strict=True)` with the issue number or cause. Remove the mark in the PR that fixes it.
- Do not delete or skip a test to make a change pass.
- Assert on `inverter.writes` for anything that writes: the exact registers, nothing more.
- Update snapshots only for an intended change (`UPDATE_SNAPSHOTS=1`) and list the changed entities in the PR.
- Undefined C++ conversions, memory limits, WiFi and RS485 differ from a real ESP32 and are not covered.
