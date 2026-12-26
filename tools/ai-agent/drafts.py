import json
import shutil
from pathlib import Path

from github import AGENT

STATE = Path("/state/jobs")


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


def review_waits(thread, remarks):
    here = folder(thread["number"])
    if not (here / "review.json").exists() or not (here / "pull.json").exists():
        return False
    meta, head = load(thread["number"], "pull"), thread["pull"]["head"]
    same = meta["head"] == head and [item["last"] for item in meta["items"]] == [item["last"] for item in remarks]
    return same and head not in thread["pull"]["verdicts"] and fingerprint(load(thread["number"], "thread")) == fingerprint(thread)


def begin(thread, commit, **more):
    new, old = staged(thread["number"]), folder(thread["number"])
    shutil.rmtree(new, ignore_errors=True)
    new.mkdir(parents=True)
    for name in ("triage.json", "answer.json"):
        if (old / name).exists() and (name == "triage.json" or current(thread)):
            shutil.copy(old / name, new / name)
    save(new / "thread.json", json.dumps(thread))
    save(new / "commit", commit)
    for name, value in more.items():
        save(new / f"{name}.json", json.dumps(value))


def keep(number, skill, output):
    new, old = staged(number), folder(number)
    if skill == "revise":
        save((new if new.exists() else old) / "implement.json", json.dumps({key: value for key, value in output.items() if key != "replies"}))
    save((new if new.exists() else old) / f"{skill}.json", json.dumps(output))
    if skill == "triage" and output["needs_reply"]:
        return
    if skill == "triage":
        (new / "answer.json").unlink(missing_ok=True)
    if new.exists():
        shutil.rmtree(old, ignore_errors=True)
        new.rename(old)
