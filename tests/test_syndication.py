"""Tests for the dev.to syndication Markdown and the built-feed check.

Run: python -m unittest discover -s tests
"""

from __future__ import annotations

import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts"))
import check_syndication as C
import syndicate_devto as S

PORTFOLIO = "https://blog.furkankoykiran.com.tr/en/"


def post(markdown: str) -> dict[str, str]:
    return {
        "markdown": markdown,
        "canonical_url": "https://blog.furkankoykiran.com.tr/en/posts/demo/",
    }


class DevToMarkdownTest(unittest.TestCase):
    def test_raw_shortcodes_are_rejected(self) -> None:
        for markdown in (
            '{{< demo url="https://example.com/" name="Demo" >}}',
            '{{< github-star repo="furkankoykiran/demo" >}}',
            "{{% notice warning %}}",
        ):
            with (
                self.subTest(markdown=markdown),
                self.assertRaisesRegex(ValueError, "unconverted Hugo shortcode"),
            ):
                S.to_devto_markdown(post(markdown), PORTFOLIO)

    def test_resolved_markdown_passes_and_gets_footer(self) -> None:
        markdown = (
            "[Demo](https://example.com/)\n\n"
            "[furkankoykiran/demo on GitHub](https://github.com/furkankoykiran/demo)\n\n"
            "> [!NOTE]\n> Fine text.\n"
        )
        out = S.to_devto_markdown(post(markdown), PORTFOLIO)
        self.assertNotIn("{{<", out)
        self.assertNotIn("{{%", out)
        self.assertIn("> **Note:**", out)
        self.assertTrue(out.rstrip().endswith(".*"))

    def test_relative_links_are_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "relative link or image"):
            S.to_devto_markdown(post("[local](/posts/other/)"), PORTFOLIO)


class BuiltFeedCheckTest(unittest.TestCase):
    def test_clean_feed_passes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            public = pathlib.Path(tmp)
            (public / "en").mkdir()
            (public / "en" / "syndication.json").write_text(
                '{"posts": [{"canonical_url": "https://example.com/a/", '
                '"markdown": "[Demo](https://example.com/)"}]}',
                encoding="utf-8",
            )
            self.assertEqual(C.check(public), 0)

    def test_feed_with_raw_shortcode_fails(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            public = pathlib.Path(tmp)
            (public / "en").mkdir()
            (public / "en" / "syndication.json").write_text(
                '{"posts": [{"canonical_url": "https://example.com/a/", '
                '"markdown": "{{< demo url=\\"https://example.com/\\" >}}"}]}',
                encoding="utf-8",
            )
            self.assertEqual(C.check(public), 1)
            self.assertEqual(C.find_raw_shortcodes({"posts": [{"markdown": "{{% x %}}"}]}), ["?"])

    def test_missing_feed_is_skipped(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(C.check(pathlib.Path(tmp)), 0)


if __name__ == "__main__":
    unittest.main()
