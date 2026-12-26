# Remote mode (3P HV, optional)

Remote mode hands control of the inverter to an external controller, such as an energy management system (EMS). It is not a supported way of changing a few settings: the inverter follows the controller instead of much of its own configuration. Deye does not document it well.

The normal way to manage energy is through Time of Use, battery settings and System Work Mode. Use remote mode only if you need something those cannot do.

## Risks

| Risk | Detail |
|---|---|
| Grid limits are ignored | The grid export limit set on the inverter is not respected. A wrong command can blow the fuses of your grid connection. |
| Grid code | The inverter can work against your local grid code or your agreement with the grid operator. |
| Your controller is the only limit | Configure the correct limits in the EMS, or clamp every command before sending it. |
| Modes 2 and 3 | Their difference from mode 1 is unknown. They may apply even fewer limits. |
| Partial updates | Each entity is written on its own. A failed write leaves a mix of old and new values. |
| Watchdog | How the inverter behaves when the watchdog time runs out has not been verified. Do not rely on it. |

With remote mode 1, the inverter was reported to still obey the limits of the battery BMS.

## Tested hardware

Remote mode registers were reported to work by one user on a SUN-15K-SG01HP3-EU-AM2 (firmware version not reported). 3P LV (SG0XLP3) and 1P inverters are not verified; do not add this package to them.

## Installation

The package is not enabled by default. Add it next to the inverter package:

```yaml
packages:
  pv_inverter:
    url: https://github.com/Lewa-Reka/esphome-deye-inverter
    refresh: 12h
    files: pv_inverter/deye_hybrid_3p_hv.yaml
  remote_mode:
    url: https://github.com/Lewa-Reka/esphome-deye-inverter
    refresh: 12h
    files: pv_inverter/packages/deye_hybrid_3p/remote.yaml
```

In Home Assistant you get a device named `{friendly_name} Remote Mode`.

## Lock

Writes are blocked unless **Allow Remote Mode (AT YOUR OWN RISK)** is on. It is off after every restart of the ESP board.

- Selecting `Disable` in **Remote mode** works even while locked.
- Turning the lock off does **not** end remote mode. Select `Disable` for that.
- A restart of the ESP board does not end remote mode either.

## Safe mode

When Home Assistant stays disconnected longer than `safe_mode_delay`, safe mode also sets **Remote mode** to `Disable`, so that the safe settings apply again. This needs a working ESP board and Modbus connection.

## Order of writes

1. Turn on the lock.
2. Write the setpoints.
3. Write the control selects (**Battery side control**, **AC power control mode**, **Inverter output power control mode**).
4. Select the remote mode last.

When changing the control mode while remote mode is active, write the new setpoints first and the control mode last.

## Entities

| Register | Entity | Range |
|---|---|---|
| 1100 | Remote mode | Disable, remote mode 1, 2, 3 |
| 1101 | Remote mode watchdog time | 10 to 65535 |
| 1104 | Inverter output power control mode | AC side, battery side, grid side |
| 1105 | Battery side control | Power, SOC, Voltage+Current, Power+SOC |
| 1106 | AC power control mode | 3 phase together, each phase independent |
| 1107 | Battery constant voltage mode | 150 to 710 V |
| 1108 | Battery constant current mode | 0 to 200 A |
| 1109 | Battery constant power mode | -120 to 120 % |
| 1110 | Battery constant SOC mode | 0 to 100 % |
| 1111 | Inverter output power phase ABC | -120 to 120 % |
| 1112-1114 | Inverter output power phase A, B, C | -120 to 120 % |
| 1115 | Remote Mode max solar power | 0 to 200 % |
