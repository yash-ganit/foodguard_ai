# FoodGuard API

All `/api/*` requests require an `X-API-Key` header. The key is read from the
`FOODGUARD_API_KEY` environment variable and defaults to `foodguard-demo`.
`POST /api/auth/login` validates a key (`{"api_key": "..."}` → 200 or 401)
and `GET /api/auth/whoami` reports whether a key is configured. `/health` and
the login endpoint are exempt from the header check.

The FastAPI application reads operational case fields from Lakebase PostgreSQL
and establishment and inspection history from the Gold Delta tables
`foodguard_ai.gold.dim_establishment` and `foodguard_ai.gold.fact_inspection`.

`GET /api/dashboard` combines active Lakebase cases with their related Gold
inspection and establishment details. Cases are linked to Gold inspections by
`inspection_id`.

`GET /api/establishments/search?q=...` searches Gold establishment names,
addresses, license numbers, and IDs. It returns up to 25 matches by default;
`limit` (maximum 100) and `offset` support pagination. Search terms must contain
at least two characters. `GET /api/establishments/{establishment_key}/inspections`
returns the establishment's Gold inspection history and any linked Lakebase
case. The UI can request
`POST /api/inspections/{inspection_id}/summary-jobs` to summarize that
inspection's cited violations with the local Qwen3 model asynchronously: it
returns `202` with a running job, and
`GET /api/inspections/{inspection_id}/summary-jobs` reports
`running`, `done`, or `error`. A done job carries a result with a summary,
suggested checklist items, and a `source` of `ai` or `fallback`. When the
model is unavailable or times out, the job completes with rule-based
suggestions derived from the citations, marked `source: fallback`, so the UI
never blocks. Results are cached per inspection; a repeated POST returns the
completed job. Summaries are advisory and do not change the historical
inspection or case.

`GET /api/establishments/{establishment_key}/checklist-suggestions` generates
advisory suggestions using all Gold inspection citations and available Lakebase
case, checklist, and visit history for that establishment. Both new-case
creation and `GET /api/cases/{case_id}/checklist-suggestions` use this same
establishment-level context. Previous generated and approved checklists are
included to help avoid duplicate work.

The UI offers one create-case action per establishment. It links the case to
the most recent Gold inspection that does not already have a linked case, while
using the full establishment history to prepare the checklist. `POST /api/cases`
saves the reviewed checklist with the case; send an `inspection_id`, `due_date`,
and one to 50 checklist items. `inspector` is optional. Every
AI-suggested item must be reviewed and approved before case creation. The API
generates the case ID in state `OPEN`; assigning an inspector emits a separate
assignment event and the workflow consumer advances it to `ASSIGNED`. An
inspection can have only one case.

`PATCH /api/cases/{case_id}/assignment` updates the inspector and due date for
an existing case. Both endpoints use the existing Lakebase
`public.inspection_cases` table; inspector names are free text because this PoC
does not yet have an inspector directory. A case may be created without an
assignee and assigned later.

`GET /api/cases/{case_id}/checklist` loads the case's current plan, and
`PUT /api/cases/{case_id}/checklist` saves edits. Use
`GET /api/cases/{case_id}/checklist-suggestions` to generate fresh suggestions
for a follow-up plan. Suggestions use Qwen3 0.6B and are grounded against
retrieved pages from the Chicago and FDA food-safety PDFs. They are advisory;
review and approve included AI suggestions before saving the plan.

`POST /api/cases/{case_id}/visits` schedules a scheduled or surprise visit and
copies the approved case checklist into a visit-specific snapshot. A case must
have a non-empty checklist and cannot have another active visit. Use
`GET /api/cases/{case_id}/visits` to list visits and
`GET /api/visits/{visit_id}` to load a visit. `POST /api/visits/{visit_id}/start`
starts work for an assigned inspector. Inspectors can edit visit-specific
checklist items and observations, save a draft with `PUT /api/visits/{visit_id}`,
and submit with `POST /api/visits/{visit_id}/submit`. Checklist items use
`Completed`, `Partially Completed`, `Not Completed`, or `Not Verified`;
every submitted item requires an inspector observation. On submission,
Lakebase records the assigned inspector and server timestamp as verifier for
each item. The workflow consumer requires all items to be completed and
verified by that inspector before the case can enter review.
Submitted visits cannot be edited.

