#!/usr/bin/env python3
"""Re-reads every figure on the page and fails if one no longer matches its source.

Each number in index.html sits beside a link to the thing that proves it: a
GitHub search, a repository's commit list, a pull request list, pub.dev, dev.to,
or the repositories tab. This script takes the number and the link together,
runs the link's query again, and prints a line per figure. It exits non-zero
listing every figure that disagrees, and it fails if a noindex robots meta tag
comes back.

Usage:
    python3 scripts/verify_numbers.py                  # the index.html in this repo
    python3 scripts/verify_numbers.py --page URL       # a served copy, e.g. the live page
    GITHUB_TOKEN=... python3 scripts/verify_numbers.py # higher limit on the REST calls

The GitHub search calls are deliberately made without a token. A token also
counts commits and pull requests in private repositories, and the page counts
public work, so the token would make every commit figure look wrong. When
GITHUB_TOKEN is set it is used only for the REST calls (commit counts, the
repository list), where the unauthenticated limit is 60 requests an hour.
"""

import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_PAGE = os.path.join(ROOT, "index.html")
UA = "2026-archive-number-check"
WORDS = {
    "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
    "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12,
}

results = []      # (ok, label, page_value, source_value)
skipped = []      # figures this script cannot check on its own


def number(text):
    text = text.strip().replace(",", "").replace("\u00a0", "")
    if text.lower() in WORDS:
        return WORDS[text.lower()]
    if re.fullmatch(r"-?\d+", text):
        return int(text)
    return None


