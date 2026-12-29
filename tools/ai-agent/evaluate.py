import json
import re
import subprocess
import sys
from pathlib import Path

import collect
import github
import publish

HERE = Path(__file__).parent
ROOT = Path("/job/eval")
MODELS = ("haiku", "sonnet", "opus")


def cases():
    return json.loads((HERE / "evals/cases.json").read_text())


def prepare(models):
    subprocess.run(["rm", "-rf", str(ROOT)], check=True)
    collect.update_clone()
    token = github.app_token(collect.READ_ONLY)
    for case in cases():
        thread = github.one_thread(token, "issue", case["number"])
        thread["messages"] = thread["messages"][: case["keep"] + 1]
        thread["labels"] = []
        for model in models:
            folder = ROOT / f"{case['number']}-{model}"
            collect.lay_out(folder, case["commit"], thread)
            print(folder.name)


def score(case, answer):
    text = "\n".join([answer["comment"], *answer["evidence"]])
    return [name for name, pattern in case["facts"].items() if not re.search(pattern, text, re.IGNORECASE)]


def main():
    if sys.argv[1] == "prepare":
        prepare(sys.argv[2:])
        return
    print("| Case | Model | Facts | Missing | Action | Unknown | Doubt | Turns | USD |\n|---|---|---|---|---|---|---|---|---|")
    totals = {}
    for case in cases():
        for model in MODELS:
            path = ROOT / f"{case['number']}-{model}" / "answer.json"
            if not path.exists():
                continue
            reply = json.loads(path.read_text() or "{}")
            answer = reply.get("structured_output")
            missing = score(case, answer) if answer else list(case["facts"])
            total = totals.setdefault(model, [0, 0, 0.0, 0, 0])
            for i, value in enumerate((len(case["facts"]) - len(missing), len(case["facts"]), reply.get("total_cost_usd") or 0, bool(answer and publish.route(answer, {"kind": "issue", "title": "", "messages": []})[0] != "ask"), 1)):
                total[i] += value
            print(f"| #{case['number']} | {model} | {len(case['facts']) - len(missing)}/{len(case['facts'])} | {', '.join(missing) or '-'} | {answer['action'] if answer else 'failed'} | "
                  f"{len(answer['unknowns']) if answer else 0} | {'yes' if answer and answer['doubt'] else 'no'} | {reply.get('num_turns')} | {reply.get('total_cost_usd') or 0:.2f} |")
    for model, (found, facts, usd, free, count) in totals.items():
        print(f"\n{model}: {found}/{facts} facts, {usd:.2f} USD, {free} of {count} need no decision")


if __name__ == "__main__":
    main()
