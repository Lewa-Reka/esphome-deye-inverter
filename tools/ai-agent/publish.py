import json
import re
import sys
import time
from pathlib import Path

import drafts
import github
import policy
from drafts import load
from github import MAINTAINER, NEEDS_MAINTAINER, OWNER, REPO

JOB = Path("/job")
SCHEMAS = Path(__file__).parent / "schemas.json"
SECRET = re.compile(r"sk-ant-|gh[opsur]_[A-Za-z0-9]{20}|github_pat_|-----BEGIN|eyJ[A-Za-z0-9_-]{20}")
MENTION = re.compile(r"(?<![\w`/])@([A-Za-z0-9][A-Za-z0-9-]*)")
LINK = re.compile(r"https?://([^/\s)>\]]+)")
HOSTS = {"github.com", "esphome.io", "www.home-assistant.io"}
LIMIT = re.compile(r"(hit|reached) your .*limit|usage limit|rate limit", re.IGNORECASE)
FOOTER = "\n\n---\n*I am Lewa Reka AI Agent, a bot run by the maintainer of this project. The maintainer reads along and has the last word.*"
PERMISSIONS = {
    "issue": {"issues": "write"},
    "pull_request": {"issues": "write", "pull_requests": "write"},
    "discussion": {"issues": "write", "discussions": "write"},
}
NOTHING = {"action": "nothing", "comment": "", "labels": [], "evidence": [], "topics": [], "unknowns": [], "doubt": ""}
FAILED, CHANGED, BLOCKED, UNDECLARED, USED_UP = 1, 3, 4, 6, 75


class Stop(Exception):
    def __init__(self, code, text):
        super().__init__(text)
        self.code = code


def people(thread):
    pull = thread.get("pull") or {"reviews": []}
    messages = [*thread["messages"], *(m for review in [*pull["reviews"], *pull.get("settled", [])] for m in review["messages"])]
    trusted = [m["body"] for m in messages if github.by_agent(m) or m["author"] == MAINTAINER]
    return {m["author"] for m in messages} | {name for text in trusted for name in MENTION.findall(text)} | ({pull["author"]} if "author" in pull else set())


def problems(comment, participants):
    found = []
    if SECRET.search(comment):
        found.append("looks like it contains a secret")
    if "<!--" in comment:
        found.append("contains hidden text")
    found += [f"mentions @{name}, who is not in the thread" for name in MENTION.findall(comment) if name not in {*participants, MAINTAINER}]
    found += [f"links to {host}" for host in LINK.findall(comment) if host not in HOSTS]
    return found


def fits(value, schema):
    if "enum" in schema:
        return value in schema["enum"]
    if schema["type"] == "object":
        return isinstance(value, dict) and set(value) == set(schema["required"]) and all(fits(value[k], schema["properties"][k]) for k in value)
    if schema["type"] == "array":
        return isinstance(value, list) and len(value) <= schema.get("maxItems", 1000) and all(fits(item, schema["items"]) for item in value)
    if schema["type"] == "string" and isinstance(value, str) and len(value) > schema.get("maxLength", 10_000):
        return False
    return type(value) is {"string": str, "integer": int, "boolean": bool}[schema["type"]]


def complete(skill, output):
    return skill != "answer" or bool(output["comment"].strip()) == (output["action"] != "nothing")


def store(number, skill, model):
    try:
        reply = json.loads((JOB / f"{skill}.json").read_text())
    except (OSError, json.JSONDecodeError):
        reply = {"is_error": True, "result": "the session left no result"}
    output = reply.get("structured_output")
    good = not reply.get("is_error") and output is not None and fits(output, json.loads(SCHEMAS.read_text())[skill]) and complete(skill, output)
    text = "" if good else str(reply.get("result") or reply.get("subtype") or "the result does not fit the schema")[:300]
    print(json.dumps({"time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "kind": "session", "number": int(number), "skill": skill, "model": model,
                      "turns": reply.get("num_turns"), "usd": reply.get("total_cost_usd"), "ok": good} | ({} if good else {"error": text})))
    if not good:
        raise Stop(USED_UP if LIMIT.search(text) else FAILED, f"{skill}: {text}")
    drafts.keep(number, skill, output)
    if skill == "triage":
        print("reply" if output["needs_reply"] else "quiet", output["difficulty"])


def draft(number):
    return load(number, "answer") if (drafts.folder(number) / "answer.json").exists() else NOTHING


def show(number):
    thread, triage, answer = load(number, "thread"), load(number, "triage"), draft(number)
    print(f"\n=== #{thread['number']} {thread['title']}\n{thread['url']}")
    print(f"triage: {triage['type']}, {triage['family']}, {triage['difficulty']}. {triage['reason']}")
    print(f"action: {answer['action']}   labels: {', '.join(answer['labels']) or 'none'}")
    if answer["comment"]:
        print(f"\n{answer['comment']}{FOOTER}\n")
        for problem in problems(answer["comment"], people(thread)):
            print(f"BLOCKED: the comment {problem}")
    if answer["evidence"]:
        print("evidence:", *answer["evidence"], sep="\n  - ")
    if answer.get("unknowns"):
        print("unknown, and the comment says so:", *answer["unknowns"], sep="\n  - ")
    if answer["doubt"]:
        print(f"doubt: {answer['doubt']}")