Visit submission writes one event to the Lakebase outbox without changing the
case state. The workflow consumer validates the event against the persisted
case, active/latest visit, and checklist outcomes, then advances the case to
`AWAITING_FOLLOWUP` if any item is incomplete or unverified, or `UNDER_REVIEW`
if all items are completed and verified. Follow-up visits are scheduled by a
supervisor after editing the case checklist and reviewing AI suggestions.

`GET /api/cases/{case_id}/supervisor-review` returns the latest eligible visit.
`POST /api/cases/{case_id}/supervisor-review` records a reviewer, notes, and a
decision of `approve` or `request_followup` in Lakebase and writes a Kafka input
event in the same transaction. The workflow consumer revalidates the review;
only an approved decision advances the case to `CLOSED`, while a request for
more work advances it to `AWAITING_FOLLOWUP`. Reviewer names are free text
because authentication is not part of this PoC.

The case states are `OPEN`, `ASSIGNED`, `IN_PROGRESS`, `AWAITING_FOLLOWUP`,
`UNDER_REVIEW`, and `CLOSED`. Kafka input events are validated against Lakebase
and routed to `foodguard.state.open`, `foodguard.state.assigned`,
`foodguard.state.in_progress`, `foodguard.state.awaiting_followup`,
`foodguard.state.under_review`, or `foodguard.state.closed`; stale or mismatched
events go to `foodguard.workflow.rejected`. Workflow decisions and routed
output events use the transactional outbox.
Checklists have a one-to-50 item limit; FastAPI enforces review of AI
recommendations before a case plan is saved or a visit is submitted. Editing an
AI finding or action clears its approval and requires another review.

On startup, the API creates or migrates the case, checklist, visit, review,
outbox, and consumer event tables in Lakebase. Case plans and visit outcomes
are stored in Lakebase, separate from historical Gold inspection data.

The visit tables are `public.inspection_visits` (case, visit type/date, draft
or submitted status, observations, and timestamps) and
`public.visit_checklist_items` (finding, corrective action, checklist status,
observations, AI-suggestion marker, verifier, verification timestamp, and
display order).
Supervisor decisions are audited in `public.supervisor_reviews`. The editable case plan
is stored in `public.case_checklist_items` and copied to each visit so later
plan changes do not alter submitted or scheduled visit records.

Configure the local Databricks profile and copy `.env.example` to `.env`. For a
local API process, start the optional model with
`docker compose --profile ai up -d`; it serves Ollama at
`http://localhost:11434` and downloads Qwen3 on first start. Build the Lakebase
knowledge index before generating checklist recommendations:

```bash
python -m pip install torch --index-url https://download.pytorch.org/whl/cpu
python -m pip install -r backend/foodguard_apis/requirements.txt
PYTHONPATH=.:backend/foodguard_apis python -m ai.rag.build_index
```

The index script uses `all-MiniLM-L6-v2` because Qwen3 0.6B does not support
embeddings. Then run the API from the repository root:

```bash
cp backend/foodguard_apis/.env.example backend/foodguard_apis/.env
python -m pip install -r backend/foodguard_apis/requirements.txt
PYTHONPATH=.:backend/foodguard_apis uvicorn app:app --app-dir backend/foodguard_apis --reload
```

Gold lookups use the latest inspection by date. `backend/tests/test_connection_live.py`
is an opt-in live check (set `RUN_CONNECTION_TESTS=1` with real credentials).

## Module layout

- `app.py` — composition root: middleware (API key auth, request logging),
  lifespan, CORS, router registration.
- `routers/` — HTTP endpoints by area (`auth`, `dashboard`, `establishments`,
  `cases`, `visits`, `ai_jobs`).
- `schemas.py` — all Pydantic request/response models.
- `repositories/` — data access by aggregate (`connection`, `cases`,
  `checklists`, `visits`, `reviews`, `establishments`, `dashboard`, `outbox`,
  `workflow`). The package `__init__` re-exports the public API, so
  `from repositories import X` keeps working for the Kafka modules.
