import { Fragment, useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import "./styles.css";

const API_BASE_URL = (
  import.meta.env.VITE_API_BASE_URL || "http://localhost:8000/api"
).replace(/\/$/, "");
const ESTABLISHMENTS_PAGE_SIZE = 25;
const CURRENT_USER = "Supervisor";

async function getJson(path) {
  const response = await fetch(`${API_BASE_URL}${path}`);
  const result = await response.json();
  if (!response.ok) {
    throw new Error(
      typeof result.detail === "string"
        ? result.detail
        : `API request failed (${response.status})`,
    );
  }
  return result;
}

async function sendJson(path, method, data) {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    method,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
  });
  const result = await response.json();
  if (!response.ok) {
    throw new Error(
      typeof result.detail === "string"
        ? result.detail
        : `API request failed (${response.status})`,
    );
  }
  return result;
}

function emptyEstablishmentSuggestionMessage(establishment) {
  return `No checklist suggestions were returned from ${establishment.inspection_count} historic inspections or prior case records. Add checklist items manually.`;
}

function CaseForm({
  mode,
  inspection,
  establishment,
  existingCase,
  onClose,
  onSaved,
}) {
  const creating = mode === "create";
  const suggestionsPath =
    creating && establishment
      ? `/establishments/${encodeURIComponent(establishment.establishment_key)}/checklist-suggestions`
      : null;
  const [dueDate, setDueDate] = useState(existingCase?.due_date || "");
  const [checklist, setChecklist] = useState([]);
  const [saving, setSaving] = useState(false);
  const [suggesting, setSuggesting] = useState(false);
  const [error, setError] = useState("");
  const [suggestionMessage, setSuggestionMessage] = useState("");

  useEffect(() => {
    if (!suggestionsPath) return undefined;
    let active = true;
    setSuggesting(true);
    setError("");
    setSuggestionMessage("");
    getJson(suggestionsPath)
      .then((result) => {
        if (!active) return;
        if (result.length) {
          setChecklist(result);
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
  }, [suggestionsPath, establishment?.inspection_count]);

  async function generateSuggestions() {
    setSuggesting(true);
    setError("");
    setSuggestionMessage("");
    try {
      const suggestions = await getJson(suggestionsPath);
      if (suggestions.length > MAX_CHECKLIST_ITEMS) {
        throw new Error(
          `The generated checklist exceeds the ${MAX_CHECKLIST_ITEMS}-item limit.`,
        );
      }
      if (suggestions.length) {
        setChecklist(suggestions);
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
            inspector: CURRENT_USER,
            due_date: dueDate,
            checklist,
          }
        : { inspector: CURRENT_USER, due_date: dueDate };
      onSaved(await sendJson(path, creating ? "POST" : "PATCH", data));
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
          {creating ? "Create establishment case" : "Assign case to supervisor"}
        </h2>
        <p>
          {creating
            ? `${establishment.name} · ${establishment.inspection_count} historic inspections. This case will link to inspection ${inspection.inspection_id}.`
            : `Case ${existingCase.id}`}
        </p>
        <form className="case-form" onSubmit={submit}>
          <label>
            Assigned to
            <input value={CURRENT_USER} readOnly />
          </label>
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
                Suggestions use all Gold inspection history and prior
                FoodGuard case records. Review, edit, or add items, then
                approve each suggestion before creating the case.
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

const CHECKLIST_STATUSES = [
  "Not Verified",
  "Completed",
  "Partially Completed",
  "Not Completed",
];
const MAX_CHECKLIST_ITEMS = 50;

function ChecklistEditor({
  checklist,
  setChecklist,
  readOnly = false,
  showOutcome = false,
  verificationInspector = "",
  emptyMessage = "Generate recommendations or add a checklist item to continue.",
}) {
  function updateItem(index, field, value) {
    setChecklist((current) =>
      current.map((item, itemIndex) =>
        itemIndex === index
          ? {
              ...item,
              [field]: value,
              ...(item.suggested_by_ai &&
              ["finding", "corrective_action"].includes(field)
                ? { inspector_verified: false }
                : {}),
            }
          : item,
      ),
    );
  }

  return (
    <div className="checklist-items">
      {checklist.map((item, index) => (
        <article className="checklist-item" key={index}>
          <div className="checklist-item-heading">
            <strong>
              Item {index + 1}
              {item.suggested_by_ai && (
                <span className="suggestion-label">AI recommendation</span>
              )}
            </strong>
            {!readOnly && (
              <button
                className="text-action"
                type="button"
                onClick={() =>
                  setChecklist((current) =>
                    current.filter((_, itemIndex) => itemIndex !== index),
                  )
                }
              >
                Remove
              </button>
            )}
          </div>
          <label>
            Finding / item
            <textarea
              required
              maxLength="500"
              readOnly={readOnly}
              value={item.finding}
              onChange={(event) =>
                updateItem(index, "finding", event.target.value)
              }
            />
          </label>
          <label>
            Corrective action
            <textarea
              required
              maxLength="1000"
              readOnly={readOnly}
              value={item.corrective_action}
              onChange={(event) =>
                updateItem(index, "corrective_action", event.target.value)
              }
            />
          </label>
          {showOutcome && (
            <>
              <label>
                Checklist status
                <select
                  disabled={readOnly}
                  value={item.status}
                  onChange={(event) =>
                    updateItem(index, "status", event.target.value)
                  }
                >
                  {CHECKLIST_STATUSES.map((status) => (
                    <option key={status}>{status}</option>
                  ))}
                </select>
              </label>
              <label>
                Inspector observation
                <textarea
                  maxLength="2000"
                  readOnly={readOnly}
                  required={!readOnly}
                  value={item.observations}
                  onChange={(event) =>
                    updateItem(index, "observations", event.target.value)
                  }
                  placeholder="Record what you observed for this item"
                />
              </label>
              <label>
                Verified by
                <input
                  readOnly
                  value={item.verified_by || verificationInspector}
                  placeholder="Recorded when the visit is submitted"
                />
              </label>
              <p className="secondary">
                Verified at:{" "}
                {item.verified_at
                  ? new Date(item.verified_at).toLocaleString()
                  : "Recorded when the visit is submitted"}
              </p>
            </>
          )}
          {item.suggested_by_ai && (
            <label className="verification-check">
              <input
                type="checkbox"
                checked={item.inspector_verified}
                disabled={readOnly}
                onChange={(event) =>
                  updateItem(index, "inspector_verified", event.target.checked)
                }
              />
              I reviewed and approve this recommendation
            </label>
          )}
        </article>
      ))}
      {!readOnly && (
        <button
          className="history-toggle add-checklist-item"
          type="button"
          disabled={checklist.length >= MAX_CHECKLIST_ITEMS}
          onClick={() =>
            setChecklist((current) => [
              ...current,
              {
                finding: "",
                corrective_action: "",
                status: "Not Verified",
                observations: "",
                suggested_by_ai: false,
                inspector_verified: false,
              },
            ])
          }
        >
          Add checklist item
        </button>
      )}
      {checklist.length === 0 && emptyMessage && (
        <p className="history-message" role="status">
          {emptyMessage}
        </p>
      )}
    </div>
  );
}

function CaseChecklistEditor({ caseItem, onClose, onSaved }) {
  const [checklist, setChecklist] = useState([]);
  const [loading, setLoading] = useState(true);
  const [suggesting, setSuggesting] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [suggestionMessage, setSuggestionMessage] = useState("");

  useEffect(() => {
    let active = true;
    getJson(`/cases/${encodeURIComponent(caseItem.id)}/checklist`)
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
    try {
      const suggestions = await getJson(
        `/cases/${encodeURIComponent(caseItem.id)}/checklist-suggestions`,
      );
      if (suggestions.length > MAX_CHECKLIST_ITEMS) {
        throw new Error(
          `The generated checklist exceeds the ${MAX_CHECKLIST_ITEMS}-item limit.`,
        );
      }
      if (suggestions.length) {
        setChecklist(suggestions);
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
      await sendJson(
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
            <h2 id="case-checklist-heading">Case checklist</h2>
            <p>
              {caseItem.establishment} · Case {caseItem.id}
            </p>
          </div>
          <button className="history-toggle" type="button" onClick={onClose}>
            Close
          </button>
        </div>
        <p className="history-note">
          Update and approve this plan before scheduling the next visit.
          Follow-up suggestions use outstanding findings from submitted visits
          when available.
        </p>
        {error && (
          <p className="error" role="alert">
            {error}
          </p>
        )}
        {loading ? (
          <p className="history-message">Loading checklist…</p>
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

function CaseSupervisorReview({ caseItem, onClose, onReviewed }) {
  const [review, setReview] = useState(null);
  const [reviewNotes, setReviewNotes] = useState("");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    getJson(`/cases/${encodeURIComponent(caseItem.id)}/supervisor-review`)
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
    try {
      await sendJson(
        `/cases/${encodeURIComponent(caseItem.id)}/supervisor-review`,
        "POST",
        {
          reviewed_by: CURRENT_USER,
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
                <label>
                  Supervisor
                  <input autoFocus value={CURRENT_USER} readOnly />
                </label>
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

function VisitManager({ caseItem, onClose, onChanged }) {
  const [visits, setVisits] = useState([]);
  const [visit, setVisit] = useState(null);
  const [visitType, setVisitType] = useState("Scheduled");
  const [visitDate, setVisitDate] = useState(() => {
    const today = new Date();
    return [
      today.getFullYear(),
      String(today.getMonth() + 1).padStart(2, "0"),
      String(today.getDate()).padStart(2, "0"),
    ].join("-");
  });
  const [checklist, setChecklist] = useState([]);
  const [observations, setObservations] = useState("");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    getJson(`/cases/${encodeURIComponent(caseItem.id)}/visits`)
      .then((result) => active && setVisits(result))
      .catch((requestError) => active && setError(requestError.message))
      .finally(() => active && setLoading(false));
    return () => {
      active = false;
    };
  }, [caseItem.id]);

  async function startVisit(event) {
    event.preventDefault();
    setSaving(true);
    setError("");
    try {
      const created = await sendJson(
        `/cases/${encodeURIComponent(caseItem.id)}/visits`,
        "POST",
        { visit_type: visitType, visit_date: visitDate },
      );
      setVisit(created);
      setChecklist(created.checklist);
      setObservations("");
      setVisits((current) => [created, ...current]);
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setSaving(false);
    }
  }

  async function openVisit(visitId) {
    setError("");
    try {
      const result = await getJson(`/visits/${encodeURIComponent(visitId)}`);
      setVisit(result);
      setChecklist(result.checklist);
      setObservations(result.observations);
    } catch (requestError) {
      setError(requestError.message);
    }
  }

  async function startWork() {
    setSaving(true);
    setError("");
    try {
      const started = await sendJson(
        `/visits/${encodeURIComponent(visit.visit_id)}/start`,
        "POST",
        {},
      );
      setVisit(started);
      setVisits((current) =>
        current.map((item) =>
          item.visit_id === started.visit_id ? { ...item, ...started } : item,
        ),
      );
      onChanged();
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
      const saved = await sendJson(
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
      onChanged();
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setSaving(false);
    }
  }

  const readOnly = visit?.status === "Submitted";
  const hasUnapprovedSuggestions = checklist.some(
    (item) => item.suggested_by_ai && !item.inspector_verified,
  );

  return (
    <div className="dialog-backdrop">
      <section
        className="case-dialog visit-dialog"
        role="dialog"
        aria-modal="true"
        aria-labelledby="visits-heading"
      >
        <div className="visit-dialog-header">
          <div>
            <h2 id="visits-heading">Inspection visits</h2>
            <p>
              {caseItem.establishment} · Case {caseItem.id}
            </p>
          </div>
          <button className="history-toggle" type="button" onClick={onClose}>
            Close
          </button>
        </div>

        {error && (
          <p className="error" role="alert">
            {error}
          </p>
        )}

        {visit ? (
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

            {!readOnly && (
              <>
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
              </>
            )}
          </section>
        ) : (
          <>
            <form className="new-visit-form" onSubmit={startVisit}>
              <label>
                Visit type
                <select
                  value={visitType}
                  onChange={(event) => setVisitType(event.target.value)}
                >
                  <option>Scheduled</option>
                  <option>Surprise</option>
                </select>
              </label>
              <label>
                Visit date
                <input
                  type="date"
                  required
                  value={visitDate}
                  onChange={(event) => setVisitDate(event.target.value)}
                />
              </label>
              <button className="primary-action" type="submit" disabled={saving}>
                {saving ? "Scheduling…" : "Schedule visit"}
              </button>
            </form>

            <h3>Previous visits</h3>
            {loading ? (
              <p className="history-message">Loading visits…</p>
            ) : visits.length === 0 ? (
              <p className="history-message">No visits recorded for this case.</p>
            ) : (
              <div className="table-scroll">
                <table>
                  <thead>
                    <tr>
                      <th scope="col">Visit</th>
                      <th scope="col">Date</th>
                      <th scope="col">Status</th>
                      <th scope="col">Checklist</th>
                    </tr>
                  </thead>
                  <tbody>
                    {visits.map((item) => (
                      <tr key={item.visit_id}>
                        <td>{item.visit_type}</td>
                        <td>{item.visit_date}</td>
                        <td>{item.status}</td>
                        <td>
                          <button
                            className="history-toggle"
                            type="button"
                            onClick={() => openVisit(item.visit_id)}
                          >
                            {item.status === "Draft" ? "Edit draft" : "View"}
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </>
        )}
      </section>
    </div>
  );
}

function HistoricEstablishments({ onCaseChanged }) {
  const [query, setQuery] = useState("");
  const [establishments, setEstablishments] = useState([]);
  const [offset, setOffset] = useState(0);
  const [hasMore, setHasMore] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [expandedKey, setExpandedKey] = useState(null);
  const [history, setHistory] = useState([]);
  const [historyLoading, setHistoryLoading] = useState(false);
  const [historyError, setHistoryError] = useState("");
  const [violationSummaries, setViolationSummaries] = useState({});
  const [summaryErrors, setSummaryErrors] = useState({});
  const [summarizingInspectionId, setSummarizingInspectionId] = useState(null);
  const [caseForm, setCaseForm] = useState(null);

  useEffect(() => {
    let active = true;
    const search = query.trim();

    if (search.length < 2) {
      setEstablishments([]);
      setHasMore(false);
      setLoading(false);
      return () => {
        active = false;
      };
    }

    const timeout = setTimeout(async () => {
      setLoading(true);
      setError("");
      try {
        const result = await getJson(
          `/establishments/search?q=${encodeURIComponent(search)}&limit=${ESTABLISHMENTS_PAGE_SIZE}&offset=${offset}`,
        );
        if (active) {
          setEstablishments((current) =>
            offset === 0
              ? result.establishments
              : [...current, ...result.establishments],
          );
          setHasMore(result.has_more);
        }
      } catch (requestError) {
        if (active) {
          setError(requestError.message);
        }
      } finally {
        if (active) setLoading(false);
      }
    }, 250);

    return () => {
      active = false;
      clearTimeout(timeout);
    };
  }, [query, offset]);

  useEffect(() => {
    if (expandedKey === null) return;
    let active = true;
    setHistory([]);
    setHistoryLoading(true);
    setHistoryError("");
    getJson(`/establishments/${expandedKey}/inspections`)
      .then((result) => active && setHistory(result))
      .catch((requestError) => {
        if (active) setHistoryError(requestError.message);
      })
      .finally(() => {
        if (active) setHistoryLoading(false);
      });

    return () => {
      active = false;
    };
  }, [expandedKey]);

  function updateQuery(value) {
    setQuery(value);
    setOffset(0);
    setEstablishments([]);
    setHasMore(false);
    setLoading(value.trim().length >= 2);
    setExpandedKey(null);
    setError("");
  }

  async function summarizeInspection(inspectionId) {
    setSummarizingInspectionId(inspectionId);
    setSummaryErrors((current) => ({ ...current, [inspectionId]: "" }));
    try {
      const result = await sendJson(
        `/inspections/${inspectionId}/violation-summary`,
        "POST",
        {},
      );
      setViolationSummaries((current) => ({
        ...current,
        [inspectionId]: result,
      }));
    } catch (requestError) {
      setSummaryErrors((current) => ({
        ...current,
        [inspectionId]: requestError.message,
      }));
    } finally {
      setSummarizingInspectionId(null);
    }
  }

  return (
    <section className="case-section" aria-labelledby="history-heading">
      <div className="section-header">
        <div>
          <h2 id="history-heading">Establishment history</h2>
          <p>
            Search Gold-layer inspection history by name, address, license, or
            establishment ID.
          </p>
        </div>
        <label className="search">
          <span className="visually-hidden">Search establishments</span>
          <input
            type="search"
            placeholder="Name, address, license, or ID"
            value={query}
            onChange={(event) => updateQuery(event.target.value)}
          />
        </label>
      </div>

      <p className="history-note">
        Each case links to one Gold inspection. The establishment-level action
        uses the most recent inspection without a linked case.
      </p>

      {error && (
        <p className="error" role="alert">
          Could not search establishments: {error}. Check that the API is
          running.
        </p>
      )}

      <div className="table-scroll">
        <table>
          <thead>
            <tr>
              <th scope="col">Establishment</th>
              <th scope="col">Facility type</th>
              <th scope="col">Last inspection</th>
              <th scope="col">Risk</th>
              <th scope="col">Latest result</th>
              <th scope="col">Inspections</th>
              <th scope="col">History</th>
            </tr>
          </thead>
          <tbody>
            {establishments.map((establishment) => {
              const isExpanded =
                expandedKey === establishment.establishment_key;
              const availableInspection = isExpanded
                ? history.find((inspection) => !inspection.case_id)
                : null;

              return (
                <Fragment key={establishment.establishment_key}>
                  <tr>
                    <td>
                      <strong>{establishment.name}</strong>
                      <span className="secondary">
                        {establishment.license_no ||
                          establishment.establishment_key}
                        {establishment.address && ` · ${establishment.address}`}
                      </span>
                    </td>
                    <td>{establishment.facility_type || "—"}</td>
                    <td>{establishment.last_inspection_date || "—"}</td>
                    <td>
                      <span
                        className={`tag risk-${establishment.risk.toLowerCase()}`}
                      >
                        {establishment.risk}
                      </span>
                    </td>
                    <td>{establishment.latest_result || "—"}</td>
                    <td>{establishment.inspection_count}</td>
                    <td>
                      <button
                        className="history-toggle"
                        type="button"
                        aria-expanded={isExpanded}
                        onClick={() =>
                          setExpandedKey(
                            isExpanded ? null : establishment.establishment_key,
                          )
                        }
                      >
                        {isExpanded ? "Hide" : "View"}
                      </button>
                    </td>
                  </tr>
                  {isExpanded && (
                    <tr className="history-row">
                      <td colSpan="7">
                        {history.length > 0 && (
                          <div className="history-case-action">
                            {availableInspection ? (
                              <button
                                className="history-toggle"
                                type="button"
                                onClick={() =>
                                  setCaseForm({
                                    inspection: availableInspection,
                                    establishment,
                                  })
                                }
                              >
                                Create case
                              </button>
                            ) : (
                              <p className="history-message">
                                Every historic inspection already has a linked
                                case.
                              </p>
                            )}
                            <p className="history-note">
                              Checklist suggestions use all Gold inspections
                              and prior FoodGuard case records.
                            </p>
                          </div>
                        )}
                        {historyLoading && (
                          <p className="history-message">
                            Loading inspection history…
                          </p>
                        )}
                        {historyError && (
                          <p className="error" role="alert">
                            Could not load inspection history: {historyError}
                          </p>
                        )}
                        {!historyLoading &&
                          !historyError &&
                          history.length === 0 && (
                            <p className="history-message">
                              No Gold-layer inspections were found.
                            </p>
                          )}
                        {history.length > 0 && (
                          <div className="table-scroll">
                            <table className="inspection-history">
                              <thead>
                                <tr>
                                  <th scope="col">Date</th>
                                  <th scope="col">Inspection</th>
                                  <th scope="col">Risk</th>
                                  <th scope="col">Result</th>
                                  <th scope="col">Violations</th>
                                  <th scope="col">AI summary</th>
                                  <th scope="col">Case</th>
                                </tr>
                              </thead>
                              <tbody>
                                {history.map((inspection) => (
                                  <Fragment key={inspection.inspection_id}>
                                    <tr>
                                      <td>{inspection.date || "—"}</td>
                                      <td>
                                        {inspection.inspection_type || "—"}
                                        <span className="secondary">
                                          ID {inspection.inspection_id}
                                        </span>
                                      </td>
                                      <td>
                                        <span
                                          className={`tag risk-${inspection.risk.toLowerCase()}`}
                                        >
                                          {inspection.risk}
                                        </span>
                                      </td>
                                      <td>{inspection.result || "—"}</td>
                                      <td>
                                        {inspection.violation_count} (
                                        {inspection.critical_count} critical)
                                      </td>
                                      <td>
                                        <button
                                          className="history-toggle"
                                          type="button"
                                          disabled={summarizingInspectionId !== null}
                                          onClick={() =>
                                            summarizeInspection(
                                              inspection.inspection_id,
                                            )
                                          }
                                        >
                                          {summarizingInspectionId ===
                                          inspection.inspection_id
                                            ? "Summarizing…"
                                            : "Summarize"}
                                        </button>
                                        {summaryErrors[inspection.inspection_id] && (
                                          <p className="error" role="alert">
                                            {summaryErrors[inspection.inspection_id]}
                                          </p>
                                        )}
                                      </td>
                                      <td>
                                        {inspection.case_id ? (
                                          <>
                                            <strong>{inspection.case_id}</strong>
                                            <span className="secondary">
                                              {inspection.case_status}
                                            </span>
                                          </>
                                        ) : (
                                          "—"
                                        )}
                                      </td>
                                    </tr>
                                    {violationSummaries[inspection.inspection_id] && (
                                      <tr>
                                        <td
                                          className="violation-summary-cell"
                                          colSpan="7"
                                          aria-live="polite"
                                        >
                                          <strong>
                                            Historical violation summary
                                          </strong>
                                          <p>
                                            {
                                              violationSummaries[
                                                inspection.inspection_id
                                              ].summary
                                            }
                                          </p>
                                          <span className="secondary">
                                            AI-generated advisory; historical
                                            citations do not establish current
                                            conditions.
                                          </span>
                                        </td>
                                      </tr>
                                    )}
                                  </Fragment>
                                ))}
                              </tbody>
                            </table>
                          </div>
                        )}
                      </td>
                    </tr>
                  )}
                </Fragment>
              );
            })}
            {loading && establishments.length === 0 && (
              <tr>
                <td className="empty" colSpan="7">
                  Searching Gold history…
                </td>
              </tr>
            )}
            {!loading && query.trim().length < 2 && (
              <tr>
                <td className="empty" colSpan="7">
                  Enter at least two characters to search historic
                  establishments.
                </td>
              </tr>
            )}
            {!loading &&
              !error &&
              query.trim().length >= 2 &&
              establishments.length === 0 && (
                <tr>
                  <td className="empty" colSpan="7">
                    No matching establishments found.
                  </td>
                </tr>
              )}
          </tbody>
        </table>
      </div>

      {hasMore && (
        <div className="load-more">
          <button
            className="history-toggle"
            type="button"
            disabled={loading}
            onClick={() => setOffset(establishments.length)}
          >
            {loading ? "Loading…" : "Show more"}
          </button>
        </div>
      )}
      {caseForm && (
        <CaseForm
          mode="create"
          inspection={caseForm.inspection}
          establishment={caseForm.establishment}
          onClose={() => setCaseForm(null)}
          onSaved={(createdCase) => {
            setHistory((current) =>
              current.map((item) =>
                item.inspection_id === createdCase.inspection_id
                  ? {
                      ...item,
                      case_id: createdCase.case_id,
                      case_status: createdCase.status,
                    }
                  : item,
              ),
            );
            setCaseForm(null);
            onCaseChanged();
          }}
        />
      )}
    </section>
  );
}

function App() {
  const [dashboard, setDashboard] = useState({ cases: [], summary: null });
  const [dashboardVersion, setDashboardVersion] = useState(0);
  const [query, setQuery] = useState("");
  const [view, setView] = useState("cases");
  const [assignmentCase, setAssignmentCase] = useState(null);
  const [checklistCase, setChecklistCase] = useState(null);
  const [supervisorCase, setSupervisorCase] = useState(null);
  const [visitCase, setVisitCase] = useState(null);
  const [reviewNotice, setReviewNotice] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  function refreshDashboard() {
    setDashboardVersion((version) => version + 1);
  }

  useEffect(() => {
    let active = true;
    setError("");

    async function loadDashboard() {
      try {
        const result = await getJson("/dashboard");
        if (active) setDashboard(result);
      } catch (requestError) {
        if (active) {
          setError(requestError.message);
        }
      } finally {
        if (active) setLoading(false);
      }
    }

    loadDashboard();
    return () => {
      active = false;
    };
  }, [dashboardVersion]);

  useEffect(() => {
    const interval = window.setInterval(
      () => setDashboardVersion((version) => version + 1),
      10000,
    );
    return () => window.clearInterval(interval);
  }, []);

  const search = query.trim().toLowerCase();
  const filteredCases = dashboard.cases.filter((item) =>
    [item.id, item.establishment, item.address, item.inspector]
      .join(" ")
      .toLowerCase()
      .includes(search),
  );
  const reviewCases = dashboard.cases.filter(
    (item) => item.status === "UNDER_REVIEW",
  );

  return (
    <main className="page">
      <header className="page-header">
        <div>
          <p className="eyebrow">FOOD SAFETY OPERATIONS</p>
          <h1>Inspection follow-ups</h1>
          <p className="intro">
            Manage cases, inspections, and closure as the supervisor.
          </p>
        </div>
        <span className="demo-label">
          Supervisor · Databricks Gold · Lakebase
        </span>
      </header>

      <nav className="view-tabs" aria-label="Dashboard views">
        <button
          className={view === "cases" ? "selected" : ""}
          type="button"
          aria-current={view === "cases" ? "page" : undefined}
          onClick={() => setView("cases")}
        >
          Inspection follow-ups
        </button>
        <button
          className={view === "reviews" ? "selected" : ""}
          type="button"
          aria-current={view === "reviews" ? "page" : undefined}
          onClick={() => setView("reviews")}
        >
          Supervisor review
          {reviewCases.length > 0 && ` (${reviewCases.length})`}
        </button>
        <button
          className={view === "history" ? "selected" : ""}
          type="button"
          aria-current={view === "history" ? "page" : undefined}
          onClick={() => setView("history")}
        >
          Establishment history
        </button>
      </nav>

      {reviewNotice && (
        <p className="history-message" role="status">
          {reviewNotice}
        </p>
      )}

      {view === "cases" && (
        <>
          <section className="summary" aria-label="Case summary">
            <article className="summary-card">
              <span>Open cases</span>
              <strong>{dashboard.summary?.open_cases ?? "—"}</strong>
            </article>
            <article className="summary-card">
              <span>Awaiting visit</span>
              <strong>{dashboard.summary?.awaiting_visit ?? "—"}</strong>
            </article>
            <article className="summary-card">
              <span>High risk</span>
              <strong>{dashboard.summary?.high_risk ?? "—"}</strong>
            </article>
          </section>

          <section className="case-section" aria-labelledby="cases-heading">
            <div className="section-header">
              <div>
                <h2 id="cases-heading">Active cases</h2>
                <p>
                  Search by establishment, case number, address, or inspector.
                </p>
              </div>
              <label className="search">
                <span className="visually-hidden">Search cases</span>
                <input
                  type="search"
                  placeholder="Search cases"
                  value={query}
                  onChange={(event) => setQuery(event.target.value)}
                />
              </label>
            </div>

            {error && (
              <p className="error" role="alert">
                Could not load dashboard data: {error}. Check that the API is
                running.
              </p>
            )}

            <div className="table-scroll">
              <table>
                <thead>
                  <tr>
                    <th scope="col">Establishment</th>
                    <th scope="col">Risk</th>
                    <th scope="col">Status</th>
                    <th scope="col">Inspector</th>
                    <th scope="col">Due</th>
                    <th scope="col">Checklist</th>
                    <th scope="col">Assignment</th>
                    <th scope="col">Visits</th>
                    <th scope="col">Supervisor review</th>
                  </tr>
                </thead>
                <tbody>
                  {filteredCases.map((item) => (
                    <tr key={item.id}>
                      <td>
                        <strong>{item.establishment}</strong>
                        <span className="secondary">
                          {item.id} · {item.address}
                        </span>
                      </td>
                      <td>
                        <span className={`tag risk-${item.risk.toLowerCase()}`}>
                          {item.risk}
                        </span>
                      </td>
                      <td>{item.status}</td>
                      <td>{item.inspector || "—"}</td>
                      <td>{item.due}</td>
                      <td>
                        <button
                          className="history-toggle"
                          type="button"
                          onClick={() => setChecklistCase(item)}
                        >
                          Edit
                        </button>
                      </td>
                      <td>
                        {["OPEN", "ASSIGNED"].includes(item.status) ? (
                          <button
                            className="history-toggle"
                            type="button"
                            onClick={() => setAssignmentCase(item)}
                          >
                            Assign to supervisor
                          </button>
                        ) : (
                          "—"
                        )}
                      </td>
                      <td>
                        <button
                          className="history-toggle"
                          type="button"
                          onClick={() => setVisitCase(item)}
                        >
                          Visits
                        </button>
                      </td>
                      <td>
                        {item.status === "UNDER_REVIEW" ? (
                          <button
                            className="history-toggle"
                            type="button"
                            onClick={() => setSupervisorCase(item)}
                          >
                            Review
                          </button>
                        ) : (
                          "—"
                        )}
                      </td>
                    </tr>
                  ))}
                  {loading && (
                    <tr>
                      <td className="empty" colSpan="9">
                        Loading cases…
                      </td>
                    </tr>
                  )}
                  {!loading && !error && filteredCases.length === 0 && (
                    <tr>
                      <td className="empty" colSpan="9">
                        {dashboard.cases.length === 0
                          ? "No cases are available."
                          : `No cases match “${query}”.`}
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </section>
        </>
      )}

      {view === "reviews" && (
        <section className="case-section" aria-labelledby="reviews-heading">
          <div className="section-header">
            <div>
              <h2 id="reviews-heading">Cases awaiting supervisor review</h2>
              <p>
                Review the submitted visit and approve closure or request
                follow-up work.
              </p>
            </div>
            <button
              className="history-toggle"
              type="button"
              onClick={refreshDashboard}
            >
              Refresh
            </button>
          </div>
          {error && (
            <p className="error" role="alert">
              Could not load review cases: {error}. Check that the API is
              running.
            </p>
          )}
          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  <th scope="col">Establishment</th>
                  <th scope="col">Case</th>
                  <th scope="col">Assigned to</th>
                  <th scope="col">Due</th>
                  <th scope="col">Review</th>
                </tr>
              </thead>
              <tbody>
                {reviewCases.map((item) => (
                  <tr key={item.id}>
                    <td>
                      <strong>{item.establishment}</strong>
                      <span className="secondary">{item.address}</span>
                    </td>
                    <td>{item.id}</td>
                    <td>{item.inspector || "—"}</td>
                    <td>{item.due}</td>
                    <td>
                      <button
                        className="primary-action"
                        type="button"
                        onClick={() => setSupervisorCase(item)}
                      >
                        Review and decide
                      </button>
                    </td>
                  </tr>
                ))}
                {loading && (
                  <tr>
                    <td className="empty" colSpan="5">
                      Loading review cases…
                    </td>
                  </tr>
                )}
                {!loading && !error && reviewCases.length === 0 && (
                  <tr>
                    <td className="empty" colSpan="5">
                      No cases are awaiting supervisor review.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {view === "history" && (
        <HistoricEstablishments onCaseChanged={refreshDashboard} />
      )}

      {assignmentCase && (
        <CaseForm
          mode="assign"
          existingCase={assignmentCase}
          onClose={() => setAssignmentCase(null)}
          onSaved={() => {
            setAssignmentCase(null);
            refreshDashboard();
          }}
        />
      )}
      {checklistCase && (
        <CaseChecklistEditor
          caseItem={checklistCase}
          onClose={() => setChecklistCase(null)}
          onSaved={() => {
            setChecklistCase(null);
            refreshDashboard();
          }}
        />
      )}
      {supervisorCase && (
        <CaseSupervisorReview
          caseItem={supervisorCase}
          onClose={() => setSupervisorCase(null)}
          onReviewed={(decision) => {
            setSupervisorCase(null);
            setReviewNotice(
              decision === "approve"
                ? `Closure approved for ${supervisorCase.id}. The workflow will remove it from active cases when closure is confirmed.`
                : `Follow-up requested for ${supervisorCase.id}. The case will return to the follow-up workflow.`,
            );
            refreshDashboard();
          }}
        />
      )}
      {visitCase && (
        <VisitManager
          caseItem={
            dashboard.cases.find((item) => item.id === visitCase.id) ||
            visitCase
          }
          onClose={() => setVisitCase(null)}
          onChanged={refreshDashboard}
        />
      )}

      <footer>
        Active cases come from Lakebase and link to individual Databricks Gold
        inspections. Historic inspection data is read from Gold.
      </footer>
    </main>
  );
}

createRoot(document.getElementById("root")).render(<App />);
