#!/usr/bin/env python3
"""Check that the built syndication feed contains no unconverted shortcodes.

    hugo --gc --minify && python scripts/check_syndication.py [--public DIR]

``layouts/home.syndication.json`` renders every English post through
``layouts/partials/fk/abs-markdown.html``. If that partial stops resolving a
shortcode, a raw ``{{< ... >}}`` or ``{{% ... %}}`` tag reaches
``public/en/syndication.json`` and the dev.to cross-post script rejects the
post. This check runs after the Hugo build so the regression fails lint before
it reaches the scheduled syndication job.

Exit codes: 0 clean or no feed, 1 raw shortcodes were found, 2 usage error.
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path
from typing import Any

from common import REPO_ROOT, ScriptError, add_logging_flags, setup_logging

log = logging.getLogger("check_syndication")

SHORTCODE_MARKERS = ("{{<", "{{%")


def find_raw_shortcodes(feed: dict[str, Any]) -> list[str]:
    """Return the canonical URLs of posts whose Markdown still has a shortcode."""
    bad: list[str] = []
    for post in feed.get("posts", []):
        markdown = post.get("markdown") or ""
        if any(marker in markdown for marker in SHORTCODE_MARKERS):
            url = post.get("canonical_url") or post.get("permalink") or post.get("bundle") or "?"
            bad.append(url)
    return bad


def check(public: Path) -> int:
    feed_path = public / "en" / "syndication.json"
    if not feed_path.is_file():
        log.warning("%s does not exist; skipping", feed_path)
        return 0
    try:
        feed = json.loads(feed_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ScriptError(f"could not read {feed_path}: {exc}") from exc
    bad = find_raw_shortcodes(feed)
    if bad:
        for url in bad:
            log.error("unconverted Hugo shortcode in %s", url)
        return 1
    log.info("%d posts, no raw shortcodes", len(feed.get("posts", [])))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--public", type=Path, default=REPO_ROOT / "public")
    add_logging_flags(parser)
    args = parser.parse_args(argv)
    setup_logging(args)
    try:
        return check(args.public)
    except ScriptError as exc:
        log.error("%s", exc)
        return 1


if __name__ == "__main__":
    sys.exit(main())
