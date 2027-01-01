# ReliefOps AI — Shared Project Context

## 1. Project Overview

ReliefOps AI is an agentic disaster-relief coordination platform.

It transforms unstructured reports from volunteers, field responders and relief organizations into structured incident information. It helps coordinators verify reports, assess incident priority, understand resource requirements and generate allocation recommendations.

The platform is a decision-support system. It does not independently dispatch rescue teams, make emergency decisions or replace authorized emergency personnel.

### Core workflow

1. Collect disaster reports.
2. Extract structured incident information.
3. Identify duplicates, missing details and conflicting reports.
4. Allow authorized coordinators to verify reports.
5. Assess incident priority using deterministic rules.
6. Track available relief resources.
7. Generate resource allocation recommendations.
8. Allow authorized humans to approve or reject recommendations.
9. Generate situation reports.

## 2. Target Users

- **Volunteer:** Submits disaster reports, descriptions, locations and evidence.
- **Field responder:** Submits updates and resource information.
- **Incident coordinator:** Reviews reports, verifies incidents and manages priorities.
- **Resource manager:** Maintains inventory and reviews resource allocation proposals.
- **Administrator:** Manages organizations, users, permissions and system configuration.

## 3. Proposed Technology Stack

### Frontend
- React
- TypeScript
- Tailwind CSS
- MapLibre GL or Leaflet
- React Query or equivalent server-state management

### Backend
- Python
- FastAPI
- Pydantic
- SQLAlchemy
- PostgreSQL
- PostGIS

### AI and Agent Orchestration
- LangGraph
- LLM provider abstraction: Gemini or OpenAI
- OCR / document and image processing
- Qdrant for semantic retrieval where required
- MCP for narrowly scoped tool integrations

### Optimization and Geospatial
- Google OR-Tools
- OpenStreetMap data
- OSRM or openrouteservice for routing

### Infrastructure and Monitoring
- GCP Cloud Run
- Google Cloud Storage
- Cloud Tasks or Pub/Sub initially
- Kafka only if justified by throughput or integration requirements
- OpenTelemetry
- Prometheus
- Grafana

Do not introduce every technology immediately. Build a modular, testable MVP first.

## 4. High-Level Architecture

The frontend communicates with FastAPI.

FastAPI handles authentication, authorization, validation and persistence. It creates background jobs for processing reports.

LangGraph coordinates the multi-step AI workflow. Individual agents perform bounded tasks and communicate through typed state.

PostgreSQL is the source of truth. PostGIS handles spatial queries. Qdrant is optional and supports semantic retrieval; it must never replace authorization checks or the relational source of truth.

Object storage stores original uploaded evidence.

Human review gates are required before incident verification decisions and consequential operational actions.

## 5. Agent Responsibilities

### Agent 1: Report Intelligence Agent

Purpose:
Convert incoming reports into structured incident drafts.

Input:
- Text description
- Image or other supported evidence
- Reported location
- Observed time
- Reporter metadata within authorized scope

Output:
- Incident type
- Description
- Location candidate
- Observed time
- Reported needs
- Evidence references
- Missing information
- Extraction confidence or quality flags

Rules:
- Never invent missing information.
- Preserve the original report.
- Return null for unknown fields.
- Do not verify an incident.

### Agent 2: Verification Assistant

Purpose:
Help coordinators evaluate report credibility and possible duplicates.

Responsibilities:
- Find similar existing reports.
- Identify conflicting information.
- Display supporting evidence.
- Highlight missing details.
- Suggest duplicate candidates.

Rules:
- Similarity does not prove duplication.
- AI cannot independently declare an incident verified.
- Human review is mandatory.

### Agent 3: Risk Assessment Service

Purpose:
Calculate transparent incident priority.

Possible factors:
- Reported impact.
- Number of affected people, if available.
- Infrastructure damage.
- Reported urgency.
- Accessibility constraints.
- Evidence and verification status.

Use deterministic, versioned rules.

Return:
- Score or priority band.
- Factor contributions.
- Missing information.
- Ruleset version.

Do not rely on an opaque LLM-generated risk score.

### Agent 4: Resource Allocation Service

Purpose:
Recommend resource allocation.

Possible resources:
- Food.
- Drinking water.
- Medical supplies.
- Rescue equipment.
- Temporary shelter.
- Transport.

Use Google OR-Tools for constraint-based optimization.

Consider:
- Available quantity.
- Resource location.
- Incident requirements.
- Transport capacity.
- Competing demand.
- Resource availability.

Return candidate plans, assumptions and unmet demand.

Never dispatch automatically.

### Agent 5: Logistics Assistant

Purpose:
Help coordinators understand possible routes and transportation constraints.

Responsibilities:
- Request geocoding.
- Retrieve routes.
- Estimate travel time using configured routing providers.
- Present route alternatives.

Show the provider and freshness of route information.

Do not claim that route information guarantees physical accessibility or safety.

### Agent 6: Situation Report Agent

Purpose:
Generate operational summaries from authorized incident records.

Include:
- Verified incidents.
- Unverified reports.
- Geographic distribution.
- Resource availability.
- Resource shortages.
- Recent changes.
- Unresolved issues.

All important claims should link to source records.

Generated reports require human approval before publication.

## 6. LangGraph Workflow

Recommended initial workflow:

