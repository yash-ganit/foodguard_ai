# Project Instructions

FoodGuard is a proof of concept. Keep code simple, direct, and easy for a new
contributor to understand.

- Read `docs/project_context.md` for the business problem, domain rules, and
  current PoC boundaries before changing domain behavior. The full source
  specification is in `docs/chicago_food_inspections_problem_statement.docx`.
- Prefer the smallest clear solution. Keep logic close to where it is used.
- Minimize total code: remove unused fields, endpoints, diagnostics, and
  compatibility layers that the proof of concept no longer needs. Do not use
  code golf; readability and essential behavior come first.
- Avoid unnecessary abstractions, dependencies, configuration, and production
  infrastructure.
- Use underscores in project-owned file and directory names, following the
  existing naming style.
- Preserve essential behavior when refactoring. Simplify proof-of-concept
  notebooks by removing redundant checks and display code, but keep the data
  transformations and checks that protect data correctness.
- Keep responsibilities straightforward: FastAPI serves data, React presents
  it, Lakebase stores cases, and Databricks Gold provides inspection history.
  Cases link to Gold inspections by `inspection_id`.
- Keep names descriptive and control flow obvious. Add comments only for
  non-obvious decisions.
- Keep credentials out of source control. Use local `.env` files and safe
  placeholders in `.env.example`.
- Update the relevant README when behavior or setup changes. Run the smallest
  useful build, syntax check, or API check after changing code.
