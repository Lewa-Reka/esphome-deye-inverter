# AGENTS.md

ESPHome YAML packages that expose Deye hybrid inverters to Home Assistant over Modbus RTU. There is no application code: the product is YAML with short C++ lambdas.

## Layout

- `pv-inverter*.yaml`: user entry points.
- `devices/`: board presets and factory images.
- `pv_inverter/`: the packages. Read `pv_inverter/AGENTS.md` before editing.
- `docs/firmware/`: what differs between inverter models and firmware versions. Read the file for the affected family before changing any register, and update it in the same PR.
- `docs/modbus_communication_protocols/`: vendor protocol documents.
- `tests/`: configurations built by CI, and simulation tests. Read `tests/AGENTS.md` before editing.
- `ai-agent`, `tools/ai-agent/`: Lewa Reka AI Agent, which drafts answers to issues. Read `tools/ai-agent/AGENTS.md` before editing.

## Rules

- **No comments in code.** Use clear names; register knowledge belongs in `docs/firmware/`. Exceptions: license headers and hints in files users edit (`pv-inverter*.yaml`, `devices/`, the `substitutions` of `pv_inverter/deye_hybrid_*.yaml`).
- **Smallest diff that solves the problem.** No drive-by refactors, renames or reformatting. Keep the line endings of the file (many use CRLF).
- **Never guess a register, scale or bit.** Without evidence, ask for it.
- Code and documentation are in English.
- A change to an entity or parameter updates the matching file in `docs/`.
- New YAML files start with the Apache 2.0 header used in existing files.

## Safety

- Flash or OTA a device only when the user explicitly asks.
- Do not weaken safe mode (`set_safe_modbus_registers`) or the locks on grid settings.

- `.claude/settings.json` keeps Claude Code in this folder. Do not loosen it to get a task done; ask the maintainer.

## Validate

Run the simulation tests (`tests/AGENTS.md`) after any YAML change.

Compare the output with the same run on `main`: only the entities you meant to change may differ. CI runs only what the changed files can affect, by the filters in `.github/workflows/ci.yaml`, and everything every night. A new folder needs a filter there.

`esphome config` proves the YAML is valid, not that a register is right. Say which inverter a change was tested on, or that it was not tested on hardware.

## Commits and pull requests

- Title: `fix(1P): scale battery current by AC power ratio`. Scopes: `1P`, `3P`, `3P LV`, `3P HV`.
- One topic per PR.
- Description: what changed, why, and what it was tested on, in a few sentences. Do not narrate the diff or list steps taken.
- Mark breaking changes: a removed or renamed entity, or a value that will jump in Home Assistant history.
