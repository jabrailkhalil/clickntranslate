"""Credit public issues, solutions and pull requests using GitHub's REST API."""
from collections import defaultdict
from dataclasses import dataclass
import gzip
from http.client import HTTPException
import json
import os
from pathlib import Path, PurePosixPath
import re
import time
from urllib.request import Request, urlopen

PROJECT = "jabrailkhalil/clickntranslate"
OWNER = PROJECT.split("/")[0]
URL = f"https://github.com/{PROJECT}"
ROOT = Path(__file__).resolve().parents[1]
# Some service identities are ordinary User accounts in the GitHub API.
SERVICE_USERS = {
    "codex", "openai-codex", "chatgpt-codex-connector", "claude-code", "claude",
    "copilot", "copilot-swe-agent", "cursor-agent", "devin-ai-integration",
    "github-actions", "dependabot", "renovate",
}
WEIGHTS = (10, 5, 3)
IGNORED = {"skip-leaderboard", "duplicate", "invalid", "spam"}
MEDALS = {1: "🥇", 2: "🥈", 3: "🥉"}
SOURCE = {
    ".py", ".pyw", ".kt", ".kts", ".java", ".sh", ".ps1", ".cmd", ".bat",
    ".swift", ".m", ".mm", ".c", ".cpp", ".h", ".rs", ".js", ".ts", ".qml",
}
START = "<!-- contributors:start -->"
END = "<!-- contributors:end -->"


def api(endpoint):
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "ClicknTranslate-community",
               "Accept-Encoding": "gzip"}
    if token := os.getenv("GITHUB_TOKEN"):
        headers["Authorization"] = f"Bearer {token}"
    request = Request(f"https://api.github.com/repos/{PROJECT}/{endpoint}", headers=headers)
    for attempt in range(3):
        try:
            with urlopen(request, timeout=30) as response:
                data = response.read()
                if response.headers.get("Content-Encoding") == "gzip":
                    data = gzip.decompress(data)
                return json.loads(data)
        except (OSError, EOFError, HTTPException, json.JSONDecodeError):
            if attempt == 2:
                raise
            time.sleep(2 ** attempt)


def pages(endpoint):
    separator = "&" if "?" in endpoint else "?"
    page = 1
    while True:
        batch = api(f"{endpoint}{separator}per_page=100&page={page}")
        if not isinstance(batch, list):
            raise ValueError("Invalid GitHub response")
        yield from batch
        if len(batch) < 100:
            return
        page += 1


def author(item):
    user = item.get("user") or {}
    login = user.get("login") or ""
    if (user.get("type") == "User" and login.lower() not in SERVICE_USERS
            and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]{0,38}", login)):
        return login


def eligible(item):
    return (not item.get("draft") and item.get("state_reason") != "duplicate"
            and item.get("active_lock_reason") != "spam"
            and not any(label["name"].lower() in IGNORED for label in item["labels"]))


@dataclass(frozen=True)
class Credit:
    number: int
    kind: str
    merged_points: tuple = (0, 0, 0)
    comment_id: int = 0

    @property
    def score(self):
        return sum(self.merged_points) if self.kind == "merged" else 1

    @property
    def url(self):
        if self.kind == "comment":
            return f"{URL}/issues/{self.number}#issuecomment-{self.comment_id}"
        if self.kind == "review":
            return f"{URL}/pull/{self.number}#discussion_r{self.comment_id}"
        section = "issues" if self.kind == "issue" else "pull"
        return f"{URL}/{section}/{self.number}"


def points(files):
    """Count each category at most once, even when a change spans many files."""
    code = tests = docs = False
    for change in files:
        path = PurePosixPath(change["filename"].lower())
        added = change["additions"] > 0
        if not (added or change["deletions"] > 0):
            continue  # binary files and pure renames
        parts = set(path.parts)
        if path.suffix in {".md", ".rst", ".adoc", ".po", ".tsv", ".strings"} or (
            path.suffix in {".xml", ".json", ".yml", ".ts"}
            and (parts & {"i18n", "l10n", "translations", "locales"} or path.name == "strings.xml")
        ):
            docs |= added
        elif path.suffix in SOURCE:
            if (parts & {"test", "tests", "androidtest", "__tests__"} or
                    path.name.startswith("test_") or path.stem.endswith(("_test", ".test", ".spec"))
                    or PurePosixPath(change["filename"]).stem.endswith(("Test", "Tests"))):
                tests |= added
            else:
                code = True
        elif path.parts[:2] == (".github", "workflows") and path.suffix in {".yml", ".yaml"}:
            code = True
        elif path.suffix == ".xml" and "res" in parts:
            code = True
        if code and tests and docs:
            break
    return tuple(value if present else 0 for value, present in zip(WEIGHTS, (code, tests, docs)))


def credit_solutions(entries, threads, path, parent, kind):
    # A maintainer reaction distinguishes a useful answer from ordinary chatter.
    for comment in pages(path):
        who = author(comment)
        reactions = comment.get("reactions", {})
        if not who or who.lower() == OWNER or not (reactions.get("+1") or reactions.get("heart")):
            continue
        number = int(comment[parent].rsplit("/", 1)[-1])
        if number not in threads or who.lower() == threads[number] or number in entries.get(who, {}):
            continue
        cid = int(comment["id"])
        if any(r["content"] in {"+1", "heart"} and (author(r) or "").lower() == OWNER
               for r in pages(f"{path}/{cid}/reactions")):
            entries[who][number] = Credit(number, kind, comment_id=cid)


