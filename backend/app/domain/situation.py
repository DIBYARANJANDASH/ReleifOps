"""Builds a situation report from records by template, so every claim has its sources.

Free text written by reporters is never copied, and coordinates are coarsened to about 11 km.
"""

from collections import defaultdict
from collections.abc import Iterable
from datetime import datetime, timedelta
from uuid import UUID

from app.domain.allocation import STALE_AFTER
from app.domain.enums import IncidentStatus, PriorityBand, Provenance, ReportStatus
from app.schemas.common import SourceRef
from app.schemas.situation import Claim, IncidentFact, SituationInput, SituationReportDraft

RECENT = timedelta(hours=24)
_BANDS = list(PriorityBand)


def _words(value: str) -> str:
    return value.replace("_", " ")


def _ref(kind: str, record_id: UUID, provenance: Provenance, at: datetime) -> SourceRef:
    return SourceRef(
        source_type=kind, source_id=str(record_id), provenance=provenance, recorded_at=at
    )


def _incident_sources(incident: IncidentFact) -> list[SourceRef]:
    provenance = {
        IncidentStatus.VERIFIED: Provenance.VERIFIED,
        IncidentStatus.DISPUTED: Provenance.DISPUTED,
    }.get(incident.status, Provenance.REPORTED)
    return [
        _ref("incident", incident.id, provenance, incident.recorded_at),
        *(
            _ref("report", r, Provenance.REPORTED, incident.recorded_at)
            for r in incident.report_ids
        ),
    ]


def _describe(incident: IncidentFact) -> str:
    people = (
        "number affected unknown"
        if incident.people_affected is None
        else f"{incident.people_affected} people affected"
    )
    kind = _words(incident.incident_type or "unknown type")
    place = f" at {incident.place}" if incident.place else " (place not described)"
    return f"{kind.capitalize()}{place}: {people}; priority {incident.priority}."


def build_draft(data: SituationInput) -> SituationReportDraft:
    live = sorted(
        (i for i in data.incidents if i.status != IncidentStatus.REJECTED),
        key=lambda i: (_BANDS.index(i.priority), str(i.id)),
    )
    verified, unverified, unresolved, areas = [], [], [], defaultdict(list)
    for incident in live:
        sources = _incident_sources(incident)
        if incident.status == IncidentStatus.VERIFIED:
            verified.append(Claim(text=_describe(incident), sources=sources))
            if incident.missing:
                gaps = ", ".join(map(_words, incident.missing))
                unresolved.append(
                    Claim(
                        text=f"A verified {_words(incident.incident_type or 'incident')} "
                        f"still lacks: {gaps}.",
                        sources=sources,
                    )
                )
        else:
            label = _words(incident.status).upper()
            unverified.append(Claim(text=f"{label}: {_describe(incident)}", sources=sources))
            if incident.status != IncidentStatus.UNVERIFIED:
                unresolved.append(
                    Claim(text=f"{label} incident awaits resolution.", sources=sources)
                )
        cell = (
            f"around {incident.location.latitude:.1f}, {incident.location.longitude:.1f}"
            if incident.location
            else "with no map location"
        )
        areas[cell].append(incident)

    pending: dict[ReportStatus, list[SourceRef]] = defaultdict(list)
    for report in data.pending_reports:
        pending[report.status].append(
            _ref("report", report.id, Provenance.REPORTED, report.received_at)
        )
    for status, sources in sorted(pending.items()):
        unverified.append(
            Claim(
                text=f"{len(sources)} report(s) not yet turned into incidents "
                f"({_words(status)}). Their content is unreviewed.",
                sources=sources,
            )
        )

    distribution = []
    for cell, members in sorted(areas.items()):
        confirmed = sum(i.status == IncidentStatus.VERIFIED for i in members)
        distribution.append(
            Claim(
                text=f"{len(members)} incident(s) {cell}, {confirmed} of them verified.",
                sources=[_incident_sources(i)[0] for i in members],
            )
        )

    stock_refs: dict[str, list[SourceRef]] = defaultdict(list)
    totals: dict[str, int] = defaultdict(int)
    for row in data.stock:
        totals[row.resource_type] += row.available
        stock_refs[row.resource_type].append(
            _ref("resource", row.id, Provenance.REPORTED, row.updated_at)
        )
    availability = [
        Claim(
            text=f"{_words(kind).capitalize()}: {total} available "
            f"in {len(stock_refs[kind])} inventory record(s).",
            sources=stock_refs[kind],
        )
        for kind, total in sorted(totals.items())
    ]
    for row in data.stock:
        if data.as_of - row.updated_at > STALE_AFTER:
            unresolved.append(
                Claim(
                    text=f"{_words(row.resource_type).capitalize()} at {row.depot_name} "
                    "has not been confirmed for over 24 hours.",
                    sources=[_ref("resource", row.id, Provenance.REPORTED, row.updated_at)],
                )
            )

    wanted: dict[str, int] = defaultdict(int)
    need_refs: dict[str, list[SourceRef]] = defaultdict(list)
    for need in data.needs:
        wanted[need.resource_type] += need.outstanding
        need_refs[need.resource_type].append(
            _ref("need", need.id, Provenance.ESTIMATED, need.recorded_at)
        )
    shortages = []
    for kind, quantity in sorted(wanted.items()):
        sources = [*need_refs[kind], *stock_refs.get(kind, [])]
        have = totals.get(kind, 0)
        text = f"{_words(kind).capitalize()}: {quantity} still needed, {have} available"
        if quantity > have:
            shortages.append(
                Claim(text=f"{text}, short by {quantity - have}.", sources=sources)
            )
        else:
            unresolved.append(Claim(text=f"{text}; not yet allocated.", sources=sources))

    return SituationReportDraft(
        generated_at=data.as_of,
        verified_incidents=verified,
        unverified_reports=unverified,
        geographic_distribution=distribution,
        resource_availability=availability,
        resource_shortages=shortages,
        recent_changes=list(_changes(data)),
        unresolved_issues=unresolved,
    )


def _changes(data: SituationInput) -> Iterable[Claim]:
    # Reasons are left out: they are free text and may name people.
    for change in sorted(data.changes, key=lambda c: (c.occurred_at, str(c.audit_id))):
        if data.as_of - change.occurred_at > RECENT:
            continue
        before = f" from {_words(change.previous_state)}" if change.previous_state else ""
        # Some states carry a record ID after the status; keep the status only.
        after = _words(change.new_state.split(" ")[0])
        yield Claim(
            text=f"{change.occurred_at:%Y-%m-%d %H:%M} UTC: "
            f"{_words(change.target_type)} moved{before} to {after}.",
            sources=[
                _ref("audit_event", change.audit_id, Provenance.REPORTED, change.occurred_at),
                _ref(
                    change.target_type, change.target_id, Provenance.REPORTED, change.occurred_at
                ),
            ],
        )
