# 3P LV (SG0XLP3)

Versions are the middle part of `Device MAIN Firmware Version` (register 15).

## Differences

| Registers | Entities | Condition | Behaviour | Package | Status |
|---|---|---|---|---|---|
| 104 | Zero Export Power | MAIN 1184 and newer | Signed, negative values can be set | Reads signed, accepts -500 to 500 W on every version | reported: SUN-12K-SG05LP3, MAIN 1184, protocol version unknown, -60 W read wrong as 65476 before the register was signed ([#144](https://github.com/Lewa-Reka/esphome-deye-inverter/issues/144)) |
| 104 | Zero Export Power | MAIN 1183 and older | Negative values are unreliable: unstable over Modbus on 1135, without effect when set on the LCD on 1183 ([DeyeFirmware](https://github.com/Mights001/DeyeFirmware), not checked here) | Not limited: do not set values below 20 W, or update the inverter | reported: model and protocol version unknown |

[DeyeFirmware](https://github.com/Mights001/DeyeFirmware) is a community collection of firmware files. Its README, wiki and issues give hints about changes between versions, but it is not a complete change log.

## Open questions

| Registers | Entity | Report | Missing |
|---|---|---|---|
| 133, 636, 667 | Power Losses | With a smart load on, losses read about -3100 W while the generator port read about +3300 W, so output power seems to include the smart load; the microinverter case is not measured ([#126](https://github.com/Lewa-Reka/esphome-deye-inverter/issues/126)) | PV, battery, generator port and output power read at the same moment, with model and MAIN version, for each Generator Port Use |
| 104 | Zero Export Power | The range of -500 to 500 W comes from user reports outside this project, with model and protocol version unknown; one user could not go below -20 W on MAIN 1184 | The limits on the screen, with model, MAIN and HMI version |
