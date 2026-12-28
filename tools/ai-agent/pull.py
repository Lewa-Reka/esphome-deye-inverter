import base64
import difflib
import json
import re

import entity_diff
import github
import patch
from drafts import folder, load, save
from github import NEEDS_MAINTAINER, OWNER, REPO, REVISION
from publish import BLOCKED, CHANGED, FAILED, FOOTER, JOB, UNDECLARED, Stop, answer_remark, call_maintainer, label_ids, people, problems, unclear

TITLE = re.compile(r"(fix|feat|docs)(\((1P|3P|3P LV|3P HV)\))?: [^\n]{5,80}")
MARKS = {"fixed": "**Fixed.**", "declined": "**No change.**", "left": f"**Right, left for @{github.MAINTAINER}:** I may not change this file.", "ask": f"**Question for @{github.MAINTAINER}:**"}
BOXES = {"1P LV": "1P_LV", "3P LV": "3P_LV", "3P HV": "3P_HV"}


def reject(text):
    raise Stop(FAILED, text)


def revision(number):
    return load(number, "remarks") if (folder(number) / "remarks.json").exists() else None


def adoption(number):
    return load(number, "adopt") if (folder(number) / "adopt.json").exists() else None


def by_agent(review):
    return review is None or review["mine"]


def link(number):
    if adopted := adoption(number):
        return f"Continues #{int(number)} by @{adopted['author']}. The first commit is the work from there."
    review = revision(number)
    issue, kind = (review["issue"], review["kind"]) if review else (int(number), load(number, "thread")["kind"])
    return f"{'Fixes' if load(number, 'implement')['closes'] and kind == 'issue' else 'Refs'} #{issue}"


def check(number):
    commit = (folder(number) / "commit").read_text()
    for name in ("patch.json", "results.json"):
        (folder(number) / name).unlink(missing_ok=True)
    review = revision(number)
    try:
        if review:
            changes = patch.between(commit, review["head"]) | patch.collect(JOB / "repo", review["head"], may_be_empty=True, tests_of=commit if review["mine"] else None)
        elif adopted := adoption(number):
            changes = patch.between(commit, adopted["tree"]) | patch.collect(JOB / "repo", adopted["tree"])
        else:
            changes = patch.collect(JOB / "repo", commit)
    except patch.Rejected as error:
        reject(str(error))
    report = load(number, "implement")
    if by_agent(review) and not TITLE.fullmatch(report["title"]):
        reject("The title must look like `fix(1P): short text`.")
    save(folder(number) / "patch.json", json.dumps(changes))
    if review:
        replies = load(number, "revise")["replies"]
        if sorted(reply["number"] for reply in replies) != list(range(1, len(review["items"]) + 1)):
            reject(f"`replies` must answer each of the remarks 1 to {len(review['items'])} exactly once.")
        if vague := unclear(replies):
            reject(f"`headline` of remark {', '.join(map(str, vague))} must be one sentence: for `ask` the question itself, ending with a question mark, for `left` what the maintainer has to change.")
        same = patch.difference(commit, review["head"], changes) == ({}, [])
        if same and any(reply["verdict"] == "fixed" for reply in replies):
            reject("A reply says `fixed`, but no file differs from the pull request.")
        if same:
            print("same")
            return
    print(" ".join(patch.families(changes)))


def changed_names(diff):
    return {name for result in diff.values() for key in ("removed", "added", "changed", "settings") for name in result[key]} | {name for result in diff.values() for name in result["renamed"]}


def results_in(lines):
    return [json.loads(line) for line in lines if line.startswith('{"side"')]


def declared(number, runs):
    entities = next((run for run in runs if run["side"] == "entities"), None)
    if entities is None or entities["diff"] is None:
        reject("The configuration is not valid:\n\n" + (entities or {}).get("tail", "no result"))
    if not by_agent(revision(number)):
        return entities["diff"]
    named = set(load(number, "implement")["expected_entity_changes"])
    if undeclared := sorted(changed_names(entities["diff"]) - named):
        raise Stop(UNDECLARED, "These entities or settings changed, but `expected_entity_changes` does not name them. Undo the change or declare it:\n" + "\n".join(f"- {name}" for name in undeclared[:30]))
    return entities["diff"]


