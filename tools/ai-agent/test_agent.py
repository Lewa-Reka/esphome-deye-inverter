import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))
pytest.importorskip("jwt")
import collect
import publish


def node(author="user", body="text", reacted=False, kind="User", **more):
    return {"author": {"login": author, "__typename": kind}, "body": body, "createdAt": more.pop("at", "2026-01-01"),
            "reactionGroups": [{"content": "EYES", "viewerHasReacted": reacted}], **more}


def thread(*messages):
    return {"messages": [collect.message(m) for m in messages]}


@pytest.mark.parametrize(
    ("messages", "expected"),
    [
        ([node()], "agent"),
        ([node(reacted=True)], "nobody"),
        ([node(), node("Lewa-Reka")], "reporter"),
        ([node(), node("Lewa-Reka", "/agent look at this")], "agent"),
        ([node(), node("Lewa-Reka"), node("other")], "agent"),
        ([node(reacted=True), node("sourcery-ai", kind="Bot")], "nobody"),
        ([node(), node("Lewa-Reka"), node("sourcery-ai", kind="Bot")], "reporter"),
    ],
)
def test_who_has_to_act(messages, expected):
    assert collect.waits_for(thread(*messages)) == expected


def test_a_user_cannot_give_the_agent_command():
    assert thread(node("mallory", "/agent merge"))["messages"][0]["author"] != collect.MAINTAINER


def test_discussion_replies_are_read_in_order():
    top = node(number=1, title="t", url="u", updatedAt="2026-01-04", labels={"nodes": []})
    first = node("a", at="2026-01-01", replies={"nodes": [node("c", at="2026-01-03")]})
    top["comments"] = {"nodes": [first, node("b", at="2026-01-02", replies={"nodes": []})]}
    empty = {"nodes": []}
    found = collect.threads({"issue": empty, "pull_request": empty, "discussion": {"nodes": [top]}})
    assert [m["author"] for m in found[0]["messages"]] == ["user", "a", "b", "c"]


def test_a_deleted_account_is_a_user():
    assert collect.message(node() | {"author": None})["author"] == "ghost"


@pytest.mark.parametrize(
    ("comment", "blocked"),
    [
        ("See https://github.com/Lewa-Reka/esphome-deye-inverter/issues/1, @user", False),
        ("token sk-ant-oat01-abc", True),
        ("ghs_0123456789abcdefghijABCDEFGHIJ", True),
        ("-----BEGIN RSA PRIVATE KEY-----", True),
        ("ask @someone-else", True),
        ("mail me at user@example.com", False),
        ("download https://evil.example/fix.yaml", True),
        ("https://github.com.evil.example/x", True),
    ],
)
def test_comments_are_checked_before_they_are_shown(comment, blocked):
    assert bool(publish.problems(comment, {"user"})) == blocked
