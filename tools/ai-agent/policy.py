import re

SUBJECTS = {
    "safe_mode": re.compile(r"set_safe_modbus_registers|safe[ _-]?mode|tryb\w* awaryjn", re.IGNORECASE),
    "grid_settings": re.compile(r"grid[ _-](settings|protection)|ustawie\w+ sieci", re.IGNORECASE),
}
PATTERNS = SUBJECTS | {
    "register_write": re.compile(r"write_lambda|use_write_multiple|set_action|turn_o(n|ff)_action", re.IGNORECASE),
    "esphome_version": re.compile(r"min_version|minimum esphome version", re.IGNORECASE),
    "renamed_or_removed_entity": re.compile(r"(renam|remov)\w+ (the |this |an? )?(entity|sensor|switch|select|number)|(zmian\w+ nazwy|usuni\w+) (encji|sensora)", re.IGNORECASE),
}
NOT_BY_ITSELF = {"safe_mode", "grid_settings", "renamed_or_removed_entity", "esphome_version", "closing_a_thread", "release", "conflicting_evidence"}
ONLY_FOR_CHANGES = {"esphome_version"}


def topics(answer, thread):
    text = "\n".join([answer["comment"], *answer["evidence"], *answer.get("unknowns", [])])
    asked = "\n".join([thread["title"], *[m["body"] for m in thread["messages"] if not m["bot"]][-1:]])
    found = {name for name, pattern in PATTERNS.items() if pattern.search(text)}
    return {*answer["topics"], *found, *(name for name, pattern in SUBJECTS.items() if pattern.search(asked))}


def decide(answer, thread, problems):
    reasons = [f"the comment {problem}" for problem in problems]
    if answer["action"] == "ask_maintainer":
        return ("ask" if reasons else "publish"), reasons
    if answer["action"] == "propose_fix":
        reasons += [f"protected topic: {name}" for name in sorted(topics(answer, thread) & NOT_BY_ITSELF)]
        reasons += ["the change belongs to a pull request of somebody else"] * (thread["kind"] == "pull_request")
        return ("ask" if reasons else "fix"), reasons
    if answer["doubt"].strip():
        reasons.append(f"doubt: {answer['doubt'].strip()}")
    reasons += [f"protected topic: {name}" for name in sorted(topics(answer, thread) - ONLY_FOR_CHANGES)]
    return ("ask", reasons) if reasons else ("publish", [f"unknown: {fact}" for fact in answer.get("unknowns", [])])
