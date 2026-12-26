import json
import sys

NEEDED = 10


def streak(entries):
    count = 0
    for entry in entries:
        if entry["kind"] == "decision" and not entry.get("auto") and entry["outcome"] != "marked":
            count = count + 1 if entry["outcome"] == "published" and not entry["edited"] else 0
    return count


def summary(entries):
    sessions = [e for e in entries if e["kind"] == "session"]
    decisions = [e for e in entries if e["kind"] == "decision"]
    published = [e for e in decisions if e["outcome"] == "published"]
    lines = [f"threads: {len({e['number'] for e in sessions})}, sessions: {len(sessions)}, failed: {sum(not e['ok'] for e in sessions)}",
             f"published: {len(published)}, without edits: {sum(not e['edited'] for e in published)}, by --auto: {sum(bool(e.get('auto')) for e in published)}",
             f"marked without an answer: {sum(e['outcome'] == 'marked' for e in decisions)}, skipped: {sum(e['outcome'] == 'skipped' for e in decisions)}, left for you by --auto: {sum(e['outcome'] == 'left' for e in decisions)}"]
    for model in sorted({e["model"] for e in sessions}):
        used = [e for e in sessions if e["model"] == model]
        lines.append(f"{model}: {len(used)} sessions, {sum(e['usd'] or 0 for e in used):.2f} USD at API prices")
    return lines + [f"answers in a row that you published without edits: {streak(entries)} of {NEEDED}"]


def main():
    entries = [json.loads(line) for line in sys.stdin if line.strip()]
    print(streak(entries) if sys.argv[1:] == ["streak"] else "\n".join(summary(entries)))


if __name__ == "__main__":
    main()
