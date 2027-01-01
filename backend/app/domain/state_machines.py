"""Allowed status changes. Permission checks and audit events belong to the service layer."""

from collections.abc import Mapping
from enum import StrEnum

from app.domain.enums import AllocationStatus as A
from app.domain.enums import IncidentStatus as I
from app.domain.enums import ReportStatus as R
from app.domain.enums import SituationReportStatus as S

Transitions = Mapping[StrEnum, frozenset[StrEnum]]

REPORT: Transitions = {
    R.RECEIVED: frozenset({R.PROCESSING}),
    R.PROCESSING: frozenset({R.NEEDS_REVIEW, R.FAILED}),
    # A failed report can be retried, or handled by a person without AI extraction.
    R.FAILED: frozenset({R.PROCESSING, R.NEEDS_REVIEW}),
    R.NEEDS_REVIEW: frozenset({R.LINKED, R.REJECTED, R.CLARIFICATION_REQUESTED}),
    R.CLARIFICATION_REQUESTED: frozenset({R.PROCESSING, R.LINKED, R.REJECTED}),
    R.LINKED: frozenset(),
    # A mistaken rejection of a real emergency must be reversible.
    R.REJECTED: frozenset({R.NEEDS_REVIEW}),
}

INCIDENT: Transitions = {
    I.UNVERIFIED: frozenset({I.VERIFIED, I.DISPUTED, I.REJECTED, I.CLARIFICATION_REQUESTED}),
    I.CLARIFICATION_REQUESTED: frozenset({I.VERIFIED, I.DISPUTED, I.REJECTED}),
    I.VERIFIED: frozenset({I.DISPUTED, I.REJECTED}),
    I.DISPUTED: frozenset({I.VERIFIED, I.REJECTED, I.CLARIFICATION_REQUESTED}),
    I.REJECTED: frozenset({I.UNVERIFIED}),
}

ALLOCATION: Transitions = {
    A.PROPOSED: frozenset({A.APPROVED, A.REJECTED, A.SUPERSEDED}),
    A.APPROVED: frozenset(),
    A.REJECTED: frozenset(),
    A.SUPERSEDED: frozenset(),
}

SITUATION_REPORT: Transitions = {
    S.DRAFT: frozenset({S.APPROVED, S.REJECTED}),
    S.APPROVED: frozenset(),
    S.REJECTED: frozenset(),
}


class InvalidTransition(ValueError):
    def __init__(self, current: StrEnum, target: StrEnum) -> None:
        super().__init__(f"cannot change status from '{current}' to '{target}'")
        self.current = current
        self.target = target


def ensure_transition(table: Transitions, current: StrEnum, target: StrEnum) -> None:
    if target not in table[current]:
        raise InvalidTransition(current, target)
