import { useEffect, useState } from "react";
import { apiGet, apiSend } from "../api.js";
import { MAX_CHECKLIST_ITEMS } from "../constants.js";
import ChecklistEditor from "./ChecklistEditor.jsx";

export default function CaseChecklistEditor({ caseItem, onClose, onSaved }) {
  const readOnly = caseItem.status === "CLOSED";
  const [checklist, setChecklist] = useState([]);
  const [loading, setLoading] = useState(true);
  const [suggesting, setSuggesting] = useState(false);
  const [suggestionSource, setSuggestionSource] = useState(null);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [suggestionMessage, setSuggestionMessage] = useState("");

  useEffect(() => {
    let active = true;
    apiGet(`/cases/${encodeURIComponent(caseItem.id)}/checklist`)
      .then((result) => active && setChecklist(result))
      .catch((requestError) => active && setError(requestError.message))
      .finally(() => active && setLoading(false));
    return () => {
      active = false;
    };
  }, [caseItem.id]);

  async function generateFollowupSuggestions() {
    setSuggesting(true);
    setError("");
    setSuggestionMessage("");
    setSuggestionSource(null);
    try {
      const { checklist: suggestions, source } = await apiGet(
        `/cases/${encodeURIComponent(caseItem.id)}/checklist-suggestions`,
      );
      if (suggestions.length > MAX_CHECKLIST_ITEMS) {
        throw new Error(
          `The generated checklist exceeds the ${MAX_CHECKLIST_ITEMS}-item limit.`,
        );
      }
      if (suggestions.length) {
        setChecklist(suggestions);
        setSuggestionSource(source);
      } else {
        setSuggestionMessage(
          "No follow-up suggestions were returned. Your existing checklist is unchanged; add items manually or try again.",
        );
      }
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setSuggesting(false);
    }
  }

  async function saveChecklist(event) {
    event.preventDefault();
    setSaving(true);
    setError("");
    try {
      await apiSend(
        `/cases/${encodeURIComponent(caseItem.id)}/checklist`,
        "PUT",
        { checklist },
      );
      onSaved();
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setSaving(false);
    }
  }

  const hasUnapprovedSuggestions = checklist.some(
    (item) => item.suggested_by_ai && !item.inspector_verified,
  );

  return (
    <div className="dialog-backdrop">
      <section
        className="case-dialog visit-dialog"
        role="dialog"
        aria-modal="true"
        aria-labelledby="case-checklist-heading"
      >
        <div className="visit-dialog-header">
          <div>
            <h2 id="case-checklist-heading">
              {readOnly ? "Case checklist (closed)" : "Case checklist"}
            </h2>
            <p>
              {caseItem.establishment} · Case {caseItem.id}
            </p>
          </div>
          <button className="history-toggle" type="button" onClick={onClose}>
            Close
          </button>
        </div>
        {readOnly ? (
          <p className="history-note">
            This case is closed. The checklist is shown for reference and
            can no longer be edited.
          </p>
        ) : (
          <p className="history-note">
            Update and approve this plan before scheduling the next visit.
            Follow-up suggestions use outstanding findings from submitted visits
            when available.
          </p>
        )}
        {error && (
          <p className="error" role="alert">
            {error}
          </p>
        )}
        {loading ? (
          <p className="history-message">Loading checklist…</p>
        ) : readOnly ? (
          <ChecklistEditor checklist={checklist} setChecklist={() => {}} readOnly />
        ) : (
          <form onSubmit={saveChecklist}>
            <button
              className="history-toggle"
              type="button"
              disabled={suggesting}
              onClick={generateFollowupSuggestions}
            >
              {suggesting
                ? "Generating suggestions…"
                : "Generate follow-up suggestions"}
            </button>
            {suggestionSource === "fallback" && (
              <p className="history-message" role="status">
                <span className="suggestion-label fallback-badge">
                  rule-based fallback
                </span>{" "}
                The AI model or knowledge base was unavailable; these suggestions use a simpler rule-based checklist. Review carefully.
              </p>
            )}
            {suggestionMessage && (
              <p className="history-message" role="status">
                {suggestionMessage}
              </p>
            )}
            <ChecklistEditor
              checklist={checklist}
              setChecklist={setChecklist}
              emptyMessage={suggestionMessage ? "" : undefined}
            />
            {hasUnapprovedSuggestions && (
              <p className="history-message review-required" role="status">
                Review and approve each AI suggestion before saving the
                checklist.
              </p>
            )}
            <div className="case-form-actions visit-actions">
              <button
                className="primary-action"
                type="submit"
                disabled={
                  saving ||
                  suggesting ||
                  checklist.length === 0 ||
                  hasUnapprovedSuggestions
                }
              >
                {saving ? "Saving…" : "Save checklist"}
              </button>
            </div>
          </form>
        )}
      </section>
    </div>
  );
}
