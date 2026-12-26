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

"""Every entity of every family for one fixed set of registers.

A changed scale, address or name shows up as a difference. After an intended change run
`UPDATE_SNAPSHOTS=1 pytest tests/test_snapshot.py` and review the diff."""

import json
import os
from pathlib import Path

import pytest

SNAPSHOTS = Path(__file__).parent / "snapshots"
FIRMWARE = {"1p_lv": {54: 0}, "3p_lv": {15: 0x1184}, "3p_hv": {15: 0x1134}}


def readable(value):
    return float(f"{value:.6g}") if isinstance(value, float) else value


@pytest.mark.parametrize("family", FIRMWARE)
def test_all_entities(run, family):
    firmware, _ = run(family, FIRMWARE[family], fill=lambda address: address)
    states = {name: readable(value) for name, value in sorted(firmware.settle().items())}
    path = SNAPSHOTS / f"{family}.json"
    if os.environ.get("UPDATE_SNAPSHOTS"):
        path.parent.mkdir(exist_ok=True)
        path.write_text(json.dumps(states, indent=1, ensure_ascii=False) + "\n")
    assert states == json.loads(path.read_text())