def route(answer, thread):
    return policy.decide(answer, thread, problems(answer["comment"], people(thread)))


def decide(number):
    verdict, reasons = route(draft(number), load(number, "thread"))
    print(verdict)
    print("; ".join(reasons))


def label_ids(token, names):
    query = f'{{repository(owner:"{OWNER}",name:"{REPO}"){{labels(first:100){{nodes{{id name}}}}}}}}'
    known = {label["name"]: label["id"] for label in github.graphql(token, query)["repository"]["labels"]["nodes"]}
    if NEEDS_MAINTAINER in names and NEEDS_MAINTAINER not in known:
        made = github.request(f"/repos/{OWNER}/{REPO}/labels", token, {"name": NEEDS_MAINTAINER, "color": "fbca04", "description": "Waits for a decision of the maintainer"})
        known[NEEDS_MAINTAINER] = made["node_id"]
    return [known[name] for name in names if name in known]


def comment(token, thread, handled, body):
    if thread["kind"] == "discussion":
        query = "mutation($id:ID!,$body:String!,$top:ID){addDiscussionComment(input:{discussionId:$id,body:$body,replyToId:$top}){comment{url}}}"
        return github.graphql(token, query, id=thread["id"], body=body, top=handled["top"])["addDiscussionComment"]["comment"]["url"]
    query = "mutation($id:ID!,$body:String!){addComment(input:{subjectId:$id,body:$body}){commentEdge{node{url}}}}"
    return github.graphql(token, query, id=thread["id"], body=body)["addComment"]["commentEdge"]["node"]["url"]


def answer_remark(token, thread, item, text):
    if item["type"] == "comment":
        return comment(token, {"id": thread["id"], "kind": "pull_request"}, None, text)
    query = "mutation($id:ID!,$body:String!){addPullRequestReviewThreadReply(input:{pullRequestReviewThreadId:$id,body:$body}){comment{url}}}"
    return github.graphql(token, query, id=item["id"], body=text)["addPullRequestReviewThreadReply"]["comment"]["url"]


def unclear(replies):
    return [reply["number"] for reply in replies if reply["verdict"] == "ask" and not reply["headline"].strip().endswith("?") or reply["verdict"] == "left" and not reply["headline"].strip()]


def for_maintainer(replies, items, links):
    entry = lambda reply: f"[`{items[reply['number'] - 1]['where']}`]({links[reply['number']]}): {reply['headline'].strip()}" if links.get(reply["number"]) else f"`{items[reply['number'] - 1]['where']}`: {reply['headline'].strip()}"
    asks, left = ([entry(reply) for reply in replies if reply["verdict"] == verdict] for verdict in ("ask", "left"))
    if not asks and not left:
        return ""
    lines = [f"@{MAINTAINER}, " + (f"I need your answer to {len(asks)} question{'s' if len(asks) > 1 else ''}." if asks else "I have no question, but something is left for you to change.")]
    if asks:
        lines += ["", "## Questions", "", *(f"{place}. {text}" for place, text in enumerate(asks, 1)), "", "Please answer in the linked thread. The letter of an option is enough."]
    if left:
        lines += ["", "## Right, but only you may change these files", "", *(f"- [ ] {text}" for text in left)]
    if rest := len(replies) - len(asks) - len(left):
        lines += ["", f"The other {rest} remark{'s need' if rest > 1 else ' needs'} nothing from you."]
    return "\n".join(lines)


def call_maintainer(token, thread, replies, items, links):
    text = for_maintainer(replies, items, links)
    marker = f"<!-- lewa-reka-ai-agent:summary:{items[-1]['last']} -->" if items else ""
    if text and not any(github.by_agent(m) and marker in m["body"] for m in thread["messages"]):
        print("\nWhat needs you:", comment(token, {"id": thread["id"], "kind": "pull_request"}, None, f"{text}{FOOTER}\n{marker}"))
        print(text)


