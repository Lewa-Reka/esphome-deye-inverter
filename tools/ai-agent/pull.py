import base64
import difflib
import json
import re

import entity_diff
import github
import patch
from drafts import folder, load, save
from github import NEEDS_MAINTAINER, OWNER, REPO
from publish import BLOCKED, FAILED, FOOTER, JOB, Stop, label_ids, problems

TITLE = re.compile(r"(fix|feat|docs)(\((1P|3P|3P LV|3P HV)\))?: [^\n]{5,80}")
BOXES = {"1P LV": "1P_LV", "3P LV": "3P_LV", "3P HV": "3P_HV"}


def reject(text):
    raise Stop(FAILED, text)


def check(number):
    commit = (folder(number) / "commit").read_text()
    for name in ("patch.json", "results.json"):
        (folder(number) / name).unlink(missing_ok=True)
    try:
        changes = patch.collect(JOB / "repo", commit)
    except patch.Rejected as error:
        reject(str(error))
    report = load(number, "implement")
    if not TITLE.fullmatch(report["title"]):
        reject("The title must look like `fix(1P): short text`.")
    save(folder(number) / "patch.json", json.dumps(changes))
    print(" ".join(patch.families(changes)))


def changed_names(diff):
    return {name for result in diff.values() for key in ("removed", "added", "changed", "settings") for name in result[key]} | {name for result in diff.values() for name in result["renamed"]}


def results_in(lines):
    return [json.loads(line) for line in lines if line.startswith('{"side"')]


def declared(number, runs):
    entities = next((run for run in runs if run["side"] == "entities"), None)
    if entities is None or entities["diff"] is None:
        reject("The configuration is not valid:\n\n" + (entities or {}).get("tail", "no result"))
    named = set(load(number, "implement")["expected_entity_changes"])
    if undeclared := sorted(changed_names(entities["diff"]) - named):
        reject("These entities or settings changed, but `expected_entity_changes` does not name them. Undo the change or declare it:\n" + "\n".join(f"- {name}" for name in undeclared[:30]))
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
    if any(path.startswith("pv_inverter/") for path in changes) and not proof:
        reject("No test fails on main and passes with your change. Add one that shows the problem.")
    save(folder(number) / "results.json", json.dumps({"proof": proof, "passed": sum(value == "pass" for value in on["change"].values()), "diff": diff}))
    print("good")


def body(number):
    report, results = load(number, "implement"), load(number, "results")
    tick = lambda on: "x" if on else " "
    lines = ["## What and why", "", report["summary"], "", f"Refs #{int(number)}", "", "## Family", ""]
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
        yield from difflib.unified_diff(old, base64.b64decode(content).decode().splitlines(), f"main/{path}", f"change/{path}", lineterm="", n=2)


def preview(number):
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
    people = {message["author"] for message in thread["messages"]}
    if found := problems(f"{report['title']}\n{text}", people):
        raise Stop(BLOCKED, "blocked: the pull request " + "; ".join(found))
    token = github.app_token({"contents": "write", "pull_requests": "write", "issues": "write"} | ({"discussions": "write"} if thread["kind"] == "discussion" else {}))
    root = f"/repos/{OWNER}/{REPO}"
    opened = github.request(f"{root}/pulls?state=open&head={OWNER}:{name}", token)
    if not opened:
        commit = (folder(number) / "commit").read_text()
        if github.request(f"{root}/git/matching-refs/heads/{name}", token):
            github.request(f"{root}/git/refs/heads/{name}", token, {"sha": commit, "force": True}, "PATCH")
        else:
            github.request(f"{root}/git/refs", token, {"ref": f"refs/heads/{name}", "sha": commit})
        additions = [{"path": path, "contents": content} for path, content in load(number, "patch").items()]
        github.graphql(token, "mutation($input:CreateCommitOnBranchInput!){createCommitOnBranch(input:$input){commit{oid}}}", input={
            "branch": {"repositoryNameWithOwner": f"{OWNER}/{REPO}", "branchName": name}, "expectedHeadOid": commit,
            "message": {"headline": report["title"], "body": f"Refs #{int(number)}"}, "fileChanges": {"additions": additions}})
        opened = [github.request(f"{root}/pulls", token, {"title": report["title"], "head": name, "base": "main", "body": text + FOOTER})]
    print("pull request", opened[0]["html_url"])
    if NEEDS_MAINTAINER in thread["labels"]:
        github.graphql(token, "mutation($id:ID!,$labels:[ID!]!){removeLabelsFromLabelable(input:{labelableId:$id,labelIds:$labels}){clientMutationId}}",
                       id=thread["id"], labels=label_ids(token, [NEEDS_MAINTAINER]))
    if last := github.last_human(thread):
        github.graphql(token, "mutation($id:ID!){addReaction(input:{subjectId:$id,content:EYES}){clientMutationId}}", id=last["id"])
