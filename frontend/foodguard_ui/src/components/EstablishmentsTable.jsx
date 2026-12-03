import { Fragment } from "react";
import InspectionHistory from "./InspectionHistory.jsx";

function HistoryBlock({
  history,
  historyLoading,
  historyError,
  onSuggestedChecklist,
}) {
  if (historyLoading) {
    return <p className="history-message">Loading inspection history…</p>;
  }
  if (historyError) {
    return (
      <p className="error" role="alert">
        Could not load inspection history: {historyError}
      </p>
    );
  }
  if (history.length === 0) {
    return (
      <p className="history-message">No Gold-layer inspections were found.</p>
    );
  }
  return (
    <InspectionHistory
      history={history}
      loading={false}
      error=""
      onSuggestedChecklist={onSuggestedChecklist}
    />
  );
}

/**
 * The establishments results table, including the expanded history row.
 */
export default function EstablishmentsTable({
  establishments,
  loading,
  error,
  expandedKey,
  setExpandedKey,
  history,
  historyLoading,
  historyError,
  suggestedChecklists,
  onSuggestedChecklist,
  onCreateCase,
}) {
  return (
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
            const seeded =
              Boolean(availableInspection) &&
              (suggestedChecklists[availableInspection.inspection_id] || [])
                .length > 0;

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
                                onCreateCase(availableInspection, establishment)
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
                            {seeded
                              ? "Checklist seeded from the AI violation summary for the latest inspection."
                              : "Checklist suggestions use all Gold inspections and prior FoodGuard case records."}
                          </p>
                        </div>
                      )}
                      <HistoryBlock
                        history={history}
                        historyLoading={historyLoading}
                        historyError={historyError}
                        onSuggestedChecklist={onSuggestedChecklist}
                      />
                    </td>
                  </tr>
                )}
              </Fragment>
            );
          })}
          {loading && establishments.length === 0 && (
            <tr>
              <td className="empty" colSpan="7">
                Loading establishments…
              </td>
            </tr>
          )}
          {!loading && !error && establishments.length === 0 && (
            <tr>
              <td className="empty" colSpan="7">
                No establishments match the current search and filters.
              </td>
            </tr>
          )}
        </tbody>
      </table>
    </div>
  );
}
