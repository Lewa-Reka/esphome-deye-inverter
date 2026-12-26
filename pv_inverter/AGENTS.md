# Inverter packages

## Families

| Family | Entry file | Packages |
|---|---|---|
| 1P LV | `deye_hybrid_1p_lv.yaml` | `packages/deye_hybrid_1p/` |
| 3P LV | `deye_hybrid_3p_lv.yaml` | `packages/deye_hybrid_3p/` |
| 3P HV | `deye_hybrid_3p_hv.yaml` | 3P LV + overrides in `packages/deye_hybrid_3p/_hv.yaml` |

- 1P and 3P have **separate register maps**. Never copy an address or scale between them.
- HV differences go only into `_hv.yaml`, through `!extend`. An entity needs an `id` to be extended.
- There is one package per family for every firmware. Do not fork files per version.

## Changing a scale or address

1. Read `docs/firmware/<family>.md`. The answer or a conflicting report may already be there.
2. Collect evidence: inverter model, MAIN firmware, raw register value, value on the inverter screen.
3. One inverter does not justify a change for the whole family. Find out whether the model or the firmware makes the difference.
4. Choose the scale at runtime from the first source that works:
   1. a register that states the scale (1P: `ac_power_ratio`, register 54),
   2. the firmware version (3P: `device_firmware_raw_15`, hex digits, so MAIN 1098 is `0x1098`),
   3. a user substitution, only when neither exists.
5. Until that source has been read, publish nothing: `if (std::isnan(...)) return {};`.
6. Put a lambda shared by several entities into `substitutions` as `func_*`.

## Entities

Match the nearest existing entity in the same file.

- Before adding an address, search the family for it. Two entities writing one register overwrite each other.
- `name` and `id` are public: renaming breaks users' dashboards and history.
- Writes use `use_write_multiple: true`.
- Internal helpers: `internal: true`. Rarely used entities: `disabled_by_default: true`.
- Energy counters: `state_class: total_increasing`. Power, voltage, current: `measurement`.
- Use substitutions such as `${modbus_controller_id}`. Never hardcode pins or the inverter address.

## Registers with several fields

A plain `modbus_controller` switch with `bitmask` writes `state ? bitmask : 0` and clears the other bits. For a shared register:

- keep the raw value in one internal entity,
- change only your own bits and write the whole word back,
- keep the written value for 3 s with `${func_remember_write}` and `${func_keep_recent_write}`: a read that was already on its way returns the old word, and the next change would undo this one,
- skip the write until the register was read: start the `write_lambda` of the raw entity with `${func_require_first_read}`. A `number` starts at 0, not NaN, so `isnan()` does not detect this.

Follow the Time of Use switches in `packages/deye_hybrid_1p/tou.yaml`.