def fetch(url, token=None):
    headers = {"User-Agent": UA, "Accept": "application/vnd.github+json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    request = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(request, timeout=60) as response:
        return response.read().decode("utf-8", "replace"), dict(response.headers)


def github_json(url, token=None, attempts=4):
    """GET a GitHub URL, waiting out the search rate limit instead of failing."""
    for attempt in range(attempts):
        try:
            body, _ = fetch(url, token)
            return json.loads(body)
        except urllib.error.HTTPError as error:
            if error.code in (403, 429) and attempt + 1 < attempts:
                time.sleep(20)
                continue
            raise
    raise RuntimeError("gave up on " + url)


def search_count(kind, query):
    """A GitHub search total, counted the way a logged-out reader sees it."""
    url = "https://api.github.com/search/%s?per_page=1&q=%s" % (kind, urllib.parse.quote(query))
    time.sleep(1)
    return github_json(url)["total_count"]


def search_items(kind, query, limit=1000):
    items = []
    page = 1
    while len(items) < limit:
        url = "https://api.github.com/search/%s?per_page=100&page=%d&q=%s" % (
            kind, page, urllib.parse.quote(query))
        time.sleep(1)
        body = github_json(url)
        batch = body.get("items", [])
        items.extend(batch)
        if len(batch) < 100 or len(items) >= body.get("total_count", 0):
            break
        page += 1
    return items


def commit_count(full_name, token):
    url = "https://api.github.com/repos/%s/commits?per_page=1" % full_name
    _, headers = fetch(url, token)
    link = headers.get("Link") or headers.get("link") or ""
    match = re.search(r'[?&]page=(\d+)>; rel="last"', link)
    if match:
        return int(match.group(1))
    return 1


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--page", default=DEFAULT_PAGE,
                        help="path or URL of the page to check (default: index.html in this repo)")
    parser.add_argument("--token", default=os.environ.get("GITHUB_TOKEN"),
                        help="token for the REST calls only; search stays unauthenticated")
    args = parser.parse_args()

    if re.match(r"https?://", args.page):
        body, _ = fetch(args.page)
        where = args.page
    else:
        with open(args.page, encoding="utf-8") as handle:
            body = handle.read()
        where = args.page

    print("checking " + where)

    # ---- the page's own links and the two lists of pull requests -------------
    stats = re.findall(
        r'<div class="arch-stat">.*?<a href="([^"]+)" class="arch-num-link">([^<]+)</a>'
        r'.*?<dd class="arch-stat-note">([^<]+)</dd>', body, re.S)
    proofs = re.findall(
        r'<span class="arch-proof-value"><a href="([^"]+)" class="arch-num-link">([^<]+)</a></span>'
        r'<span class="arch-proof-note">([^<]+)</span>', body, re.S)
    merged_list = re.findall(r'<ul class="arch-prs">(.*?)</ul>', body, re.S)
    open_block = re.findall(r'<div class="arch-open">(.*?)</div>', body, re.S)
    merged_links = re.findall(r'href="(https://github\.com/[^"]+/pull/\d+)"', merged_list[0]) if merged_list else []
    open_links = re.findall(r'href="(https://github\.com/[^"]+/pull/\d+)"', open_block[0]) if open_block else []

    decoded = urllib.parse.unquote(body)   # the search links are percent-encoded
    year_match = re.search(r"committer-date:(\d{4})-01-01\.\.(\d{4})-12-31", decoded)
    year = year_match.group(1) if year_match else str(time.gmtime().tm_year - 1)
    author_match = re.search(r"author:(\w+)", decoded)
    author = author_match.group(1) if author_match else ""

    # ---- the stat strip ------------------------------------------------------
    merged_items = None
    for href, value, note in stats:
        shown = number(value)
        if "/search?" in href:
            query = urllib.parse.parse_qs(urllib.parse.urlparse(href).query).get("q", [""])[0]
            kind = "commits" if "type=commits" in href else "issues"
            actual = search_count(kind, query)
        elif href == "#upstream":
            if merged_items is None:
                merged_items = search_items(
                    "issues", "author:%s is:pr is:merged created:%s-01-01..%s-12-31" % (author, year, year))
            actual = sum(1 for item in merged_items
                         if item["repository_url"].split("/repos/")[1].split("/")[0].lower() != author.lower())
        elif "tab=repositories" in href:
            repos = []
            page = 1
            while True:
                body_json = github_json(
                    "https://api.github.com/users/%s/repos?per_page=100&type=owner&sort=created&direction=desc&page=%d"
                    % (author, page), args.token)
                repos.extend(body_json)
                if len(body_json) < 100:
                    break
                page += 1
            actual = sum(1 for repo in repos
                         if not repo["fork"] and not repo["private"] and repo["created_at"][:4] == year)
        elif "dev.to/" in href:
            handle = href.rstrip("/").split("/")[-1]
            actual = len(json.loads(fetch("https://dev.to/api/articles?username=%s&per_page=100" % handle)[0]))
        elif "pub.dev/" in href:
            packages = set(re.findall(r"https://pub\.dev/packages/([a-z0-9_]+)", body))
            for name in packages:
                fetch("https://pub.dev/api/packages/" + name)
            actual = len(packages)
        else:
            skipped.append("%s %s (%s)" % (value, note, href))
            continue
        results.append((shown == actual, "%s %s" % (value, note), shown, actual))

    # ---- the proof lines under each project ---------------------------------
    for href, value, note in proofs:
        shown = number(value)
        commits = re.search(r"github\.com/([^/]+/[^/]+)/commits/", href)
        pulls = re.search(r"github\.com/([^/]+/[^/]+)/pulls\?", href)
        pub = re.search(r"pub\.dev/packages/([a-z0-9_]+)", href)
        if commits:
            actual = commit_count(commits.group(1), args.token)
        elif pulls and "is%3Amerged" in href:
            actual = search_count("issues", "repo:%s is:pr is:merged" % pulls.group(1))
        elif pub and shown is None:
            latest = json.loads(fetch("https://pub.dev/api/packages/" + pub.group(1))[0])["latest"]["version"]
            results.append((value.strip() == latest, "%s %s" % (value, note), value.strip(), latest))
            continue
        else:
            skipped.append("%s %s (%s)" % (value, note, href))
            continue
        if shown is None:
            skipped.append("%s %s (%s)" % (value, note, href))
            continue
        results.append((shown == actual, "%s %s" % (value, note), shown, actual))

    # ---- the sentence above the two pull request lists ----------------------
    lede = re.search(r'<p class="arch-lede">(.*?)</p>', body, re.S)
    if lede:
        sentence = re.sub(r"<[^>]+>", "", lede.group(1))
        words = re.findall(r"\b([A-Za-z]+|\d+)\b", sentence)
        counts = [number(word) for word in words]
        counts = [count for count in counts if count is not None]
        if len(counts) >= 3:
            if merged_items is None:
                merged_items = search_items(
                    "issues", "author:%s is:pr is:merged created:%s-01-01..%s-12-31" % (author, year, year))
            upstream = [item for item in merged_items
                        if item["repository_url"].split("/repos/")[1].split("/")[0].lower() != author.lower()]
            open_items = search_items("issues", "author:%s is:pr is:open" % author)
            open_upstream = [item for item in open_items
                             if item["repository_url"].split("/repos/")[1].split("/")[0].lower() != author.lower()]
            results.append((counts[0] == len(upstream), "merged pull requests in repos I do not own",
                            counts[0], len(upstream)))
            results.append((counts[1] == len({item["repository_url"] for item in upstream}),
                            "projects those merged into", counts[1],
                            len({item["repository_url"] for item in upstream})))
            results.append((counts[2] == len(open_upstream), "open pull requests upstream",
                            counts[2], len(open_upstream)))
            results.append((counts[0] == len(merged_links), "merged pull requests listed", counts[0], len(merged_links)))
            results.append((counts[2] == len(open_links), "open pull requests listed", counts[2], len(open_links)))

    # ---- the sentence under the stat strip ----------------------------------
    turn = re.search(r'<p class="arch-turn">(.*?)</p>', body, re.S)
    if turn:
        sentence = re.sub(r"<[^>]+>", "", turn.group(1))
        numbers = [int(value) for value in re.findall(r"\b(\d+)\b", sentence)]
        if len(numbers) >= 2:
            december = search_count(
                "commits", "author:%s committer-date:%s-12-01..%s-12-31" % (author, year, year))
            results.append((numbers[1] == december, "commits in December", numbers[1], december))
            early = search_count(
                "commits", "author:%s committer-date:%s-01-01..%s-10-31" % (author, year, year))
            results.append((numbers[0] == early, "commits in the first ten months", numbers[0], early))

    # ---- the post list against dev.to --------------------------------------
    page_posts = len(re.findall(r'<li><a href="https://dev\.to/', body))
    devto = len(json.loads(fetch("https://dev.to/api/articles?username=%s&per_page=100" % author.lower())[0]))
    results.append((page_posts == devto, "posts listed on the page", page_posts, devto))

    # ---- nothing may hide the page from search engines ---------------------
    hidden = [value for value in re.findall(r'<meta name="robots" content="([^"]+)"', body)
              if "noindex" in value.lower()]
    results.append((not hidden, "noindex robots meta tag", "absent" if not hidden else hidden[0], "absent"))

    # ---- report -------------------------------------------------------------
    failures = 0
    for ok, label, shown, actual in results:
        print("%-5s %-58s page %-10s source %s" % ("ok" if ok else "FAIL", label, shown, actual))
        if not ok:
            failures += 1

    if skipped:
        print("\nnot machine-checked here (their source is a README, a pull request or a CI run):")
        for item in skipped:
            print("  " + item)

    if failures:
        print("\nFAIL: %d figure(s) disagree with their source" % failures)
        return 1
    print("\nok: %d figures match their source" % len(results))
    return 0


if __name__ == "__main__":
    sys.exit(main())
