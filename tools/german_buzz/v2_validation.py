"""Offline structural and publication validation for German Buzz v2.

Used by the website generator. Successful validation does not check release
timing or constitute editorial approval or authorization to publish.
"""

from __future__ import annotations

import re
from datetime import date, datetime
from typing import Any


class V2ValidationError(ValueError):
    pass


def _text(obj: Any, key: str, where: str) -> str:
    if not isinstance(obj, dict) or not isinstance(obj.get(key), str) or not obj[key].strip():
        raise V2ValidationError(f"{where}: missing or invalid {key}")
    return obj[key]


def validate_v2(raw: Any, *, for_publication: bool = True) -> None:
    """Validate the approved v2 shape; draft checks do not imply eligibility."""
    if not isinstance(raw, dict) or type(raw.get("schemaVersion")) is not int or raw["schemaVersion"] != 2:
        raise V2ValidationError("Expected schemaVersion 2")
    revision = raw.get("contentRevision")
    if type(revision) is not int or revision < 1:
        raise V2ValidationError("contentRevision must be a positive integer")
    issue_id = _text(raw, "id", "issue")
    match = re.fullmatch(r"([0-9]{4})-W([0-9]{2})", issue_id)
    if not match:
        raise V2ValidationError("Invalid issue ID")
    year, week = map(int, match.groups())
    if type(raw.get("year")) is not int or raw["year"] != year or type(raw.get("weekNumber")) is not int or raw["weekNumber"] != week:
        raise V2ValidationError("Issue ID and year/week must match")
    try:
        date.fromisocalendar(year, week, 1)
    except ValueError as exc:
        raise V2ValidationError("Invalid ISO week") from exc
    for key in ("title", "dateRange", "tagline", "weeklySummary"):
        _text(raw, key, "issue")
    if type(raw.get("published")) is not bool:
        raise V2ValidationError("published must be a boolean")
    if for_publication:
        if raw["published"] is not True:
            raise V2ValidationError("Issue is not published")
        timestamp = _text(raw, "publishedAt", "issue")
        try:
            parsed = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
        except ValueError as exc:
            raise V2ValidationError("Invalid ISO publishedAt") from exc
        if parsed.tzinfo is None or parsed.utcoffset() is None or "T" not in timestamp:
            raise V2ValidationError("publishedAt requires a time and UTC offset")
    topics = raw.get("topics")
    if not isinstance(topics, list) or len(topics) != 4:
        raise V2ValidationError("Exactly four topics required")
    ids, titles = set(), set()
    for index, topic in enumerate(topics, 1):
        where = f"topic {index}"
        topic_id, title = _text(topic, "topicId", where), _text(topic, "title", where)
        if topic_id in ids or title in titles:
            raise V2ValidationError(f"{where}: duplicate topic ID or title")
        ids.add(topic_id)
        titles.add(title)
        versions = topic.get("versions")
        if not isinstance(versions, dict) or set(versions) != {"en", "conversational", "expert"}:
            raise V2ValidationError(f"{where}: invalid versions")
        english = versions["en"]
        if not isinstance(english, dict) or set(english) != {"title", "explanation"}:
            raise V2ValidationError(f"{where}: English must contain title and explanation only")
        _text(english, "title", where)
        _text(english, "explanation", where)
        for language in ("conversational", "expert"):
            value = versions[language]
            if not isinstance(value, dict) or set(value) != {"title", "explanation", "conversations", "vocabulary", "exampleSentence"}:
                raise V2ValidationError(f"{where}: invalid {language}")
            for key in ("title", "explanation", "exampleSentence"):
                _text(value, key, where)
            for key, fields in (("conversations", ("speaker", "text")), ("vocabulary", ("term", "meaningEn"))):
                items = value.get(key)
                if not isinstance(items, list) or not items:
                    raise V2ValidationError(f"{where}: {language} {key} must not be empty")
                for item in items:
                    if not isinstance(item, dict) or set(item) != set(fields):
                        raise V2ValidationError(f"{where}: invalid {key} entry")
                    for field in fields:
                        _text(item, field, where)
        conversational, expert = versions["conversational"], versions["expert"]
        if conversational == expert:
            raise V2ValidationError(f"{where}: German versions must differ")
        expected = {
            "title": conversational["title"],
            "whatsHappening": conversational["explanation"],
            "conversationStarters": [f'{item["speaker"]}: {item["text"]}' for item in conversational["conversations"]],
            "possibleReplies": [f'{item["term"]} — {item["meaningEn"]}' for item in conversational["vocabulary"]],
            "germanContext": conversational["exampleSentence"],
        }
        if any(topic.get(key) != value for key, value in expected.items()):
            raise V2ValidationError(f"{where}: legacy projection does not match conversational version")
