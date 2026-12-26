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


def test_energy_is_unknown_until_the_firmware_version_was_read(run):
    firmware, inverter = run("3p_hv", {DAILY_PV: 123}, connect=False)
    inverter.rejected.add(15)
    firmware.connect()
    firmware.settle()
    assert "Daily PV Production" not in firmware.states
