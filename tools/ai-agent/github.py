import hashlib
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
REVIEWED = re.compile(r"<!-- lewa-reka-ai-agent:review:([0-9a-f]{7,40}):(pass|changes|ask) -->")
REVISION = "Address review remarks"
FINDING = "<!-- lewa-reka-ai-agent:finding -->"
MINOR = "**minor**"
BRANCH = re.compile(r"agent/(\d+)-[a-z0-9-]+")
API = "https://api.github.com"

FIELDS = "id number title body url closed updatedAt createdAt author{login __typename} labels(first:20){nodes{name}} reactionGroups{content viewerHasReacted}"
COMMENT = "id body createdAt author{login __typename} reactionGroups{content viewerHasReacted}"
PULL = ("headRefName headRefOid isDraft isCrossRepository commits(last:50){nodes{commit{committedDate messageHeadline}}} closingIssuesReferences(first:1){nodes{number}} "
        "reviews(last:100){nodes{id body createdAt author{login __typename} reactionGroups{content viewerHasReacted}}} reviewThreads(first:100){pageInfo{hasNextPage} nodes{id isResolved path line "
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
            return json.loads(reply.read() or "null")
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
    if kind == "pull_request":
        messages += [message(r, None) for r in node["reviews"]["nodes"] if (r["body"] or "").strip() and (r["author"] or {}).get("__typename") != "Bot"]
    messages.sort(key=lambda m: m["created"])
    found = {"kind": kind, "id": node["id"], "number": node["number"], "title": node["title"], "url": node["url"], "closed": node["closed"],
            "updated": node["updatedAt"], "labels": [label["name"] for label in node["labels"]["nodes"]], "messages": [message(node, None), *messages]}
    if kind == "pull_request":
        found["pull"] = {"branch": node["headRefName"], "head": node["headRefOid"], "fork": node["isCrossRepository"],
                         "draft": node["isDraft"], "pushed": node["commits"]["nodes"][-1]["commit"]["committedDate"], "author": (node["author"] or {"login": "ghost"})["login"],
                         "issue": next((i["number"] for i in node["closingIssuesReferences"]["nodes"]), None),
                         "verdicts": dict(m for r in node["reviews"]["nodes"] if is_agent(r["author"]) for m in REVIEWED.findall(r["body"] or "")),
                         "more_reviews": node["reviewThreads"]["pageInfo"]["hasNextPage"],
                         "reviews": review_threads(node, False), "settled": review_threads(node, True)}
        found["pull"]["rounds"] = sum(c["commit"]["messageHeadline"] == REVISION and c["commit"]["committedDate"] > maintainer_wrote(found) for c in node["commits"]["nodes"])
    return found


def review_threads(node, resolved):
    return [{"id": t["id"], "path": t["path"], "line": t["line"], "messages": [message(m, None) for m in t["comments"]["nodes"]]}
            for t in node["reviewThreads"]["nodes"] if t["isResolved"] == resolved]


def maintainer_wrote(found):
    threads = [*found["pull"]["reviews"], *found["pull"]["settled"]]
    return max((m["created"] for m in [*found["messages"], *(m for t in threads for m in t["messages"])] if m["author"] == MAINTAINER), default="")


def is_agent(author):
    return author is not None and author["__typename"] == "Bot" and author["login"] == AGENT


def by_agent(m):
    return m["bot"] and m["author"] == AGENT


def is_mine(found):
    first = found["messages"][0]
    return "pull" in found and first["bot"] and first["author"] == AGENT and BRANCH.fullmatch(found["pull"]["branch"]) is not None


def linked(token, number, known=()):
    found = next((t for t in known or open_threads(token) if t["number"] == number), None)
    if found:
        return found
    try:
        return one_thread(token, "issue", number)
    except SystemExit:
        return one_thread(token, "pull_request", number)


def is_ours(found):
    return is_mine(found) or "pull" in found and found["pull"]["author"] == MAINTAINER and not found["pull"]["fork"]


def open_remark(found, r):
    last = r["messages"][-1]
    if is_ours(found) and by_agent(last):
        return FINDING in last["body"]
    if is_mine(found) or is_ours(found) and len(r["messages"]) > 1 and by_agent(r["messages"][-2]):
        return True
    if last["author"] == MAINTAINER and is_ours(found):
        return last["body"].lstrip().startswith("/agent")
    if last["author"] == found["pull"]["author"]:
        return False
    return not by_agent(last)


def questions(found):
    people = [m for m in found["messages"][1:] if not m["bot"]]
    if is_mine(found):
        return [m for m in people if not m["handled"]]
    return [m for m in people[-1:] if not m["handled"] and (m["author"] != MAINTAINER or not is_ours(found) or m["body"].lstrip().startswith("/agent"))]


def remarks(found):
    items = [{"type": "thread", "id": r["id"], "last": r["messages"][-1]["id"], "where": f"{r['path']}:{r['line'] or '?'}", "messages": r["messages"]}
             for r in found["pull"]["reviews"] if r["messages"] and open_remark(found, r)]
    return items + [{"type": "comment", "id": m["id"], "last": m["id"], "where": "conversation", "messages": [m]} for m in questions(found)]


def only_minor(found):
    pull = found["pull"]
    lasts = [item["messages"][-1] for item in remarks(found)]
    return pull["verdicts"].get(pull["head"]) == "pass" and all(by_agent(m) and FINDING in m["body"] and m["body"].startswith(MINOR) for m in lasts)


def state(found):
    last = last_human(found)
    parts = sorted([found["pull"]["head"], *(item["last"] for item in remarks(found))]) if "pull" in found else [last["id"] if last else ""]
    return hashlib.sha256(" ".join(parts).encode()).hexdigest()[:16]


def failed_mark(found):
    return f"<!-- lewa-reka-ai-agent:failed:{state(found)} -->"


def gave_up(found):
    mark = failed_mark(found)
    return any(by_agent(m) and mark in m["body"] for m in found["messages"])


def stuck_mark(found):
    return f"<!-- lewa-reka-ai-agent:stuck:{state(found)} -->"


def stuck(found):
    mark, since_then = stuck_mark(found), maintainer_wrote(found)
    told = any(by_agent(m) and mark in m["body"] and m["created"] >= since_then for m in found["messages"])
    return None if told else "stuck"


def next_step(found):
    pull, waiting = found["pull"], NEEDS_MAINTAINER in found["labels"]
    if pull["draft"] or gave_up(found):
        return None
    if is_ours(found):
        waiting = waiting and (is_mine(found) or pull["head"] in pull["verdicts"])
        if waiting and not any(m["author"] == MAINTAINER for item in remarks(found) for m in item["messages"][-1:]):
            return None
        if remarks(found) and not only_minor(found):
            return "revise" if pull["rounds"] < ROUNDS else stuck(found)
        if pull["head"] not in pull["verdicts"]:
            return "review"
        return "merge" if pull["verdicts"][pull["head"]] == "pass" else stuck(found)
    return "review" if remarks(found) or pull["head"] not in pull["verdicts"] else None


def message(node, top):
    author = node["author"] or {"login": "ghost", "__typename": "User"}
    return {"id": node["id"], "top": top, "created": node["createdAt"], "author": author["login"], "bot": author["__typename"] == "Bot",
            "body": node["body"] or "", "handled": any(group["viewerHasReacted"] for group in node.get("reactionGroups") or [])}


def wants_fix(found):
    last = last_human(found)
    return last is not None and last["author"] == MAINTAINER and not last["handled"] and last["body"].lstrip().lower().startswith("/agent fix")


def since(found):
    if "pull" in found:
        return max([found["pull"]["pushed"], *(m["created"] for item in remarks(found) for m in item["messages"])])
    return last_human(found)["created"]


def last_human(found):
    return next((m for m in reversed(found["messages"]) if not m["bot"]), None)


def maintainer_answered(found):
    asked = max((i for i, m in enumerate(found["messages"]) if m["bot"] and "<!-- lewa-reka-ai-agent:" in m["body"]), default=None)
    return asked is not None and any(m["author"] == MAINTAINER for m in found["messages"][asked + 1:])


def waits_for(found):
    if "pull" in found:
        return "agent" if next_step(found) else "maintainer" if is_ours(found) or NEEDS_MAINTAINER in found["labels"] else "author"
    last = last_human(found)
    waiting = NEEDS_MAINTAINER in found["labels"]
    if last is None or last["handled"]:
        return "maintainer" if waiting else "nobody"
    return "agent"
