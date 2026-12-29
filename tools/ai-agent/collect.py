import base64
import os
import shutil
import subprocess
import sys
from pathlib import Path

import attachments
import drafts
import patch
from github import AGENT, BRANCH, MAINTAINER, OWNER, REPO, app_token, is_mine, is_ours, linked, next_step, open_threads, remarks, since, state, waits_for, wants_fix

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
    shutil.rmtree(folder / "repo/.claude", ignore_errors=True)
    shutil.copytree("/opt/ai-agent/skills", folder / "repo/.claude/skills")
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


def decisions(*threads):
    found = []
    for thread in threads:
        found += [(m["created"], f"{thread['kind']} #{thread['number']}", [m]) for m in thread["messages"][1:] if m["author"] == MAINTAINER]
        for remark in [*thread["pull"]["reviews"], *thread["pull"]["settled"]] if "pull" in thread else []:
            asked = []
            for m in remark["messages"]:
                asked.append(m)
                if m["author"] == MAINTAINER:
                    found.append((m["created"], f"{' '.join(remark['path'].split())}:{remark['line'] or '?'}", asked))
                    asked = []
    lines = ["# What the maintainer decided, oldest first", ""]
    for created, where, messages in sorted(found, key=lambda entry: entry[0]):
        lines += [f"## {created} at {where}", ""]
        for m in messages:
            lines += [f"### {m['author']} ({role(m)})", "", *quote(m), ""]
    if found:
        (JOB / "repo/DECISIONS.md").write_text("\n".join(lines))


def prepare_revision(pull, token):
    branch, head, items = pull["pull"]["branch"], pull["pull"]["head"], remarks(pull)
    for old in JOB.iterdir():
        shutil.rmtree(old) if old.is_dir() else old.unlink()
    update_clone()
    subprocess.run(["git", "-C", str(CLONE), "fetch", "-q", "origin", f"+refs/heads/{branch}:refs/remotes/origin/{branch}"], check=True)
    base = patch.git("merge-base", "origin/main", head).decode().strip()
    number = int(BRANCH.fullmatch(branch)[1]) if is_mine(pull) else pull["pull"]["issue"]
    issue = number and linked(token, number)
    lay_out(JOB, head, issue or pull)
    (JOB / "repo/PULL.md").write_text(packet(pull, {}))
    (JOB / "repo/REVIEW.md").write_text(review(items))
    decisions(*([issue] if issue else []), pull)
    (JOB / "repo/CHANGE.diff").write_bytes(patch.git("diff", base, head))
    kept = [{key: item[key] for key in ("type", "id", "last", "where")} for item in items]
    drafts.begin(pull, base, remarks={"head": head, "branch": branch, "issue": number, "kind": issue["kind"] if issue else None, "mine": is_mine(pull), "items": kept})


def prepare_review(pull, token):
    number, head, items = pull["number"], pull["pull"]["head"], remarks(pull)
    for old in JOB.iterdir():
        shutil.rmtree(old) if old.is_dir() else old.unlink()
    update_clone()
    subprocess.run(["git", "-C", str(CLONE), "fetch", "-q", "origin", f"+refs/pull/{number}/head:refs/remotes/pull/{number}"], check=True)
    base = patch.git("merge-base", "origin/main", head).decode().strip()
    own = BRANCH.fullmatch(pull["pull"]["branch"]) if is_mine(pull) else None
    issue = int(own[1]) if own else pull["pull"]["issue"]
    origin = linked(token, issue) if issue else None
    lay_out(JOB, "origin/main", origin or pull)
    (JOB / "repo/PULL.md").write_text(packet(pull, {}))
    decisions(*([origin] if origin else []), pull)
    (JOB / "repo/CHANGE.diff").write_bytes(patch.git("diff", "-U8", base, head)[:600_000])
    if items:
        (JOB / "repo/REVIEW.md").write_text(review(items))
    changes = patch.between(base, head)
    for path, content in changes.items():
        data = base64.b64decode(content or "")
        if content is not None and b"\0" not in data and len(data) < 400_000:
            (JOB / "repo/AFTER" / path).parent.mkdir(parents=True, exist_ok=True)
            (JOB / "repo/AFTER" / f"{path}.txt").write_bytes(data)
    kept = [{key: item[key] for key in ("type", "id", "last", "where")} for item in items]
    drafts.begin(pull, base, pull={"head": head, "items": kept, "mine": is_mine(pull), "ours": is_ours(pull)}, patch=changes)
    print("review", "opus" if any(path.startswith("pv_inverter/") for path in changes) else "sonnet", *patch.families(changes))


