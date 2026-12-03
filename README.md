# FoodGuard

FoodGuard is a proof of concept for managing follow-up work after a food
inspection. It connects historic Chicago inspection data to editable
corrective-action cases, inspector visits, and supervisor-reviewed closure.

## Project workflow

1. A supervisor searches an establishment and reviews its historic inspections
   from Databricks Gold. A failed historic inspection is not automatically
   treated as an unresolved current violation.
2. The supervisor creates a case from the establishment history. The case is
   linked to the most recent Gold inspection without an existing case, while
   checklist suggestions use all Gold inspections and available Lakebase case,
   checklist, and visit history for the establishment. FastAPI can summarize
   violations and suggest actions using the local Qwen3 model and indexed
   Chicago and FDA food-safety documents. The supervisor reviews the checklist
   before saving it. Inspector assignment is optional.
3. An inspector can be assigned later. A supervisor schedules a visit, which
   receives a snapshot of the approved case checklist.
4. The inspector records a result and observation for each checklist item,
   then submits the visit. Lakebase records the assigned inspector and server
   time as verifier and verification time.
5. FastAPI stores the submitted visit and an event in Lakebase PostgreSQL in
   one transaction. The outbox publisher sends pending events to Kafka and
   marks them delivered only after Kafka acknowledges them.
6. The workflow consumer validates each event against Lakebase before changing
   case state. Incomplete actions move the case to `AWAITING_FOLLOWUP`;
   completed and verified actions move it to `UNDER_REVIEW`.
7. A supervisor reviews the visit. Approval closes the case; a request for
   further work returns it to `AWAITING_FOLLOWUP`. Follow-up visits are
   scheduled by a supervisor, not automatically by Kafka.

The case states are `OPEN`, `ASSIGNED`, `IN_PROGRESS`,
`AWAITING_FOLLOWUP`, `UNDER_REVIEW`, and `CLOSED`.

```mermaid
stateDiagram-v2
    [*] --> OPEN: case created (supervisor)
    OPEN --> ASSIGNED: inspector assigned
    ASSIGNED --> IN_PROGRESS: inspector starts visit
    IN_PROGRESS --> UNDER_REVIEW: all items completed and verified
    IN_PROGRESS --> AWAITING_FOLLOWUP: any item incomplete or unverified
    AWAITING_FOLLOWUP --> IN_PROGRESS: follow-up visit started
    UNDER_REVIEW --> CLOSED: supervisor approves
    UNDER_REVIEW --> AWAITING_FOLLOWUP: supervisor requests more work
    CLOSED --> [*]
```

## Component responsibilities

| Component | Responsibility |
| --- | --- |
| React UI | Establishment search, case and checklist editing, visit outcomes, and supervisor review |
| FastAPI | Reads historic Gold data, serves the UI, and manages cases and visits |
| Lakebase PostgreSQL | Source of truth for cases, assignments, checklists, visits, reviews, and the transactional outbox |
| Databricks Gold | Historic Chicago inspection and violation data |
| Kafka | Carries business events and validated case-state outcomes |
| Outbox publisher | Relays committed Lakebase events to Kafka, including after broker downtime |
| Workflow consumer | Validates input events against Lakebase and routes valid state changes |
| Ollama/Qwen3 | Optional, advisory summaries and checklist suggestions through FastAPI background jobs with a rule-based fallback |
| Databricks notebooks | Ingest and transform historic inspection data; run on a Databricks schedule, not in Compose |

There is one Kafka consumer in the PoC: the workflow consumer. There is no
notification consumer or separate AI consumer. AI recommendations are handled
by FastAPI. The outbox publisher is still required: case and visit operations
commit their events to Lakebase before Kafka delivery, so events remain pending
if Kafka is unavailable.

## Start and stop the full project

Configure Databricks CLI authentication and copy
`backend/foodguard_apis/.env.example` to
`backend/foodguard_apis/.env`, then set the required connection values. See the
[API setup guide](backend/foodguard_apis/README.md) for environment and
knowledge-index details.

```bash
docker compose -f compose.yaml -f compose.full.yaml --profile full up -d --build --wait --wait-timeout 600 --remove-orphans
```

The UI is at `http://localhost:5173` and the API is at
`http://localhost:8000`. The UI asks for the API key on first load; it is
`foodguard-demo` unless `FOODGUARD_API_KEY` is set. The first Qwen3 start
downloads its model; checklist recommendations also require the food-safety
knowledge index in Lakebase.

All services run at the same time, including during AI inference. Memory
limits keep the whole stack within roughly 2.6 GiB of real usage on an 8 GiB
host (qwen3 capped at 2 GiB, Kafka heap at 512 MiB, API 768 MiB, UI 128 MiB,
workers 256/192 MiB).

Stop the project and remove its containers and network:

```bash
docker compose -f compose.yaml -f compose.full.yaml --profile full down --remove-orphans
```

This frees the project containers while preserving named volumes, including
the downloaded Qwen3 model. Run this command from the repository root.

Application logs are written to container stdout/stderr only; FoodGuard does
not create or persist log files. Follow all service logs with:

```bash
docker compose -f compose.yaml -f compose.full.yaml --profile full logs -f --tail=100
```

Pass a service name (for example, `api` or `workflow_consumer`) to follow only
that container. Python services default to `DEBUG` in the development
environment; set `APP_ENV=production` to default to `INFO`, or override either
environment's level with `LOG_LEVEL`.

## Further reading

- [Domain rules and PoC boundaries](docs/project_context.md)
- [API setup, endpoints, and Compose profiles](backend/foodguard_apis/README.md)
- [Frontend usage](frontend/foodguard_ui/README.md)
- [Knowledge indexing](ai/rag/README.md)

## Data engineering

Run the notebooks under `data_engineering/foodguard_ingestion/` in Databricks
to ingest Chicago inspection records and build the Bronze, Silver, and Gold
layers. Schedule those jobs in Databricks; they are intentionally not started
by Docker Compose.

## Proof-of-concept boundaries

The application has a demo API key (`foodguard-demo` by default) but no
real user accounts, roles, or inspector directory. Inspector and supervisor
names are supplied as text. AI output is advisory; humans approve checklist
content and case closure. The local Kafka broker uses plaintext; a production
deployment would use SASL/SSL listeners.

## Tests and CI

GitHub Actions runs lint (ruff), the backend and Kafka test suites
(`python -m pytest backend/tests kafka/tests`), and the frontend build on
every push and pull request. Locally:

```bash
python -m pip install -r requirements-dev.txt
python -m pytest backend/tests kafka/tests
ruff check backend/foodguard_apis kafka ai
cd frontend/foodguard_ui && npm run build
```

