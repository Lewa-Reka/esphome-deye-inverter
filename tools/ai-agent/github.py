import json
import os
import time
import urllib.error
import urllib.request
from pathlib import Path

import jwt

OWNER, REPO = "Lewa-Reka", "esphome-deye-inverter"
MAINTAINER = "Lewa-Reka"
AGENT = "lewa-reka-ai-agent"
NEEDS_MAINTAINER = "needs-maintainer"
API = "https://api.github.com"

FIELDS = "id number title body url closed updatedAt createdAt author{login __typename} labels(first:20){nodes{name}} reactionGroups{content viewerHasReacted}"
COMMENT = "id body createdAt author{login __typename} reactionGroups{content viewerHasReacted}"
KINDS = {
    "issue": f"{FIELDS} comments(last:50){{nodes{{{COMMENT}}}}}",
    "pull_request": f"{FIELDS} comments(last:50){{nodes{{{COMMENT}}}}}",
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
    return {"kind": kind, "id": node["id"], "number": node["number"], "title": node["title"], "url": node["url"], "closed": node["closed"],
            "updated": node["updatedAt"], "labels": [label["name"] for label in node["labels"]["nodes"]], "messages": [message(node, None), *messages]}


def message(node, top):
    author = node["author"] or {"login": "ghost", "__typename": "User"}
    return {"id": node["id"], "top": top, "created": node["createdAt"], "author": author["login"], "bot": author["__typename"] == "Bot",
            "body": node["body"] or "", "handled": any(group["viewerHasReacted"] for group in node["reactionGroups"] or [])}


def wants_fix(found):
    last = last_human(found)
    return last is not None and last["author"] == MAINTAINER and not last["handled"] and last["body"].lstrip().lower().startswith("/agent fix")


def last_human(found):
    return next((m for m in reversed(found["messages"]) if not m["bot"]), None)


def maintainer_answered(found):
    asked = max((i for i, m in enumerate(found["messages"]) if m["bot"] and "<!-- lewa-reka-ai-agent:" in m["body"]), default=None)
    return asked is not None and any(m["author"] == MAINTAINER for m in found["messages"][asked + 1:])


def waits_for(found):
    last = last_human(found)
    waiting = NEEDS_MAINTAINER in found["labels"]
    if last is None or last["handled"]:
        return "maintainer" if waiting else "nobody"
    if last["author"] != MAINTAINER or last["body"].lstrip().startswith("/agent") or waiting:
        return "agent"
    return "reporter"
