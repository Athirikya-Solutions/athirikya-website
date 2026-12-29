"""Exercise synthetic generation against an isolated copy of the real archive."""

import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import generate_website as gen
from test_v2_validation import issue as synthetic_issue

ROOT = Path(__file__).resolve().parents[2]


def archive_hashes(directory):
    return {p.relative_to(directory).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in directory.glob('kw-*/index.html')}


class FullArchiveTests(unittest.TestCase):
    def test_existing_archive_bytes_preserved_after_new_issue(self):
        source = ROOT / gen.ISSUES_DIR
        before = archive_hashes(source)
        expected = {f'kw-{week}/index.html' for week in range(28, 53)}
        self.assertTrue(expected.issubset(before), 'Published 2026 archive baseline is incomplete')
        with tempfile.TemporaryDirectory(prefix='gb001-archive-test-') as name:
            root = Path(name)
            destination = root / gen.ISSUES_DIR
            shutil.copytree(source, destination)
            # A future-year archive page must also survive the next generation.
            nested = destination / '2027/kw-2/index.html'
            nested.parent.mkdir(parents=True, exist_ok=True)
            self.assertFalse(nested.exists(), 'Choose an unused synthetic archive path')
            nested.write_bytes(b'pre-existing synthetic nested archive page')
            shutil.copy2(ROOT / gen.SITEMAP, root / gen.SITEMAP)
            sitemap_before = (root / gen.SITEMAP).read_bytes()
            raw = synthetic_issue()
            raw['tagline'] = 'SYNTHETIC TEST ONLY — NOT FOR PUBLICATION'
            issue = root / 'synthetic.json'
            issue.write_text(json.dumps(raw), encoding='utf-8')
            enrichment = root / 'synthetic.web.json'
            enrichment.write_text(json.dumps({'issueId': raw['id'], 'topics': [
                {'title': t['title'], 'englishTitle': f'Context {i}', 'englishContext': f'Extra context {i}',
                 'interestingFacts': {'enabled': True, 'de': f'Fakt {i}', 'en': f'Fact {i}'},
                 'guides': [{'title': f'Guide {i}', 'summary': f'Synthetic guide {i}', 'url': f'https://example.org/guide-{i}'}]}
                for i, t in enumerate(raw['topics'])]}), encoding='utf-8')
            process = subprocess.run([sys.executable, str(ROOT / 'tools/german_buzz/generate_website.py'),
                                      str(issue), '--repo-root', str(root), '--enrichment-file', str(enrichment),
                                      '--require-enrichment'], capture_output=True, text=True)
            self.assertEqual(process.returncode, 0, process.stderr)
            self.assertEqual(before, archive_hashes(destination))
            self.assertEqual(nested.read_bytes(), b'pre-existing synthetic nested archive page')
            sitemap_after = (root / gen.SITEMAP).read_bytes()
            sitemap_prefix, marker, sitemap_suffix = sitemap_before.partition(b'</urlset>')
            self.assertTrue(marker, 'Original sitemap must contain a closing urlset')
            self.assertTrue(sitemap_after.startswith(sitemap_prefix))
            self.assertTrue(sitemap_after.endswith(marker + sitemap_suffix))
            page = (destination / '2027/kw-1/index.html').read_text(encoding='utf-8')
            self.assertIn('SYNTHETIC TEST ONLY', page)
            sections = page.split('<section class="topic-card">')[1:]
            self.assertEqual(len(sections), 4)
            for i, section in enumerate(sections):
                self.assertIn(f'Guide {i}', section)
                self.assertNotIn(f'Guide {(i + 1) % 4}', section)
            landing = (destination / 'index.html').read_text(encoding='utf-8')
            self.assertLess(landing.index('data-issue-id="2027-W01"'), landing.index('data-issue-id="2026-W52"'))
            self.assertIn('href="kw-28/"', landing)
            self.assertIn('/2027/kw-1/', (root / gen.SITEMAP).read_text(encoding='utf-8'))


if __name__ == '__main__':
    unittest.main()
