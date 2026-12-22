"""Build the community leaderboard using the public pull request history."""
from collections import defaultdict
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


def eligible(pr):
    author = pr.get("user") or {}
    login = author.get("login", "").lower()
    return (
        pr.get("merged_at") and pr["base"]["ref"] in {"main", "android"}
        and author.get("type") == "User" and login not in SERVICE_USERS
        and re.fullmatch(r"[a-z0-9][a-z0-9-]{0,38}", login)
        and not any(label["name"].lower() == "skip-leaderboard" for label in pr["labels"])
    )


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


def collect():
    entries = defaultdict(dict)
    seen = set()
    for pr in pages("pulls?state=closed&sort=created&direction=asc"):
        if not eligible(pr):
            continue
        number = int(pr["number"])
        if number in seen:
            continue
        seen.add(number)
        award = points(pages(f"pulls/{number}/files"))
        if any(award):
            entries[pr["user"]["login"].lower()][number] = award
    return entries


def totals(entries):
    return tuple(map(sum, zip(*entries.values())))


def ranked(entries):
    scores = {who: sum(totals(prs)) for who, prs in entries.items() if who != OWNER and prs}
    previous = None
    for i, who in enumerate(sorted(scores, key=lambda u: (-scores[u], u)), start=1):
        if scores[who] != previous:
            rank = i
            previous = scores[who]
        yield rank, who, scores[who]


def account(who):
    return f"[@{who}](https://github.com/{who})"


def highlights(entries, *, rtl=False):
    rows = []
    for rank, who, score in ranked(entries):
        if rank > 5:
            break
        prs = entries[who]
        target = (f"{URL}/pull/{next(iter(prs))}" if len(prs) == 1
                  else f"{URL}/pulls?q=is%3Apr+is%3Amerged+author%3A{who}")
        # Keep the @ on the left of the GitHub handle in Arabic readers.
        handle = account(who).replace("[@", "[&lrm;@") if rtl else account(who)
        rows.append(f"| {MEDALS.get(rank, rank)} | {handle} | [{len(prs)}]({target}) | **{score}** |")
    return rows or ["| — | — | — | — |"]


def details(entries, ru):
    people = list(ranked(entries))
    rows = []
    for rank, who, score in people:
        code, tests, docs = totals(entries[who])
        rows.append(f"| {MEDALS.get(rank, rank)} | {account(who)} | {code} | {tests} | {docs} | **{score}** |")
    if not rows:
        rows.append("| — | — | — | — | — | — |")
    rows += ["", "## За что начислены баллы" if ru else "## Points by pull request", ""]
    for _, who, _ in people:
        rows += [f"### {account(who)}", "", *receipts(entries[who], ru), ""]
    rows += ["## Автор проекта" if ru else "## Project maintainer", ""]
    if ru:
        rows.append(f"{account(OWNER)} участвует вне конкурса. В зачёт идут только принятые PR по тем же правилам.")
    else:
        rows.append(f"{account(OWNER)} is listed separately so contributors can compete for first place. The same scoring rules apply.")
    if entries.get(OWNER):
        score = sum(totals(entries[OWNER]))
        rows += ["", f"**{'Итого' if ru else 'Total'} · {score}**", "", *receipts(entries[OWNER], ru)]
    return rows


def receipts(prs, ru):
    labels = ("код", "тесты", "документация и локализация") if ru else ("code", "tests", "docs and localization")
    for number, award in sorted(prs.items(), reverse=True):
        terms = " + ".join(f"{n} ({label})" for label, n in zip(labels, award) if n)
        yield f"- [#{number}]({URL}/pull/{number}) · {terms} = **{sum(award)}**"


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
        pages_to_update[path] = highlights(entries, rtl=path.name == "README.ar.md")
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
