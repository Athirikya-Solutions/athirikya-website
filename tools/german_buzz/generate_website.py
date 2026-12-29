#!/usr/bin/env python3
"""Generate a German Buzz website issue from the canonical app JSON and optional website enrichment."""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from datetime import date
from urllib.parse import urlsplit

from issue_path import resolve_future_issue
from v2_validation import validate_v2, V2ValidationError

SITE_URL = "https://athirikya.com"
ISSUES_DIR = Path("mygermanfreund/german-buzz")
LANDING_PAGE = ISSUES_DIR / "index.html"
SITEMAP = Path("sitemap.xml")
START_MARKER = "<!-- GERMAN_BUZZ_ISSUES_START -->"
END_MARKER = "<!-- GERMAN_BUZZ_ISSUES_END -->"


class ValidationError(ValueError):
    pass


def require_text(data: dict[str, Any], key: str, context: str = "") -> str:
    value = data.get(key)
    if not isinstance(value, str) or not value.strip():
        prefix = f"{context}: " if context else ""
        raise ValidationError(f"{prefix}missing required text field: {key}")
    return value.strip()


def escape(value: str) -> str:
    return html.escape(value, quote=True)


@dataclass(frozen=True)
class Guide:
    title: str
    summary: str
    url: str


@dataclass(frozen=True)
class Enrichment:
    english_title: str
    english_context: str
    fact_de: str | None
    fact_en: str | None
    guides: tuple[Guide, ...]


@dataclass(frozen=True)
class Topic:
    title: str
    whats_happening: str
    sentence: str
    enrichment: Enrichment | None = None
    versions: dict[str, Any] | None = None


@dataclass(frozen=True)
class Issue:
    issue_id: str
    year: int
    week: int
    date_range: str
    tagline: str
    weekly_summary: str
    topics: tuple[Topic, ...]

    @property
    def slug(self) -> str:
        if self.year >= 2027:
            return resolve_future_issue(self.issue_id).relative_path.rstrip("/")
        return f"kw-{self.week}"

    @property
    def kw(self) -> str:
        return f"KW {self.week}"

    @property
    def display_date_range(self) -> str:
        return self.date_range if re.search(r"\b\d{4}\b", self.date_range) else f"{self.date_range} {self.year}"

    @property
    def url(self) -> str:
        return f"{SITE_URL}/mygermanfreund/german-buzz/{self.slug}/"


def normalize_issue(raw: dict[str, Any]) -> Issue:
    if not isinstance(raw, dict):
        raise ValidationError("The JSON root must be an object.")
    issue_id = require_text(raw, "id")
    is_v2 = type(raw.get("schemaVersion")) is int and raw["schemaVersion"] == 2
    if "schemaVersion" in raw and not (type(raw["schemaVersion"]) is int and raw["schemaVersion"] in (1, 2)):
        raise ValidationError("Unsupported schemaVersion.")
    if is_v2:
        try:
            validate_v2(raw, for_publication=True)
        except V2ValidationError as exc:
            raise ValidationError(str(exc)) from exc
    match = re.fullmatch(r"(\d{4})-W(\d{2})", issue_id)
    if not match:
        raise ValidationError("id must use YYYY-W## format, for example 2026-W31.")
    year, week = int(match.group(1)), int(match.group(2))
    if year >= 2027 and not is_v2:
        raise ValidationError("Issues from 2027 require the v2 contract.")
    if year >= 2027 and raw.get("published") is not True:
        raise ValidationError("Future issue must have published set to true.")
    if type(raw.get("year")) is not int or type(raw.get("weekNumber")) is not int or raw.get("year") != year or raw.get("weekNumber") != week:
        raise ValidationError("year and weekNumber must match a valid id field.")
    try:
        date.fromisocalendar(year, week, 1)
    except ValueError as exc:
        raise ValidationError("id must contain a real ISO week for its year.") from exc
    topics_raw = raw.get("topics")
    if not isinstance(topics_raw, list) or len(topics_raw) != 4:
        raise ValidationError("topics must contain exactly four items.")
    topics = tuple(
        Topic(
            title=require_text(item, "title", f"Topic {index}"),
            whats_happening=require_text(item, "whatsHappening", f"Topic {index}"),
            sentence=require_text(item, "germanContext", f"Topic {index}"),
            versions=item.get("versions") if is_v2 else None,
        )
        for index, item in enumerate(topics_raw, 1)
        if isinstance(item, dict)
    )
    if len(topics) != 4:
        raise ValidationError("Each topic must be an object.")
    return Issue(issue_id, year, week, require_text(raw, "dateRange"), require_text(raw, "tagline"),
                 require_text(raw, "weeklySummary"), topics)