def publish(number, text):
    stored, answer = load(number, "thread"), draft(number)
    text = text.strip()
    token = github.app_token(PERMISSIONS[stored["kind"]])
    now = github.one_thread(token, stored["kind"], number)
    handled = github.last_human(stored)
    if handled is None:
        raise Stop(BLOCKED, "blocked: nobody but bots wrote in this thread")
    if now["closed"]:
        raise Stop(CHANGED, "changed: the thread was closed")
    if drafts.fingerprint(now) != drafts.fingerprint(stored):
        raise Stop(CHANGED, "changed: the title or a message is not the same as when the draft was made")
    marker = f"<!-- lewa-reka-ai-agent:{handled['id']} -->"
    done = any(m["bot"] and marker in m["body"] for m in now["messages"])
    if text and not done:
        if found := problems(text, people(now)):
            raise Stop(BLOCKED, "blocked: the comment " + "; ".join(found))
        if answer["action"] == "ask_maintainer" and f"@{MAINTAINER}" not in text:
            text = f"@{MAINTAINER}, I need your decision.\n\n{text}"
        print("published", comment(token, stored, handled, f"{text}{FOOTER}\n{marker}"))
    elif done:
        print("already done: this message has an answer")
    asks = answer["action"] == "ask_maintainer"
    allowed = json.loads(SCHEMAS.read_text())["answer"]["properties"]["labels"]["items"]["enum"]
    names = [name for name in answer["labels"] if name in allowed] + [NEEDS_MAINTAINER] * asks
    if ids := label_ids(token, names) if names else []:
        github.graphql(token, "mutation($id:ID!,$labels:[ID!]!){addLabelsToLabelable(input:{labelableId:$id,labelIds:$labels}){clientMutationId}}", id=stored["id"], labels=ids)
    if not asks and NEEDS_MAINTAINER in now["labels"] and github.maintainer_answered(stored):
        ids = label_ids(token, [NEEDS_MAINTAINER])
        github.graphql(token, "mutation($id:ID!,$labels:[ID!]!){removeLabelsFromLabelable(input:{labelableId:$id,labelIds:$labels}){clientMutationId}}", id=stored["id"], labels=ids)
    github.graphql(token, "mutation($id:ID!){addReaction(input:{subjectId:$id,content:EYES}){clientMutationId}}", id=handled["id"])
    print("handled")


def failed(number, reason):
    folder = drafts.staged(number) if drafts.staged(number).exists() else drafts.folder(number)
    stored = json.loads((folder / "thread.json").read_text())
    token = github.app_token(PERMISSIONS[stored["kind"]])
    now = github.one_thread(token, stored["kind"], number)
    if now["closed"]:
        return
    last, mark = github.last_human(stored), github.failed_mark(stored)
    if github.failed_mark(now) != mark:
        print("changed: something new was written or pushed, so the failure is not reported")
        return
    if not any(github.by_agent(m) and mark in m["body"] for m in now["messages"]):
        shown = "The reason looks like it contains a secret. It is only in the local log." if SECRET.search(reason) else reason.strip()[:1500]
        shown = shown.replace("@", "@\u200b").replace("```", "~~~").replace("<!--", "< !--")
        text = (f"@{MAINTAINER}, I could not finish this change, so nothing was pushed. The last result:\n\n```text\n{shown}\n```\n\n"
                "I do not try it again by myself. Answer with `/agent` and what to do differently, and I start again.")
        print("reason published", comment(token, stored, last or {"top": None}, f"{text}{FOOTER}\n{mark}"))
    github.graphql(token, "mutation($id:ID!,$labels:[ID!]!){addLabelsToLabelable(input:{labelableId:$id,labelIds:$labels}){clientMutationId}}", id=stored["id"], labels=label_ids(token, [NEEDS_MAINTAINER]))
    if stored["kind"] != "pull_request" and last:
        github.graphql(token, "mutation($id:ID!){addReaction(input:{subjectId:$id,content:EYES}){clientMutationId}}", id=last["id"])


def main():
    command, number, *rest = sys.argv[1:]
    try:
        if command == "store":
            store(number, *rest)
        elif command == "show":
            show(number)
        elif command == "decide":
            decide(number)
        elif command == "text":
            print(draft(number)["comment"])
        elif command == "kind":
            print("review" if (drafts.folder(number) / "pull.json").exists() else "answer")
        elif command == "proposed":
            print("yes" if draft(number)["action"] == "propose_fix" else "no")
        elif command == "ready":
            print("yes" if (drafts.folder(number) / "results.json").exists() and not drafts.staged(number).exists() else "no")
        elif command in ("check", "entities", "judge", "preview", "pull", "update"):
            import pull

            {"check": pull.check, "entities": lambda n: pull.declared(n, pull.results_in(sys.stdin)), "judge": lambda n: pull.judge(n, sys.stdin), "preview": pull.preview, "pull": pull.open_pull, "update": pull.update_pull}[command](number)
        elif command in ("evidence", "check-review", "preview-review", "review", "merge", "take-over", "stuck"):
            import reviewing

            {"evidence": lambda n: reviewing.evidence(n, sys.stdin), "check-review": reviewing.check, "preview-review": reviewing.preview,
             "review": reviewing.publish_review, "merge": reviewing.merge, "take-over": reviewing.take_over, "stuck": reviewing.call_when_stuck}[command](number)
        elif command == "failed":
            failed(number, sys.stdin.read())
        elif command == "publish":
            publish(number, sys.stdin.read())
    except Stop as stop:
        print(stop, file=sys.stderr)
        raise SystemExit(stop.code) from None


if __name__ == "__main__":
    sys.modules["publish"] = sys.modules["__main__"]
    main()
