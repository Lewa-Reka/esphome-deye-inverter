import ast
import base64
import json
import subprocess
import sys
import tempfile
from pathlib import Path

from defusedxml import ElementTree

import patch
from drafts import folder as kept
from drafts import staged


def outcomes(report):
    found = {}
    for case in ElementTree.parse(report).iter("testcase"):
        kinds = {child.tag for child in case}
        found[f"{case.get('classname')}::{case.get('name')}"] = "fail" if kinds & {"failure", "error"} else "skip" if "skipped" in kinds else "pass"
    return found


def functions(text):
    return {node.name: ast.dump(node) for node in ast.parse(text).body if isinstance(node, ast.FunctionDef) and node.name.startswith("test_")}


def new_tests(commit, changes):
    known, found = patch.committed(commit), []
    for path, content in changes.items():
        if content is not None and path.startswith("tests/test_") and path != "tests/test_snapshot.py":
            old = functions(patch.before(commit, path)) if path in known else {}
            found += [f"{path}::{name}" for name, code in functions(base64.b64decode(content)).items() if old.get(name) != code]
    return found


def tests(family, commit, changes, only):
    files = [*new_tests(commit, changes), "--maxfail=3"] if only and new_tests(commit, changes) else [] if only else ["tests"]
    if not files:
        return {"outcomes": {}, "tail": ""}
    patch.write(Path("/src"), commit, changes, only)
    done = subprocess.run([sys.executable, "-m", "pytest", "-q", "--tb=short", "-p", "no:cacheprovider", "--junitxml=/tmp/report.xml", *files, "-k", family],
                          cwd="/src", capture_output=True, text=True)
    lines = [line for line in done.stdout.splitlines() if "aioesphomeapi" not in line]
    return {"outcomes": outcomes("/tmp/report.xml") if Path("/tmp/report.xml").exists() else {}, "tail": "\n".join(lines[-100:])[-9000:]}


def entities(commit, changes):
    import entity_diff

    with tempfile.TemporaryDirectory() as old, tempfile.TemporaryDirectory() as new:
        patch.write(Path(old), commit, {})
        patch.write(Path(new), commit, changes)
        try:
            return {"diff": entity_diff.diff(old, new)}
        except SystemExit as error:
            return {"diff": None, "tail": str(error)}


def main():
    number, side, family = sys.argv[1:]
    folder = staged(number) if staged(number).exists() else kept(number)
    commit, changes = (folder / "commit").read_text(), json.loads((folder / "patch.json").read_text())
    found = entities(commit, changes) if side == "entities" else tests(family, commit, changes, "tests/" if side == "main" else "")
    print("\n" + json.dumps({"side": side, "family": family} | found, default=str))


if __name__ == "__main__":
    main()
