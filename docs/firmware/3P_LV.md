# 3P LV (SG0XLP3)

Versions are the middle part of `Device MAIN Firmware Version` (register 15).

## Differences

None recorded.

## Open questions

| Registers | Entity | Report | Missing |
|---|---|---|---|
| 104 | Zero Export Power | A setting of -60 W reads as 65476 on SG05LP3, MAIN 1184, so the register is signed there. The package does not support negative values yet and accepts only 20 to 500 W: [#144](https://github.com/Lewa-Reka/esphome-deye-inverter/issues/144) | Whether older firmware accepts negative values |
