import gzip
from http.client import IncompleteRead
from unittest import mock

import pytest

from tools import contributor_board as board


def test_truncated_response_is_retried():
    response = mock.MagicMock()
    response.__enter__.return_value = response
    response.headers = {"Content-Encoding": "gzip"}
    response.read.side_effect = [IncompleteRead(b"["), gzip.compress(b"[1]")]
    with mock.patch.object(board, "urlopen", return_value=response), mock.patch.object(board.time, "sleep"):
        assert board.api("pulls") == [1]
    assert response.read.call_count == 2


def pr(number=7, login="alice", branch="main"):
    return {
        "number": number, "merged_at": "2026-10-21", "base": {"ref": branch},
        "user": {"type": "User", "login": login}, "labels": [],
    }


def changed(path, additions=1, deletions=0):
    return {"filename": path, "additions": additions, "deletions": deletions}


@pytest.mark.parametrize("record", [
    pr(login="codex"), pr(login="Copilot"), pr(login="github-actions[bot]"),
    pr(login="cursor-agent"), pr(login="a](https://bad.example)"),
    dict(pr(), user=None), dict(pr(), user={"type": "Bot", "login": "automation"}),
    dict(pr(), draft=True), pr(branch="experiments"), dict(pr(), active_lock_reason="spam"),
    dict(pr(), state_reason="duplicate"), dict(pr(), labels=[{"name": "Invalid"}]),
    dict(pr(), labels=[{"name": "skip-leaderboard"}]),
])
def test_unscored_authors_and_requests(record):
    with mock.patch.object(board, "api", side_effect=[[], [record], [], []]):
        assert not board.collect()


def test_points_reward_categories_once_per_merged_change():
    assert board.points([changed("src/contest.py"), changed("app/Screen.kt"),
                         changed("tests/test_ocr.py"), changed("README.md")]) == (10, 5, 3)
    assert board.points([changed("app/src/androidTest/ExampleTest.kt"),
                         changed("app/res/values-fr/strings.xml")]) == (0, 5, 3)
    assert board.points([changed("src/main.py", 0), changed("tests/a.py", 0, 4),
                         changed("logo.png", 0)]) == (0, 0, 0)
    assert board.points([changed("file.py", 0, 6)]) == (10, 0, 0)


def test_ties_and_maintainer():
    scores = {"bob": {2: board.Credit(2, "merged", (10, 0, 0))},
              "alice": {1: board.Credit(1, "merged", (10, 0, 0))},
              "carol": {3: board.Credit(3, "issue")},
              board.OWNER: {4: board.Credit(4, "merged", (10, 5, 3))}}
    assert list(board.ranked(scores)) == [(1, board.OWNER, 18), (2, "alice", 10),
                                           (2, "bob", 10), (4, "carol", 1)]
    assert "[&lrm;@alice]" in board.highlights(scores, rtl=True)[1]
    assert 'name="user-carol"' in "".join(board.details(scores, False))
    scores[board.OWNER] = {4: board.Credit(4, "issue")}
    assert list(board.ranked(scores))[0] == (1, "alice", 10)


def test_pagination_and_duplicate_results():
    first = [dict(pr(i), draft=True) for i in range(99)] + [pr()]
    with mock.patch.object(board, "api", side_effect=[[], first, [changed("main.py")] * 100,
                                                     [changed("tests/x.py")], [pr(), pr(login="codex")], [], []]):
        assert board.collect() == {"alice": {7: board.Credit(7, "merged", (10, 5, 0))}}


@pytest.mark.parametrize("merged,expected", [(None, 1), ("2026-10-21", 15)])
def test_proposal_becomes_merged_without_duplicate_points(merged, expected):
    proposed = dict(pr(branch="android"), merged_at=merged)
    # PRs appear in both /issues and /pulls. A real issue must count separately.
    issues = [dict(proposed, pull_request={}), pr(1, "DocStep"), pr(2, "DocStep"),
              pr(3, "copilot"), dict(pr(4, "Bob"), labels=[{"name": "spam"}])]
    files = [changed("app.kt"), changed("tests/first.py")]
    with mock.patch.object(board, "api", side_effect=[issues, [proposed], files, [], []]):
        entries = board.collect()
    assert set(entries) == {"alice", "DocStep"}
    assert entries["alice"][7].score == expected
    assert sum(c.score for c in entries["DocStep"].values()) == 2
    assert entries["DocStep"][1].url.endswith("/issues/1")
    assert entries["alice"][7].url.endswith("/pull/7")


def test_solutions_need_maintainer_recognition_and_count_once_per_thread():
    def comment(cid, who, number):
        return dict(pr(login=who), id=cid, issue_url=f"{board.URL}/issues/{number}",
                    pull_request_url=f"{board.URL}/pulls/{number}", reactions={"+1": 1})

    replies = [comment(1, "alice", 7), comment(2, "carol", 7), comment(3, "carol", 7),
               comment(4, "bob", 7), comment(5, "codex", 1), comment(6, "eve", 13),
               comment(7, board.OWNER, 1)]
    reviews = [comment(8, "carol", 7), comment(9, "tom", 7)]
    reactions = [dict(pr(login=board.OWNER), content="heart")]
    fake = [dict(pr(login="bob"), content="+1"), dict(pr(login=board.OWNER), content="eyes")]
    results = [[pr(1, "dana")], [pr()], [changed("src/main.py")], replies, reactions,
               fake, reviews, reactions]
    with mock.patch.object(board, "api", side_effect=results):
        entries = board.collect()
    assert set(entries) == {"alice", "dana", "carol", "tom"}
    assert entries["alice"][7].score == 10
    assert entries["carol"][7].url.endswith("/issues/7#issuecomment-2")
    assert entries["tom"][7].url.endswith("/pull/7#discussion_r9")
    assert entries["tom"][7].score == 1


def test_markdown_preserves_localized_headers_and_rejects_bad_markers():
    prefix = "A\n" + board.START + "\n\n| Место | Баллы |\n| --- | ---: |\n"
    text = prefix + "\n" + board.END + "\nB"
    out = board.replace_block(text, ["| 🥇 | 10 |"])
    assert out.startswith(prefix) and out.endswith("\nB")
    assert out == board.replace_block(out, ["| 🥇 | 10 |"])
    with pytest.raises(ValueError):
        board.replace_block(text * 2, [])
    with pytest.raises(ValueError):
        board.replace_block(text.replace("| --- |", "error"), [])
