import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import jwt

OWNER, REPO = "Lewa-Reka", "esphome-deye-inverter"
MAINTAINER = "Lewa-Reka"
API = "https://api.github.com"
CLONE, JOB = Path("/state/repo"), Path("/job")
READ_ONLY = {"contents": "read", "issues": "read", "pull_requests": "read", "discussions": "read"}

FIELDS = "number title body url updatedAt author{login __typename} labels(first:10){nodes{name}} reactionGroups{content viewerHasReacted}"
COMMENT = "body createdAt author{login __typename} reactionGroups{content viewerHasReacted}"
KINDS = {
    "issue": f"{FIELDS} comments(last:50){{nodes{{{COMMENT}}}}}",
    "pull_request": f"{FIELDS} isDraft comments(last:50){{nodes{{{COMMENT}}}}}",
    "discussion": f"{FIELDS} comments(last:30){{nodes{{{COMMENT} replies(last:20){{nodes{{{COMMENT}}}}}}}}}",
}
LISTS = {
    "issue": "issues(first:50,states:OPEN,orderBy:{field:UPDATED_AT,direction:DESC})",
    "pull_request": "pullRequests(first:30,states:OPEN,orderBy:{field:UPDATED_AT,direction:DESC})",
    "discussion": "discussions(first:30,states:OPEN,orderBy:{field:UPDATED_AT,direction:DESC})",
}


def request(path, token, data=None):
    call = urllib.request.Request(API + path, None if data is None else json.dumps(data).encode())
    call.add_header("Authorization", f"Bearer {token}")
    call.add_header("Accept", "application/vnd.github+json")
    with urllib.request.urlopen(call, timeout=60) as reply:
        return json.load(reply)


def app_token(permissions):
    now = int(time.time())
    key = Path("/run/secrets/app_key").read_text()
    app = jwt.encode({"iat": now - 60, "exp": now + 300, "iss": os.environ["AGENT_APP_ID"]}, key, "RS256")
    installation = request(f"/repos/{OWNER}/{REPO}/installation", app)["id"]
    return request(f"/app/installations/{installation}/access_tokens", app, {"repositories": [REPO], "permissions": permissions})["token"]


def fetch(token):
    body = " ".join(f"{kind}:{LISTS[kind]}{{nodes{{{fields}}}}}" for kind, fields in KINDS.items())
    reply = request("/graphql", token, {"query": f'{{repository(owner:"{OWNER}",name:"{REPO}"){{{body}}}}}'})
    if "errors" in reply:
        raise SystemExit(f"GitHub: {reply['errors'][0]['message']}")
    return threads(reply["data"]["repository"])


def threads(repository):
    found = []
    for kind in KINDS:
        for node in repository[kind]["nodes"]:
            messages = [node]
            for comment in node["comments"]["nodes"]:
                messages += [comment, *comment.get("replies", {}).get("nodes", [])]
            messages[1:] = sorted(messages[1:], key=lambda m: m["createdAt"])
            found.append({"kind": kind, "number": node["number"], "title": node["title"], "url": node["url"], "updated": node["updatedAt"],
                          "labels": [label["name"] for label in node["labels"]["nodes"]], "messages": [message(m) for m in messages]})
    return found


def message(node):
    author = node["author"] or {"login": "ghost", "__typename": "User"}
    return {"author": author["login"], "bot": author["__typename"] == "Bot", "body": node["body"],
            "handled": any(group["viewerHasReacted"] for group in node["reactionGroups"] or [])}


def waits_for(thread):
    last = [m for m in thread["messages"] if not m["bot"]][-1:]
    if not last or last[0]["handled"]:
        return "nobody"
    if last[0]["author"] == MAINTAINER:
        return "agent" if last[0]["body"].lstrip().startswith("/agent") else "reporter"
    return "agent"


def update_clone():
    if not (CLONE / ".git").exists():
        subprocess.run(["git", "clone", "-q", f"https://github.com/{OWNER}/{REPO}.git", str(CLONE)], check=True)
    subprocess.run(["git", "-C", str(CLONE), "fetch", "-q", "origin", "main"], check=True)
    subprocess.run(["git", "-C", str(CLONE), "checkout", "-q", "--force", "--detach", "origin/main"], check=True)


def packet(thread):
    lines = [f"# {thread['kind']} #{thread['number']}: {thread['title']}", f"Labels: {', '.join(thread['labels']) or 'none'}", ""]
    for m in thread["messages"]:
        role = "maintainer" if m["author"] == MAINTAINER else "bot" if m["bot"] else "user"
        lines += [f"## {m['author']} ({role})", "", (m["body"] or "")[:8000], ""]
    return "\n".join(lines)


def prepare(thread):
    for old in JOB.iterdir():
        shutil.rmtree(old) if old.is_dir() else old.unlink()
    update_clone()
    archive = subprocess.run(["git", "-C", str(CLONE), "archive", "origin/main"], check=True, capture_output=True).stdout
    (JOB / "repo").mkdir()
    subprocess.run(["tar", "x", "-C", str(JOB / "repo")], input=archive, check=True)
    shutil.copytree("/opt/ai-agent/skills", JOB / "repo/.claude/skills", dirs_exist_ok=True)
    (JOB / "repo/THREAD.md").write_text(packet(thread))
    (JOB / "thread.json").write_text(json.dumps(thread))


def main():
    found = fetch(app_token(READ_ONLY))
    if sys.argv[1] == "status":
        for thread in found:
            print(f"{waits_for(thread):9} #{thread['number']:<4} {thread['kind']:13} {thread['updated'][:10]}  {thread['title'][:80]}")
    elif sys.argv[1] == "queue":
        print(" ".join(str(thread["number"]) for thread in found if waits_for(thread) == "agent"))
    else:
        match = [thread for thread in found if thread["number"] == int(sys.argv[1])]
        if not match:
            raise SystemExit(f"#{sys.argv[1]} is not an open issue, pull request or discussion")
        prepare(match[0])


if __name__ == "__main__":
    main()
