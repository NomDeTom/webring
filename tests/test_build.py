import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import build  # noqa: E402


def write_member(directory, slug, front_matter):
    (directory / (slug + ".md")).write_text(front_matter, encoding="utf-8")


class BuildTests(unittest.TestCase):
    def test_repository_members_and_static_source(self):
        sites = build.load_sites()
        self.assertEqual(
            [site["slug"] for site in sites],
            ["nomdetom", "sqtactical", "t-miura"],
        )
        self.assertFalse((ROOT / "CNAME").exists())
        self.assertFalse((ROOT / "index.html").exists())
        self.assertFalse((ROOT / "webring.opml").exists())
        self.assertTrue((ROOT / "LICENSE").is_file())

    def test_build_outputs_all_pages(self):
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "site"
            result = subprocess.run(
                [
                    sys.executable,
                    str(ROOT / "scripts" / "build.py"),
                    "--output",
                    str(output),
                    "--url",
                    "https://ring.example/base/",
                ],
                capture_output=True,
                text=True,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            index = (output / "index.html").read_text(encoding="utf-8")
            # Three members: three columns, so the list is not left-heavy.
            self.assertIn("column-count: 3;", index)
            self.assertNotIn("{{COLUMNS", index)
            self.assertIn('<li id="nomdetom" data-lang="en">', index)
            self.assertIn('<li id="sqtactical" data-lang="es">', index)
            self.assertIn('<li id="t-miura" data-lang="en">', index)
            self.assertLess(index.index('id="nomdetom"'), index.index('id="sqtactical"'))
            self.assertLess(index.index('id="sqtactical"'), index.index('id="t-miura"'))
            self.assertIn("html:target li a.rss", index)
            self.assertIn("prefers-color-scheme: dark", index)

            sites = json.loads((output / "sites.json").read_text(encoding="utf-8"))
            self.assertEqual(
                [site["slug"] for site in sites],
                ["nomdetom", "sqtactical", "t-miura"],
            )
            self.assertEqual(sites[0]["prev"], "t-miura")
            self.assertEqual(sites[0]["next"], "sqtactical")
            self.assertEqual(sites[1]["joined"], "2026-12-16")
            self.assertEqual(sites[2]["joined"], "2026-12-16")

            opml = (output / "webring.opml").read_text(encoding="utf-8")
            self.assertIn("<opml version=\"2.0\">", opml)
            self.assertNotIn("<outline", opml)

            next_page = (
                output / "nomdetom" / "next" / "index.html"
            ).read_text(encoding="utf-8")
            self.assertIn("https://sqtactical.github.io/", next_page)
            self.assertIn('http-equiv="refresh"', next_page)
            self.assertIn("<a href=", next_page)
            prev_page = (
                output / "nomdetom" / "prev" / "index.html"
            ).read_text(encoding="utf-8")
            self.assertIn("https://t-miura.github.io/", prev_page)

            random_page = (output / "random" / "index.html").read_text(
                encoding="utf-8"
            )
            self.assertIn("<noscript>", random_page)
            self.assertIn("sites.json", random_page)
            self.assertIn("NomDeTom microsite", random_page)

            join_page = (output / "join" / "index.html").read_text(
                encoding="utf-8"
            )
            self.assertIn("https://ring.example/base/#your-slug", join_page)
            self.assertIn("https://ring.example/base/your-slug/next/", join_page)
            self.assertNotIn("icon.", join_page)
            # The join page is the README's join sections, rendered with the
            # snippets shown as escaped code and the ring URL filled in.
            self.assertIn(
                "src=&quot;https://ring.example/base/your-slug/embed/&quot;",
                join_page,
            )
            self.assertIn('<h2 id="report-a-problem">', join_page)
            self.assertIn("<li><strong><code>slug</code></strong>", join_page)
            self.assertNotIn("&lt;RING_URL&gt;", join_page)
            self.assertNotIn("source:start", join_page)
            self.assertNotIn("Local build", join_page)
            self.assertIn("prefers-color-scheme: dark", join_page)

            for slug in ("nomdetom", "sqtactical", "t-miura"):
                embed = (
                    output / slug / "embed" / "index.html"
                ).read_text(encoding="utf-8")
                self.assertIn('href="../prev/"', embed)
                self.assertIn('href="../next/"', embed)
                self.assertIn('href="../../random/"', embed)
                self.assertIn("Webring", embed)
                self.assertNotIn("<script", embed)

            built_readme = (output / "README.md").read_text(encoding="utf-8")
            self.assertIn(
                "https://ring.example/base/#your-slug", built_readme
            )
            self.assertIn(
                "https://ring.example/base/your-slug/prev/", built_readme
            )
            self.assertNotIn("icon.", built_readme)
            self.assertIn(
                "https://ring.example/base/your-slug/embed/", built_readme
            )
            self.assertNotIn("<RING_URL>", built_readme)
            self.assertNotIn("source:start", built_readme)

            self.assertFalse((output / "favicon.ico").exists())
            self.assertTrue((output / "404.html").is_file())

    def test_check_mode_does_not_create_output(self):
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "site"
            result = subprocess.run(
                [
                    sys.executable,
                    str(ROOT / "scripts" / "build.py"),
                    "--check",
                    "--output",
                    str(output),
                ],
                capture_output=True,
                text=True,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertFalse(output.exists())

    def test_order_options_and_escaping(self):
        with tempfile.TemporaryDirectory() as temp:
            sites_dir = Path(temp)
            write_member(
                sites_dir,
                "b-site",
                "---\nurl: https://b.example/?a=1&b=2\ntitle: B & <site>\n"
                "rss: https://b.example/feed.xml\nbutton: https://b.example/b.gif\n"
                "lang: en fr\njoined: 2026-01-02\n---\n",
            )
            write_member(
                sites_dir,
                "a-site",
                "---\nurl: https://a.example/\ntitle: A\njoined: 2026-01-02\n---\n",
            )
            write_member(
                sites_dir,
                "c-site",
                "---\nurl: https://c.example/\ntitle: C\njoined: 2026-01-01\n---\n",
            )
            sites = build.load_sites(sites_dir)
            self.assertEqual(
                [site["slug"] for site in sites],
                ["c-site", "a-site", "b-site"],
            )
            self.assertEqual(sites[0]["prev"], "b-site")
            self.assertEqual(sites[0]["next"], "a-site")
            self.assertNotIn("lang", sites[1])

            index = build.render_index(
                sites,
                (build.TEMPLATES_DIR / "index.html").read_text(encoding="utf-8"),
            )
            self.assertIn('<li id="a-site">', index)
            self.assertIn("B &amp; &lt;site&gt;", index)
            self.assertIn('<a href="https://b.example/?a=1&amp;b=2">', index)
            self.assertIn(
                '<a href="https://b.example/feed.xml" class="rss">rss</a>',
                index,
            )
            self.assertIn('data-lang="en fr"', index)
            self.assertIn('width="88" height="31"', index)

            opml = build.render_opml(sites)
            self.assertEqual(opml.count("<outline "), 1)
            self.assertIn('htmlUrl="https://b.example/?a=1&amp;b=2"', opml)
            self.assertIn('xmlUrl="https://b.example/feed.xml"', opml)

            records = json.loads(build.render_sites_json(sites))
            self.assertEqual(records[2]["slug"], "b-site")
            self.assertEqual(records[2]["lang"], "en fr")
            self.assertNotIn("rss", records[1])

    def test_validation_rejects_bad_members(self):
        cases = [
            (
                "Bad_Slug",
                "---\nurl: https://x.example/\ntitle: X\njoined: 2026-01-01\n---\n",
                "filename",
            ),
            (
                "missing",
                "---\nurl: https://x.example/\njoined: 2026-01-01\n---\n",
                "missing required field: title",
            ),
            (
                "date",
                "---\nurl: https://x.example/\ntitle: X\njoined: 2026-13-40\n---\n",
                "invalid YAML front matter",
            ),
            (
                "quoted-date",
                "---\nurl: https://x.example/\ntitle: X\njoined: \"2026-13-40\"\n---\n",
                "joined must be a valid",
            ),
            (
                "unknown",
                "---\nurl: https://x.example/\ntitle: X\njoined: 2026-01-01\nfoo: bar\n---\n",
                "unknown front matter field",
            ),
            (
                "body",
                "---\nurl: https://x.example/\ntitle: X\njoined: 2026-01-01\n---\nhello\n",
                "front matter only",
            ),
            (
                "url",
                "---\nurl: ftp://x.example/\ntitle: X\njoined: 2026-01-01\n---\n",
                "http(s) URL",
            ),
        ]
        for slug, content, message in cases:
            with self.subTest(slug=slug), tempfile.TemporaryDirectory() as temp:
                sites_dir = Path(temp)
                write_member(sites_dir, slug, content)
                with self.assertRaises(build.SiteError) as context:
                    build.load_sites(sites_dir)
                self.assertIn(message, str(context.exception))

    def test_duplicate_urls_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            sites_dir = Path(temp)
            write_member(
                sites_dir,
                "one",
                "---\nurl: https://same.example/\ntitle: One\njoined: 2026-01-01\n---\n",
            )
            write_member(
                sites_dir,
                "two",
                "---\nurl: https://same.example\ntitle: Two\njoined: 2026-01-02\n---\n",
            )
            with self.assertRaises(build.SiteError) as context:
                build.load_sites(sites_dir)
            self.assertIn("duplicate url", str(context.exception))


if __name__ == "__main__":
    unittest.main()