Report Received
→ Payload Validation
→ Original Evidence Storage
→ Text and Metadata Extraction
→ Report Intelligence Agent
→ Duplicate Candidate Matching
→ Verification Review
→ Human Approval
→ Incident Persistence
→ Deterministic Risk Assessment
→ Resource Needs Review
→ Allocation Optimization
→ Human Approval
→ Task Creation or Export
→ Situation Report Draft

Use typed graph state, retries, timeouts and checkpoints.

Workflow retries must be idempotent. Reprocessing the same report must not create duplicate incidents or tasks.

## 7. Core Data Entities

Start with these PostgreSQL entities:

- Organization
- User
- Membership
- Report
- EvidenceAsset
- Incident
- IncidentReportLink
- VerificationEvent
- RiskAssessment
- Resource
- ResourceNeed
- AllocationProposal
- Task
- AuditEvent

Use UUIDs for identifiers.

Add organization scope to relevant records.

Use PostGIS for location queries.

Keep original report content separate from extracted and verified incident data.

## 8. Backend API Structure

Suggested endpoints:

### Reports
- POST /api/v1/reports
- GET /api/v1/reports
- GET /api/v1/reports/{id}
- POST /api/v1/reports/{id}/review

### Incidents
- GET /api/v1/incidents
- GET /api/v1/incidents/{id}
- POST /api/v1/incidents/{id}/verification
- POST /api/v1/incidents/{id}/risk-assessments

### Resources
- GET /api/v1/resources
- POST /api/v1/resources
- PATCH /api/v1/resources/{id}

### Allocation
- POST /api/v1/allocations/proposals
- POST /api/v1/allocations/{id}/decision

### Situation Reports
- POST /api/v1/situation-reports/drafts
- GET /api/v1/situation-reports

All endpoints must validate authentication, organization scope and permissions.

## 9. Frontend Screens

### Overview Dashboard
- Incident count.
- Verified and unverified reports.
- Priority incidents.
- Resource shortages.
- Map overview.
- Recent activity.

### Incident Desk
- Filterable incident queue.
- Interactive map.
- Incident status.
- Report age and type.
- Selected incident detail panel.

### Incident Detail
- Incident description.
- Location.
- Linked reports.
- Evidence.
- Verification timeline.
- Risk factors.
- Resource needs.
- Related tasks.

### Verification Workspace
- Original report.
- AI-extracted information.
- Missing fields.
- Duplicate candidates.
- Evidence references.
- Verify, dispute, reject or request clarification actions.

### Resource Center
- Resource inventory.
- Quantity and availability.
- Resource location.
- Resource update history.

### Allocation Planning
- Incident requirements.
- Available resources.
- Candidate allocation plans.
- Unmet demand.
- Optimization assumptions.
- Approve, edit or reject actions.

### Situation Reports
- Generated report drafts.
- Source references.
- Unverified information section.
- Review and approval.
- Export.

## 10. UI Design Principles

- Clean, professional operational dashboard.
- Desktop-first coordinator experience.
- Mobile-friendly responder report submission.
- Consistent status labels.
- Map and list must remain synchronized.
- Display source and timestamp for extracted information.
- Distinguish reported, extracted, verified, disputed and estimated information.
- Do not use color as the only indicator of severity.
- Consequential actions require confirmation and appropriate permissions.

## 11. Security and Safety

- Enforce role-based access control.
- Enforce organization-level data isolation.
- Treat incoming reports and uploaded documents as untrusted input.
- Validate and scan uploads.
- Protect reporter identity and precise location.
- Do not expose sensitive information in logs.
- Maintain audit records for approvals and edits.
- Do not allow an LLM to bypass authorization.
- Do not automatically dispatch resources.
- Do not present unverified reports as confirmed facts.

## 12. Development Phases

### Phase 0: Repository Discovery
Understand existing code, architecture and dependencies.

### Phase 1: Foundation
Authentication, authorization, PostgreSQL, PostGIS, FastAPI and frontend shell.

### Phase 2: Report Intake
Report form, evidence upload, validation and processing status.

### Phase 3: Intelligence
Report extraction, duplicate candidates and verification workflow.

### Phase 4: Incident Operations
Incident dashboard, map, incident details and risk assessment.

### Phase 5: Resource Management
Inventory, resource needs and OR-Tools allocation proposals.

### Phase 6: Situation Reports
Source-linked drafts and approval workflow.

### Phase 7: Hardening
Testing, monitoring, deployment, documentation and security review.

## 13. Instructions for All Development Agents

1. Read this context before making changes.
2. Inspect the existing repository before implementing.
3. Do not assume that a proposed feature already exists.
4. Do not duplicate work performed by another agent.
5. Follow existing project conventions.
6. Use typed schemas and clear interfaces.
7. Write tests for every meaningful feature.
8. Do not hard-code credentials.
9. Keep business logic separate from LLM prompts.
10. Document architecture and important decisions.
11. Never bypass authorization or human approval.
12. Report exactly what you implemented and what remains incomplete.

## 14. Definition of Done

A feature is complete when:
- Backend and frontend integration works.
- Data is persisted correctly.
- Input and output schemas are validated.
- Authorization is enforced.
- Error and retry paths are handled.
- Tests pass.
- Relevant audit events are recorded.
- Documentation is updated.

The platform is a human-supervised disaster coordination system, not an autonomous emergency response system.