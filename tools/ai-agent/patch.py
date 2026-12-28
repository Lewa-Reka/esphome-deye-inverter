import base64
import re
import subprocess
from pathlib import Path

CLONE = Path("/state/repo")
ALLOWED = re.compile(r"pv_inverter/.+\.yaml|pv-inverter[\w.-]*\.yaml|docs/.+\.md|tests/test_\w+\.py|tests/snapshots/\w+\.json|tests/(?:host/[13]p_\w+|deye_hybrid_\w+)\.yaml")
LARGEST = 400_000


class Rejected(Exception):
    pass


def may_change(path):
    return ALLOWED.fullmatch(path) is not None and ".." not in path and not path.endswith(("AGENTS.md", "CLAUDE.md"))


def git(*args):
    return subprocess.run(["git", "-C", str(CLONE), *args], check=True, capture_output=True).stdout


def committed(commit):
    found = {}
    for line in git("ls-tree", "-r", "-z", commit).decode().split("\0"):
        if line:
            mode, _, _, path = re.split(r"[ \t]", line, maxsplit=3)
            found[path] = mode
    return found


def before(commit, path):
    return git("show", f"{commit}:{path}")


def ours(path, base):
    return path in ("THREAD.md", "NOTE.md", "REVIEW.md", "CHANGE.diff", "PULL.md", "EVIDENCE.md", "DECISIONS.md") or path.startswith((".claude/", "ATTACHMENTS/")) or (path.endswith(".txt") and f"{path[:-4]}.pdf" in base)


def keep_line_endings(old, new):
    unix = new.replace(b"\r\n", b"\n")
    return unix.replace(b"\n", b"\r\n") if old.count(b"\r\n") * 2 > old.count(b"\n") else unix


def tests_in(text):
    return set(re.findall(r"^def (test_\w+)", text, re.MULTILINE))


def marks_in(text):
    return len(re.findall(r"\b(?:skip|skipif|xfail|importorskip)\b", text))


def collect(tree, commit, may_be_empty=False, tests_of=None):
    base, changes, wrong = committed(commit), {}, []
    known = committed(tests_of) if tests_of else base
    seen = set()
    for file in sorted(tree.rglob("*")):
        path = file.relative_to(tree).as_posix()
        if ours(path, base) or (file.is_dir() and not file.is_symlink()):
            continue
        seen.add(path)
        if base.get(path) == "120000" and file.is_symlink():
            continue
        if file.is_symlink() or not file.is_file():
            wrong.append(f"{path} is not a plain file")
            continue
        if file.stat().st_size > LARGEST and path not in base:
            wrong.append(f"{path} is too large")
            continue
        new, old = file.read_bytes(), before(commit, path) if path in base else None
        if new == old:
            continue
        if not may_change(path):
            wrong.append(f"{path} may not be changed")
            continue
        try:
            text = new.decode("utf-8")
        except UnicodeDecodeError:
            text = "\0"
        if "\0" in text or len(new) > LARGEST:
            wrong.append(f"{path} is not a text file of a normal size")
            continue
        if old is not None:
            new = keep_line_endings(old, new)
            if new == old:
                continue
            if path.startswith("tests/test_"):
                protected = tests_in(before(tests_of or commit, path).decode()) if path in known else set()
                if lost := (tests_in(old.decode()) & protected) - tests_in(text):
                    wrong.append(f"{path} lost the tests {', '.join(sorted(lost))}")
                if marks_in(text) > marks_in(old.decode()):
                    wrong.append(f"{path} skips more tests than before")
        changes[path] = base64.b64encode(new).decode()
    wrong += [f"{path} was deleted" for path in base if path not in seen and not ours(path, base)]
    if wrong:
        raise Rejected("These changes are not allowed. Undo them:\n" + "\n".join(f"- {line}" for line in wrong[:20]))
    if not changes and not may_be_empty:
        raise Rejected("Nothing was changed.")
    return changes


def changed(base, head):
    return [path for path in git("diff", "--name-only", "--no-renames", "-z", base, head).decode().split("\0") if path]


def links(base, head):
    there = committed(head)
    return {path for path in changed(base, head) if there.get(path) not in (None, "100644", "100755")}


def between(base, head):
    there, skipped = committed(head), links(base, head)
    return {path: base64.b64encode(before(head, path)).decode() if path in there else None for path in changed(base, head) if path not in skipped}


def shown_lines(diff):
    found, path, line = set(), None, 0
    for text in diff.splitlines():
        if text.startswith("+++ "):
            path = text[6:] if text.startswith("+++ b/") else None
        elif text.startswith("@@"):
            line = int(re.match(r"@@ -\S+ \+(\d+)", text)[1])
        elif text[:1] in ("+", " ") and path:
            found.add((path, line))
            line += 1
    return found


def difference(base, head, changes):
    known, there, skipped = committed(base), committed(head), links(base, head)
    want = {path: None if content is None else base64.b64decode(content) for path, content in changes.items()}
    want |= {path: before(base, path) if path in known else None for path in changed(base, head) if path not in changes and path not in skipped}
    is_new = {path: content for path, content in want.items() if content != (before(head, path) if path in there else None)}
    return {path: base64.b64encode(content).decode() for path, content in is_new.items() if content is not None}, [path for path, content in is_new.items() if content is None]


def families(paths):
    found = set()
    for path in paths:
        if not path.startswith(("pv_inverter/", "tests/")) or path.endswith(".md"):
            continue
        if "1p" in path:
            found.add("1p_lv")
        elif "3p_hv" in path or path.endswith("/_hv.yaml"):
            found.add("3p_hv")
        elif "3p" in path:
            found |= {"3p_lv", "3p_hv"}
        else:
            found |= {"1p_lv", "3p_lv", "3p_hv"}
    return sorted(found)


def write(tree, commit, changes, only=""):
    archive = git("archive", commit, "pv_inverter", "tests")
    subprocess.run(["tar", "x", "-C", str(tree)], input=archive, check=True)
    for path, content in changes.items():
        if path.startswith(("pv_inverter/", "tests/")) and path.startswith(only):
            if content is None:
                (tree / path).unlink(missing_ok=True)
                continue
            (tree / path).parent.mkdir(parents=True, exist_ok=True)
            (tree / path).write_bytes(base64.b64decode(content))
