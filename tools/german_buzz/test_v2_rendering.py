"""V2 generator integration tests. Fixtures are synthetic, not publishable."""

import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import generate_website as gen
from test_v2_validation import issue as sample


class V2RenderingTests(unittest.TestCase):
    def test_controls_default_and_different_versions(self):
        raw = sample()
        value = gen.normalize_issue(raw)
        page = gen.render_issue(value)
        self.assertIn('id="buzz-level-conversational" checked', page)
        self.assertIn('id="buzz-level-en"', page)
        self.assertIn('id="buzz-level-expert"', page)
        self.assertIn('Different expert text', page)
        self.assertIn('Simple text', page)
        self.assertIn('lang="en"', page)
        self.assertIn('@supports selector(:has(*))', page)
        self.assertNotIn('<script src=', page)

    def test_equal_title_is_not_repeated_but_distinct_title_is_preserved(self):
        raw = sample()
        raw['topics'][0]['versions']['expert']['title'] = 'Different expert heading'
        page = gen.render_issue(gen.normalize_issue(raw))
        first = page.split('<section class="topic-card">', 1)[1].split('</section>', 1)[0]
        self.assertIn('<h2>Topic 0</h2>', first)
        self.assertNotIn('<h3>Topic 0</h3>', first)
        self.assertIn('<h3>Different expert heading</h3>', first)
        self.assertIn('<h3>English</h3>', first)

    def test_controls_retain_native_radios_and_focus_style(self):
        page = gen.render_issue(gen.normalize_issue(sample()))
        self.assertEqual(page.count('name="buzz-level"'), 3)
        self.assertIn('input:focus-visible', page)
        self.assertIn('forced-colors:active', page)
        self.assertIn('@supports selector(:has(*))', page)

    def test_facts_and_guides_stay_with_their_topics(self):
        value = gen.normalize_issue(sample())
        enrichment = {}
        for i, t in enumerate(value.topics):
            guide = gen.Guide(f"Guide {i}", f"Summary {i}", f"https://example.org/{i}")
            enrichment[t.title] = gen.Enrichment("ignored title", "ignored text", f"Fakt {i}", f"Fact {i}", (guide,))
        page = gen.render_issue(gen.with_enrichment(value, enrichment))
        sections = page.split('<section class="topic-card">')[1:]
        self.assertEqual(len(sections), 4)
        for i, section in enumerate(sections):
            self.assertIn(f"Fakt {i}", section)
            self.assertIn(f"Fact {i}", section)
            self.assertNotIn("English context:", section)
            self.assertIn("ignored text", section)
            self.assertIn(f"Guide {i}", section)
            self.assertNotIn(f"Guide {(i + 1) % 4}", section)
        self.assertEqual(page.count('More information'), 4)

    def test_english_context_replaces_issue_explanation_and_is_escaped(self):
        value = gen.normalize_issue(sample())
        enrichment = {t.title: gen.Enrichment('title', '<b>Web context</b>', None, None, ()) for t in value.topics}
        page = gen.render_issue(gen.with_enrichment(value, enrichment))
        first = page.split('<section class="topic-card">', 1)[1].split('</section>', 1)[0]
        english = first.split('<div class="buzz-panel buzz-en"', 1)[1].split('</div>', 1)[0]
        self.assertIn('&lt;b&gt;Web context&lt;/b&gt;', english)
        self.assertNotIn('<b>Web context</b>', english)
        self.assertEqual(english.count('Web context'), 1)
        self.assertNotIn(value.topics[0].versions['en']['explanation'], english)
        self.assertNotIn('English context:', english)

    def test_missing_or_blank_english_context_is_rejected(self):
        value = gen.normalize_issue(sample())
        for context in (None, '', '   '):
            with self.subTest(context=context), tempfile.TemporaryDirectory() as temp:
                entries = [{'title': t.title, 'englishTitle': 'Title', 'englishContext': 'Context',
                            'interestingFacts': {'enabled': False}, 'guides': []} for t in value.topics]
                if context is None:
                    del entries[0]['englishContext']
                else:
                    entries[0]['englishContext'] = context
                path = Path(temp) / 'enrichment.json'
                path.write_text(json.dumps({'issueId': value.issue_id, 'topics': entries}), encoding='utf-8')
                with self.assertRaises(gen.ValidationError):
                    gen.load_enrichment(path, value)

    def test_escape_dynamic_content(self):
        raw = sample()
        raw['topics'][0]['versions']['en']['explanation'] = '<script>alert(1)</script>'
        page = gen.render_issue(gen.normalize_issue(raw))
        self.assertNotIn('<script>alert(1)</script>', page)
        self.assertIn('&lt;script&gt;alert(1)&lt;/script&gt;', page)

    def test_structured_data_cannot_close_script(self):
        raw = sample()
        raw['weeklySummary'] = '</script><script>alert(1)</script>'
        page = gen.render_issue(gen.normalize_issue(raw))
        self.assertNotIn('</script><script>alert(1)</script>', page)
        self.assertIn('\\u003c/script\\u003e', page)

    def test_v2_rejects_unsafe_guide_scheme(self):
        value = gen.normalize_issue(sample())
        enrichment = {t.title: gen.Enrichment('title', 'context', None, None, ()) for t in value.topics}
        enrichment[value.topics[0].title] = gen.Enrichment('title', 'context', None, None, (gen.Guide('bad', 'bad', 'javascript:alert(1)'),))
        with self.assertRaises(gen.ValidationError):
            gen.with_enrichment(value, enrichment)

    def test_missing_v2_enrichment_fails_before_writes(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            landing = root / gen.LANDING_PAGE
            landing.parent.mkdir(parents=True)
            landing.write_text('unchanged', encoding='utf-8')
            (root / gen.SITEMAP).write_text('unchanged', encoding='utf-8')
            issue_path = root / 'issue.json'
            issue_path.write_text(json.dumps(sample()), encoding='utf-8')
            script = Path(gen.__file__).resolve()
            result = subprocess.run([sys.executable, str(script), str(issue_path), '--repo-root', str(root)], capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('Missing website enrichment', result.stderr)
            self.assertEqual(landing.read_text(encoding='utf-8'), 'unchanged')
            self.assertEqual((root / gen.SITEMAP).read_text(encoding='utf-8'), 'unchanged')

    def test_reject_invalid_publication_metadata(self):
        for changes in ({"published": False}, {"contentRevision": 0}, {"publishedAt": None}, {"schemaVersion": 3}):
            raw = sample()
            raw.update(changes)
            with self.subTest(changes=changes), self.assertRaises(gen.ValidationError):
                gen.normalize_issue(raw)

    def test_reject_projection_mismatch(self):
        raw = sample()
        raw['topics'][0]['germanContext'] = 'mismatched'
        with self.assertRaises(gen.ValidationError):
            gen.normalize_issue(raw)

    def test_legacy_has_no_new_controls(self):
        raw = sample()
        raw.pop('schemaVersion')
        raw['id'], raw['year'], raw['weekNumber'] = '2026-W52', 2026, 52
        page = gen.render_issue(gen.normalize_issue(raw))
        self.assertNotIn('buzz-language-controls', page)
        self.assertIn('Worum geht es?', page)


if __name__ == '__main__':
    unittest.main()
