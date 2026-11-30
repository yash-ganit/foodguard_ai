# FoodSafe — React frontend starter

A React/Vite operational workflow UI for the Food Inspection Department case-management project. This package is frontend-only; there is currently no FastAPI backend.

## Run locally

```bash
npm install
cp .env.example .env
npm run dev
```

Open the local URL printed by Vite (normally `http://localhost:5173`). The existing screens run with illustrative demo data.

## Included screens

- Operations overview
- Compliance cases and case detail tabs
- Establishment search and historical inspection context
- Corrective-action checklist
- Inspector workspace and visit capture
- Analytics placeholder
- Users & roles and application settings

## Project rules reflected in the UI and proposed API

- Internal roles only: Food Safety Inspector, Inspection Supervisor, Department Administrator.
- Restaurant owners do not have login accounts.
- A surprise inspection is a visit type within an existing case.
- Checklist statuses: Completed, Partially Completed, Not Completed, Not Verified.
- Partial completion requires an observation.
- AI outputs are advisory drafts and require human review/approval.
- Historical failed inspections do not automatically mean a violation is currently unresolved.
- Submit visit outcomes as one consolidated business event; do not publish Kafka events for individual checklist edits.

## Backend integration status

**Not connected.** The API facade and a proposed API contract are included to help you build FastAPI consistently. The screens in `src/main.jsx` still use local UI state and demo fixtures; they have not yet been wired end-to-end to the adapter. See:

- `docs/api_contract.md` — proposed routes, payload examples, ownership boundaries, and backend business rules.
- `src/api/README.md` — how to use the API facade and switch data mode.
- `.env.example` — local environment configuration.

Do not treat the proposed endpoints or sample values as live data or an implemented backend contract. Agree on the contract before implementing the corresponding FastAPI routes.

## Data ownership recommendation

- Databricks Gold: historical inspections, violations, establishment history, and analytical features (read-only to the app).
- Lakebase PostgreSQL: operational cases, assignments, approved checklist versions, visits, outcomes, and audit records.
- FastAPI: orchestrates reads/writes across these sources. React talks only to FastAPI.
- Avoid copying the historical inspection dataset into Lakebase. Store source IDs in operational records and fetch historical detail from Gold when needed.

## Design tokens

- Primary: `#176B55`; deep sidebar: `#102B27`; background: `#F5F7F6`.
- Surface: `#FFFFFF`; main text: `#182B28`; muted: `#73817E`.
- Fonts: DM Sans + Manrope.
