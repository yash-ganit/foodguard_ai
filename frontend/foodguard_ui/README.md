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
The Historic establishments view searches the Gold layer and displays each
establishment's inspection history. Create a case from an inspection with no
existing case and set its due date; inspector assignment is optional. Use
Assign in the inspection follow-ups table to assign or change the inspector and
due date.
Use Summarize on an inspection to request a historical violation summary from
FastAPI and the optional local Qwen3 model container.
Open Visits on a case to start a scheduled or surprise follow-up. Checklist
recommendations use the local Qwen3 model and linked historic citations. They
are grounded with the indexed Chicago and FDA food-safety PDFs. They are
advisory; edit or remove recommendations and add checklist items as needed.
Checklists have a 50-item PoC soft limit. Mark AI recommendations as
inspector-reviewed before submission. Every submitted checklist item requires
an inspector observation. Submitted visit records are read-only.