def prepare_adoption(pull, token):
    number, head, issue = pull["number"], pull["pull"]["head"], pull["pull"]["issue"]
    for old in JOB.iterdir():
        shutil.rmtree(old) if old.is_dir() else old.unlink()
    update_clone()
    subprocess.run(["git", "-C", str(CLONE), "fetch", "-q", "origin", f"+refs/pull/{number}/head:refs/remotes/pull/{number}"], check=True)
    main = patch.git("rev-parse", "origin/main").decode().strip()
    joined = subprocess.run(["git", "-C", str(CLONE), "merge-tree", "--write-tree", "--name-only", main, head], capture_output=True, text=True)
    if joined.returncode:
        raise SystemExit(f"#{number} conflicts with main, so it cannot be continued on an own branch")
    tree = joined.stdout.split()[0]
    if closed := [path for path in patch.changed(main, tree) if not patch.may_change(path) or path in patch.links(main, tree)]:
        raise SystemExit(f"#{number} changes files that are up to you: {', '.join(closed[:5])}")
    findings = drafts.load(number, "review")["findings"] if (drafts.folder(number) / "review.json").exists() else []
    lay_out(JOB, tree, pull)
    decisions(*([linked(token, issue)] if issue else []), pull)
    (JOB / "repo/CHANGE.diff").write_bytes(patch.git("diff", main, tree))
    (JOB / "repo/REVIEW.md").write_text("\n\n".join(["# Findings of your review", *(f"- {f['severity']}, {f['path']}:{f['line']}: {f['text']}" for f in findings), review(remarks(pull))]))
    drafts.begin(pull, main, adopt={"head": head, "tree": tree, "author": pull["pull"]["author"]})
    print("adopt")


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


def kept(thread):
    return drafts.current(thread) or "pull" in thread and drafts.review_waits(thread, remarks(thread))


def reviewed_here(pull):
    folder = drafts.folder(pull["number"])
    return (folder / "evidence.json").exists() and drafts.load(pull["number"], "pull")["head"] == pull["pull"]["head"]


def main():
    token = app_token(READ_ONLY)
    found = open_threads(token)
    if sys.argv[1] == "status":
        for thread in found:
            print(f"{waits_for(thread):10} #{thread['number']:<4} {thread['kind']:13} {thread['updated'][:10]}  {thread['title'][:80]}")
    elif sys.argv[1] in ("queue", "new", "loop", "pending"):
        waiting = [thread for thread in found if waits_for(thread) == "agent" and kept(thread) == (sys.argv[1] == "pending")]
        if sys.argv[1] in ("new", "loop") and sys.argv[2:]:
            waiting = [thread for thread in waiting if is_ours(thread) or since(thread) >= sys.argv[2]]
        token = lambda thread: f"@{state(thread)}@{next_step(thread) if 'pull' in thread else 'answer'}" if sys.argv[1] == "loop" else ""
        print(" ".join(f"{thread['number']}{token(thread)}" for thread in sorted(waiting, key=since, reverse=True)))
    else:
        match = [thread for thread in found if thread["number"] == int(sys.argv[1])]
        if not match:
            raise SystemExit(f"#{sys.argv[1]} is not an open issue, pull request or discussion")
        if "pull" in match[0]:
            if sys.argv[2:] == ["adopt"]:
                prepare_adoption(match[0], token)
                return
            step = next_step(match[0])
            if step == "revise":
                prepare_revision(match[0], token)
                print("revise")
            elif step == "review" or step == "merge" and not reviewed_here(match[0]):
                prepare_review(match[0], token)
            else:
                print(step or "nothing")
            return
        prepare(match[0], os.environ.get("NOTE", ""), sys.argv[2:] == ["change"])
        print("fix" if wants_fix(match[0]) else "answer")


if __name__ == "__main__":
    main()
