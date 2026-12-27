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

import subprocess
from pathlib import Path

import pytest
import yaml

TIME_SYNC = Path(__file__).resolve().parent.parent / "pv_inverter/packages/deye_hybrid_3p/time_sync.yaml"
SAFE_WRITES = [(108, 140), (143, 12000), (142, 1), (145, 1), (179, 0)]


@pytest.mark.parametrize(
    ("value", "enabled"),
    [(value, True) for value in ("True", "true", "TRUE", "on", "On", "1")]
    + [(value, False) for value in ("False", "false", "off", "0", "")],
)
def test_scheduled_time_sync_accepts_the_value(tmp_path, value, enabled):
    package = yaml.safe_load(TIME_SYNC.read_text(encoding="utf-8-sig"))
    condition = package["time"][0]["on_time"][0]["then"][0]["if"]["condition"]["lambda"]
    body = condition.replace("${enable_sync_time}", value)
    source = tmp_path / "condition.cpp"
    source.write_text(f"#include <cstring>\n#include <string>\nint main() {{\n{body}\n}}\n")
    program = tmp_path / "condition"
    subprocess.run(["g++", str(source), "-o", str(program)], check=True)
    assert subprocess.run([str(program)]).returncode == int(enabled)


def test_safe_mode_writes_the_defaults_after_home_assistant_disconnects(run):
    firmware, inverter = run("3p_lv", {108: 200, 143: 5000, 142: 0, 145: 0, 179: 1})
    firmware.wait_for("Maximum Battery Charge Current", 200)
    firmware.disconnect()
    firmware.wait_until(lambda: len(inverter.writes) >= len(SAFE_WRITES), lambda: f"safe mode wrote {inverter.writes}")
    firmware.settle()
    assert inverter.writes == SAFE_WRITES


def test_safe_mode_stays_off_when_home_assistant_returns(run):
    firmware, inverter = run("3p_lv")
    firmware.wait_for("Maximum Battery Charge Current")
    firmware.disconnect()
    firmware.connect()
    firmware.settle()
    assert inverter.writes == []


@pytest.mark.parametrize(
    ("gen_port_use", "daily", "total"),
    [(0, 9, 90), (1, 6, 60), (2, 9, 90)],
    ids=["generator input", "smart load", "microinverter"],
)
def test_power_losses_follow_the_generator_port_use(run, gen_port_use, daily, total):
    power = {636: 900, 667: 2000, 672: 1000}
    daily_energy = {520: 10, 526: 150, 529: 200, 536: 30}
    total_energy = {522: 100, 527: 1500, 534: 2000, 537: 300}
    firmware, _ = run("3p_lv", {133: gen_port_use, **power, **daily_energy, **total_energy})
    firmware.wait_for("Power Losses", 100)
    firmware.wait_for("Daily Losses", daily)
    firmware.wait_for("Total Losses", total)


def test_power_losses_are_unknown_without_a_generator_port_use(run):
    firmware, _ = run("3p_lv", {133: 3, 672: 100})
    firmware.wait_for("Power Losses", 100)
    firmware.settle()
    assert "Daily Losses" not in firmware.states
    assert "Total Losses" not in firmware.states


def test_zero_export_power_is_read_as_signed(run):
    firmware, _ = run("3p_lv", {104: 65476})
    firmware.wait_for("Zero Export Power", -60)


@pytest.mark.parametrize(("value", "raw"), [(-500, 65036), (-60, 65476), (0, 0), (5, 5)])
def test_zero_export_power_is_written(run, value, raw):
    firmware, inverter = run("3p_lv", {104: 100})
    firmware.wait_for("Zero Export Power", 100)
    firmware.number("Zero Export Power", value)
    firmware.wait_until(lambda: inverter.writes)
    assert inverter.writes == [(104, raw)]


def test_grid_peak_shaving_keeps_the_other_bits(run):
    firmware, inverter = run("3p_lv", {178: 0x2A08})
    firmware.wait_until(lambda: any(start <= 178 < start + count for start, count in inverter.reads))
    firmware.settle(1)
    firmware.switch("Grid Peak Shaving Enable", True)
    firmware.wait_until(lambda: inverter.writes)
    assert inverter.writes == [(178, 0x2A18)]


@pytest.mark.parametrize("name", ["Grid Peak Shaving Enable", "Time of Use Monday", "Time of Use 1 Grid Charge"])
def test_shared_register_is_not_written_before_it_was_read(run, name):
    firmware, inverter = run("3p_lv", silent=True)
    firmware.switch(name, True)
    firmware.settle()
    assert inverter.writes == []


def test_unlocked_grid_settings_are_not_written_before_they_were_read(run):
    firmware, inverter = run("3p_lv", silent=True)
    firmware.switch("Allow Changes (AT YOUR OWN RISK)", True)
    firmware.wait_for("Allow Changes (AT YOUR OWN RISK)", True)
    firmware.switch("P(f) FFR", True)
    firmware.settle()
    assert inverter.writes == []


def test_values_return_after_communication_was_lost(run):
    firmware, inverter = run("3p_lv", {588: 50})
    firmware.wait_for("Battery", 50)
    inverter.broken_crc = True
    inverter.registers[588] = 60
    firmware.settle()
    assert firmware.states["Battery"] == 50
    inverter.broken_crc = False
    firmware.wait_for("Battery", 60)


def test_grid_settings_are_not_written_while_locked(run):
    firmware, inverter = run("3p_lv", {185: 2530, 365: 0})
    firmware.wait_for("Grid Voltage High", 253)
    firmware.number("Grid Voltage High", 260)
    firmware.switch("P(U) Enable", True)
    firmware.settle()
    assert inverter.writes == []


def test_grid_settings_are_written_after_unlocking(run):
    firmware, inverter = run("3p_lv", {185: 2530})
    firmware.wait_for("Grid Voltage High", 253)
    firmware.switch("Allow Changes (AT YOUR OWN RISK)", True)
    firmware.wait_for("Allow Changes (AT YOUR OWN RISK)", True)
    firmware.number("Grid Voltage High", 260)
    firmware.wait_until(lambda: inverter.writes)
    assert inverter.writes == [(185, 2600)]


@pytest.mark.parametrize(
    ("register", "first", "second", "expected"),
    [(146, "Time of Use Monday", "Time of Use Tuesday", 0b110), (178, "Grid Peak Shaving Enable", "Generator Peak Shaving Enable", 0x14)],
)
def test_a_read_in_progress_does_not_undo_a_change(run, register, first, second, expected):
    firmware, inverter = run("3p_lv")
    firmware.settle()
    firmware.change_during_read(inverter, register, lambda: firmware.switch(first, True))
    firmware.switch(second, True)
    firmware.wait_until(lambda: len(inverter.writes) == 2)
    assert inverter.registers[register] == expected


def test_a_change_made_on_the_inverter_is_read_after_a_write(run):
    firmware, inverter = run("3p_lv")
    firmware.settle()
    firmware.switch("Time of Use Monday", True)
    firmware.wait_until(lambda: inverter.writes)
    inverter.registers[146] = 0b100
    firmware.wait_for("Time of Use Tuesday", True)
    firmware.wait_for("Time of Use Monday", False)
