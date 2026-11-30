# FoodSafe API contract — proposed frontend/backend agreement

**Status: proposed, not implemented.** The FastAPI backend does not exist yet. These routes and schemas are a starting contract for implementation, not claims about existing endpoints. Agree on identifiers, enums, pagination, and authentication before treating this as version 1.

## Data ownership

- Databricks Gold (read-only from the app): historical inspections, violations, establishment history, and approved analytical/risk features.
- Lakebase PostgreSQL (operational system of record): cases, assignments, approved corrective-action checklist versions, visits, visit outcomes, and audit records.
- FastAPI is the boundary between React and both data stores. React must not connect directly to Databricks or PostgreSQL.
- Do not copy the historical inspection dataset into Lakebase. The API can return a combined response assembled from Gold and operational records when a screen needs both.

## Proposed endpoints

| Capability            | Method and path                                          | Owner / notes                                                                 |
| --------------------- | -------------------------------------------------------- | ----------------------------------------------------------------------------- |
| Search establishments | `GET /api/establishments?search=`                        | Gold-backed read                                                              |
| Establishment profile | `GET /api/establishments/{establishment_id}`             | Gold-backed read                                                              |
| Inspection history    | `GET /api/establishments/{establishment_id}/inspections` | Gold-backed read; support pagination                                          |
| List cases            | `GET /api/cases`                                         | Lakebase; filters and pagination                                              |
| Create case           | `POST /api/cases`                                        | Lakebase; reference a source inspection ID, do not duplicate its full row     |
| Case detail           | `GET /api/cases/{case_id}`                               | Combined operational + historical context                                     |
| Assign inspector      | `PATCH /api/cases/{case_id}/assignment`                  | Lakebase                                                                      |
| Read checklist        | `GET /api/cases/{case_id}/actions`                       | Lakebase approved version                                                     |
| Generate AI draft     | `POST /api/cases/{case_id}/actions/generate`             | Advisory draft only; must not auto-approve or overwrite approved checklist    |
| Approve checklist     | `POST /api/cases/{case_id}/actions/approve`              | Lakebase; human actor and version required                                    |
| Submit visit          | `POST /api/cases/{case_id}/visits`                       | Persist visit + all item outcomes transactionally                             |
| Close case            | `POST /api/cases/{case_id}/close`                        | Validate closure criteria server-side                                         |
| Analytics overview    | `GET /api/analytics/overview`                            | Gold-backed aggregates and/or operational counts; document lineage per metric |

## Suggested request/response shapes

### Create case — `POST /api/cases`

Request:

```json
{
  "establishment_id": "<gold-establishment-id>",
  "source_inspection_id": "<gold-inspection-id>",
  "priority": "high",
  "reason": "Repeated critical temperature-control findings",
  "assigned_inspector_id": "<internal-user-id>",
  "target_follow_up_date": "2026-12-15"
}
```

Response: `201 Created`

```json
{
  "id": "<case-id>",
  "establishment_id": "<gold-establishment-id>",
  "source_inspection_id": "<gold-inspection-id>",
  "status": "draft",
  "priority": "high",
  "assigned_inspector_id": "<internal-user-id>",
  "target_follow_up_date": "2026-12-15",
  "created_at": "2026-11-30T09:00:00Z",
  "version": 1
}
```

### Submit visit — `POST /api/cases/{case_id}/visits`

Request:

```json
{
  "visit_type": "scheduled",
  "visited_at": "2026-12-15T10:30:00Z",
  "inspector_id": "<internal-user-id>",
  "observations": "Observed conditions during the visit.",
  "outcomes": [
    {
      "action_id": "<case-action-id>",
      "status": "partially_completed",
      "observation": "Equipment installed; calibration record still outstanding."
    }
  ]
}
```

Use `visit_type: "surprise"` for an unannounced visit within the existing case. Allowed outcome statuses: `completed`, `partially_completed`, `not_completed`, `not_verified`. Require a non-empty observation for `partially_completed`; consider requiring one for other non-completed outcomes as well. Validate all action IDs belong to the case.

Response: `201 Created` with visit ID, submitted timestamp, inspector, visit type, and persisted outcomes.

## Business rules the API must enforce

1. Restaurant representatives have no application accounts; only authorized internal users use the app.
2. Historical failed findings are context, not proof that a current condition remains unresolved.
3. AI-generated summaries/actions are drafts. An authorized human reviews and approves them.
4. One case is assigned to an inspector; corrective actions are checklist items under that case.
5. A surprise visit is a visit type attached to an existing case, not a separate case.
6. Partial completion requires an observation.
7. Do not publish Kafka messages for every checklist field edit. Commit the visit and all outcomes first, then publish one consolidated `inspection_visit_submitted` event via a transactional outbox. Consumers should be idempotent.
8. Keep audit history for case creation, assignment, checklist generation/review/approval, visit submission, and closure.

## Response conventions to settle before implementation

- Use ISO-8601 timestamps in UTC and date-only `YYYY-MM-DD` for due dates.
- Use stable IDs, not display names, for relationships.
- Choose one pagination convention (for example `items`, `next_cursor`, `has_more`).
- Define error response shape consistently (recommended: `{ "detail": "...", "code": "..." }`).
- Add authentication/authorization before connecting real operational data. The role selector in the demo UI is only a visual preview, not security.
- Add optimistic concurrency (`version` or `If-Match`) for checklist approval and visit submission to avoid overwriting concurrent edits.
