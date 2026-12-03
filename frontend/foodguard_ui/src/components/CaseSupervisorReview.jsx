import { useEffect, useState } from "react";
import { apiGet, apiSend } from "../api.js";
import { CURRENT_USER } from "../constants.js";
import PersonInput from "./PersonInput.jsx";
import ChecklistEditor from "./ChecklistEditor.jsx";

export default function CaseSupervisorReview({ caseItem, onClose, onReviewed }) {
  const [review, setReview] = useState(null);
  const [reviewNotes, setReviewNotes] = useState("");
  const [reviewer, setReviewer] = useState(CURRENT_USER);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    apiGet(`/cases/${encodeURIComponent(caseItem.id)}/supervisor-review`)
      .then((result) => active && setReview(result))
      .catch((requestError) => active && setError(requestError.message))
      .finally(() => active && setLoading(false));
    return () => {
      active = false;
    };
  }, [caseItem.id]);

  async function submitReview(decision) {
    setSaving(true);
    setError("");
    const reviewedBy = reviewer.trim();
    if (!reviewedBy) {
      setError("Enter who is recording this review.");
      setSaving(false);
      return;
    }
    try {
      await apiSend(
        `/cases/${encodeURIComponent(caseItem.id)}/supervisor-review`,
        "POST",
        {
          reviewed_by: reviewedBy,
          review_notes: reviewNotes.trim(),
          decision,
        },
      );
      onReviewed(decision);
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setSaving(false);
    }
  }

  function handleReview(event, decision) {
    event.preventDefault();
    submitReview(decision);
  }

  return (
    <div className="dialog-backdrop">
      <section
        className="case-dialog visit-dialog"
        role="dialog"
        aria-modal="true"
        aria-labelledby="supervisor-review-heading"
      >
        <div className="visit-dialog-header">
          <div>
            <h2 id="supervisor-review-heading">Supervisor review</h2>
            <p>
              {caseItem.establishment} · Case {caseItem.id}
            </p>
          </div>
          <button className="history-toggle" type="button" onClick={onClose}>
            Cancel
          </button>
        </div>
        <p className="history-note">
          Review the most recent visit and either approve case closure or
          request follow-up work. Decisions are recorded before Kafka applies
          the next case state.
        </p>
        {error && (
          <p className="error" role="alert">
            {error}
          </p>
        )}
        {loading ? (
          <p className="history-message">Loading visit evidence…</p>
        ) : (
          review && (
            <>
              <div className="visit-detail-heading">
                <div>
                  <strong>
                    {review.visit.visit_type} visit · {review.visit.visit_date}
                  </strong>
                  <span className="secondary">
                    Submitted {review.visit.submitted_at}
                  </span>
                </div>
              </div>
              <ChecklistEditor
                checklist={review.visit.checklist}
                setChecklist={() => {}}
                readOnly
                showOutcome
                verificationInspector={caseItem.inspector || ""}
              />
              <p className="closure-observations">
                <strong>Visit observations</strong>
                <span>{review.visit.observations || "None recorded."}</span>
              </p>
              <form
                className="closure-review-form"
                onSubmit={(event) => handleReview(event, "approve")}
              >
                <PersonInput
                  label="Reviewed by"
                  value={reviewer}
                  onChange={setReviewer}
                  placeholder="Type a supervisor's name"
                  autoFocus
                />
                <label>
                  Review notes
                  <textarea
                    required
                    maxLength="2000"
                    value={reviewNotes}
                    onChange={(event) => setReviewNotes(event.target.value)}
                    placeholder="Summarize your review and next steps"
                  />
                </label>
                <div className="case-form-actions visit-actions">
                  <button
                    className="history-toggle"
                    type="button"
                    onClick={(event) => handleReview(event, "request_followup")}
                    disabled={saving || !reviewNotes.trim()}
                  >
                    {saving ? "Saving…" : "Request follow-up"}
                  </button>
                  <button
                    className="primary-action"
                    type="submit"
                    disabled={saving || !reviewNotes.trim()}
                  >
                    {saving ? "Saving…" : "Approve closure"}
                  </button>
                </div>
              </form>
            </>
          )
        )}
      </section>
    </div>
  );
}
