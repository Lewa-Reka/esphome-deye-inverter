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

AC_POWER_RATIO, BATTERY_CURRENT = 54, 191
GENERATOR_SIGNALS = 195
TIME_OF_USE, TIME_OF_USE_1 = 248, 274


@pytest.mark.parametrize(("ratio", "expected"), [(10, 12.0), (0, 1.2)])
def test_battery_current_scale_follows_register_54(run, ratio, expected):
    firmware, _ = run("1p_lv", {AC_POWER_RATIO: ratio, BATTERY_CURRENT: 120})
    firmware.wait_for("Battery Current", expected)
    assert firmware.history["Battery Current"] == [pytest.approx(expected)]


@pytest.mark.parametrize(
    ("raw", "relay", "switch", "power"),
    [
        (0x000, "Disconnected (Not attached)", "Power Off", "Not Generating"),
        (0x111, "Closed (Actuation)", "Power On", "Generating"),
        (0x013, "Running & Closed", "Power On", "Not Generating"),
    ],
)
def test_generator_signals_are_decoded_from_register_195(run, raw, relay, switch, power):
    firmware, _ = run("1p_lv", {GENERATOR_SIGNALS: raw})
    states = firmware.settle()
    assert states["Generator Relay Status"] == relay
    assert states["Generator Switch Signal"] == switch
    assert states["Generator Power Signal"] == power


def test_time_of_use_switch_keeps_the_other_bits(run):
    firmware, inverter = run("1p_lv", {TIME_OF_USE: 0b1_0101_0100})
    firmware.wait_for("Time of Use Tuesday", True)
    firmware.switch("Time of Use", True)
    firmware.wait_until(lambda: inverter.writes)
    assert inverter.writes == [(TIME_OF_USE, 0b1_0101_0101)]


def test_charge_switch_keeps_the_sell_bit(run):
    firmware, inverter = run("1p_lv", {TIME_OF_USE_1: 0b100_0001})
    firmware.wait_for("Time of Use 1 Charge Enable", True)
    firmware.switch("Time of Use 1 Charge Enable", False)
    firmware.wait_until(lambda: inverter.writes)
    assert inverter.writes == [(TIME_OF_USE_1, 0b100_0000)]


@pytest.mark.parametrize("name", ["Time of Use", "Time of Use Monday", "Time of Use 1 Charge Enable", "Meter 1 CT Enable", "Grid Peak Shaving Enable"])
def test_shared_register_is_not_written_before_it_was_read(run, name):
    firmware, inverter = run("1p_lv", silent=True)
    firmware.switch(name, True)
    firmware.settle()
    assert inverter.writes == []


def test_time_of_use_soc_is_not_written_before_the_other_byte_was_read(run):
    firmware, inverter = run("1p_lv", silent=True)
    firmware.number("Time of Use 1 SoC", 50)
    firmware.number("Time of Use 1 Gen SoC", 50)
    firmware.settle()
    assert inverter.writes == []


@pytest.mark.parametrize(
    ("register", "first", "second", "expected"),
    [(248, "Time of Use Monday", "Time of Use Tuesday", 0b110), (274, "Time of Use 1 Charge Enable", "Time of Use 1 Gen Charge", 0b11)],
)
def test_a_read_in_progress_does_not_undo_a_change(run, register, first, second, expected):
    firmware, inverter = run("1p_lv")
    firmware.settle()
    firmware.change_during_read(inverter, register, lambda: firmware.switch(first, True))
    firmware.switch(second, True)
    firmware.wait_until(lambda: len(inverter.writes) == 2)
    assert inverter.registers[register] == expected


def test_a_read_in_progress_does_not_undo_a_soc_change(run):
    firmware, inverter = run("1p_lv", {268: 40 << 8 | 20})
    firmware.wait_for("Time of Use 1 Gen SoC", 40)
    firmware.change_during_read(inverter, 268, lambda: firmware.number("Time of Use 1 SoC", 50))
    firmware.number("Time of Use 1 Gen SoC", 60)
    firmware.wait_until(lambda: len(inverter.writes) == 2)
    assert inverter.registers[268] == 60 << 8 | 50



def test_time_of_use_soc_keeps_the_other_byte(run):
    firmware, inverter = run("1p_lv", {268: 40 << 8 | 20})
    firmware.wait_for("Time of Use 1 Gen SoC", 40)
    firmware.number("Time of Use 1 SoC", 50)
    firmware.wait_until(lambda: inverter.writes)
    assert inverter.writes == [(268, 40 << 8 | 50)]


def test_total_energy_bought_accepts_a_first_reading_above_1000_kwh(run):
    firmware, inverter = run("1p_lv", {78: 18216, 80: 0})
    firmware.wait_for("Total Energy Bought", 1821.6, timeout=12)
    inverter.registers[78] = 38216
    seen = len(inverter.reads)
    firmware.wait_until(lambda: any(start <= 78 < start + count for start, count in inverter.reads[seen:]))
    assert firmware.settle()["Total Energy Bought"] == pytest.approx(1821.6)