def load_enrichment(path: Path, issue: Issue) -> dict[str, Enrichment]:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise ValidationError(f"Missing website enrichment: {path}")
    except json.JSONDecodeError as exc:
        raise ValidationError(f"Invalid website enrichment JSON: {exc}") from exc
    if not isinstance(raw, dict) or raw.get("issueId") != issue.issue_id:
        raise ValidationError("website enrichment issueId must match the app issue id.")
    entries = raw.get("topics")
    if not isinstance(entries, list) or len(entries) != 4:
        raise ValidationError("website enrichment must contain exactly four topics.")
    expected = {topic.title for topic in issue.topics}
    result: dict[str, Enrichment] = {}
    for index, entry in enumerate(entries, 1):
        if not isinstance(entry, dict):
            raise ValidationError(f"Website topic {index} must be an object.")
        title = require_text(entry, "title", f"Website topic {index}")
        if title not in expected or title in result:
            raise ValidationError(f"Website topic titles must match the app topics exactly: {title}")
        facts = entry.get("interestingFacts")
        if not isinstance(facts, dict) or not isinstance(facts.get("enabled"), bool):
            raise ValidationError(f"Website topic {index}: interestingFacts.enabled must be boolean.")
        enabled = facts["enabled"]
        fact_de = require_text(facts, "de", f"Website topic {index} fact") if enabled else None
        fact_en = require_text(facts, "en", f"Website topic {index} fact") if enabled else None
        guides_raw = entry.get("guides")
        if not isinstance(guides_raw, list):
            raise ValidationError(f"Website topic {index}: guides must be an array.")
        urls: set[str] = set()
        guides: list[Guide] = []
        for guide_index, guide in enumerate(guides_raw, 1):
            if not isinstance(guide, dict):
                raise ValidationError(f"Website topic {index} guide {guide_index} must be an object.")
            url = require_text(guide, "url", f"Website topic {index} guide {guide_index}")
            if url in urls:
                raise ValidationError(f"Website topic {index}: duplicate guide URL {url}")
            urls.add(url)
            guides.append(Guide(require_text(guide, "title", f"Website topic {index} guide {guide_index}"),
                                require_text(guide, "summary", f"Website topic {index} guide {guide_index}"), url))
        result[title] = Enrichment(require_text(entry, "englishTitle", f"Website topic {index}"),
                                   require_text(entry, "englishContext", f"Website topic {index}"),
                                   fact_de, fact_en, tuple(guides))
    if set(result) != expected:
        raise ValidationError("Website enrichment must cover every app topic exactly once.")
    return result


def with_enrichment(issue: Issue, enrichment: dict[str, Enrichment] | None) -> Issue:
    if enrichment is None:
        return issue
    if any(t.versions is not None for t in issue.topics):
        for entry in enrichment.values():
            for guide in entry.guides:
                parsed = urlsplit(guide.url)
                if not ((parsed.scheme in ("http", "https") and parsed.netloc) or
                        (not parsed.scheme and not parsed.netloc and guide.url.startswith("/") and not guide.url.startswith("//"))):
                    raise ValidationError("V2 guide URLs must use HTTP(S) or an absolute local path.")
    return Issue(issue.issue_id, issue.year, issue.week, issue.date_range, issue.tagline, issue.weekly_summary,
                 tuple(Topic(t.title, t.whats_happening, t.sentence, enrichment[t.title], t.versions) for t in issue.topics))


