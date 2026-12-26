import json
import re
from pathlib import Path

JOB = Path("/job")
SECRET = re.compile(r"sk-ant-|gh[opsur]_[A-Za-z0-9]{20}|github_pat_|-----BEGIN|eyJ[A-Za-z0-9_-]{20}")
MENTION = re.compile(r"(?<![\w`/])@([A-Za-z0-9][A-Za-z0-9-]*)")
LINK = re.compile(r"https?://([^/\s)>\]]+)")
HOSTS = {"github.com", "esphome.io", "www.home-assistant.io"}
FOOTER = "\n\n---\n*I am Lewa Reka AI Agent, a bot run by the maintainer of this project. @Lewa-Reka reads along and has the last word.*"


def problems(comment, participants):
    found = []
    if SECRET.search(comment):
        found.append("looks like it contains a secret")
    found += [f"mentions @{name}, who is not in the thread" for name in MENTION.findall(comment) if name not in participants]
    found += [f"links to {host}" for host in LINK.findall(comment) if host not in HOSTS]
    return found


def result(name):
    reply = json.loads((JOB / f"{name}.json").read_text())
    if reply.get("is_error") or "structured_output" not in reply:
        raise SystemExit(f"{name} failed: {str(reply.get('result') or reply.get('subtype'))[:300]}")
    return reply["structured_output"], reply


def main():
    thread = json.loads((JOB / "thread.json").read_text())
    triage, _ = result("triage")
    print(f"\n=== #{thread['number']} {thread['title']}\n{thread['url']}")
    print(f"triage: {triage['type']}, {triage['family']}, {triage['difficulty']}. {triage['reason']}")
    if not (JOB / "answer.json").exists():
        return
    answer, session = result("answer")
    print(f"action: {answer['action']}   labels: {', '.join(answer['labels']) or 'none'}   turns: {session['num_turns']}")
    if answer["comment"]:
        print(f"\n{answer['comment']}{FOOTER}\n")
        for problem in problems(answer["comment"], {m["author"] for m in thread["messages"]}):
            print(f"BLOCKED: the comment {problem}")
    print("evidence:", *answer["evidence"], sep="\n  - ")
    if answer["doubt"]:
        print(f"doubt: {answer['doubt']}")


if __name__ == "__main__":
    main()
