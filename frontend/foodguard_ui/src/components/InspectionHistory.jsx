import { Fragment, useEffect } from "react";
import { useSummaryJob } from "../hooks/useSummaryJob.js";

function toChecklistItems(suggested) {
  if (!Array.isArray(suggested)) return [];
  return suggested.map((item) => ({
    finding: item.finding || "",
    corrective_action: item.corrective_action || "",
    status: "Not Verified",
    observations: "",
    suggested_by_ai: true,
    inspector_verified: false,
  }));
}

function SummaryResult({ result }) {
  if (!result) return null;
  const suggested = result.suggested_checklist || [];
  return (
    <>
      <strong>
        Historical violation summary
        {result.source === "fallback" && (
          <span className="suggestion-label fallback-badge">
            rule-based fallback
          </span>
        )}
      </strong>
      <p>{result.summary}</p>
      {suggested.length > 0 && (
        <>
          <span className="secondary">Suggested checklist items</span>
          <ul className="suggested-checklist">
            {suggested.map((item, index) => (
              <li key={index}>
                <strong>{item.finding || `Item ${index + 1}`}</strong>
                <span className="secondary">
                  {item.corrective_action || ""}
                </span>
              </li>
            ))}
          </ul>
        </>
      )}
      <span className="secondary">
        AI-generated advisory; historical citations do not establish current
        conditions.
      </span>
    </>
  );
}

function InspectionHistoryRow({ inspection, onSuggestedChecklist }) {
  const { status, result, error, start } = useSummaryJob(
    inspection.inspection_id,
  );

  useEffect(() => {
    if (result && result.suggested_checklist) {
      onSuggestedChecklist(
        inspection.inspection_id,
        toChecklistItems(result.suggested_checklist),
      );
    }
  }, [result, inspection.inspection_id, onSuggestedChecklist]);

  return (
    <Fragment>
      <tr>
        <td>{inspection.date || "—"}</td>
        <td>
          {inspection.inspection_type || "—"}
          <span className="secondary">ID {inspection.inspection_id}</span>
        </td>
        <td>
          <span className={`tag risk-${inspection.risk.toLowerCase()}`}>
            {inspection.risk}
          </span>
        </td>
        <td>{inspection.result || "—"}</td>
        <td>
          {inspection.violation_count} ({inspection.critical_count} critical)
        </td>
        <td>
          <button
            className="history-toggle"
            type="button"
            disabled={status === "running"}
            onClick={start}
          >
            {status === "running"
              ? "Summarizing…"
              : "Summarize"}
          </button>
          {status === "running" && (
            <p className="history-message" role="status">
              Generating summary… this runs in the background.
            </p>
          )}
          {error && (
            <p className="error" role="alert">
              {error}{" "}
              <button className="text-action" type="button" onClick={start}>
                Retry
              </button>
            </p>
          )}
        </td>
        <td>
          {inspection.case_id ? (
            <>
              <strong>{inspection.case_id}</strong>
              <span className="secondary">{inspection.case_status}</span>
            </>
          ) : (
            "—"
          )}
        </td>
      </tr>
      {result && (
        <tr>
          <td className="violation-summary-cell" colSpan="7" aria-live="polite">
            <SummaryResult result={result} />
          </td>
        </tr>
      )}
    </Fragment>
  );
}

export default function InspectionHistory({
  history,
  loading,
  error,
  onSuggestedChecklist,
}) {
  if (loading) {
    return <p className="history-message">Loading inspection history…</p>;
  }
  if (error) {
    return (
      <p className="error" role="alert">
        Could not load inspection history: {error}
      </p>
    );
  }
  if (history.length === 0) {
    return (
      <p className="history-message">No Gold-layer inspections were found.</p>
    );
  }
  return (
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
            <InspectionHistoryRow
              key={inspection.inspection_id}
              inspection={inspection}
              onSuggestedChecklist={onSuggestedChecklist}
            />
          ))}
        </tbody>
      </table>
    </div>
  );
}
