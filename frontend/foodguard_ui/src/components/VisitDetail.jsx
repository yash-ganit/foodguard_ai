import { useState } from "react";
import { apiSend } from "../api.js";
import ChecklistEditor from "./ChecklistEditor.jsx";

export default function VisitDetail({
  caseItem,
  visit,
  setVisit,
  setVisits,
  onChanged,
}) {
  const [checklist, setChecklist] = useState(visit.checklist);
  const [observations, setObservations] = useState(visit.observations);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  async function startWork() {
    setSaving(true);
    setError("");
    try {
      const started = await apiSend(
        `/visits/${encodeURIComponent(visit.visit_id)}/start`,
        "POST",
        {},
      );
      setVisit(started);
      setChecklist(started.checklist);
      setVisits((current) =>
        current.map((item) =>
          item.visit_id === started.visit_id ? { ...item, ...started } : item,
        ),
      );
      // Starting work on an assigned/awaiting-followup case moves it to
      // IN_PROGRESS once the workflow consumer applies the event; show
      // that expected state immediately rather than waiting for it.
      onChanged("IN_PROGRESS");
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setSaving(false);
    }
  }

  async function saveVisit(submit) {
    setSaving(true);
    setError("");
    try {
      const saved = await apiSend(
        `/visits/${encodeURIComponent(visit.visit_id)}${submit ? "/submit" : ""}`,
        submit ? "POST" : "PUT",
        { observations, checklist },
      );
      setVisit(saved);
      setChecklist(saved.checklist);
      setObservations(saved.observations);
      setVisits((current) =>
        current.map((item) =>
          item.visit_id === saved.visit_id ? { ...item, ...saved } : item,
        ),
      );
      if (submit) {
        // Mirrors the workflow consumer's own rule (workflow.py): a
        // submitted visit moves the case to UNDER_REVIEW only when every
        // item is Completed and verified by the assigned inspector;
        // otherwise it moves to AWAITING_FOLLOWUP.
        const allCompletedAndVerified = saved.checklist.every(
          (item) => item.status === "Completed" && item.verified_by,
        );
        onChanged(
          allCompletedAndVerified ? "UNDER_REVIEW" : "AWAITING_FOLLOWUP",
        );
      } else {
        onChanged();
      }
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setSaving(false);
    }
  }

  const readOnly = visit.status === "Submitted";
  const hasUnapprovedSuggestions = checklist.some(
    (item) => item.suggested_by_ai && !item.inspector_verified,
  );

  return (
    <section aria-label="Visit checklist">
      <div className="visit-detail-heading">
        <div>
          <strong>
            {visit.visit_type} visit · {visit.visit_date}
          </strong>
          <span className="secondary">Status: {visit.status}</span>
        </div>
        <button
          className="history-toggle"
          type="button"
          onClick={() => setVisit(null)}
        >
          All visits
        </button>
      </div>
      <p className="history-note">
        Checklist recommendations are reviewed before the visit is
        scheduled. Record the visit outcome for each item below.
      </p>
      <ChecklistEditor
        checklist={checklist}
        setChecklist={setChecklist}
        readOnly={readOnly}
        showOutcome
        verificationInspector={caseItem.inspector || ""}
      />

      <label className="visit-observations">
        Visit observations
        <textarea
          maxLength="5000"
          readOnly={readOnly}
          value={observations}
          onChange={(event) => setObservations(event.target.value)}
        />
      </label>

      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}

      {!readOnly && (
        <div className="case-form-actions visit-actions">
          <button
            className="history-toggle"
            type="button"
            disabled={saving || checklist.length === 0}
            onClick={() => saveVisit(false)}
          >
            Save draft
          </button>
          <button
            className="primary-action"
            type="button"
            disabled={
              saving ||
              checklist.length === 0 ||
              hasUnapprovedSuggestions ||
              visit.status !== "In Progress"
            }
            onClick={() => saveVisit(true)}
          >
            {saving ? "Saving…" : "Submit visit"}
          </button>
          {visit.status === "Draft" && (
            <button
              className="primary-action"
              type="button"
              disabled={saving}
              onClick={startWork}
            >
              {saving ? "Starting…" : "Start work"}
            </button>
          )}
        </div>
      )}
    </section>
  );
}