def judge(number, lines):
    runs, changes = results_in(lines), load(number, "patch")
    diff = declared(number, runs)
    on = {side: {f"{name}": value for run in runs if run["side"] == side for name, value in run["outcomes"].items()} for side in ("main", "change")}
    tested = {run["family"] for run in runs if run["side"] == "change"}
    if tested != set(patch.families(changes)):
        reject("The tests did not run for every family.")
    bad = [name for name, value in on["change"].items() if value == "fail"]
    if bad or any(not run["outcomes"] for run in runs if run["side"] == "change"):
        tails = "\n\n".join(run["tail"] for run in runs if run["side"] == "change" and ("fail" in run["outcomes"].values() or not run["outcomes"]))
        reject(f"Tests fail with your change: {', '.join(bad) or 'the firmware does not build'}\n\n{tails[-9000:]}")
    proof = sorted(name for name, value in on["change"].items() if value == "pass" and on["main"].get(name) == "fail" and "test_snapshot" not in name)
    if by_agent(revision(number)) and any(path.startswith("pv_inverter/") for path in changes) and not proof:
        reject("No test fails on main and passes with your change. Add one that shows the problem.")
    save(folder(number) / "results.json", json.dumps({"proof": proof, "passed": sum(value == "pass" for value in on["change"].values()), "diff": diff}))
    print("good")


def body(number):
    report, results = load(number, "implement"), load(number, "results")
    tick = lambda on: "x" if on else " "
    lines = ["## What and why", "", report["summary"], "", link(number), "", "## Family", ""]
    lines += [f"- [{tick(key in report['families'])}] {name}" for name, key in BOXES.items()]
    lines += [f"- [{tick(not report['families'])}] Docs / other", "", "## Tested on", ""]
    lines += [report["tested_on"] or "Not tested on hardware.", ""]
    if results["proof"]:
        lines += ["Simulation: all tests pass. These fail on `main` and pass here:", "", *(f"- `{name.split('::')[-1]}`" for name in results["proof"][:10]), ""]
    if report["register_changes"]:
        lines += ["## Register changes", "", *(f"- {line}" for line in report["register_changes"]), ""]
    lines += ["## Entity changes", "", entity_diff.markdown(results["diff"]).strip(), "", "## Breaking changes", "", report["breaking"] or "none"]
    if report["doubt"]:
        lines += ["", "## Open doubt", "", report["doubt"]]
    return "\n".join(lines)


def files(number):
    commit = (folder(number) / "commit").read_text()
    base = patch.committed(commit)
    for path, content in load(number, "patch").items():
        old = patch.before(commit, path).decode().splitlines() if path in base else []
        yield from difflib.unified_diff(old, base64.b64decode(content or "").decode().splitlines(), f"main/{path}", f"change/{path}", lineterm="", n=2)


def preview(number):
    if revision(number):
        for reply in load(number, "revise")["replies"]:
            print(f"\n--- remark {reply['number']} at {revision(number)['items'][reply['number'] - 1]['where']}: {reply['verdict']}\n{reply['text']}")
        if not (folder(number) / "results.json").exists():
            return
        if not by_agent(revision(number)):
            head = revision(number)["head"]
            there = patch.committed(head)
            edits, _ = patch.difference((folder(number) / "commit").read_text(), head, load(number, "patch"))
            for path, content in edits.items():
                old = patch.before(head, path).decode().splitlines() if path in there else []
                print("\n".join(difflib.unified_diff(old, base64.b64decode(content).decode().splitlines(), f"pull request/{path}", f"change/{path}", lineterm="", n=2)))
            return
    results = load(number, "results")
    print(f"\n=== Pull request for #{int(number)}: {load(number, 'implement')['title']}\n\n{body(number)}\n")
    lines = list(files(number))
    print("\n".join(lines[:300]) + (f"\n… {len(lines) - 300} more lines" if len(lines) > 300 else ""))
    if writes := sorted({name for result in results["diff"].values() for name in result["writes_changed"]}):
        print(f"\nATTENTION: this changes what is written to the inverter: {', '.join(writes)}")


