"""Create a local-only, synthetic preview in a fresh system temporary folder.

This utility never publishes or writes generated pages into the source checkout.
It copies only the site files needed by the preview. The temporary folder is
retained for inspection; the operator may remove it later.
"""

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from test_v2_validation import issue as synthetic_issue

ROOT = Path(__file__).resolve().parents[2]


def main():
    root = Path(tempfile.mkdtemp(prefix='gb001-synthetic-preview-'))
    shutil.copytree(ROOT / 'mygermanfreund', root / 'mygermanfreund')
    if (ROOT / 'assets').is_dir():
        shutil.copytree(ROOT / 'assets', root / 'assets')
    for pattern in ('*.html', '*.css'):
        for path in ROOT.glob(pattern):
            shutil.copy2(path, root / path.name)
    shutil.copy2(ROOT / 'sitemap.xml', root / 'sitemap.xml')
    raw = synthetic_issue()
    raw['tagline'] = 'SYNTHETIC PREVIEW ONLY — DO NOT PUBLISH'
    raw['weeklySummary'] = 'Synthetic example topics for a local preview'
    names = ('Winterwege', 'Wochenmarkt', 'Bibliothek', 'Busfahrplan')
    for i, topic in enumerate(raw['topics']):
        title = f'Example {i + 1}: {names[i]}'
        topic['title'] = title
        topic['versions']['conversational']['title'] = title
        topic['versions']['expert']['title'] = title
        topic['versions']['en']['title'] = f'English example: {names[i]}'
        topic['versions']['en']['explanation'] = f'English explanation for example {i + 1}.'
    issue_file = root / 'synthetic-issue.json'
    issue_file.write_text(json.dumps(raw, ensure_ascii=False), encoding='utf-8')
    enrichment = {'issueId': raw['id'], 'topics': [
        {'title': t['title'], 'englishTitle': f'Extra context {i + 1}',
         'englishContext': f'Synthetic context for example {i + 1}.',
         'interestingFacts': {'enabled': True, 'de': f'Beispiel-Fakt {i + 1}', 'en': f'Example fact {i + 1}'},
         'guides': [{'title': f'Synthetic guide {i + 1}', 'summary': 'Example link only',
                     'url': f'https://example.org/preview-guide-{i + 1}'}]}
        for i, t in enumerate(raw['topics'])]}
    enrich_file = root / 'synthetic.web.json'
    enrich_file.write_text(json.dumps(enrichment, ensure_ascii=False), encoding='utf-8')
    command = [sys.executable, str(ROOT / 'tools/german_buzz/generate_website.py'), str(issue_file),
               '--repo-root', str(root), '--enrichment-file', str(enrich_file), '--require-enrichment']
    subprocess.run(command, check=True)
    page = root / 'mygermanfreund/german-buzz/2027/kw-1/index.html'
    print('\nLOCAL SYNTHETIC PREVIEW ONLY — NOT PUBLICATION')
    print(page.as_uri())
    print(f'Temporary folder retained: {root}')


if __name__ == '__main__':
    main()
