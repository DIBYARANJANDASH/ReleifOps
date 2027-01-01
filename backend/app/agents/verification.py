"""Verification Assistant: suggests possible duplicates. It decides nothing.

Tools: none. It compares records the caller has already limited to one organization.
"""

from collections.abc import Iterable

from app.domain.duplicates import find_duplicate_candidates
from app.schemas.verification import ComparableRecord, DuplicateCandidate


def suggest_duplicates(
    subject: ComparableRecord, candidates: Iterable[ComparableRecord]
) -> list[DuplicateCandidate]:
    return find_duplicate_candidates(subject, candidates, limit=5)
