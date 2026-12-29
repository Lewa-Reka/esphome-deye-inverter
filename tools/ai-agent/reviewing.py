import json

import entity_diff
import gates
import github
import patch
from drafts import folder, load, save, staged
from github import FINDING, MAINTAINER, NEEDS_MAINTAINER, OWNER, REPO
from publish import BLOCKED, CHANGED, FAILED, FOOTER, Stop, answer_remark, call_maintainer, label_ids, people, problems, unclear
from pull import results_in

ROOT = f"/repos/{OWNER}/{REPO}"
MANY = 100
HEADINGS = {
    "pass": "**Recommendation: this can be merged.**",
    "changes": "**Recommendation: change this before the merge.**",
    "ask": f"**@{MAINTAINER}, this needs your decision.**",
}
MARKS = {"right": "**This remark is right.**", "wrong": "**This remark does not hold.**", "ask": f"**Question for @{MAINTAINER}:**"}


def evidence(number, lines):
    runs = results_in(lines)
    missing = {"diff": None, "tail": "The comparison left no result."} if patch.families(json.loads((folder_of(number) / "patch.json").read_text())) else {"diff": {}}
    entities = next((run for run in runs if run["side"] == "entities"), missing)
    proof = sorted(name for run in runs if run["side"] == "main" for name, value in run["outcomes"].items() if value == "fail")
    save(folder_of(number) / "evidence.json", json.dumps({"diff": entities["diff"], "proof": proof}))
    print("# What a program found out\n")
    print("The configuration is not valid:\n\n" + entities.get("tail", "") if entities["diff"] is None else entity_diff.markdown(entities["diff"]))
    print("\nNew or changed tests that fail on `main`: " + (", ".join(name.split("::")[-1] for name in proof) or "none"))
    print("\nWhether all tests pass with the change is decided by CI, not here.")


def folder_of(number):
    return staged(number) if staged(number).exists() else folder(number)


def check(number):
    replies = load(number, "review")["replies"]
    numbers = sorted(reply["number"] for reply in replies)
    if numbers != list(range(1, len(load(number, "pull")["items"]) + 1)):
        raise Stop(FAILED, "the review does not answer every remark exactly once")
    if unclear(replies):
        raise Stop(FAILED, "a question to the maintainer is not worded as a question")


def take_over(number):
    review, meta, thread = load(number, "review"), load(number, "pull"), load(number, "thread")
    asked = any(m["author"] == MAINTAINER for m in thread["messages"]) or any(m["author"] == MAINTAINER for r in [*thread["pull"]["reviews"], *thread["pull"].get("settled", [])] for m in r["messages"])
    print("yes" if review["take_over"] and asked and not meta["ours"] else "no")


def split(number):
    review, meta = load(number, "review"), load(number, "pull")
    shown = patch.shown_lines(patch.git("diff", (folder(number) / "commit").read_text(), meta["head"]).decode(errors="replace"))
    inline = [finding for finding in review["findings"] if (finding["path"], finding["line"]) in shown]
    return review, meta, inline, [finding for finding in review["findings"] if finding not in inline]


def body(number):
    review, _, inline, other = split(number)
    lines = [HEADINGS[review["verdict"]], "", review["summary"]]
    if other:
        lines += ["", *(f"- **{f['severity']}**, `{f['path']}`: {f['text']}" for f in other)]
    if inline:
        lines += ["", f"{len(inline)} finding{'s' if len(inline) > 1 else ''} at the lines below."]
    if review["doubt"]:
        lines += ["", f"Not certain: {review['doubt']}"]
    return "\n".join(lines)


def preview(number):
    review, meta, inline, _ = split(number)
    print(f"\n=== Review of #{int(number)} at {meta['head'][:7]}: {review['verdict']}\n\n{body(number)}")
    for finding in inline:
        print(f"\n--- {finding['severity']} at {finding['path']}:{finding['line']}\n{finding['text']}")
    for reply in review["replies"]:
        print(f"\n--- remark {reply['number']} at {meta['items'][reply['number'] - 1]['where']}: {reply['verdict']}\n{reply['text']}")


def label(token, thread, add):
    action = "addLabelsToLabelable" if add else "removeLabelsFromLabelable"
    github.graphql(token, f"mutation($id:ID!,$labels:[ID!]!){{{action}(input:{{labelableId:$id,labelIds:$labels}}){{clientMutationId}}}}", id=thread["id"], labels=label_ids(token, [NEEDS_MAINTAINER]))


