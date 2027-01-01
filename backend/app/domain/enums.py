"""Shared vocabulary. Values are part of the API and database contract."""

from enum import StrEnum


class Role(StrEnum):
    VOLUNTEER = "volunteer"
    FIELD_RESPONDER = "field_responder"
    COORDINATOR = "coordinator"
    RESOURCE_MANAGER = "resource_manager"
    ADMIN = "admin"


class Provenance(StrEnum):
    REPORTED = "reported"
    EXTRACTED = "extracted"
    VERIFIED = "verified"
    DISPUTED = "disputed"
    ESTIMATED = "estimated"


class ReportStatus(StrEnum):
    RECEIVED = "received"
    PROCESSING = "processing"
    NEEDS_REVIEW = "needs_review"
    CLARIFICATION_REQUESTED = "clarification_requested"
    LINKED = "linked"
    REJECTED = "rejected"
    FAILED = "failed"


class IncidentStatus(StrEnum):
    UNVERIFIED = "unverified"
    VERIFIED = "verified"
    DISPUTED = "disputed"
    REJECTED = "rejected"
    CLARIFICATION_REQUESTED = "clarification_requested"


class AllocationStatus(StrEnum):
    PROPOSED = "proposed"
    APPROVED = "approved"
    REJECTED = "rejected"
    SUPERSEDED = "superseded"


class SituationReportStatus(StrEnum):
    DRAFT = "draft"
    APPROVED = "approved"
    REJECTED = "rejected"


class IncidentType(StrEnum):
    FLOOD = "flood"
    FIRE = "fire"
    EARTHQUAKE = "earthquake"
    LANDSLIDE = "landslide"
    STORM = "storm"
    BUILDING_COLLAPSE = "building_collapse"
    MEDICAL = "medical"
    OTHER = "other"


class ResourceType(StrEnum):
    FOOD = "food"
    DRINKING_WATER = "drinking_water"
    MEDICAL_SUPPLIES = "medical_supplies"
    RESCUE_EQUIPMENT = "rescue_equipment"
    TEMPORARY_SHELTER = "temporary_shelter"
    TRANSPORT = "transport"


class Urgency(StrEnum):
    LOW = "low"
    MODERATE = "moderate"
    HIGH = "high"
    LIFE_THREATENING = "life_threatening"


class DamageLevel(StrEnum):
    NONE = "none"
    MINOR = "minor"
    MAJOR = "major"
    DESTROYED = "destroyed"


class AccessConstraint(StrEnum):
    NONE = "none"
    LIMITED = "limited"
    CUT_OFF = "cut_off"


class PriorityBand(StrEnum):
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    UNASSESSED = "unassessed"
