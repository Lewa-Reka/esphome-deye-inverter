# 3P LV (SG0XLP3)

Versions are the middle part of `Device MAIN Firmware Version` (register 15).

## Differences

| Registers | Entities | Condition | Behaviour | Package | Status |
|---|---|---|---|---|---|
| 104 | Zero Export Power | MAIN 1184 and newer | Signed, negative values can be set | Reads signed, accepts -500 to 500 W | confirmed: [#144](https://github.com/Lewa-Reka/esphome-deye-inverter/issues/144), [DeyeFirmware](https://github.com/Mights001/DeyeFirmware) |
| 104 | Zero Export Power | MAIN 1183 and older | Negative values are unreliable: unstable over Modbus on 1135, without effect when set on the LCD on 1183 ([DeyeFirmware](https://github.com/Mights001/DeyeFirmware), not checked here) | Accepts 0 to 500 W, negative writes are skipped | reported |

[DeyeFirmware](https://github.com/Mights001/DeyeFirmware) is a community collection of firmware files. Its README, wiki and issues give hints about changes between versions, but it is not a complete change log.

## Open questions

| Registers | Entity | Report | Missing |
|---|---|---|---|
| 104 | Zero Export Power | The range of -500 to 500 W comes from user reports outside this project; one user could not go below -20 W on MAIN 1184 | The limits on the screen of other models and versions |
