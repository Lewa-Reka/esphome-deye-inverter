import base64
import os
import shutil
import subprocess
import sys
from pathlib import Path

import attachments
import drafts
import patch
from github import AGENT, BRANCH, MAINTAINER, OWNER, REPO, app_token, is_mine, one_thread, open_threads, remarks, since, waits_for, wants_fix

CLONE, JOB = Path("/state/repo"), Path("/job")
READ_ONLY = {"contents": "read", "issues": "read", "pull_requests": "read", "discussions": "read"}


def update_clone():
    if not (CLONE / ".git").exists():
        subprocess.run(["git", "clone", "-q", f"https://github.com/{OWNER}/{REPO}.git", str(CLONE)], check=True)
    subprocess.run(["git", "-C", str(CLONE), "fetch", "-q", "origin", "main"], check=True)
    subprocess.run(["git", "-C", str(CLONE), "checkout", "-q", "--force", "--detach", "origin/main"], check=True)


def role(m):
    return "maintainer" if m["author"] == MAINTAINER else "you, earlier" if m["bot"] and m["author"] == AGENT else "bot" if m["bot"] else "user"


def quote(m):
    return [f"> {line}" for line in m["body"][:8000].splitlines()]


def packet(thread, files):
    lines = [f"# {thread['kind']} #{thread['number']}: {' '.join(thread['title'].split())}", f"Labels: {', '.join(thread['labels']) or 'none'}", ""]
    for number, m in enumerate(thread["messages"], 1):
        lines += [f"## {m['author']} ({role(m)})", *(f"Attachment: {note}" for note in files.get(number, [])), "", *quote(m), ""]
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


def review(items):
    lines = ["# Remarks", ""]
    for number, item in enumerate(items, 1):
        lines += [f"## Remark {number} at {item['where']}", ""]
        for m in item["messages"]:
            lines += [f"### {m['author']} ({role(m)})", "", *quote(m), ""]
    return "\n".join(lines)


def prepare_revision(pull, token):
    branch, head, items = pull["pull"]["branch"], pull["pull"]["head"], remarks(pull)
    for old in JOB.iterdir():
        shutil.rmtree(old) if old.is_dir() else old.unlink()
    update_clone()
    subprocess.run(["git", "-C", str(CLONE), "fetch", "-q", "origin", f"+refs/heads/{branch}:refs/remotes/origin/{branch}"], check=True)
    base = patch.git("merge-base", "origin/main", head).decode().strip()
    number = int(BRANCH.fullmatch(branch)[1])
    issue = next((t for t in open_threads(token) if t["number"] == number), None) or one_thread(token, "issue", number)
    lay_out(JOB, head, issue)
    (JOB / "repo/REVIEW.md").write_text(review(items))
    (JOB / "repo/CHANGE.diff").write_bytes(patch.git("diff", base, head))
    kept = [{key: item[key] for key in ("type", "id", "last", "where")} for item in items]
    drafts.begin(pull, base, review={"head": head, "branch": branch, "issue": number, "kind": issue["kind"], "items": kept})


def restore_change(number, commit):
    folder = drafts.folder(number)
    if (folder / "patch.json").exists() and (folder / "commit").read_text() == commit:
        for path, content in drafts.load(number, "patch").items():
            (JOB / "repo" / path).parent.mkdir(parents=True, exist_ok=True)
            (JOB / "repo" / path).write_bytes(base64.b64decode(content))


def prepare(thread, note="", change=False):
    for old in JOB.iterdir():
        shutil.rmtree(old) if old.is_dir() else old.unlink()
    update_clone()
    lay_out(JOB, "origin/main", thread)
    commit = subprocess.run(["git", "-C", str(CLONE), "rev-parse", "origin/main"], check=True, capture_output=True, text=True).stdout.strip()
    if note and change:
        restore_change(thread["number"], commit)
        (JOB / "repo/NOTE.md").write_text(f"# Note from the maintainer\n\n{note}\n")
    elif note:
        draft = drafts.load(thread["number"], "answer")["comment"]
        (JOB / "repo/NOTE.md").write_text(f"# Note from the maintainer\n\n{note}\n\n# Your previous draft\n\n{draft}\n")
    drafts.begin(thread, commit)


def main():
    token = app_token(READ_ONLY)
    found = open_threads(token)
    if sys.argv[1] == "status":
        for thread in found:
            print(f"{waits_for(thread):10} #{thread['number']:<4} {thread['kind']:13} {thread['updated'][:10]}  {thread['title'][:80]}")
    elif sys.argv[1] in ("queue", "new", "pending"):
        waiting = [thread for thread in found if waits_for(thread) == "agent" and drafts.current(thread) == (sys.argv[1] == "pending")]
        if sys.argv[1] == "new":
            waiting = [thread for thread in waiting if is_mine(thread) or since(thread) >= sys.argv[2]]
        print(" ".join(str(thread["number"]) for thread in sorted(waiting, key=since, reverse=True)))
    else:
        match = [thread for thread in found if thread["number"] == int(sys.argv[1])]
        if not match:
            raise SystemExit(f"#{sys.argv[1]} is not an open issue, pull request or discussion")
        if is_mine(match[0]):
            if not remarks(match[0]):
                raise SystemExit(f"#{sys.argv[1]} has no open remarks")
            prepare_revision(match[0], token)
            print("revise")
            return
        prepare(match[0], os.environ.get("NOTE", ""), sys.argv[2:] == ["change"])
        print("fix" if wants_fix(match[0]) else "answer")


if __name__ == "__main__":
    main()
