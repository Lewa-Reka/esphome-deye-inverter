import json
import shutil
import subprocess
import sys
import tempfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import yaml

FAMILIES = {"1P LV": "deye_hybrid_1p_lv", "3P LV": "deye_hybrid_3p_lv", "3P HV": "deye_hybrid_3p_hv"}
ENTITIES = ("sensor", "text_sensor", "binary_sensor", "number", "select", "switch", "button", "datetime")
WRITERS = ("number", "select", "switch", "button", "datetime")
WRITE_FIELDS = {"address", "bitmask", "register_type", "value_type", "multiply", "optionsmap", "min_value", "max_value", "step", "write_lambda",
                "use_write_multiple", "turn_on_action", "turn_off_action", "set_action", "on_press", "force_new_range", "custom_command"}
WRITING_SECTIONS = {"script", "interval", "time", "api", "modbus", "modbus_controller", "uart"}
IGNORED = {"esphome.project"}


class Loader(yaml.SafeLoader):
    pass


Loader.add_multi_constructor("!", lambda loader, tag, node: loader.construct_scalar(node) if isinstance(node, yaml.ScalarNode) else str(node))


def configuration(tree, file):
    with tempfile.TemporaryDirectory() as folder:
        shutil.copytree(Path(tree) / "pv_inverter", Path(folder) / "pv_inverter")
        for config in (Path(tree) / "tests").glob("*.yaml"):
            shutil.copy(config, folder)
        done = subprocess.run(["esphome", "config", f"{folder}/{file}.yaml"], capture_output=True, text=True)
    if done.returncode:
        raise SystemExit(f"{file} is not valid:\n{(done.stdout + done.stderr)[-2000:]}")
    return yaml.load(done.stdout, Loader)


def entities(config):
    found, names = {}, Counter()
    for kind in ENTITIES:
        for item in config.get(kind) or []:
            for part in parts(item):
                name = f"{kind}: {part.get('name') or part.get('id') or part['platform']}"
                names[name] += 1
                found[name if names[name] == 1 else f"{name} ({names[name]})"] = part
    return found


def parts(item):
    if "name" in item or "id" in item:
        return [item]
    nested = [{"platform": item.get("platform"), "part": key, **value} for key, value in item.items() if isinstance(value, dict) and "name" in value]
    return nested or [item]


def rest(config):
    found = {}
    for section, value in config.items():
        if section in ENTITIES or section == "substitutions":
            continue
        if isinstance(value, dict):
            found |= {f"{section}.{key}": inner for key, inner in value.items()}
        elif isinstance(value, list):
            found |= {f"{section}.{item.get('id', number) if isinstance(item, dict) else number}": item for number, item in enumerate(value)}
        else:
            found[section] = value
    return {key: value for key, value in found.items() if key not in IGNORED}


def register(name, entity):
    if not isinstance(entity.get("address"), int):
        return None
    return name.split(":")[0], entity["address"], entity.get("bitmask"), entity.get("value_type")


def shared_writers(found):
    plain = {}
    for name, entity in found.items():
        if name.split(":")[0] in WRITERS and entity.get("platform") == "modbus_controller" and "write_lambda" not in entity:
            plain.setdefault(entity.get("address"), []).append(name)
    return {address: names for address, names in plain.items() if len(names) > 1}


def compare(before, after):
    old, new = entities(before), entities(after)
    removed, added = [n for n in old if n not in new], [n for n in new if n not in old]
    renamed = {}
    for name in removed:
        match = [other for other in added if register(name, old[name]) and register(other, new[other]) == register(name, old[name])]
        if len(match) == 1:
            renamed[name] = match[0]
            added.remove(match[0])
    removed = [name for name in removed if name not in renamed]
    changed = {}
    for name in old:
        other = new.get(renamed.get(name, name))
        if other is not None:
            fields = {key: [old[name].get(key), other.get(key)] for key in {**old[name], **other} if old[name].get(key) != other.get(key) and not (name in renamed and key == "name")}
            if fields:
                changed[name] = fields
    settings = {key: [a.get(key), b.get(key)] for a, b in [(rest(before), rest(after))] for key in {**a, **b} if a.get(key) != b.get(key)}
    writer = lambda name: name.split(":")[0] in WRITERS
    writes = [n for n in [*removed, *added] if writer(n)] + [n for n, fields in changed.items() if writer(n) and WRITE_FIELDS & set(fields)]
    writes += [key for key in settings if key.split(".")[0] in WRITING_SECTIONS]
    known = shared_writers(old)
    clashes = {str(address): names for address, names in shared_writers(new).items() if set(names) != set(known.get(address, []))}
    templates = sorted(name for name in changed if old[name].get("platform") == "template")
    reads = [name for name in added if new[name].get("platform") == "modbus_controller" and not writer(name)]
    return {"removed": removed, "added": added, "renamed": renamed, "changed": changed, "settings": settings, "writes_changed": sorted(writes), "new_clashes": clashes, "templates": templates, "new_reads": reads}


def short(value):
    text = " ".join(str(value).split()).replace("|", "\\|").replace("`", "'")
    return "-" if value is None else f"`{text if len(text) <= 60 else text[:59] + '…'}`"


def pair(a, b):
    a, b = (None if value is None else " ".join(str(value).split()) for value in (a, b))
    if a and b:
        same = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
        if same > 25:
            a, b = f"…{a[same - 15:]}", f"…{b[same - 15:]}"
    return short(a), short(b)


def markdown(results):
    lines = []
    for family, result in results.items():
        rows = [(name, "removed", "", "") for name in result["removed"]] + [(name, "added", "", "") for name in result["added"]]
        rows += [(name, "renamed", short(name), short(other)) for name, other in result["renamed"].items()]
        rows += [(name, field, *pair(a, b)) for name, fields in result["changed"].items() for field, (a, b) in sorted(fields.items())]
        rows += [(name, "setting", *pair(a, b)) for name, (a, b) in result["settings"].items()]
        rows += [(f"register {address}", "two plain writers", "", ", ".join(names)) for address, names in result["new_clashes"].items()]
        if rows:
            lines += [f"**{family}**", "", "| Entity | Field | Before | After |", "|---|---|---|---|", *(f"| {' | '.join(row)} |" for row in rows[:40])]
            lines += [f"| … | {len(rows) - 40} more | | |"] if len(rows) > 40 else []
            lines += ["", f"Writes changed: {', '.join(result['writes_changed']) or 'none'}", ""]
    return "\n".join(lines) or "No entity changes."


def diff(before, after):
    jobs = [(tree, file) for file in FAMILIES.values() for tree in (before, after)]
    with ThreadPoolExecutor() as pool:
        configs = list(pool.map(lambda job: configuration(*job), jobs))
    return {family: compare(configs[2 * i], configs[2 * i + 1]) for i, family in enumerate(FAMILIES)}


if __name__ == "__main__":
    results = diff(sys.argv[1], sys.argv[2])
    print(json.dumps(results, indent=1, ensure_ascii=False, default=str) if "--json" in sys.argv else markdown(results))
