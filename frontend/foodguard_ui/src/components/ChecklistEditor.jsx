import { CHECKLIST_STATUSES, MAX_CHECKLIST_ITEMS } from "../constants.js";

export default function ChecklistEditor({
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
