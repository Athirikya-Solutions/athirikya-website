"""Validated identity and URL-path helpers for future German Buzz issues.

The website generator uses this module for 2027 and later issues.
Published 2026 paths require separate historical handling.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class IssuePath:
    issue_id: str
    year: int
    week: int
    relative_path: str


def resolve_future_issue(issue_id: str) -> IssuePath:
    """Resolve a 2027+ canonical ID to its unpadded public path.

    Legacy URLs are deliberately rejected: callers must use the verified
    historical inventory rather than infer the path of a published page.
    """
    if not isinstance(issue_id, str):
        raise ValueError("Issue ID must be a string in YYYY-W## format")
    match = re.fullmatch(r"([0-9]{4})-W([0-9]{2})", issue_id)
    if match is None:
        raise ValueError("Issue ID must use YYYY-W## format")
    year, week = map(int, match.groups())
    if year < 2027:
        raise ValueError("Legacy issues require an audited path inventory")
    try:
        date.fromisocalendar(year, week, 1)
    except ValueError as exc:
        raise ValueError("Invalid ISO week for issue year") from exc
    return IssuePath(issue_id, year, week, f"{year}/kw-{week}/")