def branch(number):
    words = re.sub(r"[^a-z0-9]+", "-", load(number, "implement")["title"].split(": ", 1)[1].lower()).strip("-")
    return f"agent/{int(number)}-{words[:40].strip('-')}"


def open_pull(number):
    report, thread = load(number, "implement"), load(number, "thread")
    text, name = body(number), branch(number)
    if found := problems(f"{report['title']}\n{text}", people(thread)):
        raise Stop(BLOCKED, "blocked: the pull request " + "; ".join(found))
    token = github.app_token({"contents": "write", "pull_requests": "write", "issues": "write"} | ({"discussions": "write"} if thread["kind"] == "discussion" else {}))
    root = f"/repos/{OWNER}/{REPO}"
    opened = github.request(f"{root}/pulls?state=open&head={OWNER}:{name}", token)
    if not opened:
        commit, adopted = (folder(number) / "commit").read_text(), adoption(number)
        if github.request(f"{root}/git/matching-refs/heads/{name}", token):
            github.request(f"{root}/git/refs/heads/{name}", token, {"sha": commit, "force": True}, "PATCH")
        else:
            github.request(f"{root}/git/refs", token, {"ref": f"refs/heads/{name}", "sha": commit})
        start, additions, deletions = commit, load(number, "patch"), []
        if adopted:
            theirs = patch.difference(commit, commit, patch.between(commit, adopted["tree"]))
            start = push(token, name, start, thread["title"], f"From #{int(number)}\n\n{credit(token, adopted['author'])}", *theirs)
            additions, deletions = patch.difference(commit, adopted["tree"], additions)
        push(token, name, start, report["title"], f"Refs #{int(number)}", additions, deletions)
        opened = [github.request(f"{root}/pulls", token, {"title": report["title"], "head": name, "base": "main", "body": text + FOOTER})]
    if adopted := adoption(number):
        now = github.one_thread(token, thread["kind"], number)
        if not any(github.by_agent(m) and opened[0]["html_url"] in m["body"] for m in now["messages"]):
            note = f"@{adopted['author']}, thank you. I continue this in {opened[0]['html_url']} with your change as the first commit and you as its co-author, and add what the maintainer asked for here. {report['summary']}\n\nThis pull request stays open until the maintainer decides. Your test of the new branch on your inverter would help most.{FOOTER}"
            github.graphql(token, "mutation($id:ID!,$body:String!){addComment(input:{subjectId:$id,body:$body}){clientMutationId}}", id=thread["id"], body=note)
    print("pull request", opened[0]["html_url"])
    if NEEDS_MAINTAINER in thread["labels"]:
        github.graphql(token, "mutation($id:ID!,$labels:[ID!]!){removeLabelsFromLabelable(input:{labelableId:$id,labelIds:$labels}){clientMutationId}}",
                       id=thread["id"], labels=label_ids(token, [NEEDS_MAINTAINER]))
    if last := github.last_human(thread):
        github.graphql(token, "mutation($id:ID!){addReaction(input:{subjectId:$id,content:EYES}){clientMutationId}}", id=last["id"])


def credit(token, login):
    return f"Co-authored-by: {login} <{github.request(f'/users/{login}', token)['id']}+{login}@users.noreply.github.com>"


def push(token, name, start, headline, text, additions, deletions):
    done = github.graphql(token, "mutation($input:CreateCommitOnBranchInput!){createCommitOnBranch(input:$input){commit{oid}}}", input={
        "branch": {"repositoryNameWithOwner": f"{OWNER}/{REPO}", "branchName": name}, "expectedHeadOid": start,
        "message": {"headline": headline, "body": text},
        "fileChanges": {"additions": [{"path": p, "contents": c} for p, c in additions.items()], "deletions": [{"path": p} for p in deletions]}})
    return done["createCommitOnBranch"]["commit"]["oid"]


