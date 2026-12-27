# Firmware and model differences

Deye changes register scales and meanings between inverter models and firmware versions, usually without announcing it. These files record what is known, so a reading can be explained without searching old issues.

- [1P LV](1P_LV.md): SG0XLP1
- [3P LV](3P_LV.md): SG0XLP3
- [3P HV](3P_HV.md): SG0XHP3

Where the "Package" column says a scale is chosen, it happens automatically and you do not need to set a version. Other differences are not handled yet; check the table before changing such a setting.

## Finding your version

- **3P:** the `Device MAIN Firmware Version` entity, for example `3002-1134-1E10`. The files here use the middle part: MAIN `1134`.
- **1P:** the `Device Control Board Firmware Version` and `Device Protocol Version` entities, or the inverter's display menu.

## Changes between firmware versions

[Mights001/DeyeFirmware](https://github.com/Mights001/DeyeFirmware) collects Deye firmware files. Its wiki, issues and discussions hint at what changed between versions. It is not a full change log, so confirm a difference on an inverter before relying on it.

## Status

| Status | Meaning |
|---|---|
| confirmed | Measured on hardware and backed by more than one inverter or source |
| reported | Seen on one inverter, or inferred from a confirmed case |
| protocol only | Taken from the Deye document, not measured |

## Reporting a difference

[Open an issue](https://github.com/Lewa-Reka/esphome-deye-inverter/issues/new/choose) with the inverter model, the full MAIN and HMI versions, the value in Home Assistant and the value on the inverter screen at the same moment. Reports that a reading is **correct** on a listed version help too.
