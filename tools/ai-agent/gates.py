import re

import patch
import policy

MOST_LINES = 150
READ_FIELDS = {"address", "bitmask", "value_type", "register_type", "multiply", "filters", "lambda", "optionsmap", "response_size", "raw_encode", "offset"}
SHOWN_FIELDS = {"unit_of_measurement", "device_class", "state_class", "accuracy_decimals"}
GOOD = {"success", "neutral", "skipped"}


def unfinished(checks):
    names = {check["name"] for check in checks}
    return sorted(check["name"] for check in checks if check["status"] != "completed") or ([] if "CI result" in names else ["CI result"])


def as_checks(statuses):
    return [{"name": s["context"], "status": "in_progress" if s["state"] == "pending" else "completed", "conclusion": s["state"]} for s in statuses]


def failed(checks):
    return sorted(check["name"] for check in checks if check["status"] == "completed" and check["conclusion"] not in GOOD)


def section(body, title):
    found = re.search(rf"^## {re.escape(title)}\n+(.*?)(?=^## |^---$|\Z)", body.replace("\r\n", "\n"), re.MULTILINE | re.DOTALL)
    return found[1].strip() if found else ""


def entity_reasons(diff):
    found = []
    for family, result in diff.items():
        found += [f"{family}: `{name}` is removed" for name in result["removed"]] + [f"{family}: `{name}` is renamed" for name in result["renamed"]]
        found += [f"{family}: what is written changes: `{name}`" for name in result["writes_changed"]]
        found += [f"{family}: register {address} gets two writers" for address in result["new_clashes"]]
        found += [f"{family}: the reading of `{name}` changes, which needs evidence from an inverter" for name, fields in result["changed"].items()
                  if READ_FIELDS & set(fields) and name not in result["templates"] and name not in result["writes_changed"]]
        found += [f"{family}: Home Assistant shows `{name}` differently" for name, fields in result["changed"].items() if SHOWN_FIELDS & set(fields)]
        found += [f"{family}: `{name}` reads a register that was not read before, which needs evidence from an inverter" for name in result["new_reads"]]
        found += [f"{family}: the setting `{name}` changes" for name, (old, _) in result["settings"].items() if not name.startswith("globals.") or old is not None]
    return found


def reasons(body, files, evidence, review):
    found = []
    if review["verdict"] != "pass":
        found.append(f"the review ended with `{review['verdict']}`")
    if review["doubt"].strip():
        found.append(f"the review has a doubt: {review['doubt'].strip()}")
    if any(finding["severity"] == "blocking" for finding in review["findings"]):
        found.append("the review has a blocking finding")
    names = [file["filename"] for file in files]
    found += [f"`{name}` may only be changed by you" for name in names if not patch.may_change(name)]
    found += [f"`{name}` changes what the tests build" for name in names if name.startswith("tests/") and name.endswith(".yaml")]
    found += [f"`{name}` is copied by users and no test builds it" for name in names if name.startswith("pv-inverter")]
    found += [f"`{file['filename']}` is {file['status']}" for file in files if file["status"] in ("removed", "renamed")]
    lines = sum(file["additions"] + file["deletions"] for file in files if not file["filename"].startswith("tests/"))
    if lines > MOST_LINES:
        found.append(f"{lines} changed lines are more than {MOST_LINES}")
    if any(name.startswith("pv_inverter/") for name in names):
        if evidence["diff"] is None:
            found.append("the configuration is not valid")
        else:
            found += entity_reasons(evidence["diff"])
        if not evidence["proof"]:
            found.append("no test fails on `main` and passes with the change")
    if (breaking := section(body, "Breaking changes")) not in ("none", ""):
        found.append(f"users will notice: {breaking}")
    text = "\n".join([body, *(file.get("patch") or "" for file in files)])
    found += [f"it touches a protected topic: {name.replace('_', ' ')}" for name, pattern in policy.SUBJECTS.items() if pattern.search(text)]
    return found