def render_v2_topic(topic: Topic) -> str:
    versions = topic.versions
    if versions is None:
        raise ValidationError("V2 topic is missing versions.")
    def panel(key: str, language: str) -> str:
        value = versions[key]
        heading = f'<h3>{escape(value["title"])}</h3>' if value["title"].strip() != topic.title.strip() else ""
        explanation = topic.enrichment.english_context if key == "en" and topic.enrichment else value["explanation"]
        contents = f'{heading}<p>{escape(explanation)}</p>'
        if key != "en":
            dialogue = "".join(f'<li><strong>{escape(v["speaker"])}:</strong> {escape(v["text"])}</li>' for v in value["conversations"])
            vocabulary = "".join(f'<li>{escape(v["term"])} — {escape(v["meaningEn"])}</li>' for v in value["vocabulary"])
            contents += f'<h3>Gespräch</h3><ul>{dialogue}</ul><h3>Wortschatz</h3><ul>{vocabulary}</ul><p><strong>Beispiel:</strong> {escape(value["exampleSentence"])}</p>'
        if topic.enrichment:
            fact = topic.enrichment.fact_en if key == "en" else topic.enrichment.fact_de
            if fact:
                contents += f'<p><strong>Interesting to know:</strong> {escape(fact)}</p>'
        return f'<div class="buzz-panel buzz-{key}" lang="{language}">{contents}</div>'
    guides = ""
    if topic.enrichment and topic.enrichment.guides:
        links = "".join(f'<li><a href="{escape(g.url)}">{escape(g.title)}</a> — {escape(g.summary)}</li>' for g in topic.enrichment.guides)
        guides = f'<h3>More information</h3><ul>{links}</ul>'
    return f'<section class="topic-card"><h2>{escape(topic.title)}</h2>{panel("en", "en")}{panel("conversational", "de")}{panel("expert", "de")}{guides}</section>'


def render_topic(topic: Topic) -> str:
    extra = ""
    if topic.enrichment:
        e = topic.enrichment
        german_fact = f"<p><strong>Interesting to know:</strong> {escape(e.fact_de or '')}</p>" if e.fact_de else ""
        english_fact = f"<p><strong>Interesting to know:</strong> {escape(e.fact_en or '')}</p>" if e.fact_en else ""
        guides = "".join(f'<li><a href="{escape(g.url)}">{escape(g.title)}</a> — {escape(g.summary)}</li>' for g in e.guides)
        guide_block = f"<h3>More information</h3><ul>{guides}</ul>" if guides else ""
        extra = f"""
          {german_fact}
          {guide_block}
          <details class="topic-extra">
            <summary>English context</summary>
            <h3>{escape(e.english_title)}</h3>
            <p>{escape(e.english_context)}</p>
            {english_fact}
          </details>"""
    return f"""        <section class="topic-card">
          <h2>{escape(topic.title)}</h2>
          <h3>Worum geht es?</h3>
          <p>{escape(topic.whats_happening)}</p>
          <p><strong>Satz zum Thema:</strong> {escape(topic.sentence)}</p>{extra}
        </section>"""


