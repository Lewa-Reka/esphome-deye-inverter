import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import attachments
from github import MAINTAINER, OWNER, REPO, app_token, last_human, open_threads, waits_for

CLONE, JOB, STATE = Path("/state/repo"), Path("/job"), Path("/state/jobs")
READ_ONLY = {"contents": "read", "issues": "read", "pull_requests": "read", "discussions": "read"}


def update_clone():
    if not (CLONE / ".git").exists():
        subprocess.run(["git", "clone", "-q", f"https://github.com/{OWNER}/{REPO}.git", str(CLONE)], check=True)
    subprocess.run(["git", "-C", str(CLONE), "fetch", "-q", "origin", "main"], check=True)
    subprocess.run(["git", "-C", str(CLONE), "checkout", "-q", "--force", "--detach", "origin/main"], check=True)


def packet(thread, files):
    lines = [f"# {thread['kind']} #{thread['number']}: {thread['title']}", f"Labels: {', '.join(thread['labels']) or 'none'}", ""]
    for number, m in enumerate(thread["messages"], 1):
        role = "maintainer" if m["author"] == MAINTAINER else "bot" if m["bot"] else "user"
        lines += [f"## {m['author']} ({role})", *(f"Attachment: {note}" for note in files.get(number, [])), "", *(f"> {line}" for line in m["body"][:8000].splitlines()), ""]
    return "\n".join(lines)


def lay_out(folder, commit, thread):
    archive = subprocess.run(["git", "-C", str(CLONE), "archive", commit], check=True, capture_output=True).stdout
    (folder / "repo").mkdir(parents=True)
    subprocess.run(["tar", "x", "-C", str(folder / "repo")], input=archive, check=True)
    shutil.copytree("/opt/ai-agent/skills", folder / "repo/.claude/skills", dirs_exist_ok=True)
    for document in (folder / "repo/docs").rglob("*.pdf"):
        subprocess.run(["pdftotext", "-layout", str(document), str(document.with_suffix(".txt"))], check=True)
    files = attachments.fetch(thread["messages"], folder / "repo/ATTACHMENTS")
    (folder / "repo/THREAD.md").write_text(packet(thread, files))


def prepare(thread, note=""):
    kept = STATE / str(thread["number"])
    for old in JOB.iterdir():
        shutil.rmtree(old) if old.is_dir() else old.unlink()
    update_clone()
    lay_out(JOB, "origin/main", thread)
    if note:
        draft = json.loads((kept / "answer.json").read_text())["comment"]
        (JOB / "repo/NOTE.md").write_text(f"# Note from the maintainer\n\n{note}\n\n# Your previous draft\n\n{draft}\n")
    else:
        shutil.rmtree(kept, ignore_errors=True)
        kept.mkdir(parents=True)
    (kept / "thread.json").write_text(json.dumps(thread))


def drafted(thread):
    folder = STATE / str(thread["number"])
    if not (folder / "answer.json").exists():
        return False
    return last_human(json.loads((folder / "thread.json").read_text()))["id"] == last_human(thread)["id"]


def main():
    found = open_threads(app_token(READ_ONLY))
    if sys.argv[1] == "status":
        for thread in found:
            print(f"{waits_for(thread):10} #{thread['number']:<4} {thread['kind']:13} {thread['updated'][:10]}  {thread['title'][:80]}")
    elif sys.argv[1] in ("queue", "auto", "pending"):
        waiting = [thread for thread in found if waits_for(thread) == "agent"]
        if sys.argv[1] == "auto":
            waiting = [thread for thread in waiting if last_human(thread)["created"] >= sys.argv[2] and not drafted(thread)]
        if sys.argv[1] == "pending":
            waiting = [thread for thread in waiting if drafted(thread)]
        print(" ".join(str(thread["number"]) for thread in waiting))
    else:
        match = [thread for thread in found if thread["number"] == int(sys.argv[1])]
        if not match:
            raise SystemExit(f"#{sys.argv[1]} is not an open issue, pull request or discussion")
        prepare(match[0], os.environ.get("NOTE", ""))


if __name__ == "__main__":
    main()
