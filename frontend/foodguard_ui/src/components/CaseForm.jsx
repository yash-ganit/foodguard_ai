import { useEffect, useState } from "react";
import { apiGet, apiSend } from "../api.js";
import {
  CURRENT_USER,
  MAX_CHECKLIST_ITEMS,
  emptyEstablishmentSuggestionMessage,
} from "../constants.js";
import PersonInput from "./PersonInput.jsx";
import ChecklistEditor from "./ChecklistEditor.jsx";

export default function CaseForm({
  mode,
  inspection,
  establishment,
  existingCase,
  initialChecklist,
  onClose,
  onSaved,
}) {
  const creating = mode === "create";
  const suggestionsPath =
    creating && establishment
      ? `/establishments/${encodeURIComponent(establishment.establishment_key)}/checklist-suggestions`
      : null;
  const [dueDate, setDueDate] = useState(existingCase?.due_date || "");
  const [inspector, setInspector] = useState(existingCase?.inspector || CURRENT_USER);
  const [checklist, setChecklist] = useState(initialChecklist || []);
  const [saving, setSaving] = useState(false);
  const [suggesting, setSuggesting] = useState(false);
  const [suggestionSource, setSuggestionSource] = useState(null);
  const [error, setError] = useState("");
  const [suggestionMessage, setSuggestionMessage] = useState("");
  const seededFromSummary = Boolean(
    creating && initialChecklist && initialChecklist.length,
  );

  useEffect(() => {
    if (!suggestionsPath || seededFromSummary) return undefined;
    let active = true;
    setSuggesting(true);
    setError("");
    setSuggestionMessage("");
    setSuggestionSource(null);
    apiGet(suggestionsPath)
      .then((result) => {
        if (!active) return;
        if (result.checklist.length) {
          setChecklist(result.checklist);
          setSuggestionSource(result.source);
        } else {
          setSuggestionMessage(
            emptyEstablishmentSuggestionMessage(establishment),
          );
        }
      })
      .catch((requestError) => {
        if (!active) return;
        setError(requestError.message);
      })
      .finally(() => active && setSuggesting(false));
    return () => {
      active = false;
    };
  }, [suggestionsPath, establishment?.inspection_count, seededFromSummary]);

  async function generateSuggestions() {
    setSuggesting(true);
    setError("");
    setSuggestionMessage("");
    setSuggestionSource(null);
    try {
      const { checklist: suggestions, source } = await apiGet(suggestionsPath);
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
          emptyEstablishmentSuggestionMessage(establishment),
        );
      }
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setSuggesting(false);
    }
  }

  const hasUnapprovedSuggestions = checklist.some(
    (item) => item.suggested_by_ai && !item.inspector_verified,
  );

  async function submit(event) {
    event.preventDefault();
    setSaving(true);
    setError("");
    const assignedTo = inspector.trim();
    if (!assignedTo) {
      setError("Enter who this case is assigned to.");
      setSaving(false);
      return;
    }

    try {
      if (creating && checklist.length === 0) {
        throw new Error("Add at least one checklist item before creating a case.");
      }
      if (creating && hasUnapprovedSuggestions) {
        throw new Error("Review and approve each AI suggestion before creating the case.");
      }
      const path = creating
        ? "/cases"
        : `/cases/${encodeURIComponent(existingCase.id)}/assignment`;
      const data = creating
        ? {
            inspection_id: inspection.inspection_id,
            inspector: assignedTo,
            due_date: dueDate,
            checklist,
          }
        : { inspector: assignedTo, due_date: dueDate };
      onSaved(await apiSend(path, creating ? "POST" : "PATCH", data));
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="dialog-backdrop">
      <section
        className={`case-dialog${creating ? " case-creation-dialog" : ""}`}
        role="dialog"
        aria-modal="true"
        aria-labelledby="case-form-heading"
      >
        <h2 id="case-form-heading">
          {creating ? "Create establishment case" : "Assign case"}
        </h2>
        <p>
          {creating
            ? `${establishment.name} · ${establishment.inspection_count} historic inspections. This case will link to inspection ${inspection.inspection_id}.`
            : `Case ${existingCase.id}`}
        </p>
        <form className="case-form" onSubmit={submit}>
          <PersonInput
            label="Assigned to"
            value={inspector}
            onChange={setInspector}
            placeholder="Type an inspector or supervisor's name"
          />
          <label>
            Due date
            <input
              type="date"
              required
              value={dueDate}
              onChange={(event) => setDueDate(event.target.value)}
            />
          </label>
          {creating && (
            <section aria-label="Case checklist">
              <h3>Establishment checklist</h3>
              <p className="history-note">
                {seededFromSummary
                  ? "Seeded from the AI violation summary for this inspection. Review, edit, or add items, then approve each suggestion before creating the case."
                  : "Suggestions use all Gold inspection history and prior FoodGuard case records. Review, edit, or add items, then approve each suggestion before creating the case."}
              </p>
              <button
                className="history-toggle"
                type="button"
                disabled={suggesting}
                onClick={generateSuggestions}
              >
                {suggesting
                  ? "Generating suggestions…"
                  : "Generate AI suggestions"}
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
                  Approve or remove each AI suggestion to create this case.
                </p>
              )}
            </section>
          )}
          {error && (
            <p className="error" role="alert">
              {error}
            </p>
          )}
          <div className="case-form-actions">
            <button
              className="history-toggle"
              type="button"
              onClick={onClose}
            >
              Cancel
            </button>
            <button
              className="primary-action"
              type="submit"
              disabled={
                saving ||
                (creating &&
                  (suggesting ||
                    checklist.length === 0 ||
                    hasUnapprovedSuggestions))
              }
            >
              {saving
                ? "Saving…"
                : creating
                  ? "Create case"
                  : "Save assignment"}
            </button>
          </div>
        </form>
      </section>
    </div>
  );
}
