"""Duplicate candidate scoring. Similarity is a hint for a reviewer, not proof."""

import math
import re
from collections.abc import Iterable

from app.schemas.common import GeoPoint
from app.schemas.verification import ComparableRecord, Conflict, DuplicateCandidate

MAX_DISTANCE_M = 5_000.0
MAX_HOURS_APART = 72.0
THRESHOLD = 0.55
WEIGHTS = {"distance": 0.35, "time": 0.15, "type": 0.2, "text": 0.3}


def distance_m(a: GeoPoint, b: GeoPoint) -> float:
    """Great-circle (haversine) distance in metres."""
    lat1, lat2 = math.radians(a.latitude), math.radians(b.latitude)
    dlat = lat2 - lat1
    dlon = math.radians(b.longitude - a.longitude)
    h = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    return 2 * 6_371_000 * math.asin(min(1.0, math.sqrt(h)))


def _trigrams(text: str) -> set[str]:
    # Split on whitespace and punctuation only, so combining marks in Indic scripts survive.
    words = re.split(r"[\s.,;:!?()\[\]{}\"'/\\|-]+", text.casefold())
    return {p[i : i + 3] for p in (f"  {w} " for w in words if w) for i in range(len(p) - 2)}


def text_similarity(a: str, b: str) -> float:
    left, right = _trigrams(a), _trigrams(b)
    return len(left & right) / len(left | right) if left and right else 0.0


def find_conflicts(subject: ComparableRecord, other: ComparableRecord) -> list[Conflict]:
    conflicts = []
    for name in ("incident_type", "damage", "access"):
        mine, theirs = getattr(subject, name), getattr(other, name)
        if mine is not None and theirs is not None and mine != theirs:
            conflicts.append(Conflict(field=name, subject_value=mine, candidate_value=theirs))
    a, b = subject.people_affected, other.people_affected
    if a is not None and b is not None and abs(a - b) >= 5 and max(a, b) > 2 * min(a, b):
        conflicts.append(
            Conflict(field="people_affected", subject_value=str(a), candidate_value=str(b))
        )
    return conflicts


def _score(subject: ComparableRecord, other: ComparableRecord) -> DuplicateCandidate | None:
    signals = {"text": text_similarity(subject.description, other.description)}
    metres = hours = None
    if subject.location and other.location:
        metres = distance_m(subject.location, other.location)
        if metres > MAX_DISTANCE_M:
            return None
        signals["distance"] = 1 - metres / MAX_DISTANCE_M
    if subject.observed_at and other.observed_at:
        hours = abs((subject.observed_at - other.observed_at).total_seconds()) / 3600
        if hours > MAX_HOURS_APART:
            return None
        signals["time"] = 1 - hours / MAX_HOURS_APART
    if subject.incident_type and other.incident_type:
        signals["type"] = float(subject.incident_type == other.incident_type)

    # Without a location, only the wording can identify the place.
    if "distance" not in signals and signals["text"] < 0.4:
        return None

    total = sum(WEIGHTS[name] for name in signals)
    similarity = sum(WEIGHTS[name] * value for name, value in signals.items()) / total
    if similarity < THRESHOLD:
        return None
    return DuplicateCandidate(
        candidate_id=other.id,
        similarity=round(similarity, 4),
        signals={name: round(value, 4) for name, value in signals.items()},
        distance_m=metres,
        hours_apart=hours,
        conflicts=find_conflicts(subject, other),
    )


def find_duplicate_candidates(
    subject: ComparableRecord, others: Iterable[ComparableRecord], limit: int = 10
) -> list[DuplicateCandidate]:
    found = []
    for other in others:
        if other.organization_id != subject.organization_id:
            raise ValueError("candidate belongs to another organization")
        if other.id == subject.id:
            continue
        candidate = _score(subject, other)
        if candidate:
            found.append(candidate)
    return sorted(found, key=lambda c: (-c.similarity, str(c.candidate_id)))[:limit]
