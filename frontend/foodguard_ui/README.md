# FoodGuard UI PoC

A local proof-of-concept dashboard for active inspection follow-ups and historic
establishment inspections.

## Run locally

To run the containerized POC instead, see the Docker Compose profile instructions
in [the backend README](../../backend/foodguard_apis/README.md#docker-compose-profiles).
The UI is available at `http://localhost:5173`. In the full profile, AI
inference automatically switches between Qwen3 and Kafka to stay within the
configured memory budget.

Start the API from the repository root:

```bash
python -m pip install -r backend/foodguard_apis/requirements.txt
uvicorn app:app --app-dir backend/foodguard_apis --reload
```

In another terminal, start the UI:

```bash
cd frontend/foodguard_ui
npm install
npm run dev
```

The inspection follow-ups view reads case and summary data from FastAPI. Cases
come from Lakebase and are linked to individual inspections in Databricks Gold.
The Supervisor review tab lists cases with submitted, complete visits. Open a
case there to review visit observations and checklist evidence, then approve
closure or request follow-up. In this unauthenticated PoC, the current user is
treated as the supervisor; new cases are assigned to that user for inspector
steps. The dashboard refreshes case states automatically while the Kafka
workflow consumer processes events.
The Establishment history view searches the Gold layer and displays each
establishment's inspection history. It offers one create-case action per
establishment, linked to the most recent inspection without a case. Checklist
suggestions use all Gold inspections and available FoodGuard case, checklist,
and visit history for that establishment. Inspector assignment is optional.
Use Assign in the inspection follow-ups table to assign or change the inspector
and due date.
Use Summarize on an inspection to request a historical violation summary from
FastAPI and the optional local Qwen3 model container.
Open Visits on a case to start a scheduled or surprise follow-up. Checklist
recommendations in both views use the same establishment-wide historic
inspection and case-management context, local Qwen3 model, and indexed Chicago
and FDA food-safety PDFs. They are advisory; edit or remove recommendations
and add checklist items as needed. If no suggestions are returned, the dialog
explains this and allows checklist items to be added manually.
Checklists have a 50-item PoC soft limit. Mark AI recommendations as
inspector-reviewed before submission. Every submitted checklist item requires
an inspector observation. Submitted visit records are read-only.
