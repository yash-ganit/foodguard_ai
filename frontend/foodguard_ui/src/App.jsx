import { useEffect, useState } from "react";
import { useAuth } from "./auth.js";
import { useApiGet } from "./hooks/useApi.js";
import { useOptimisticCaseStatus } from "./hooks/useOptimisticCaseStatus.js";
import LoginPage from "./components/LoginPage.jsx";
import CasesView from "./components/CasesView.jsx";
import EstablishmentSearch from "./components/EstablishmentSearch.jsx";
import AnalyticsView from "./components/AnalyticsView.jsx";
import CaseForm from "./components/CaseForm.jsx";
import CaseChecklistEditor from "./components/CaseChecklistEditor.jsx";
import CaseSupervisorReview from "./components/CaseSupervisorReview.jsx";
import VisitManager from "./components/VisitManager.jsx";

export default function App() {
  const { isLoggedIn, sessionExpired, login, logout } = useAuth();

  if (!isLoggedIn) {
    return (
      <LoginPage
        onLogin={login}
        sessionExpired={sessionExpired}
      />
    );
  }
  return <MainApp logout={logout} />;
}

function MainApp({ logout }) {
  const [query, setQuery] = useState("");
  const [view, setView] = useState("cases");
  const [statusFilter, setStatusFilter] = useState("active");
  const [assignmentCase, setAssignmentCase] = useState(null);
  const [checklistCase, setChecklistCase] = useState(null);
  const [supervisorCase, setSupervisorCase] = useState(null);
  const [visitCase, setVisitCase] = useState(null);
  const [reviewNotice, setReviewNotice] = useState("");

  const { data, loading, error, refetch } = useApiGet("/dashboard", {
    pollMs: 10000,
  });
  const { applyOverlay, setOptimisticStatus, reconcile } =
    useOptimisticCaseStatus();

  const rawDashboard = data || { cases: [], summary: null };

  // Every fresh server snapshot (poll tick or an explicit refetch) is the
  // reconciliation point: drop any optimistic status the server has now
  // confirmed (or superseded), so a stale guess is never shown once the
  // Kafka workflow consumer has actually applied the real change.
  useEffect(() => {
    if (data) reconcile(data.cases);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [data]);

  const dashboard = {
    ...rawDashboard,
    cases: applyOverlay(rawDashboard.cases),
  };

  const search = query.trim().toLowerCase();
  const matchesSearch = (item) =>
    [item.id, item.establishment, item.address, item.inspector]
      .join(" ")
      .toLowerCase()
      .includes(search);

  const reviewCases = dashboard.cases.filter(
    (item) => item.status === "UNDER_REVIEW",
  );

  return (
    <main className="page">
      <header className="page-header">
        <div>
          <p className="eyebrow">FOOD SAFETY OPERATIONS</p>
          <h1>FoodGuard</h1>
          <p className="intro">
            Manage cases, inspections, and closure as the supervisor.
          </p>
        </div>
        <div className="header-actions">
          <span className="demo-label">
            Supervisor · Databricks Gold · Lakebase
          </span>
          <button className="history-toggle" type="button" onClick={logout}>
            Sign out
          </button>
        </div>
      </header>

      <nav className="view-tabs" aria-label="Dashboard views">
        <button
          className={view === "cases" ? "selected" : ""}
          type="button"
          aria-current={view === "cases" ? "page" : undefined}
          onClick={() => setView("cases")}
        >
          Cases
          {reviewCases.length > 0 && (
            <span className="tab-badge">{reviewCases.length}</span>
          )}
        </button>
        <button
          className={view === "establishments" ? "selected" : ""}
          type="button"
          aria-current={view === "establishments" ? "page" : undefined}
          onClick={() => setView("establishments")}
        >
          Establishments
        </button>
        <button
          className={view === "analytics" ? "selected" : ""}
          type="button"
          aria-current={view === "analytics" ? "page" : undefined}
          onClick={() => setView("analytics")}
        >
          Analytics
        </button>
      </nav>

      {reviewNotice && (
        <p className="history-message" role="status">
          {reviewNotice}
        </p>
      )}

      {view === "cases" && (
        <CasesView
          dashboard={dashboard}
          query={query}
          setQuery={setQuery}
          loading={loading}
          error={error}
          matchesSearch={matchesSearch}
          reviewCases={reviewCases}
          statusFilter={statusFilter}
          setStatusFilter={setStatusFilter}
          onEditChecklist={setChecklistCase}
          onAssign={setAssignmentCase}
          onVisits={setVisitCase}
          onReview={setSupervisorCase}
        />
      )}

      {view === "establishments" && (
        <EstablishmentSearch onCaseChanged={refetch} />
      )}

      {view === "analytics" && <AnalyticsView />}

      {assignmentCase && (
        <CaseForm
          mode="assign"
          existingCase={assignmentCase}
          onClose={() => setAssignmentCase(null)}
          onSaved={(savedCase) => {
            setAssignmentCase(null);
            // Assignment is validated and applied by the workflow consumer
            // asynchronously; show the expected ASSIGNED state right away.
            setOptimisticStatus(savedCase.case_id, "ASSIGNED");
            refetch();
          }}
        />
      )}
      {checklistCase && (
        <CaseChecklistEditor
          caseItem={checklistCase}
          onClose={() => setChecklistCase(null)}
          onSaved={() => {
            setChecklistCase(null);
            // Checklist edits are a direct Lakebase write with no Kafka
            // step, so a plain refetch is already immediate and correct.
            refetch();
          }}
        />
      )}
      {supervisorCase && (
        <CaseSupervisorReview
          caseItem={supervisorCase}
          onClose={() => setSupervisorCase(null)}
          onReviewed={(decision) => {
            setSupervisorCase(null);
            setOptimisticStatus(
              supervisorCase.id,
              decision === "approve" ? "CLOSED" : "AWAITING_FOLLOWUP",
            );
            setReviewNotice(
              decision === "approve"
                ? `Closure approved for ${supervisorCase.id}. The workflow will remove it from active cases when closure is confirmed.`
                : `Follow-up requested for ${supervisorCase.id}. The case will return to the follow-up workflow.`,
            );
            refetch();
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
          onChanged={(expectedStatus) => {
            if (expectedStatus) {
              setOptimisticStatus(visitCase.id, expectedStatus);
            }
            refetch();
          }}
        />
      )}

      <footer>
        Active cases come from Lakebase and link to individual Databricks Gold
        inspections. Historic inspection data is read from Gold.
      </footer>
    </main>
  );
}
