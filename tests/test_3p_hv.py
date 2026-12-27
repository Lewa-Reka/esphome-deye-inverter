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

import pytest

DAILY_PV = 529


@pytest.mark.parametrize(("main", "expected"), [(0x1077, 12.3), (0x1096, 12.3), (0x1098, 123), (0x1134, 123)])
def test_energy_scale_follows_main_firmware(run, main, expected):
    firmware, _ = run("3p_hv", {15: main, DAILY_PV: 123})
    firmware.wait_for("Daily PV Production", expected)
    assert firmware.history["Daily PV Production"] == [pytest.approx(expected)]


UNLOCK = "Allow Remote Mode (AT YOUR OWN RISK)"


def test_remote_mode_is_not_written_while_locked(run):
    firmware, inverter = run("3p_hv", {1100: 1})
    firmware.wait_for("Remote mode", "Enable remote mode 1")
    firmware._command("select_command", "Remote mode", "Enable remote mode 2")
    firmware._command("select_command", "Battery side control", "SOC")
    firmware.number("Inverter output power phase ABC", 50)
    firmware.number("Remote mode watchdog time", 60)
    firmware.settle()
    assert inverter.writes == []


def test_remote_mode_can_be_disabled_while_locked(run):
    firmware, inverter = run("3p_hv", {1100: 1})
    firmware.wait_for("Remote mode", "Enable remote mode 1")
    firmware._command("select_command", "Remote mode", "Disable")
    firmware.wait_until(lambda: inverter.writes)
    assert inverter.writes == [(1100, 0)]


@pytest.mark.parametrize(
    ("name", "value", "written"),
    [
        ("Remote mode watchdog time", 60, (1101, 60)),
        ("Battery constant voltage mode", 500, (1107, 5000)),
        ("Battery constant power mode", -50, (1109, 0x10000 - 500)),
        ("Inverter output power phase ABC", 12.5, (1111, 125)),
        ("Remote Mode max solar power", 100, (1115, 1000)),
    ],
)
def test_remote_mode_setpoint_is_written_after_unlocking(run, name, value, written):
    firmware, inverter = run("3p_hv")
    firmware.wait_for(name)
    firmware.switch(UNLOCK, True)
    firmware.wait_for(UNLOCK, True)
    firmware.number(name, value)
    firmware.wait_until(lambda: inverter.writes)
    assert inverter.writes == [written]


def test_safe_mode_writes_the_defaults_and_disables_remote_mode(run):
    expected = [(108, 140), (142, 1), (143, 1200), (145, 1), (179, 0), (1100, 0)]
    firmware, inverter = run("3p_hv", {108: 200, 143: 500, 142: 0, 145: 0, 179: 1, 1100: 1})
    firmware.wait_for("Remote mode", "Enable remote mode 1")
    firmware.wait_for("Maximum Battery Charge Current", 200)
    firmware.disconnect()
    firmware.wait_until(lambda: len(inverter.writes) >= len(expected), lambda: f"safe mode wrote {inverter.writes}")
    firmware.settle()
    assert sorted(inverter.writes) == expected


def test_zero_export_power_keeps_its_scale_and_minimum(run):
    firmware, inverter = run("3p_hv", {104: 5})
    firmware.wait_for("Zero Export Power", 50)
    firmware.number("Zero Export Power", -60)
    firmware.number("Zero Export Power", 100)
    firmware.wait_until(lambda: inverter.writes)
    assert inverter.writes == [(104, 10)]


def test_energy_is_unknown_until_the_firmware_version_was_read(run):
    firmware, inverter = run("3p_hv", {DAILY_PV: 123}, connect=False)
    inverter.rejected.add(15)
    firmware.connect()
    firmware.settle()
    assert "Daily PV Production" not in firmware.states