def render_issue(issue: Issue) -> str:
    v2 = all(topic.versions is not None for topic in issue.topics)
    topics_html = "\n".join((render_v2_topic(topic) if v2 else render_topic(topic)) for topic in issue.topics)
    controls = """<fieldset class="buzz-language-controls"><legend>Choose a language level</legend>
<label><input type="radio" name="buzz-level" value="en" id="buzz-level-en"> English</label>
<label><input type="radio" name="buzz-level" value="conversational" id="buzz-level-conversational" checked> Conversational</label>
<label><input type="radio" name="buzz-level" value="expert" id="buzz-level-expert"> Expert</label></fieldset>""" if v2 else ""
    description = f"German Buzz {issue.kw} ({issue.display_date_range}): {issue.weekly_summary}."
    structured = json.dumps({"@context":"https://schema.org","@type":"Article","headline":f"German Buzz {issue.kw}","description":description,"mainEntityOfPage":issue.url,"author":{"@type":"Organization","name":"Athirikya"},"publisher":{"@type":"Organization","name":"Athirikya","url":f"{SITE_URL}/"},"isPartOf":{"@type":"CreativeWorkSeries","name":"German Buzz"}}, ensure_ascii=False, separators=(",",":")).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    page = f"""<!doctype html>
<html lang="de"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>German Buzz {escape(issue.kw)} | MyGermanFreund</title><meta name="description" content="{escape(description)}"><link rel="canonical" href="{issue.url}">
<link rel="icon" href="../../../assets/athirikya-logo.png?v=6" type="image/png"><link rel="stylesheet" href="../../../styles.css"><link rel="stylesheet" href="../../../soothing.css"><link rel="stylesheet" href="../../../seo-content.css"><link rel="stylesheet" href="../../../humanized.css"><script type="application/ld+json">{structured}</script></head>
<body><header class="site-header"><a class="brand" href="../../../index.html" aria-label="Athirikya home"><img src="../../../assets/athirikya-wordmark.png" alt="Athirikya"></a><nav class="nav" aria-label="Main navigation"><a href="../../../index.html">Home</a><a href="../">German Buzz</a><a href="../../../mygermanfreund.html">MyGermanFreund</a></nav></header>
<main class="content-page"><nav class="breadcrumbs" aria-label="Breadcrumb"><a href="../../../index.html">Athirikya</a> / <a href="../">German Buzz</a> / {escape(issue.kw)}</nav><article><header class="content-hero issue-intro"><div class="issue-meta"><span>{escape(issue.kw)}</span><span>{escape(issue.display_date_range)}</span></div><h1>German Buzz</h1><p class="content-lead">{escape(issue.tagline)}</p><p>{escape(issue.weekly_summary)}</p></header><div class="topic-grid">
{topics_html}
</div><section class="issue-cta"><h2>Continue learning with MyGermanFreund</h2><p>The app adds guided dialogues, useful words and practical weekly conversation support.</p><a class="button primary" href="../../../mygermanfreund.html">Explore MyGermanFreund</a></section></article></main><footer class="site-footer"><div><img src="../../../assets/athirikya-wordmark.png" alt="Athirikya"></div><nav aria-label="Footer navigation"><a href="../../../privacy.html">Privacy</a><a href="../../../terms.html">Terms</a><a href="../../../impressum.html">Impressum</a><a href="../../../contact.html">Contact</a></nav><p>© 2026 Athirikya. All rights reserved.</p></footer></body></html>
"""
    if v2:
        # Native radios work without JavaScript; all panels are visible if CSS is disabled.
        css = """<style>
@supports selector(:has(*)){
.buzz-language-controls{border:0;padding:0;margin:0 0 1.5rem;display:flex;flex-wrap:wrap;gap:.5rem}
.buzz-language-controls legend{font-weight:600;margin-bottom:.6rem}
.buzz-language-controls label{position:relative;display:inline-flex;align-items:center;justify-content:center;min-height:44px;padding:.55rem 1rem;border:1px solid #76889b;border-radius:999px;background:#fff;color:#123052;font-weight:600;cursor:pointer}
.buzz-language-controls input{position:absolute;width:1px;height:1px;padding:0;margin:-1px;overflow:hidden;clip-path:inset(50%);white-space:nowrap;border:0}
.buzz-language-controls label:has(input:checked){background:#123d68;border-color:#123d68;color:#fff}
.buzz-language-controls label:has(input:focus-visible){outline:3px solid #b65b00;outline-offset:3px}
.buzz-topic-content .buzz-panel{display:none}
.buzz-topic-content:has(#buzz-level-en:checked) .buzz-en,.buzz-topic-content:has(#buzz-level-conversational:checked) .buzz-conversational,.buzz-topic-content:has(#buzz-level-expert:checked) .buzz-expert{display:block}
@media (forced-colors:active){.buzz-language-controls input{position:static;width:auto;height:auto;margin:0 .4rem 0 0;clip-path:none;overflow:visible}.buzz-language-controls label:has(input:checked){color:HighlightText;background:Highlight;border-color:Highlight}.buzz-language-controls label:has(input:focus-visible){outline-color:Highlight}}
}
</style>"""
        page = page.replace('</head>', css + '</head>', 1)
        page = page.replace('<div class="topic-grid">', '<div class="buzz-topic-content">' + controls + '<div class="topic-grid">', 1)
        page = page.replace('</div><section class="issue-cta">', '</div></div><section class="issue-cta">', 1)
    if issue.year >= 2027:
        # Adjust only template links; editorial text and guide URLs are untouched.
        head, tail = page.split(topics_html, 1)
        def adjust_template(value: str) -> str:
            return value.replace('../../../', '../../../../').replace(
                'href="../">German Buzz', 'href="../../">German Buzz')
        page = adjust_template(head) + topics_html + adjust_template(tail)
    return page


def render_issue_card(issue: Issue) -> str:
    return f'''      <article class="issue-card" data-issue-id="{escape(issue.issue_id)}">
        <div class="issue-meta"><span>{escape(issue.kw)}</span><span>{escape(issue.display_date_range)}</span></div>
        <h2>{escape(issue.weekly_summary)}</h2><p>{escape(issue.tagline)}</p>
        <a class="text-link text-link-cta" href="{escape(issue.slug)}/">Read German Buzz {escape(issue.kw)} <span aria-hidden="true">→</span></a>
      </article>'''


