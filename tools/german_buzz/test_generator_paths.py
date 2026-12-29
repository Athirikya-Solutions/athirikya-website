"""GB-001 interim path integration tests, with no production writes."""

import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import generate_website as gen
from test_v2_validation import issue as v2_example


ROOT = Path(__file__).resolve().parents[2]


def example():
    return v2_example()


class GeneratorPathTests(unittest.TestCase):
    def test_2027_paths_and_nested_links(self):
        issue = gen.normalize_issue(example())
        self.assertEqual(issue.slug, "2027/kw-1")
        self.assertTrue(issue.url.endswith("/2027/kw-1/"))
        page = gen.render_issue(issue)
        self.assertIn('href="../../../../styles.css"', page)
        self.assertIn('href="../../">German Buzz', page)
        self.assertIn('href="2027/kw-1/"', gen.render_issue_card(issue))

    def test_real_archive_cards_retained_and_w28_unchanged(self):
        landing = (ROOT / gen.LANDING_PAGE).read_text(encoding="utf-8")
        before = landing[landing.index('<article class="issue-card">'):landing.index(gen.END_MARKER)]
        updated = gen.update_landing(landing, gen.normalize_issue(example()))
        self.assertIn(before.strip(), updated)
        self.assertLess(updated.index('data-issue-id="2027-W01"'), updated.index('data-issue-id="2026-W52"'))
        self.assertEqual(updated.count('href="kw-28/"'), 1)

    def test_unknown_archive_card_fails_closed(self):
        content = gen.START_MARKER + '<article class="issue-card">unknown</article>' + gen.END_MARKER
        with self.assertRaises(gen.ValidationError):
            gen.update_landing(content, gen.normalize_issue(example()))

    def test_reject_invalid_iso_unpublished_and_invalid_v2(self):
        for update in ({"id": "2027-W53", "weekNumber": 53}, {"published": False}, {"contentRevision": 0}, {"schemaVersion": 1}):
            item = copy.deepcopy(example())
            item.update(update)
            with self.subTest(update=update), self.assertRaises(gen.ValidationError):
                gen.normalize_issue(item)

    def test_force_does_not_overwrite_existing_destination(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            path = root / "mygermanfreund/german-buzz/2027/kw-1/index.html"
            path.parent.mkdir(parents=True)
            path.write_text("existing page", encoding="utf-8")
            (root / gen.LANDING_PAGE).write_text("untouched", encoding="utf-8")
            (root / gen.SITEMAP).write_text("untouched", encoding="utf-8")
            item = root / "issue.json"
            item.write_text(json.dumps(example()), encoding="utf-8")
            enrich = root / "tools/german_buzz/web_enrichment/2027-W01.web.json"
            enrich.parent.mkdir(parents=True)
            enrich.write_text(json.dumps({"issueId": "2027-W01", "topics": [{"title": t["title"], "englishTitle": "Title", "englishContext": "Context", "interestingFacts": {"enabled": False}, "guides": []} for t in example()["topics"]]}), encoding="utf-8")
            result = subprocess.run([sys.executable, str(ROOT / "tools/german_buzz/generate_website.py"), str(item), "--repo-root", str(root), "--force"], capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(path.read_text(encoding="utf-8"), "existing page")
            self.assertEqual((root / gen.LANDING_PAGE).read_text(encoding="utf-8"), "untouched")
            self.assertEqual((root / gen.SITEMAP).read_text(encoding="utf-8"), "untouched")

    def test_synthetic_new_issue_preserves_existing_page(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            landing = root / gen.LANDING_PAGE
            landing.parent.mkdir(parents=True)
            landing.write_bytes((ROOT / gen.LANDING_PAGE).read_bytes())
            (root / gen.SITEMAP).write_bytes((ROOT / gen.SITEMAP).read_bytes())
            old_page = landing.parent / "kw-52/index.html"
            old_page.parent.mkdir()
            old_page.write_bytes(b"old archive content")
            item = root / "issue.json"
            item.write_text(json.dumps(example()), encoding="utf-8")
            enrich = root / "tools/german_buzz/web_enrichment/2027-W01.web.json"
            enrich.parent.mkdir(parents=True)
            enrich.write_text(json.dumps({"issueId": "2027-W01", "topics": [{"title": t["title"], "englishTitle": "Title", "englishContext": "Context", "interestingFacts": {"enabled": False}, "guides": []} for t in example()["topics"]]}), encoding="utf-8")
            result = subprocess.run([sys.executable, str(ROOT / "tools/german_buzz/generate_website.py"), str(item), "--repo-root", str(root)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(old_page.read_bytes(), b"old archive content")
            self.assertTrue((landing.parent / "2027/kw-1/index.html").exists())
            self.assertIn("/2027/kw-1/", (root / gen.SITEMAP).read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
