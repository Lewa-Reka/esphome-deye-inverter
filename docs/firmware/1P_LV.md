# 1P LV (SG0XLP1)

"V119" is the [protocol document](<../modbus_communication_protocols/Modbus RTU single phase (1P) V119.pdf>).

## Differences

| Registers | Entities | Condition | Behaviour | Package | Status |
|---|---|---|---|---|---|
| 54 | AC power ratio (internal) | Model | Reads 10 on SG02LP1 10 kW and 0 on SG04LP1 6 kW | Selects the scales below | confirmed: [#123](https://github.com/Lewa-Reka/esphome-deye-inverter/issues/123) |
| 167-172, 176-178 | Grid, External CT and Load power | Register 54 | 10 W per unit when it reads 10, otherwise 1 W | Scaled by register 54 | confirmed: [#123](https://github.com/Lewa-Reka/esphome-deye-inverter/issues/123) |
| 191 | Battery Current | Register 54 | 0.1 A per unit when it reads 10, otherwise 0.01 A | Scaled by register 54 | confirmed: [#127](https://github.com/Lewa-Reka/esphome-deye-inverter/issues/127), [#167](https://github.com/Lewa-Reka/esphome-deye-inverter/issues/167), [#158](https://github.com/Lewa-Reka/esphome-deye-inverter/issues/158) |
| 190 | Battery Power | None | 1 W per unit, although V119 lists it with the registers scaled by 54 | Not scaled | reported: [#127](https://github.com/Lewa-Reka/esphome-deye-inverter/issues/127) |
| 53 | Max Solar Power | Firmware, boundary unknown | Older: power limit in W. Newer: hardware bitfield, with the limit in register 340 | Not handled: always writes register 53. Do not change it on newer firmware | protocol only |
| 268-273 | Time of Use SoC, Gen SoC | Newer firmware, seen on MAIN 4389-1516 | High byte holds the generator SoC, low byte the battery SoC | Bytes handled separately | confirmed: [#141](https://github.com/Lewa-Reka/esphome-deye-inverter/issues/141), [#157](https://github.com/Lewa-Reka/esphome-deye-inverter/issues/157) |

The scale of register 191 follows the model, not the firmware: SG02LP1 uses 0.1 A on protocol 2.1 and on 3.1 ([#127](https://github.com/Lewa-Reka/esphome-deye-inverter/issues/127)).

## Register layout

| Register | Layout | Source |
|---|---|---|
| 92, 95 | Total generator energy: low word in 92, high word in 95 | V119 |
| 195 | Generator signals: bits 0-3 relay, 4-7 switch, 8-11 power | V119 |
| 242 | Bits 0-1 grid and generator signal; the upper bits carry other data on some inverters | [#154](https://github.com/Lewa-Reka/esphome-deye-inverter/issues/154) |
| 248 | Bit 0 Time of Use, bits 1-7 Monday to Sunday, bit 8 work mode 3 | V119 |
| 274-279 | Bit 0 grid charge, bit 1 generator charge, bits 2-4 GM/BU/CH, bit 6 sell. Bit 6 is missing from V119. Charge and sell can be active together | [#125](https://github.com/Lewa-Reka/esphome-deye-inverter/issues/125), [#157](https://github.com/Lewa-Reka/esphome-deye-inverter/issues/157) |
| 280 | Bit 0 microinverter export cut-off, bit 4 generator peak shaving, bit 8 grid peak shaving, bit 12 generator on-grid. Bits 4 and 8 tested on hardware | [#157](https://github.com/Lewa-Reka/esphome-deye-inverter/issues/157) |
| 326 | Bit 0 meter 1 CT, bits 1-3 phases A/B/C, bits 6-7 AC couple on grid/load side, bits 8-11 meter type, bit 12 meter 2 CT, bit 13 generator force open | V119, [#158](https://github.com/Lewa-Reka/esphome-deye-inverter/issues/158) |

Addresses that were wrong in earlier releases: Self Check Time is 21 (not 61), Generator Grid Side is 291 (not 280), Force Off Grid is 416 (not 281). Source: V119, [#158](https://github.com/Lewa-Reka/esphome-deye-inverter/issues/158).

## Open questions

| Registers | Entity | Report | Missing |
|---|---|---|---|
| unknown | Generator peak shaving | Turning it on drops the output to 120 V on SG05LP1 6 kW, MAIN 4389-1516, project v0.14: [#141](https://github.com/Lewa-Reka/esphome-deye-inverter/issues/141) | A retest on v0.16.0 or newer, where register 280 is written bit by bit |
| 53 | Max Solar Power | Writing it on newer firmware may change a hardware setting | The first version that uses register 340 |
