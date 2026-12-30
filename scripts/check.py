#!/usr/bin/env python3
"""Checks the page before it ships.

Every local reference in index.html must resolve to a file in this repository,
every in-page anchor must have a matching id, and every outbound link must be
an https URL. Exits non-zero on the first failure so CI goes red.
"""

import os
import re
import sys
from html.parser import HTMLParser

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAGE = os.path.join(ROOT, "index.html")


class Collector(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.refs = []      # (attribute, value, line)
        self.ids = set()
        self.tags = 0

    def handle_starttag(self, tag, attrs):
        self.tags += 1
        line = self.getpos()[0]
        for name, value in attrs:
            if value is None:
                continue
            if name == "id":
                self.ids.add(value)
            if name in ("href", "src"):
                self.refs.append((name, value.strip(), line))


def fail(message):
    print("FAIL: " + message)
    sys.exit(1)


def main():
    if not os.path.isfile(PAGE):
        fail("index.html is missing")

    parser = Collector()
    with open(PAGE, encoding="utf-8") as handle:
        parser.feed(handle.read())
    parser.close()

    if parser.tags < 100:
        fail("index.html parsed only %d tags, which is too few to be the page" % parser.tags)

    checked = 0
    for attribute, value, line in parser.refs:
        if not value:
            fail("empty %s at line %d" % (attribute, line))

        if value.startswith("#"):
            target = value[1:]
            if target and target not in parser.ids:
                fail("anchor %s at line %d has no matching id" % (value, line))
            checked += 1
            continue

        if value.startswith(("http://", "https://", "mailto:", "tel:")):
            if value.startswith("http://"):
                fail("insecure link at line %d: %s" % (line, value))
            checked += 1
            continue

        if value.startswith(("/", "file:", "javascript:")):
            fail("absolute or unsafe reference at line %d: %s" % (line, value))

        path = os.path.normpath(os.path.join(ROOT, value.split("?")[0].split("#")[0]))
        if not path.startswith(ROOT):
            fail("reference escapes the repository at line %d: %s" % (line, value))
        if not os.path.isfile(path):
            fail("missing file for %s at line %d: %s" % (attribute, line, value))
        checked += 1

    for asset in ("styles.css", "photos/rag-refusal.png", "photos/gate-overlap.png"):
        if not os.path.isfile(os.path.join(ROOT, asset)):
            fail("asset is missing: " + asset)

    with open(os.path.join(ROOT, "styles.css"), encoding="utf-8") as handle:
        css = handle.read()
    for selector in (".arch-hero", ".arch-system", ".arch-gen"):
        if selector not in css:
            fail("stylesheet does not define " + selector)

    print("ok: %d references checked, %d ids, %d tags" % (checked, len(parser.ids), parser.tags))


if __name__ == "__main__":
    main()