def publish_review(number):
    review, meta, inline, _ = split(number)
    token = github.app_token({"contents": "read", "pull_requests": "write", "issues": "write"})
    now = github.one_thread(token, "pull_request", number)
    if now["closed"] or now["pull"]["head"] != meta["head"]:
        raise Stop(CHANGED, "changed: the pull request was closed or got new commits")
    text = body(number)
    if found := [problem for part in (text, *(f["text"] for f in inline), *(f"{r['headline']}\n{r['text']}" for r in review["replies"])) for problem in problems(part, people(now))]:
        raise Stop(BLOCKED, "blocked: " + "; ".join(found))
    if meta["head"] not in now["pull"]["verdicts"]:
        comments = [{"path": f["path"], "line": f["line"], "side": "RIGHT", "body": f"**{f['severity']}**: {f['text']}\n{FINDING}"} for f in inline]
        marker = f"<!-- lewa-reka-ai-agent:review:{meta['head']}:{review['verdict']} -->"
        github.request(f"{ROOT}/pulls/{int(number)}/reviews", token, {"commit_id": meta["head"], "event": "COMMENT", "body": f"{text}{FOOTER}\n{marker}", "comments": comments})
        print(f"review published: {review['verdict']}, {len(review['findings'])} findings")
    links = {}
    still_open = {item["last"] for item in github.remarks(now)}
    for reply in review["replies"]:
        item = meta["items"][reply["number"] - 1]
        if item["last"] not in still_open:
            continue
        by_maintainer = any(m["id"] == item["last"] and m["author"] == MAINTAINER for m in [*now["messages"], *(m for r in now["pull"]["reviews"] for m in r["messages"])])
        mark = f"{MARKS['ask']} {reply['headline'].strip()}\n\n" if reply["verdict"] == "ask" else "" if by_maintainer else f"{MARKS[reply['verdict']]} "
        answer = f"{mark}{reply['text']}\n<!-- lewa-reka-ai-agent:{item['last']} -->"
        links[reply["number"]] = answer_remark(token, now, item, answer)
        if item["type"] == "comment":
            github.graphql(token, "mutation($id:ID!){addReaction(input:{subjectId:$id,content:EYES}){clientMutationId}}", id=item["id"])
        print(f"{reply['verdict']}: {item['where']}")
    call_maintainer(token, now, [r for r in review["replies"] if r["number"] in links], meta["items"], links)
    stuck = meta["ours"] and review["verdict"] == "changes" and not inline
    asks = meta["ours"] and review["verdict"] == "ask" and not inline
    ready = not meta["ours"] and now["pull"]["author"] != MAINTAINER and review["verdict"] in ("pass", "ask")
    if asks or ready:
        label(token, now, True)
    elif stuck and NEEDS_MAINTAINER in now["labels"]:
        label(token, now, False)


def call_when_stuck(number):
    token = github.app_token({"pull_requests": "write", "issues": "write"})
    now = github.one_thread(token, "pull_request", number)
    if now["closed"] or github.next_step(now) != "stuck":
        print("changed: the pull request is not stuck any more")
        return
    head = now["pull"]["head"]
    if waiting := github.remarks(now):
        places = "\n".join(f"- `{item['where']}`" for item in waiting)
        reason = f"I worked in remarks {github.ROUNDS} times since your last message, and these are still open:\n\n{places}"
    else:
        reason = f"My review of {head[:7]} ended with `{now['pull']['verdicts'][head]}`, but no remark is open that I could work in."
    again = "After a message from you I work in remarks again." if github.is_mine(now) else "Start your message with `/agent`, and I work in remarks again."
    text = (f"@{MAINTAINER}, I do not go on with this pull request by myself. {reason}\n\n"
            f"Please decide: merge it, close it, or say what to change. {again}{FOOTER}\n{github.stuck_mark(now)}")
    github.graphql(token, "mutation($id:ID!,$body:String!){addComment(input:{subjectId:$id,body:$body}){clientMutationId}}", id=now["id"], body=text)
    label(token, now, True)
    print(f"#{int(number)} is left for you: {reason}")


