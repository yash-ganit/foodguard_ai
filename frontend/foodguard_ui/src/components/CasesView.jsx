const STATUS_FILTERS = [
  { key: "active", label: "Active" },
  { key: "under_review", label: "Under review" },
  { key: "closed", label: "Closed" },
  { key: "all", label: "All" },
];

const ACTIVE_STATUSES = new Set([
  "OPEN",
  "ASSIGNED",
  "IN_PROGRESS",
  "AWAITING_FOLLOWUP",
]);

function matchesStatusFilter(item, statusFilter) {
  switch (statusFilter) {
    case "active":
      return ACTIVE_STATUSES.has(item.status);
    case "under_review":
      return item.status === "UNDER_REVIEW";
    case "closed":
      return item.status === "CLOSED";
    default:
      return true;
  }
}

export default function CasesView({
  dashboard,
  query,
  setQuery,
  loading,
  error,
  matchesSearch,
  reviewCases,
  statusFilter,
  setStatusFilter,
  onEditChecklist,
  onAssign,
  onVisits,
  onReview,
}) {
  const visibleCases = dashboard.cases.filter(
    (item) => matchesStatusFilter(item, statusFilter) && matchesSearch(item),
  );

  return (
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
        <article
          className={`summary-card${reviewCases.length > 0 ? " summary-card-attention" : ""}`}
        >
          <span>Awaiting your review</span>
          <strong>{reviewCases.length}</strong>
        </article>
        <article className="summary-card">
          <span>High risk</span>
          <strong>{dashboard.summary?.high_risk ?? "—"}</strong>
        </article>
      </section>

      <section className="case-section" aria-labelledby="cases-heading">
        <div className="section-header">
          <div>
            <h2 id="cases-heading">Cases</h2>
            <p>
              Search by establishment, case number, address, or inspector.
              Approve or request follow-up directly from this table.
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

        <div
          className="status-filter-pills"
          role="group"
          aria-label="Filter cases by status"
        >
          {STATUS_FILTERS.map((filter) => (
            <button
              key={filter.key}
              type="button"
              className={statusFilter === filter.key ? "selected" : ""}
              aria-pressed={statusFilter === filter.key}
              onClick={() => setStatusFilter(filter.key)}
            >
              {filter.label}
              {filter.key === "under_review" &&
                reviewCases.length > 0 &&
                ` (${reviewCases.length})`}
              {filter.key === "closed" &&
                dashboard.summary?.closed_cases > 0 &&
                ` (${dashboard.summary.closed_cases})`}
            </button>
          ))}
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
                <th scope="col">Supervisor action</th>
              </tr>
            </thead>
            <tbody>
              {visibleCases.map((item) => {
                const closed = item.status === "CLOSED";
                return (
                  <tr
                    key={item.id}
                    className={
                      item.status === "UNDER_REVIEW"
                        ? "row-attention"
                        : closed
                          ? "row-closed"
                          : ""
                    }
                  >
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
                    <td>
                      <span className={`status-pill status-${item.status.toLowerCase()}`}>
                        {item.status}
                      </span>
                    </td>
                    <td>{item.inspector || "—"}</td>
                    <td>
                      {closed && item.closed_at
                        ? `Closed ${new Date(item.closed_at).toLocaleDateString()}`
                        : item.due}
                    </td>
                    <td>
                      <button
                        className="history-toggle"
                        type="button"
                        onClick={() => onEditChecklist(item)}
                      >
                        {closed ? "View" : "Edit"}
                      </button>
                    </td>
                    <td>
                      {["OPEN", "ASSIGNED"].includes(item.status) ? (
                        <button
                          className="history-toggle"
                          type="button"
                          onClick={() => onAssign(item)}
                        >
                          Assign
                        </button>
                      ) : (
                        "—"
                      )}
                    </td>
                    <td>
                      {closed ? (
                        <button
                          className="history-toggle"
                          type="button"
                          onClick={() => onVisits(item)}
                        >
                          View
                        </button>
                      ) : (
                        <button
                          className="history-toggle"
                          type="button"
                          onClick={() => onVisits(item)}
                        >
                          Visits
                        </button>
                      )}
                    </td>
                    <td>
                      {item.status === "UNDER_REVIEW" ? (
                        <button
                          className="primary-action"
                          type="button"
                          onClick={() => onReview(item)}
                        >
                          Approve / request follow-up
                        </button>
                      ) : (
                        "—"
                      )}
                    </td>
                  </tr>
                );
              })}
              {loading && (
                <tr>
                  <td className="empty" colSpan="9">
                    Loading cases…
                  </td>
                </tr>
              )}
              {!loading && !error && visibleCases.length === 0 && (
                <tr>
                  <td className="empty" colSpan="9">
                    {dashboard.cases.length === 0
                      ? "No cases are available."
                      : query
                        ? `No cases match "${query}".`
                        : "No cases match this filter."}
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </section>
    </>
  );
}