- `ai_jobs.py` — background summary jobs with fallback and caching.
- `summarizer.py` — Ollama prompt/response handling.

## Tests

Run the backend and Kafka test suites from the repository root:

```bash
python -m pip install -r requirements-dev.txt
python -m pytest backend/tests kafka/tests
```

`backend/tests/test_outbox_recovery.py` covers the project's core guarantee:
pending outbox events survive broker downtime, are marked delivered only
after Kafka acknowledgement, and the workflow consumer commits offsets only
after validated state transitions. Lint with `ruff check backend/foodguard_apis kafka ai`.

## Docker Compose profiles

The root `compose.yaml` provides profiles for `api`, `ui`, `kafka`, and `ai`.
Start one module with `docker compose --profile <profile> up -d --build`; for
example:

```bash
docker compose --profile api up -d --build api
docker compose --profile ui up -d --build ui
docker compose --profile kafka up -d --build
docker compose --profile ai up -d
```

The `kafka` profile starts the broker, creates topics, and runs the outbox
publisher and workflow consumer. The `ai` profile runs only Qwen3.

For the complete POC, copy `backend/foodguard_apis/.env.example` to
`backend/foodguard_apis/.env` and set the Databricks profile and connection
values. Then run:

```bash
docker compose -f compose.yaml -f compose.full.yaml --profile full up -d --build --wait --wait-timeout 600
```

The API and Kafka workers use the host's Databricks CLI and profile through
read-only mounts. At startup, each container copies the host token cache into
its writable temporary filesystem so the CLI can refresh tokens without
changing the host cache. Install and authenticate the Databricks CLI on the
host first. Set `DATABRICKS_CLI_PATH` if it is not at
`/usr/local/bin/databricks`.

The UI and API stay available during AI inference: the qwen3 container is
capped at 2 GiB and the Kafka broker heap at 512 MiB, so all services run at
the same time within roughly 2.6 GiB of real memory (well under the 5-5.5 GiB
budget on an 8 GiB host).

Stop the full POC with:

```bash
docker compose -f compose.yaml -f compose.full.yaml --profile full down
```

Databricks data-engineering notebooks and scheduled jobs are intentionally not
included in any Compose profile.

## Local Kafka events

The local broker is a single-node Kafka setup for the PoC. Start the `kafka`
profile from the repository root:

```bash
docker compose --profile kafka up -d --build
```

The input topics are `foodguard.case_created`, `foodguard.case_assigned`,
`foodguard.case_work_started`, `foodguard.inspection_visit_submitted`, and
`foodguard.supervisor_reviewed`. State outcomes use
`foodguard.case.{open,assigned,in_progress,awaiting_followup,under_review,closed}`;
invalid transitions are sent to `foodguard.workflow.rejected`. Event schemas
are defined in `kafka/schemas/`. The `kafka_init` service creates the topics.

Case creation, assignment, work start, visit submission, and supervisor
decisions write an event to the Lakebase outbox in the same transaction as the
business change. Draft checklist saves do not publish events. Start the
publisher and workflow consumer in separate terminals from the repository root:

```bash
PYTHONPATH=backend/foodguard_apis python -m kafka.producers.event_publisher
PYTHONPATH=backend/foodguard_apis python -m kafka.consumers.workflow_consumer
```

The publisher marks an outbox row delivered only after Kafka acknowledges it.
If it crashes after Kafka accepts an event but before Lakebase records the
acknowledgement, it republishes the same event ID. The workflow consumer stores
that ID in Lakebase before committing its Kafka offset, then applies each
decision and writes its outcome to the outbox in one transaction, making replay
safe. It subscribes only to input topics, not its own state-output topics.
Scheduling follow-up visits remains a supervisor action in the cases dashboard.
Violation summaries and checklist recommendations are served synchronously by
FastAPI through Ollama. The local broker uses plaintext and is not intended for
deployment.

Run the recovery and transaction tests with:

```bash
python -m pytest kafka/tests
```