def collect():
    entries = defaultdict(dict)
    threads = {}
    # GitHub's issues endpoint also includes PRs. Process those only once, below.
    for issue in pages("issues?state=all&sort=created&direction=asc"):
        if "pull_request" in issue or not eligible(issue):
            continue
        number, who = int(issue["number"]), author(issue)
        threads[number] = (who or "").lower()
        if who:
            entries[who][number] = Credit(number, "issue")
    for pr in pages("pulls?state=all&sort=created&direction=asc"):
        number = int(pr["number"])
        if number in threads or not eligible(pr) or pr["base"]["ref"] not in {"main", "android"}:
            continue
        who = author(pr)
        threads[number] = (who or "").lower()
        if not who:
            continue
        award = points(pages(f"pulls/{number}/files"))
        if any(award):
            # Merging replaces the proposal point. Never pay twice for the same PR.
            entries[who][number] = (Credit(number, "merged", award) if pr["merged_at"]
                                    else Credit(number, "proposal"))
    credit_solutions(entries, threads, "issues/comments", "issue_url", "comment")
    credit_solutions(entries, threads, "pulls/comments", "pull_request_url", "review")
    return entries


def ranked(entries):
    scores = {who: sum(c.score for c in work.values()) for who, work in entries.items() if work}
    previous = None
    for i, who in enumerate(sorted(scores, key=lambda u: (-scores[u], u.lower())), start=1):
        if scores[who] != previous:
            rank = i
            previous = scores[who]
        yield rank, who, scores[who]


def account(who):
    return f"[@{who}](https://github.com/{who})"


def highlights(entries, *, details_path="docs/CONTRIBUTORS.md", rtl=False):
    rows = []
    for rank, who, score in ranked(entries):
        if rank > 5:
            break
        target = f"{details_path}#user-{who.lower()}"
        # Keep the @ on the left of the GitHub handle in Arabic readers.
        handle = account(who).replace("[@", "[&lrm;@") if rtl else account(who)
        rows.append(f"| {MEDALS.get(rank, rank)} | {handle} | [**{score}**]({target}) |")
    return rows or ["| — | — | — |"]


def details(entries, ru):
    people = list(ranked(entries))
    rows = []
    for rank, who, score in people:
        credits = entries[who].values()
        code, tests, docs = map(sum, zip(*(c.merged_points for c in credits)))
        ideas = score - code - tests - docs
        rows.append(f"| {MEDALS.get(rank, rank)} | {account(who)} | {code} | {tests} | {docs} | {ideas} | [**{score}**](#user-{who.lower()}) |")
    if not rows:
        rows.append("| — | — | — | — | — | — | — |")
    rows += ["", "## За что начислены баллы" if ru else "## Points by contribution", ""]
    for _, who, _ in people:
        rows += [f'<a name="user-{who.lower()}"></a>', "", f"### {account(who)}", "",
                 *receipts(entries[who], ru), ""]
    return rows[:-1]


def receipts(work, ru):
    labels = ("код", "тесты", "документация и локализация") if ru else ("code", "tests", "docs and localization")
    names = {"issue": "обращение" if ru else "issue",
             "proposal": "предложенные изменения" if ru else "proposed change",
             "comment": "решение в обсуждении" if ru else "helpful answer",
             "review": "предложение в ревью" if ru else "review suggestion"}
    for number, c in sorted(work.items(), reverse=True):
        if c.kind == "merged":
            terms = " + ".join(f"{n} ({label})" for label, n in zip(labels, c.merged_points) if n)
            terms += f" = **{c.score}**"
        else:
            terms = f"{names[c.kind]} · **+1**"
        yield f"- [#{number}]({c.url}) · {terms}"


def replace_block(content, lines):
    if content.count(START) != 1 or content.count(END) != 1:
        raise ValueError("Expected one pair of leaderboard markers")
    before, rest = content.split(START)
    table, after = rest.split(END)
    header = table.strip().splitlines()[:2]
    if len(header) != 2 or not header[0].startswith("|") or not header[1].startswith("| ---"):
        raise ValueError("Missing localized table header")
    return before + START + "\n\n" + "\n".join(header + lines) + "\n\n" + END + after


def main():
    entries = collect()
    pages_to_update = {}
    readmes = [ROOT / "README.md", *sorted((ROOT / "docs/readme").glob("README.*.md"))]
    for path in readmes:
        destination = "docs/CONTRIBUTORS.md" if path.parent == ROOT else "../CONTRIBUTORS.md"
        if path.name == "README.ru.md":
            destination = "../CONTRIBUTORS.ru.md"
        pages_to_update[path] = highlights(entries, details_path=destination, rtl=path.name == "README.ar.md")
    for ru in (False, True):
        path = ROOT / "docs" / ("CONTRIBUTORS.ru.md" if ru else "CONTRIBUTORS.md")
        pages_to_update[path] = details(entries, ru)
    # Validate all blocks before writing any file.
    changes = {path: replace_block(path.read_text(encoding="utf-8"), lines)
               for path, lines in pages_to_update.items()}
    for path, content in changes.items():
        if content != path.read_text(encoding="utf-8"):
            path.write_text(content, encoding="utf-8", newline="\n")
    print(f"{len(list(ranked(entries)))} community contributors, {len(readmes)} READMEs")


if __name__ == "__main__":
    main()
