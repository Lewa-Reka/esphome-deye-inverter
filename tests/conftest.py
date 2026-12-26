# Copyright 2025 Lewa-Reka <lewareka.yt@gmail.com>
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

import asyncio
import fcntl
import shutil
import subprocess
import threading
import time
from collections import Counter
from pathlib import Path

import aioesphomeapi
from aioesphomeapi.model_conversions import STATE_TYPE_TO_INFO_TYPE
import pytest

from sim.inverter import Inverter

ROOT = Path(__file__).resolve().parent.parent
BUILD = ROOT / ".esphome" / "host-tests"
API_KEY = "MDEyMzQ1Njc4OTAxMjM0NTY3ODkwMTIzNDU2Nzg5MDE="
PORTS = {"1p_lv": 16053, "3p_lv": 16054, "3p_hv": 16055}
TIMEOUT = 20


class Firmware:
    def __init__(self, family, program, serial, home):
        self.family, self.program, self.serial, self.home = family, program, serial, home
        self.states = {}
        self.history = {}
        self._entities = {}
        self._process = None
        self._client = None

    def start(self):
        self._loop = asyncio.new_event_loop()
        self._thread = threading.Thread(target=self._loop.run_forever, daemon=True)
        self._thread.start()
        self._log = (self.home / "firmware.log").open("a")
        self._process = subprocess.Popen(
            [self.program], env={"HOME": str(self.home), "PATH": "/usr/bin:/bin"}, stdout=self._log, stderr=subprocess.STDOUT
        )

    def stop(self):
        self.disconnect()
        self._process.terminate()
        self._process.wait(10)
        self._log.close()
        self._loop.call_soon_threadsafe(self._loop.stop)
        self._thread.join()

    def assert_running(self):
        code = self._process.poll()
        if code is not None:
            raise RuntimeError(f"the firmware crashed with code {code}:\n{Path(self._log.name).read_text()[-2000:]}")

    def _run(self, coroutine):
        return asyncio.run_coroutine_threadsafe(coroutine, self._loop).result(TIMEOUT)

    def connect(self):
        deadline = time.monotonic() + TIMEOUT
        while True:
            self.assert_running()
            try:
                return self._run(self._connect())
            except aioesphomeapi.APIConnectionError:
                if time.monotonic() > deadline:
                    raise
                time.sleep(0.2)

    async def _connect(self):
        client = aioesphomeapi.APIClient("127.0.0.1", PORTS[self.family], None, noise_psk=API_KEY)
        await client.connect(login=True)
        self._client = client
        entities, _ = await client.list_entities_services()
        unique = Counter(e.name for e in entities)
        kind = lambda e: type(e).__name__.removesuffix("Info").lower()
        self._entities = {e.name if unique[e.name] == 1 else f"{e.name} ({kind(e)})": e for e in entities}
        names = {(type(e), e.device_id, e.key): name for name, e in self._entities.items()}

        def on_state(state):
            info = STATE_TYPE_TO_INFO_TYPE.get(type(state))
            name = names.get((info, state.device_id, state.key))
            if name and getattr(state, "missing_state", False):
                self.states.pop(name, None)
            elif name:
                value = value_of(state)
                self.states[name] = value
                self.history.setdefault(name, []).append(value)

        client.subscribe_states(on_state)

    def disconnect(self):
        if self._client:
            self._run(self._client.disconnect())
            self._client = None

    def wait_for(self, name, expected=None, timeout=TIMEOUT):
        assert name in self._entities, f"no entity {name!r}"

        def reached():
            value = self.states.get(name)
            return value is not None and (expected is None or value == pytest.approx(expected))

        self.wait_until(reached, lambda: f"{name} is {self.states.get(name, 'unknown')}, expected {expected}", timeout)

    def switch(self, name, on):
        self._command("switch_command", name, on)

    def change_during_read(self, inverter, register, change):
        def act():
            change()
            time.sleep(0.3)

        inverter.on_read[register] = act
        self.wait_until(lambda: inverter.writes, lambda: "the change was not written")

    def number(self, name, value):
        self._command("number_command", name, value)

    def _command(self, command, name, value):
        entity = self._entities[name]

        async def send():
            getattr(self._client, command)(entity.key, value, device_id=entity.device_id)

        self._run(send())

    def wait_until(self, condition, message=lambda: "timed out", timeout=TIMEOUT):
        deadline = time.monotonic() + timeout
        while not condition():
            self.assert_running()
            assert time.monotonic() < deadline, message()
            time.sleep(0.05)

    def settle(self, quiet=6):
        seen, start = {}, time.monotonic()
        since = start
        while time.monotonic() - since < quiet:
            self.assert_running()
            assert time.monotonic() - start < TIMEOUT, f"still changing: {changed}"
            current = dict(self.states)
            if seen != current:
                changed = {name for name in current if seen.get(name) != current[name]}
                seen, since = current, time.monotonic()
            time.sleep(0.1)
        return {name: seen.get(name) for name in self._entities}


def value_of(state):
    if isinstance(state, aioesphomeapi.TimeState):
        return f"{state.hour:02}:{state.minute:02}"
    return None if state.state != state.state else state.state


def refresh_templates_every_second(package):
    lines, section, template = [], "", False
    for line in package.read_text(encoding="utf-8-sig").splitlines():
        if line and line[0].isalpha():
            section = line.split(":")[0]
        if line.startswith("  - "):
            template = section in ("sensor", "text_sensor", "datetime", "select") and line.strip() == "- platform: template"
        if template and line.startswith("    update_interval:"):
            continue
        lines.append(line)
        if template and line.startswith("  - "):
            lines.append("    update_interval: 1s")
    package.write_text("\n".join(lines) + "\n")


def build(family):
    source = BUILD / family
    serial = Path("/tmp") / f"deye-test-{family}"
    for folder in ("pv_inverter", "tests"):
        shutil.copytree(ROOT / folder, source / folder, dirs_exist_ok=True, ignore=shutil.ignore_patterns("__pycache__"))
    (source / "pv_inverter/shared/board_diagnostic.yaml").write_text("{}\n")
    for package in (source / "pv_inverter/packages").rglob("*.yaml"):
        refresh_templates_every_second(package)
    config = source / "tests/host" / f"{family}.yaml"
    command = ["esphome", "-s", "uart_port", str(serial), "-s", "api_port", str(PORTS[family]), "compile", str(config)]
    done = subprocess.run(command, capture_output=True, text=True)
    assert done.returncode == 0, (done.stdout + done.stderr)[-4000:]
    return config.parent / ".esphome/build/deye-inverter/.pioenvs/deye-inverter/program", serial


@pytest.fixture(scope="session")
def firmware_of():
    built = {}

    def get(family):
        if family not in built:
            built[family] = build(family)
        return built[family]

    return get


@pytest.fixture
def run(firmware_of, tmp_path):
    running = []

    def start(family, registers=None, connect=True, silent=False, fill=lambda address: 0):
        lock = open(f"/tmp/deye-test-{family}.lock", "w")
        running.append(lock.close)
        fcntl.flock(lock, fcntl.LOCK_EX)
        program, serial = firmware_of(family)
        inverter = Inverter(str(serial), registers, fill=fill)
        inverter.silent = silent
        firmware = Firmware(family, program, serial, tmp_path)
        inverter.__enter__()
        running.append(lambda: inverter.__exit__())
        firmware.start()
        running.append(firmware.stop)
        if connect:
            firmware.connect()
        return firmware, inverter

    yield start
    for stop in reversed(running):
        stop()
