// Mirrors backend/app/schemas. Change both together.
export type Role = "volunteer" | "field_responder" | "coordinator" | "resource_manager" | "admin";
export type ReportStatus =
  | "received" | "processing" | "needs_review" | "clarification_requested"
  | "linked" | "rejected" | "failed";
export type IncidentStatus =
  | "unverified" | "verified" | "disputed" | "rejected" | "clarification_requested";
export type PriorityBand = "critical" | "high" | "medium" | "low" | "unassessed";

export const INCIDENT_TYPES = ["flood", "fire", "earthquake", "landslide", "storm",
  "building_collapse", "medical", "other"] as const;
export const URGENCIES = ["low", "moderate", "high", "life_threatening"] as const;
export const DAMAGES = ["none", "minor", "major", "destroyed"] as const;
export const ACCESS = ["none", "limited", "cut_off"] as const;

export interface GeoPoint { latitude: number; longitude: number }

export interface Me {
  user: { id: string; email: string; display_name: string; roles: Role[] };
  organization_id: string;
  organization_name: string;
}

export interface Evidence {
  id: string; content_type: string; size_bytes: number; sha256: string; created_at: string;
}

export interface Report {
  id: string; reporter_id: string; status: ReportStatus; text: string;
  location: GeoPoint | null; location_description: string | null;
  observed_at: string | null; created_at: string; evidence: Evidence[];
}

export interface IncidentFields {
  incident_type: string | null; description: string; location: GeoPoint | null;
  location_description: string | null; observed_at: string | null;
  people_affected: number | null; urgency: string | null;
  damage: string | null; access: string | null;
}

export interface Risk {
  score: number; band: PriorityBand;
  contributions: { factor: string; value: string; points: number }[];
  missing_information: string[]; life_threatening_floor_applied: boolean;
  incident_status: IncidentStatus; ruleset_version: string;
}

export interface Incident extends IncidentFields {
  id: string; status: IncidentStatus; created_at: string; latest_risk: Risk | null;
}

export interface IncidentDetail extends Incident {
  report_ids: string[];
  verification_history: {
    actor_id: string; previous_status: IncidentStatus; new_status: IncidentStatus;
    reason: string; created_at: string;
  }[];
}

export interface Duplicate {
  candidate_id: string; similarity: number; distance_m: number | null;
  hours_apart: number | null;
  conflicts: { field: string; subject_value: string; candidate_value: string }[];
}

export interface Draft extends Omit<IncidentFields, "description"> {
  description: string | null;
  needs: { resource_type: string; quantity: number | null }[];
  quality_flags: string[];
}

export interface Analysis {
  report_id: string; outcome: "drafted" | "failed" | null; provider: string | null;
  analysed_at: string | null; draft: Draft | null; missing_information: string[];
  unanalysed_evidence_ids: string[];
  duplicate_incidents: Duplicate[]; duplicate_reports: Duplicate[];
}

export const RESOURCE_TYPES = ["food", "drinking_water", "medical_supplies", "rescue_equipment",
  "temporary_shelter", "transport"] as const;

export interface Resource {
  id: string; depot_id: string; depot_name: string; resource_type: string; available: number;
  load_per_unit: number; location: GeoPoint | null; version: number; updated_at: string;
  stale: boolean;
}

export interface AuditEntry {
  id: string; actor_id: string; action: string; occurred_at: string;
  previous_state: string | null; new_state: string; reason: string;
}

export interface Need {
  id: string; incident_id: string; resource_type: string; quantity: number; allocated: number;
  provenance: string;
}

export interface PlannedNeed {
  need_id: string; incident_id: string; incident_description: string;
  incident_status: IncidentStatus; priority: PriorityBand; resource_type: string; quantity: number;
}

export interface Proposal {
  id: string; status: "proposed" | "approved" | "rejected" | "superseded"; created_at: string;
  include_unverified: boolean; changed_resource_ids: string[];
  plan: {
    status: "optimal" | "feasible" | "no_plan";
    lines: { need_id: string; stock_id: string; quantity: number; distance_m: number | null }[];
    unmet: { need_id: string; quantity: number }[];
    assumptions: string[]; warnings: string[];
  };
  needs: PlannedNeed[];
  stock: { resource_id: string; depot_name: string; resource_type: string; available: number }[];
}

export interface Task {
  id: string; incident_id: string; incident_status: IncidentStatus; depot_name: string;
  resource_type: string; quantity: number; status: "open" | "done" | "cancelled";
}

export interface SourceRef {
  source_type: string; source_id: string; provenance: string; recorded_at: string;
}

export interface Claim { text: string; sources: SourceRef[] }

export type ReportSection =
  | "overview" | "verified_incidents" | "unverified_reports" | "geographic_distribution"
  | "resource_availability" | "resource_shortages" | "recent_changes" | "unresolved_issues";

export interface Situation {
  id: string; status: "draft" | "approved" | "rejected"; outdated_incident_ids: string[];
  draft: Record<ReportSection, Claim[]> & { generated_at: string; notes: string[] };
}

export interface Overview {
  incidents_by_status: Record<string, number>;
  reports_awaiting_review: number;
  reports_processing: number;
  priority_incidents: {
    id: string; incident_type: string | null; description: string; status: IncidentStatus;
    band: PriorityBand;
  }[];
  shortages: { resource_type: string; needed: number; available: number }[];
  recent_activity: { id: string; action: string; occurred_at: string }[];
}

export interface RouteResult {
  routes: { distance_m: number; duration_s: number | null }[];
  provider: string; retrieved_at: string; estimated: boolean; disclaimer: string;
}

export const ROLES: Role[] = ["volunteer", "field_responder", "coordinator", "resource_manager", "admin"];

export interface UserRow {
  id: string; email: string; display_name: string; roles: Role[]; active: boolean;
}
