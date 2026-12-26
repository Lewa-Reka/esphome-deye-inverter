import re

PROTECTED = {
    "safe_mode": re.compile(r"set_safe_modbus_registers|safe[ _-]?mode|tryb\w* awaryjn", re.IGNORECASE),
    "grid_settings": re.compile(r"grid[ _-]settings", re.IGNORECASE),
    "register_write": re.compile(r"write_lambda|use_write_multiple|set_action|turn_o(n|ff)_action", re.IGNORECASE),
    "esphome_version": re.compile(r"min_version", re.IGNORECASE),
}


def reasons(answer, found_problems):
    found = [f"the comment {problem}" for problem in found_problems]
    if answer["action"] == "ask_maintainer":
        return found
    if answer["action"] == "propose_fix":
        found.append("a fix needs your agreement")
    if answer["doubt"].strip():
        found.append(f"doubt: {answer['doubt'].strip()}")
    text = "\n".join([answer["comment"], *answer["evidence"]])
    topics = {*answer["topics"], *(topic for topic, pattern in PROTECTED.items() if pattern.search(text))}
    return found + [f"protected topic: {topic}" for topic in sorted(topics)]
