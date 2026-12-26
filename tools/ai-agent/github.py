import json
import os
import re
import time
import urllib.error
import urllib.request
from pathlib import Path

import jwt

OWNER, REPO = "Lewa-Reka", "esphome-deye-inverter"
MAINTAINER = "Lewa-Reka"
AGENT = "lewa-reka-ai-agent"
NEEDS_MAINTAINER = "needs-maintainer"
ROUNDS = 3
BRANCH = re.compile(r"agent/(\d+)-[a-z0-9-]+")
API = "https://api.github.com"

FIELDS = "id number title body url closed updatedAt createdAt author{login __typename} labels(first:20){nodes{name}} reactionGroups{content viewerHasReacted}"
COMMENT = "id body createdAt author{login __typename} reactionGroups{content viewerHasReacted}"
PULL = ("headRefName headRefOid commits{totalCount} reviewThreads(first:50){nodes{id isResolved path line "
        "comments(last:20){nodes{id body createdAt author{login __typename}}}}}")
KINDS = {
    "issue": f"{FIELDS} comments(last:50){{nodes{{{COMMENT}}}}}",
    "pull_request": f"{FIELDS} {PULL} comments(last:50){{nodes{{{COMMENT}}}}}",
    "discussion": f"{FIELDS} comments(last:30){{nodes{{{COMMENT} replies(last:20){{nodes{{{COMMENT}}}}}}}}}",
}
ONE = {"issue": "issue", "pull_request": "pullRequest", "discussion": "discussion"}
MANY = {
    "issue": "issues(first:50,states:OPEN,orderBy:{field:UPDATED_AT,direction:DESC})",
    "pull_request": "pullRequests(first:30,states:OPEN,orderBy:{field:UPDATED_AT,direction:DESC})",
    "discussion": "discussions(first:30,states:OPEN,orderBy:{field:UPDATED_AT,direction:DESC})",
}


def request(path, token, data=None, method=None):
    call = urllib.request.Request(API + path, None if data is None else json.dumps(data).encode(), method=method)
    call.add_header("Authorization", f"Bearer {token}")
    call.add_header("Accept", "application/vnd.github+json")
    try:
        with urllib.request.urlopen(call, timeout=60) as reply:
            return json.load(reply)
    except urllib.error.HTTPError as error:
        raise SystemExit(f"GitHub: {error.code} {error.read().decode(errors='replace')[:300]}") from None


def app_token(permissions):
    now = int(time.time())
    key = Path("/run/secrets/app_key").read_text()
    app = jwt.encode({"iat": now - 60, "exp": now + 300, "iss": os.environ["AGENT_APP_ID"]}, key, "RS256")
    installation = request(f"/repos/{OWNER}/{REPO}/installation", app)["id"]
    return request(f"/app/installations/{installation}/access_tokens", app, {"repositories": [REPO], "permissions": permissions})["token"]


def graphql(token, query, **variables):
    reply = request("/graphql", token, {"query": query, "variables": variables})
    if reply.get("errors"):
        raise SystemExit(f"GitHub: {reply['errors'][0]['message']}")
    return reply["data"]


def open_threads(token):
    body = " ".join(f"{kind}:{MANY[kind]}{{nodes{{{fields}}}}}" for kind, fields in KINDS.items())
    repository = graphql(token, f'{{repository(owner:"{OWNER}",name:"{REPO}"){{{body}}}}}')["repository"]
    return [thread(kind, node) for kind in KINDS for node in repository[kind]["nodes"]]


def one_thread(token, kind, number):
    query = f'{{repository(owner:"{OWNER}",name:"{REPO}"){{found:{ONE[kind]}(number:{int(number)}){{{KINDS[kind]}}}}}}}'
    return thread(kind, graphql(token, query)["repository"]["found"])


def thread(kind, node):
    messages = []
    for comment in node["comments"]["nodes"]:
        messages += [message(m, comment["id"]) for m in (comment, *comment.get("replies", {}).get("nodes", []))]
    messages.sort(key=lambda m: m["created"])
    found = {"kind": kind, "id": node["id"], "number": node["number"], "title": node["title"], "url": node["url"], "closed": node["closed"],
            "updated": node["updatedAt"], "labels": [label["name"] for label in node["labels"]["nodes"]], "messages": [message(node, None), *messages]}
    if kind == "pull_request":
        found["pull"] = {"branch": node["headRefName"], "head": node["headRefOid"], "commits": node["commits"]["totalCount"],
                         "reviews": [{"id": t["id"], "path": t["path"], "line": t["line"], "messages": [message(m, None) for m in t["comments"]["nodes"]]}
                                     for t in node["reviewThreads"]["nodes"] if not t["isResolved"]]}
    return found


def is_mine(found):
    first = found["messages"][0]
    return "pull" in found and first["bot"] and first["author"] == AGENT and BRANCH.fullmatch(found["pull"]["branch"]) is not None


def remarks(found):
    open_threads = [r for r in found["pull"]["reviews"] if r["messages"] and not (r["messages"][-1]["bot"] and r["messages"][-1]["author"] == AGENT)]
    items = [{"type": "thread", "id": r["id"], "last": r["messages"][-1]["id"], "where": f"{r['path']}:{r['line'] or '?'}", "messages": r["messages"]} for r in open_threads]
    return items + [{"type": "comment", "id": m["id"], "last": m["id"], "where": "conversation", "messages": [m]} for m in found["messages"][1:] if not m["bot"] and not m["handled"]]


def message(node, top):
    author = node["author"] or {"login": "ghost", "__typename": "User"}
    return {"id": node["id"], "top": top, "created": node["createdAt"], "author": author["login"], "bot": author["__typename"] == "Bot",
            "body": node["body"] or "", "handled": any(group["viewerHasReacted"] for group in node.get("reactionGroups") or [])}


def wants_fix(found):
    last = last_human(found)
    return last is not None and last["author"] == MAINTAINER and not last["handled"] and last["body"].lstrip().lower().startswith("/agent fix")


def since(found):
    if is_mine(found):
        return max((m["created"] for item in remarks(found) for m in item["messages"]), default="")
    return last_human(found)["created"]


def last_human(found):
    return next((m for m in reversed(found["messages"]) if not m["bot"]), None)


def maintainer_answered(found):
    asked = max((i for i, m in enumerate(found["messages"]) if m["bot"] and "<!-- lewa-reka-ai-agent:" in m["body"]), default=None)
    return asked is not None and any(m["author"] == MAINTAINER for m in found["messages"][asked + 1:])


def waits_for(found):
    if is_mine(found):
        if NEEDS_MAINTAINER in found["labels"] and not any(m["author"] == MAINTAINER for item in remarks(found) for m in item["messages"][-1:]):
            return "maintainer"
        return "nobody" if not remarks(found) else "agent" if found["pull"]["commits"] <= ROUNDS else "maintainer"
    last = last_human(found)
    waiting = NEEDS_MAINTAINER in found["labels"]
    if last is None or last["handled"]:
        return "maintainer" if waiting else "nobody"
    if last["author"] != MAINTAINER or last["body"].lstrip().startswith("/agent") or waiting:
        return "agent"
    return "reporter"
