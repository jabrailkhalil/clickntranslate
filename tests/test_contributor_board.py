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
    dict(pr(), merged_at=None), pr(branch="experiments"),
    dict(pr(), labels=[{"name": "skip-leaderboard"}]),
])
def test_unscored_authors_and_requests(record):
    assert not board.eligible(record)


def test_points_reward_categories_once_per_merged_change():
    assert board.eligible(pr(branch="android"))
    assert board.points([changed("src/contest.py"), changed("app/Screen.kt"),
                         changed("tests/test_ocr.py"), changed("README.md")]) == (10, 5, 3)
    assert board.points([changed("app/src/androidTest/ExampleTest.kt"),
                         changed("app/res/values-fr/strings.xml")]) == (0, 5, 3)
    assert board.points([changed("src/main.py", 0), changed("tests/a.py", 0, 4),
                         changed("logo.png", 0)]) == (0, 0, 0)
    assert board.points([changed("file.py", 0, 6)]) == (10, 0, 0)


def test_ties_and_maintainer():
    scores = {"bob": {2: (10, 0, 0)}, "alice": {1: (10, 0, 0)},
              "carol": {3: (0, 5, 0)}, board.OWNER: {4: (10, 5, 3)}}
    assert list(board.ranked(scores)) == [(1, "alice", 10), (1, "bob", 10), (3, "carol", 5)]
    assert f"[@{board.OWNER}]" not in "".join(board.highlights(scores))
    assert "[&lrm;@alice]" in board.highlights(scores, rtl=True)[0]
    assert "Total · 18" in "".join(board.details(scores, False))


def test_pagination_and_duplicate_results():
    first = [dict(pr(i), merged_at=None) for i in range(99)] + [pr()]
    with mock.patch.object(board, "api", side_effect=[first, [changed("main.py")] * 100,
                                                     [changed("tests/x.py")], [pr(), pr(login="codex")]]):
        assert board.collect() == {"alice": {7: (10, 5, 0)}}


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
