"""Offline tests; no fixture below is approved editorial content."""

import copy
import unittest

from v2_validation import V2ValidationError, validate_v2


def issue():
    topics = []
    for i in range(4):
        beginner = {"title": f"Topic {i}", "explanation": "Simple text", "conversations": [{"speaker": "A", "text": "Hello"}], "vocabulary": [{"term": "Wort", "meaningEn": "word"}], "exampleSentence": "Simple sentence"}
        expert = copy.deepcopy(beginner)
        expert["explanation"] = "Different expert text"
        topics.append({"topicId": f"topic-{i}", "title": beginner["title"], "whatsHappening": beginner["explanation"], "conversationStarters": ["A: Hello"], "possibleReplies": ["Wort — word"], "germanContext": beginner["exampleSentence"], "versions": {"en": {"title": "English", "explanation": "Context"}, "conversational": beginner, "expert": expert}})
    return {"schemaVersion": 2, "contentRevision": 1, "id": "2027-W01", "year": 2027, "weekNumber": 1, "title": "Synthetic", "dateRange": "test", "tagline": "test", "weeklySummary": "test", "published": True, "publishedAt": "2027-01-03T09:00:00+01:00", "topics": topics}


class V2ValidationTests(unittest.TestCase):
    def test_valid(self):
        validate_v2(issue())

    def test_unpublished_draft_only(self):
        raw = issue()
        raw.update(published=False, publishedAt=None)
        validate_v2(raw, for_publication=False)
        with self.assertRaises(V2ValidationError):
            validate_v2(raw)

    def test_revision_exact_positive_integer(self):
        for val in (None, True, 0, -1, 1.0, "1"):
            raw = issue()
            raw["contentRevision"] = val
            with self.subTest(value=val), self.assertRaises(V2ValidationError):
                validate_v2(raw)

    def test_published_is_boolean(self):
        for val in (None, 1, "true", False):
            raw = issue()
            raw["published"] = val
            with self.subTest(value=val), self.assertRaises(V2ValidationError):
                validate_v2(raw)

    def test_timestamp_requires_offset(self):
        for val in (None, "2027-01-03", "2027-01-03T09:00:00", "nonsense"):
            raw = issue()
            raw["publishedAt"] = val
            with self.subTest(value=val), self.assertRaises(V2ValidationError):
                validate_v2(raw)

    def test_invalid_iso_week_and_metadata(self):
        for changes in ({"id": "2027-W53", "weekNumber": 53}, {"weekNumber": True}, {"year": 2028}):
            raw = issue()
            raw.update(changes)
            with self.subTest(changes=changes), self.assertRaises(V2ValidationError):
                validate_v2(raw)

    def test_duplicate_topic_and_invalid_versions(self):
        raw = issue()
        raw["topics"][1]["topicId"] = raw["topics"][0]["topicId"]
        with self.assertRaises(V2ValidationError):
            validate_v2(raw)
        raw = issue()
        del raw["topics"][0]["versions"]["expert"]
        with self.assertRaises(V2ValidationError):
            validate_v2(raw)

    def test_english_does_not_include_dialogue(self):
        raw = issue()
        raw["topics"][0]["versions"]["en"]["conversations"] = []
        with self.assertRaises(V2ValidationError):
            validate_v2(raw)

    def test_projection_and_distinct_german_versions(self):
        raw = issue()
        raw["topics"][0]["germanContext"] = "Mismatch"
        with self.assertRaises(V2ValidationError):
            validate_v2(raw)
        raw = issue()
        raw["topics"][0]["versions"]["expert"] = copy.deepcopy(raw["topics"][0]["versions"]["conversational"])
        with self.assertRaises(V2ValidationError):
            validate_v2(raw)


if __name__ == "__main__":
    unittest.main()
