# FoodGuard Project Context

The full capstone specification is preserved in
[chicago_food_inspections_problem_statement.docx](./chicago_food_inspections_problem_statement.docx).
Use this summary as the quick reference for project goals and domain rules.

## Problem and Goal

Food safety inspection records are historical and disconnected from the
operational work of creating corrective-action cases, assigning inspectors,
tracking follow-up visits, and closing cases. FoodGuard is an internal,
AI-assisted platform that brings establishment history and those follow-up
workflows together.

The project goal is to demonstrate an end-to-end proof of concept combining
data engineering, a React and FastAPI application, PostgreSQL, event-driven
processing, and advisory AI capabilities using the Chicago Food Inspections
dataset.

## Users and Core Workflow

- **Inspectors** review assigned cases, prepare for visits, record checklist
  outcomes and observations, and submit results.
- **Supervisors** review inspection history, create compliance cases, assign
  inspectors, monitor progress, and decide whether to close or continue a case.
- **Administrators** manage internal users and access in a future authenticated
  version.
- Restaurant owners do not have application accounts; checklists can be
  printed or downloaded for offline use.

The main workflow is: search for an establishment, review its history, create
a case with an approved checklist, assign an inspector now or later, schedule
a visit, and record its outcomes. Cases can remain partially complete after a
visit; supervisors can update the checklist with new suggestions and schedule
another visit. Case closure remains a human decision.

## Data and Business Rules

- Historical Chicago inspection records come from Databricks Gold; operational
  cases and future follow-up records are application data stored in Lakebase
  PostgreSQL.
- A historical failed inspection is not proof of a currently unresolved
  violation. A user must review the history before creating a case.
- Cases link to a specific Gold inspection by `inspection_id`. A surprise visit
  is part of an existing case by default, not a separate case.
- Checklist suggestions are generated at establishment scope using its Gold
  inspection history and available Lakebase case, checklist, and visit history.
  A new case remains linked to the most recent inspection without an existing
  case.
- New visit findings must not overwrite historical inspection findings.
- Checklist states are `Completed`, `Partially Completed`, `Not Completed`, and
  `Not Verified`. Every submitted checklist item requires an inspector
  observation; the assigned inspector and submission time are recorded as
  verifier metadata.
- AI output is advisory; authorized people make final decisions about
  violations, corrective actions, and case closure.
- Each case has an editable checklist plan that must be reviewed before a visit
  is scheduled. Each visit receives a snapshot of that plan, preserving the
  visit's history if the case plan changes later.
- Cases move through `OPEN`, `ASSIGNED`, `IN_PROGRESS`,
  `AWAITING_FOLLOWUP`, `UNDER_REVIEW`, and `CLOSED`. Assignment, work start,
  visit submission, and supervisor decisions are distinct events.
- Every submitted checklist item records its corrective action, result,
  inspector observation, verifier, and verification timestamp. A visit with
  any incomplete corrective action moves to `AWAITING_FOLLOWUP`; all actions
  must be completed and verified by the assigned inspector before the case
  enters `UNDER_REVIEW`.
- The Kafka workflow consumer validates input events against Lakebase, the
  source of truth for case state, visits, checklist outcomes, and supervisor
  decisions. Valid decisions are routed to state-specific topics; stale or
  mismatched events go to a rejected-event topic. A supervisor must approve
  closure or request follow-up. Kafka never schedules a visit automatically.
- Kafka events represent case creation, assignment, work start, visit
  submission, and supervisor review. Individual checklist edits are not events;
  PostgreSQL remains the system of record.

## Current Proof-of-Concept Scope

The current application uses React, FastAPI, Lakebase PostgreSQL for cases, and
Databricks Gold for historic inspection data. Keep changes small and aligned
with this working scope. Case-linked follow-up visits and editable checklist
submissions are now part of the PoC. An optional Ollama container with Qwen3
0.6B summarizes historical violations and recommends follow-up checklist items
through FastAPI. Recommendations use retrieved passages from the Chicago and
FDA food-safety PDFs, embedded with `all-MiniLM-L6-v2` and stored in Lakebase
PostgreSQL with pgvector. AI output is advisory and does not change historical
data. Users review and approve AI recommendations while preparing the case
checklist; the approved plan is saved in Lakebase and copied into each visit.
Visit outcomes are stored separately. Checklists have a 50-item PoC soft
limit. A local Kafka broker, business-event topics, a Lakebase transactional
outbox, and an idempotent workflow consumer are also part of the PoC. The
workflow consumer validates state transitions and routes them via the
transactional outbox; only an approved supervisor decision closes a case.
Notification delivery, authentication and roles, and analytics remain future
capabilities unless a task explicitly asks to implement them.

The full specification describes a broader target architecture and stretch
goals. Do not add those components or production infrastructure just because
they appear in the specification; prioritize a clear, working PoC.