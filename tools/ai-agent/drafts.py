import json
import shutil
from pathlib import Path

from github import AGENT

STATE = Path("/state/jobs")
CHANGE = ("implement.json", "patch.json", "results.json")


def folder(number):
    return STATE / str(int(number))


def staged(number):
    return STATE / f"{int(number)}.new"


def save(path, text):
    part = path.with_name(f"{path.name}.part")
    part.write_text(text)
    part.replace(path)


def load(number, name):
    return json.loads((folder(number) / f"{name}.json").read_text())


def fingerprint(thread):
    return [thread["title"], *([m["id"], m["body"]] for m in thread["messages"] if not (m["bot"] and m["author"] == AGENT))]


def current(thread):
    if not (folder(thread["number"]) / "answer.json").exists():
        return False
    return fingerprint(load(thread["number"], "thread")) == fingerprint(thread)


def begin(thread, commit):
    new, old = staged(thread["number"]), folder(thread["number"])
    shutil.rmtree(new, ignore_errors=True)
    new.mkdir(parents=True)
    for name in ("triage.json", "answer.json"):
        if (old / name).exists() and (name == "triage.json" or current(thread)):
            shutil.copy(old / name, new / name)
    save(new / "thread.json", json.dumps(thread))
    save(new / "commit", commit)


def keep(number, skill, output):
    new, old = staged(number), folder(number)
    save((new if new.exists() else old) / f"{skill}.json", json.dumps(output))
    if skill == "triage" and output["needs_reply"]:
        return
    if skill == "triage":
        (new / "answer.json").unlink(missing_ok=True)
    if new.exists():
        shutil.rmtree(old, ignore_errors=True)
        new.rename(old)
