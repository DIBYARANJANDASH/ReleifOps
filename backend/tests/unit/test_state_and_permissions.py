from uuid import uuid4

import pytest

from app.domain import state_machines as sm
from app.domain.enums import (
    AllocationStatus,
    IncidentStatus,
    ReportStatus,
    Role,
    SituationReportStatus,
)
from app.domain.permissions import ROLE_PERMISSIONS, Permission, can_view_report, has_permission


@pytest.mark.parametrize(
    ("table", "states"),
    [
        (sm.REPORT, ReportStatus),
        (sm.INCIDENT, IncidentStatus),
        (sm.ALLOCATION, AllocationStatus),
        (sm.SITUATION_REPORT, SituationReportStatus),
    ],
)
def test_every_state_is_covered(table, states):
    assert set(table) == set(states)


def test_allowed_and_refused_transitions():
    sm.ensure_transition(sm.INCIDENT, IncidentStatus.UNVERIFIED, IncidentStatus.VERIFIED)
    sm.ensure_transition(sm.INCIDENT, IncidentStatus.REJECTED, IncidentStatus.UNVERIFIED)
    with pytest.raises(sm.InvalidTransition):
        sm.ensure_transition(sm.ALLOCATION, AllocationStatus.REJECTED, AllocationStatus.APPROVED)
    with pytest.raises(sm.InvalidTransition):
        sm.ensure_transition(sm.REPORT, ReportStatus.RECEIVED, ReportStatus.LINKED)


def test_only_the_intended_role_approves():
    def holders(permission):
        return {role for role, held in ROLE_PERMISSIONS.items() if permission in held}

    assert holders(Permission.VERIFY_INCIDENT) == {Role.COORDINATOR}
    assert holders(Permission.DECIDE_ALLOCATION) == {Role.RESOURCE_MANAGER}
    assert holders(Permission.DECIDE_SITUATION_REPORT) == {Role.COORDINATOR}
    assert set(ROLE_PERMISSIONS) == set(Role)


def test_no_roles_means_no_access():
    assert not has_permission([], Permission.SUBMIT_REPORT)


def test_report_visibility():
    me, other = uuid4(), uuid4()
    assert can_view_report([Role.VOLUNTEER], me, me)
    assert not can_view_report([Role.VOLUNTEER], me, other)
    assert can_view_report([Role.COORDINATOR], me, other)
    assert not can_view_report([], me, me)