def update_landing(content: str, issue: Issue) -> str:
    content = content.replace(">Available web issue</h2>", ">Available web issues</h2>", 1)
    card = render_issue_card(issue)
    if content.count(START_MARKER) == 1 and content.count(END_MARKER) == 1 and content.index(START_MARKER) < content.index(END_MARKER):
        before, remainder = content.split(START_MARKER, 1)
        managed, after = remainder.split(END_MARKER, 1)
        pattern = re.compile(r'<article class="issue-card"(?:\s+data-issue-id="([0-9]{4}-W[0-9]{2})")?\s*>.*?</article>', re.DOTALL)
        matches = list(pattern.finditer(managed))
        residue = pattern.sub('', managed)
        if residue.strip() or not matches:
            raise ValidationError("Unrecognized landing content; refusing to alter the archive.")
        keyed = []
        seen = set()
        for match in matches:
            existing = match.group(0)
            identity = match.group(1)
            if identity is None:
                # The verified 2026-W28 baseline card predates data-issue-id.
                if ('href="kw-28/"' in existing and '<span>KW 28</span>' in existing
                        and '6 July – 12 July 2026' in existing):
                    identity = '2026-W28'
                else:
                    raise ValidationError("Unknown legacy card identity; review the archive.")
            if identity in seen or identity == issue.issue_id:
                raise ValidationError("Duplicate or existing issue card; correction requires review.")
            seen.add(identity)
            try:
                card_year, card_week = int(identity[:4]), int(identity[6:])
                date.fromisocalendar(card_year, card_week, 1)
            except ValueError as exc:
                raise ValidationError("Invalid archive card identity.") from exc
            keyed.append(((card_year, card_week), existing))
        keyed.append(((issue.year, issue.week), card))
        keyed.sort(key=lambda item: item[0], reverse=True)
        return before + START_MARKER + "\n" + "\n".join(value for _, value in keyed) + "\n      " + END_MARKER + after
    raise ValidationError(f"Expected one correctly ordered pair of archive markers in {LANDING_PAGE}.")


def update_sitemap(content: str, issue: Issue) -> str:
    if issue.url in content:
        return content
    if "</urlset>" not in content:
        raise ValidationError(f"Could not locate closing urlset tag in {SITEMAP}.")
    return content.replace("</urlset>", f"  <url>\n    <loc>{issue.url}</loc>\n    <changefreq>never</changefreq>\n    <priority>0.8</priority>\n  </url>\n</urlset>", 1)


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate a German Buzz website issue.")
    parser.add_argument("json_file", type=Path)
    parser.add_argument("--repo-root", type=Path, default=Path.cwd())
    parser.add_argument("--enrichment-file", type=Path)
    parser.add_argument("--require-enrichment", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    try:
        root = args.repo_root.resolve()
        issue = normalize_issue(json.loads(args.json_file.resolve().read_text(encoding="utf-8")))
        enrichment_path = args.enrichment_file or root / "tools/german_buzz/web_enrichment" / f"{issue.issue_id}.web.json"
        v2_requires_enrichment = any(topic.versions is not None for topic in issue.topics)
        enrichment = load_enrichment(enrichment_path, issue) if enrichment_path.exists() or args.require_enrichment or v2_requires_enrichment else None
        if args.require_enrichment and enrichment is None:
            raise ValidationError(f"Missing website enrichment: {enrichment_path}")
        issue = with_enrichment(issue, enrichment)
        issue_path, landing_path, sitemap_path = root / ISSUES_DIR / issue.slug / "index.html", root / LANDING_PAGE, root / SITEMAP
        if not landing_path.exists() or not sitemap_path.exists():
            raise ValidationError("Missing German Buzz landing page or sitemap.")
        if issue_path.exists():
            raise ValidationError(f"Issue already exists: {issue_path}. Corrections require a separate guarded workflow; --force cannot bypass this check.")
        outputs = [(issue_path, render_issue(issue)), (landing_path, update_landing(landing_path.read_text(encoding="utf-8"), issue)), (sitemap_path, update_sitemap(sitemap_path.read_text(encoding="utf-8"), issue))]
        for path, _ in outputs: print(f"{'WOULD WRITE' if args.dry_run else 'WRITE'}: {path}")
        if not args.dry_run:
            for path, value in outputs:
                path.parent.mkdir(parents=True, exist_ok=True); path.write_text(value, encoding="utf-8")
            print("Generation complete. Review with git status and git diff before committing.")
        return 0
    except (OSError, json.JSONDecodeError, ValidationError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr); return 1


if __name__ == "__main__":
    raise SystemExit(main())