def merge(number):
    token = github.app_token({"contents": "write", "pull_requests": "write", "issues": "write", "checks": "read", "statuses": "read", "discussions": "read"})
    now = github.one_thread(token, "pull_request", number)
    head, meta = now["pull"]["head"], load(number, "pull")
    if now["closed"] or github.next_step(now) != "merge" or meta["head"] != head:
        return
    details = github.request(f"{ROOT}/pulls/{int(number)}", token)
    checks = github.request(f"{ROOT}/commits/{head}/check-runs?per_page=100", token)["check_runs"]
    statuses = github.request(f"{ROOT}/commits/{head}/status?per_page=100", token)["statuses"]
    checks += gates.as_checks(statuses)
    if waiting := gates.unfinished(checks):
        print(f"#{int(number)} waits for: {', '.join(waiting)}")
        return
    files = github.request(f"{ROOT}/pulls/{int(number)}/files?per_page=100", token)
    text = now["messages"][0]["body"]
    found = [f"the check `{name}` failed" for name in gates.failed(checks)] + gates.reasons(text, files, load(number, "evidence"), load(number, "review"))
    if now["pull"]["more_reviews"] or max(len(checks), len(files)) >= MANY:
        found.append("it has more checks, files or remarks than I can read at once")
    since = github.request(f"{ROOT}/compare/{(folder(number) / 'commit').read_text()}...main", token)["files"]
    if len(since) >= MANY or any(file["filename"].startswith(("pv_inverter/", "tests/")) for file in since):
        found.append("packages or tests on `main` changed since this branch was last updated; after an update of the branch I review it again")
    if details["base"]["ref"] != "main":
        found.append("it does not go into `main`")
    issue = int(github.BRANCH.fullmatch(now["pull"]["branch"])[1]) if github.is_mine(now) else now["pull"]["issue"]
    if github.is_mine(now) and github.linked(token, issue)["kind"] == "pull_request":
        found.append("it contains the work of somebody else")
    if details["mergeable"] is False:
        found.append("it conflicts with `main`")
    if found and not github.is_mine(now):
        print(f"#{int(number)} is left for you:\n" + "\n".join(f"- {reason}" for reason in dict.fromkeys(found)))
        return
    if found:
        lines = "\n".join(f"- {reason}" for reason in dict.fromkeys(found))
        minor = "\n".join(f"- `{item['where']}`" for item in github.remarks(now))
        minor = f"These threads with minor findings are still open. Answer in one before the merge if I should correct it:\n\n{minor}\n\n" if minor else ""
        if hits := problems(f"{lines}\n{minor}", people(now)):
            raise Stop(BLOCKED, "blocked: " + "; ".join(hits))
        note = f"The review found nothing blocking, but I do not merge this by myself:\n\n{lines}\n\n{minor}@{MAINTAINER}, please merge it or say what to change.{FOOTER}\n<!-- lewa-reka-ai-agent:gate:{head} -->"
        if not any(github.by_agent(m) and f"gate:{head}" in m["body"] for m in now["messages"]):
            github.graphql(token, "mutation($id:ID!,$body:String!){addComment(input:{subjectId:$id,body:$body}){clientMutationId}}", id=now["id"], body=note)
        label(token, now, True)
        print(f"#{int(number)} is left for you:\n{lines}")
        return
    github.request(f"{ROOT}/pulls/{int(number)}/merge", token, {"sha": head, "merge_method": "squash"}, "PUT")
    print(f"#{int(number)} merged")
    if issue:
        tell(token, issue, int(number), files)
    if github.is_mine(now):
        try:
            github.request(f"{ROOT}/git/refs/heads/{now['pull']['branch']}", token, method="DELETE")
        except SystemExit as error:
            print(f"the branch stays: {error}")


def tell(token, issue, number, files):
    if not any(file["filename"].startswith("pv_inverter/") for file in files):
        return
    thread = github.linked(token, issue)
    text = (f"The fix is on `main` now (#{number}). It passed the simulation, but nobody has tried it on an inverter yet. "
            "After your next build from `main`, please compare the values with the inverter's own screen and tell us the result here, also when everything is right.")
    if thread["kind"] == "issue":
        github.graphql(token, "mutation($id:ID!,$body:String!){addComment(input:{subjectId:$id,body:$body}){clientMutationId}}", id=thread["id"], body=text + FOOTER)
