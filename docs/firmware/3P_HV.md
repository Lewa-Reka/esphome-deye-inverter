# 3P HV (SG0XHP3)

Versions are the middle part of `Device MAIN Firmware Version` (register 15).

## Differences

| Registers | Entities | Condition | Behaviour | Package | Status |
|---|---|---|---|---|---|
| 514-516, 518, 520-522, 524, 526, 529, 534 | Battery, grid, load and PV energy | MAIN 1096 and older | 0.1 kWh per unit | Scale chosen from register 15 | confirmed: [#74](https://github.com/Lewa-Reka/esphome-deye-inverter/issues/74) |
| 514-516, 518, 520-522, 524, 526, 529, 534 | Battery, grid, load and PV energy | MAIN 1098 and newer | 1 kWh per unit | Scale chosen from register 15 | confirmed on 1098, 1100, 1122, 1134: [#74](https://github.com/Lewa-Reka/esphome-deye-inverter/issues/74), [#118](https://github.com/Lewa-Reka/esphome-deye-inverter/issues/118), [#133](https://github.com/Lewa-Reka/esphome-deye-inverter/issues/133), [#156](https://github.com/Lewa-Reka/esphome-deye-inverter/issues/156), [DeyeFirmware 11](https://github.com/Mights001/DeyeFirmware/issues/11) |
| 527, 536, 537 | Total Consumption, generator energy | as above | Assumed to follow the other energy counters | Scale chosen from register 15 | reported |

The energy entities stay unknown until register 15 has been read, because a wrong scale would corrupt the history of the counters.

## Open questions

| Registers | Entity | Report | Missing |
|---|---|---|---|
| 636, 667 | Power Losses | That output power is measured before the generator port is not measured on HV ([#126](https://github.com/Lewa-Reka/esphome-deye-inverter/issues/126)) | PV, battery, generator port and output power read at the same moment, with model and MAIN version, for each Generator Port Use |
| 133, 536-538 | Daily Losses, Total Losses | How the generator counters count with SmartLoad Output and Micro Inverter Input is not measured on HV ([#126](https://github.com/Lewa-Reka/esphome-deye-inverter/issues/126)) | Generator, load and other energy counters over a day in each mode, with model and MAIN version |
| 1100-1115 | [Remote mode](../REMOTE_MODE.md) (optional package) | Reported to work on SG01HP3: [#148](https://github.com/Lewa-Reka/esphome-deye-inverter/pull/148) | MAIN version, behaviour of modes 2 and 3 and of the watchdog |
| 216 | Battery BMS Current | Reads 10 times too high on MAIN 1077: [#165](https://github.com/Lewa-Reka/esphome-deye-inverter/issues/165) | The same comparison on MAIN 1098 or newer |