def new_body(number, old):
    origin = re.search(r"^Continues #\d+ by @[^\r\n]+", old, re.MULTILINE)
    if (folder(number) / "results.json").exists():
        return body(number).replace(link(number), origin[0] if origin else link(number), 1) + FOOTER
    return re.sub(r"^(Refs|Fixes) #\d+$", link(number), old.replace("\r\n", "\n"), count=1, flags=re.MULTILINE)


def update_pull(number):
    review, report, stored = revision(number), load(number, "revise"), load(number, "thread")
    token = github.app_token({"contents": "write", "pull_requests": "write", "issues": "write"})
    now = github.one_thread(token, "pull_request", number)
    if now["closed"] or now["pull"]["head"] != review["head"]:
        raise Stop(CHANGED, "changed: the pull request was closed or got new commits")
    texts = [f"{reply['headline']}\n{reply['text']}" for reply in report["replies"]]
    if review["mine"]:
        text = new_body(number, now["messages"][0]["body"])
        texts.append(f"{report['title']}\n{text.removesuffix(FOOTER)}")
    if found := [problem for part in texts for problem in problems(part, people(now))]:
        raise Stop(BLOCKED, "blocked: " + "; ".join(found))
    root = f"/repos/{OWNER}/{REPO}"
    additions, deletions = patch.difference((folder(number) / "commit").read_text(), review["head"], load(number, "patch"))
    if additions or deletions:
        push(token, review["branch"], review["head"], REVISION, f"Refs #{review['issue']}" if review["issue"] else "", additions, deletions)
        print("commit pushed")
    if review["mine"]:
        github.request(f"{root}/pulls/{int(number)}", token, {"title": report["title"], "body": text}, "PATCH")
    posted = "\n".join(m["body"] for m in now["messages"] if m["bot"]) + "\n".join(m["body"] for r in now["pull"]["reviews"] for m in r["messages"] if m["bot"])
    links = {}
    for reply in report["replies"]:
        item = review["items"][reply["number"] - 1]
        marker = f"<!-- lewa-reka-ai-agent:{item['last']} -->"
        question = f" {reply['headline'].strip()}" if reply["verdict"] == "ask" else ""
        links[reply["number"]] = answer(token, stored, item, f"{MARKS[reply['verdict']]}{question}\n\n{reply['text']}\n{marker}", marker in posted, reply["verdict"])
        print(f"{reply['verdict']}: {item['where']}")
    call_maintainer(token, now, report["replies"], review["items"], links)
    if any(reply["verdict"] in ("ask", "left") for reply in report["replies"]):
        github.graphql(token, "mutation($id:ID!,$labels:[ID!]!){addLabelsToLabelable(input:{labelableId:$id,labelIds:$labels}){clientMutationId}}",
                       id=stored["id"], labels=label_ids(token, [NEEDS_MAINTAINER]))
    elif NEEDS_MAINTAINER in now["labels"]:
        github.graphql(token, "mutation($id:ID!,$labels:[ID!]!){removeLabelsFromLabelable(input:{labelableId:$id,labelIds:$labels}){clientMutationId}}",
                       id=stored["id"], labels=label_ids(token, [NEEDS_MAINTAINER]))


def answer(token, stored, item, text, posted, verdict):
    link = None if posted else answer_remark(token, stored, item, text)
    if item["type"] == "comment":
        github.graphql(token, "mutation($id:ID!){addReaction(input:{subjectId:$id,content:EYES}){clientMutationId}}", id=item["id"])
    elif verdict == "fixed":
        github.graphql(token, "mutation($id:ID!){resolveReviewThread(input:{threadId:$id}){clientMutationId}}", id=item["id"])
    return link
