# 3P LV (SG0XLP3)

Versions are the middle part of `Device MAIN Firmware Version` (register 15).

## Differences

| Registers | Entities | Condition | Behaviour | Package | Status |
|---|---|---|---|---|---|
| 104 | Zero Export Power | SG05LP3, MAIN 1184 | Signed: -60 W reads as 65476: [#144](https://github.com/Lewa-Reka/esphome-deye-inverter/issues/144) | Signed, -500 to 500 W on every version | reported |
| 104 | Zero Export Power | MAIN 1183 and newer | Negative values can be set; the display also needs a recent HMI (about C05F or C070): [#144](https://github.com/Lewa-Reka/esphome-deye-inverter/issues/144) | Not checked against the version | reported |

## Open questions

| Registers | Entity | Report | Missing |
|---|---|---|---|
| 104 | Zero Export Power | The limits come from other projects and were not measured. [DeyeFirmware](https://github.com/Mights001/DeyeFirmware) notes also mention negative values on some older versions, and problems with them | The lowest value the inverter accepts, and what firmware older than 1183 does with a value below 20 W |
