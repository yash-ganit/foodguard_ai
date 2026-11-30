import React, { useMemo, useState } from "react";
import { createRoot } from "react-dom/client";
import {
  Activity,
  AlertCircle,
  ArrowDown,
  ArrowLeft,
  ArrowRight,
  Bell,
  Building2,
  CalendarDays,
  Check,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  ClipboardCheck,
  ClipboardList,
  Download,
  FileText,
  Filter,
  Home,
  LayoutDashboard,
  ListChecks,
  MapPin,
  Menu,
  MoreHorizontal,
  Plus,
  Search,
  Settings,
  ShieldCheck,
  Sparkles,
  Stethoscope,
  Users,
  X,
  Clock3,
  CircleDot,
  SlidersHorizontal,
  Eye,
  Printer,
  Send,
  History,
  TrendingUp,
  UserRound,
  LogOut,
  PanelLeftClose,
} from "lucide-react";
import "./styles.css";

const establishments = [
  {
    id: "EST-10482",
    name: "Harbor & Grain Kitchen",
    address: "1842 N Damen Ave, Chicago, IL 60647",
    type: "Restaurant",
    risk: "High",
    score: 82,
    last: "Oct 22, 2026",
    result: "Fail",
    inspections: 14,
    violations: 6,
    phone: "(773) 555-0184",
  },
  {
    id: "EST-10831",
    name: "Juniper Street Cafe",
    address: "721 W Randolph St, Chicago, IL 60661",
    type: "Cafe",
    risk: "Medium",
    score: 54,
    last: "Nov 04, 2026",
    result: "Pass",
    inspections: 9,
    violations: 2,
    phone: "(312) 555-0142",
  },
  {
    id: "EST-10217",
    name: "Lakeview Market & Deli",
    address: "935 W Belmont Ave, Chicago, IL 60657",
    type: "Grocery / Deli",
    risk: "Low",
    score: 21,
    last: "Nov 12, 2026",
    result: "Pass",
    inspections: 7,
    violations: 1,
    phone: "(773) 555-0121",
  },
  {
    id: "EST-11109",
    name: "West Loop Noodle House",
    address: "110 S Morgan St, Chicago, IL 60607",
    type: "Restaurant",
    risk: "High",
    score: 76,
    last: "Oct 18, 2026",
    result: "Fail",
    inspections: 11,
    violations: 5,
    phone: "(312) 555-0198",
  },
  {
    id: "EST-10944",
    name: "Green Table Bistro",
    address: "2551 N Clark St, Chicago, IL 60614",
    type: "Restaurant",
    risk: "Medium",
    score: 48,
    last: "Sep 29, 2026",
    result: "Pass",
    inspections: 12,
    violations: 3,
    phone: "(773) 555-0166",
  },
];
const initialCases = [
  {
    id: "CS-2026-0148",
    establishment: "Harbor & Grain Kitchen",
    address: "1842 N Damen Ave",
    status: "Awaiting visit",
    priority: "High",
    inspector: "Maya Patel",
    due: "Dec 03, 2026",
    actions: 6,
    done: 2,
    updated: "Today, 10:42 AM",
  },
  {
    id: "CS-2026-0147",
    establishment: "West Loop Noodle House",
    address: "110 S Morgan St",
    status: "In progress",
    priority: "High",
    inspector: "Daniel Brooks",
    due: "Dec 05, 2026",
    actions: 5,
    done: 3,
    updated: "Yesterday",
  },
  {
    id: "CS-2026-0142",
    establishment: "Juniper Street Cafe",
    address: "721 W Randolph St",
    status: "Under review",
    priority: "Medium",
    inspector: "Maya Patel",
    due: "Nov 30, 2026",
    actions: 4,
    done: 4,
    updated: "Nov 27, 2026",
  },
  {
    id: "CS-2026-0139",
    establishment: "Green Table Bistro",
    address: "2551 N Clark St",
    status: "Closed",
    priority: "Low",
    inspector: "Ethan Chen",
    due: "Nov 20, 2026",
    actions: 3,
    done: 3,
    updated: "Nov 20, 2026",
  },
];
const initialActions = [
  {
    id: 1,
    title: "Maintain food at safe holding temperatures",
    category: "Temperature control",
    source: "Violation 2-102.11",
    status: "Not Completed",
    note: "",
    severity: "Critical",
  },
  {
    id: 2,
    title: "Provide and use an appropriate food thermometer",
    category: "Food safety equipment",
    source: "Violation 4-302.12",
    status: "Partially Completed",
    note: "Thermometer purchased; calibration log not yet available.",
    severity: "Major",
  },
  {
    id: 3,
    title: "Clean and sanitize food-contact surfaces",
    category: "Sanitation",
    source: "Violation 4-602.11",
    status: "Completed",
    note: "Observed clean and sanitized prep surfaces.",
    severity: "Major",
  },
  {
    id: 4,
    title: "Ensure handwashing sink is accessible and supplied",
    category: "Hand hygiene",
    source: "Violation 5-205.11",
    status: "Not Verified",
    note: "",
    severity: "Major",
  },
  {
    id: 5,
    title: "Label and date all prepared food items",
    category: "Food storage",
    source: "Violation 3-302.12",
    status: "Not Completed",
    note: "",
    severity: "Minor",
  },
  {
    id: 6,
    title: "Maintain required cleaning documentation",
    category: "Documentation",
    source: "Violation 5-501.17",
    status: "Not Completed",
    note: "",
    severity: "Minor",
  },
];
const nav = [
  {
    label: "WORKSPACE",
    items: [
      ["Overview", LayoutDashboard],
      ["Compliance cases", ClipboardList],
      ["Establishments", Building2],
      ["My inspections", Stethoscope],
    ],
  },
  { label: "INSIGHTS", items: [["Analytics", TrendingUp]] },
  {
    label: "ADMINISTRATION",
    items: [
      ["Users & roles", Users],
      ["Settings", Settings],
    ],
  },
];
function Badge({ children, tone = "gray" }) {
  return <span className={`badge ${tone}`}>{children}</span>;
}
function Button({
  children,
  kind = "primary",
  onClick,
  icon: Icon,
  small = false,
}) {
  return (
    <button className={`btn ${kind} ${small ? "small" : ""}`} onClick={onClick}>
      {Icon && <Icon size={15} />}
      {children}
    </button>
  );
}
function App() {
  const [page, setPage] = useState("Overview");
  const [role, setRole] = useState("Inspection Supervisor");
  const [cases, setCases] = useState(initialCases);
  const [selectedCase, setSelectedCase] = useState(initialCases[0]);
  const [selectedEst, setSelectedEst] = useState(establishments[0]);
  const [query, setQuery] = useState("");
  const [statusFilter, setStatusFilter] = useState("All cases");
  const [modal, setModal] = useState("");
  const [actions, setActions] = useState(initialActions);
  const [visitType, setVisitType] = useState("Scheduled");
  const [toast, setToast] = useState("");
  const [tab, setTab] = useState("Overview");
  const [sidebarOpen, setSidebarOpen] = useState(true);
  const [caseForm, setCaseForm] = useState({
    establishment: "Harbor & Grain Kitchen",
    priority: "High",
    reason: "Repeated critical temperature-control violations",
    inspector: "Maya Patel",
    due: "2026-12-03",
  });
  const notify = (msg) => {
    setToast(msg);
    setTimeout(() => setToast(""), 2600);
  };
  const go = (p) => {
    setPage(p);
    setTab("Overview");
  };
  const filteredEst = useMemo(
    () =>
      establishments.filter((e) =>
        (e.name + " " + e.id + " " + e.address)
          .toLowerCase()
          .includes(query.toLowerCase()),
      ),
    [query],
  );
  const filteredCases = useMemo(
    () =>
      cases.filter(
        (c) =>
          (statusFilter === "All cases" || c.status === statusFilter) &&
          (c.id + " " + c.establishment + " " + c.inspector)
            .toLowerCase()
            .includes(query.toLowerCase()),
      ),
    [cases, statusFilter, query],
  );
  const updateAction = (id, key, value) =>
    setActions((a) => a.map((x) => (x.id === id ? { ...x, [key]: value } : x)));
  const createCase = () => {
    const e =
      establishments.find((x) => x.name === caseForm.establishment) ||
      establishments[0];
    const c = {
      id: `CS-2026-0${149 + cases.length - 4}`,
      establishment: e.name,
      address: e.address.split(",")[0],
      status: "Draft checklist",
      priority: caseForm.priority,
      inspector: caseForm.inspector,
      due: new Date(caseForm.due + "T12:00:00").toLocaleDateString("en-US", {
        month: "short",
        day: "2-digit",
        year: "numeric",
      }),
      actions: 0,
      done: 0,
      updated: "Just now",
    };
    setCases([c, ...cases]);
    setSelectedCase(c);
    setModal("");
    go("Case detail");
    notify("Compliance case created");
  };
  const submitVisit = () => {
    setModal("");
    notify("Visit submitted. Results saved; consolidated visit event queued.");
    setCases((cs) =>
      cs.map((c) =>
        c.id === selectedCase.id
          ? { ...c, status: "Under review", updated: "Just now" }
          : c,
      ),
    );
  };
  const closeCase = () => {
    setCases((cs) =>
      cs.map((c) =>
        c.id === selectedCase.id
          ? { ...c, status: "Closed", updated: "Just now" }
          : c,
      ),
    );
    setModal("");
    notify("Case closed");
  };
  const pageTitle =
    page === "Case detail"
      ? selectedCase.id
      : page === "Establishment profile"
        ? selectedEst.name
        : page;
  return (
    <div className="app-shell">
      <aside className={`sidebar ${sidebarOpen ? "" : "collapsed"}`}>
        <div className="brand">
          <div className="brand-mark">
            <ShieldCheck size={21} />
          </div>
          {sidebarOpen && (
            <div>
              <strong>FoodSafe</strong>
              <small>INSPECTION OPERATIONS</small>
            </div>
          )}
          <button
            className="collapse"
            onClick={() => setSidebarOpen(!sidebarOpen)}
          >
            <PanelLeftClose size={16} />
          </button>
        </div>
        <div className="workspace-label">WORKSPACE</div>
        {nav.map((group) => (
          <div className="nav-group" key={group.label}>
            <div className="nav-label">{sidebarOpen ? group.label : "···"}</div>
            {group.items.map(([label, Icon]) => (
              <button
                key={label}
                className={`nav-item ${page === label ? "active" : ""}`}
                onClick={() => go(label)}
                title={label}
              >
                <Icon size={18} />
                {sidebarOpen && <span>{label}</span>}
                {sidebarOpen && label === "Compliance cases" && <em>12</em>}
              </button>
            ))}
          </div>
        ))}
        <div className="sidebar-bottom">
          <div className="help-card">
            <div className="help-icon">
              <Activity size={17} />
            </div>
            {sidebarOpen && (
              <>
                <strong>System status</strong>
                <span>
                  <i /> All services operational
                </span>
              </>
            )}
          </div>
          <div className="user-mini">
            <div className="avatar">MP</div>
            {sidebarOpen && (
              <div className="user-meta">
                <strong>Maya Patel</strong>
                <small>Inspection Supervisor</small>
              </div>
            )}
            {sidebarOpen && <MoreHorizontal size={18} />}
          </div>
        </div>
      </aside>
      <main className="main">
        <header className="topbar">
          <div className="breadcrumbs">
            <span>FoodSafe</span>
            <ChevronRight size={14} />
            <strong>{pageTitle}</strong>
          </div>
          <div className="top-actions">
            <div className="role-switch">
              <span>View as</span>
              <select value={role} onChange={(e) => setRole(e.target.value)}>
                <option>Inspection Supervisor</option>
                <option>Food Safety Inspector</option>
                <option>Department Administrator</option>
              </select>
            </div>
            <button
              className="icon-btn"
              onClick={() => notify("You’re all caught up")}
            >
              <Bell size={18} />
              <i />
            </button>
            <div className="top-avatar">MP</div>
          </div>
        </header>
        <div className="content">
          {page === "Overview" && (
            <Dashboard
              go={go}
              setSelectedCase={setSelectedCase}
              cases={cases}
              notify={notify}
            />
          )}
          {page === "Compliance cases" && (
            <CasesPage
              cases={filteredCases}
              query={query}
              setQuery={setQuery}
              statusFilter={statusFilter}
              setStatusFilter={setStatusFilter}
              setSelectedCase={setSelectedCase}
              go={go}
              openCreate={() => setModal("create")}
            />
          )}
          {page === "Establishments" && (
            <EstablishmentsPage
              items={filteredEst}
              query={query}
              setQuery={setQuery}
              setSelectedEst={setSelectedEst}
              go={go}
            />
          )}
          {page === "Establishment profile" && (
            <EstablishmentProfile
              est={selectedEst}
              go={go}
              openCreate={() => {
                setCaseForm((f) => ({ ...f, establishment: selectedEst.name }));
                setModal("create");
              }}
            />
          )}
          {page === "Case detail" && (
            <CaseDetail
              item={selectedCase}
              actions={actions}
              updateAction={updateAction}
              setModal={setModal}
              go={go}
              notify={notify}
              setTab={setTab}
              tab={tab}
            />
          )}
          {page === "My inspections" && (
            <MyInspections
              cases={cases}
              setSelectedCase={setSelectedCase}
              go={go}
              setModal={setModal}
            />
          )}
          {page === "Analytics" && <Analytics />}
          {page === "Users & roles" && <UsersPage />}
          {page === "Settings" && <SettingsPage />}
        </div>
      </main>
      {modal === "create" && (
        <Modal title="Create compliance case" onClose={() => setModal("")} wide>
          <div className="modal-intro">
            Create an internal case from reviewed historical inspection
            findings. This does not imply the historical violation is currently
            unresolved.
          </div>
          <div className="form-grid">
            <label className="field full">
              Establishment
              <select
                value={caseForm.establishment}
                onChange={(e) =>
                  setCaseForm({ ...caseForm, establishment: e.target.value })
                }
              >
                {establishments.map((e) => (
                  <option>{e.name}</option>
                ))}
              </select>
            </label>
            <label className="field">
              Priority
              <select
                value={caseForm.priority}
                onChange={(e) =>
                  setCaseForm({ ...caseForm, priority: e.target.value })
                }
              >
                <option>High</option>
                <option>Medium</option>
                <option>Low</option>
              </select>
            </label>
            <label className="field">
              Assign inspector
              <select
                value={caseForm.inspector}
                onChange={(e) =>
                  setCaseForm({ ...caseForm, inspector: e.target.value })
                }
              >
                <option>Maya Patel</option>
                <option>Daniel Brooks</option>
                <option>Ethan Chen</option>
              </select>
            </label>
            <label className="field">
              Target follow-up date
              <input
                type="date"
                value={caseForm.due}
                onChange={(e) =>
                  setCaseForm({ ...caseForm, due: e.target.value })
                }
              />
            </label>
            <label className="field full">
              Reason for case
              <textarea
                value={caseForm.reason}
                onChange={(e) =>
                  setCaseForm({ ...caseForm, reason: e.target.value })
                }
              />
            </label>
          </div>
          <div className="modal-footer">
            <Button kind="ghost" onClick={() => setModal("")}>
              Cancel
            </Button>
            <Button onClick={createCase}>
              Create case <ArrowRight size={15} />
            </Button>
          </div>
        </Modal>
      )}
      {modal === "visit" && (
        <Modal title="Record follow-up visit" onClose={() => setModal("")} wide>
          <div className="modal-intro">
            Record outcomes for each corrective-action item. Surprise visits are
            recorded as a visit type within this existing case.
          </div>
          <div className="visit-meta">
            <label className="field">
              Visit type
              <select
                value={visitType}
                onChange={(e) => setVisitType(e.target.value)}
              >
                <option>Scheduled</option>
                <option>Surprise</option>
              </select>
            </label>
            <label className="field">
              Visit date
              <input type="date" defaultValue="2026-11-30" />
            </label>
            <label className="field">
              Inspector
              <input value="Maya Patel" readOnly />
            </label>
          </div>
          <div className="visit-action-list">
            {actions.map((a) => (
              <div className="visit-action" key={a.id}>
                <div>
                  <strong>{a.title}</strong>
                  <small>
                    {a.category} · {a.source}
                  </small>
                </div>
                <select
                  value={a.status}
                  onChange={(e) => updateAction(a.id, "status", e.target.value)}
                >
                  <option>Completed</option>
                  <option>Partially Completed</option>
                  <option>Not Completed</option>
                  <option>Not Verified</option>
                </select>
                <textarea
                  placeholder="Observation (required for partially completed items)"
                  value={a.note}
                  onChange={(e) => updateAction(a.id, "note", e.target.value)}
                />
              </div>
            ))}
          </div>
          <label className="field full">
            Visit observations
            <textarea placeholder="Record overall observations, evidence references, and any new findings..." />
          </label>
          <div className="modal-footer">
            <Button kind="ghost" onClick={() => setModal("")}>
              Cancel
            </Button>
            <Button onClick={submitVisit}>
              Submit visit <Send size={15} />
            </Button>
          </div>
        </Modal>
      )}
      {modal === "close" && (
        <Modal title="Close compliance case?" onClose={() => setModal("")}>
          <p className="modal-intro">
            Confirm that the latest visit outcome has been reviewed and no
            further follow-up or escalation is required.
          </p>
          <div className="modal-footer">
            <Button kind="ghost" onClick={() => setModal("")}>
              Go back
            </Button>
            <Button onClick={closeCase}>Confirm closure</Button>
          </div>
        </Modal>
      )}
      {toast && (
        <div className="toast">
          <CheckCircle2 size={17} />
          {toast}
        </div>
      )}
    </div>
  );
}
function PageHeader({ eyebrow, title, desc, children }) {
  return (
    <div className="page-header">
      <div>
        <div className="eyebrow">{eyebrow}</div>
        <h1>{title}</h1>
        <p>{desc}</p>
      </div>
      <div className="header-buttons">{children}</div>
    </div>
  );
}
function Dashboard({ go, setSelectedCase, cases, notify }) {
  return (
    <>
      <PageHeader
        eyebrow="MONDAY, NOVEMBER 30, 2026"
        title="Good morning, Maya"
        desc="Here’s what’s happening across your food safety operations."
      >
        <Button
          kind="secondary"
          icon={Download}
          onClick={() => notify("Report export prepared")}
        >
          Export report
        </Button>
        <Button icon={Plus} onClick={() => go("Establishments")}>
          New compliance case
        </Button>
      </PageHeader>
      <div className="stat-grid">
        {[
          ["Open cases", "24", "+8.2% vs last month", ClipboardList, "blue"],
          [
            "Awaiting follow-up",
            "08",
            "3 due this week",
            CalendarDays,
            "amber",
          ],
          ["Overdue actions", "06", "2 high priority", AlertCircle, "red"],
          ["Cases closed", "18", "+12.5% vs last month", CheckCircle2, "green"],
        ].map(([l, v, d, I, t]) => (
          <div className="stat-card">
            <div className="stat-top">
              <span>{l}</span>
              <div className={`stat-icon ${t}`}>
                <I size={18} />
              </div>
            </div>
            <div className="stat-value">{v}</div>
            <div className="stat-foot">{d}</div>
          </div>
        ))}
      </div>
      <div className="dashboard-grid">
        <section className="panel main-panel">
          <div className="panel-head">
            <div>
              <h2>Cases requiring attention</h2>
              <p>Prioritized work across your department</p>
            </div>
            <button
              className="text-link"
              onClick={() => go("Compliance cases")}
            >
              View all cases <ArrowRight size={14} />
            </button>
          </div>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>CASE / ESTABLISHMENT</th>
                  <th>STATUS</th>
                  <th>INSPECTOR</th>
                  <th>DUE DATE</th>
                  <th></th>
                </tr>
              </thead>
              <tbody>
                {cases.slice(0, 4).map((c) => (
                  <tr
                    onClick={() => {
                      setSelectedCase(c);
                      go("Case detail");
                    }}
                  >
                    <td>
                      <strong>{c.id}</strong>
                      <span>{c.establishment}</span>
                    </td>
                    <td>
                      <Badge
                        tone={
                          c.status === "Closed"
                            ? "green"
                            : c.status === "Under review"
                              ? "purple"
                              : c.status === "In progress"
                                ? "blue"
                                : "amber"
                        }
                      >
                        {c.status}
                      </Badge>
                    </td>
                    <td>{c.inspector}</td>
                    <td>{c.due}</td>
                    <td>
                      <ChevronRight size={16} className="muted" />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
        <section className="panel activity-panel">
          <div className="panel-head">
            <div>
              <h2>Recent activity</h2>
              <p>Latest updates from your team</p>
            </div>
            <button className="icon-btn">
              <MoreHorizontal size={18} />
            </button>
          </div>
          <div className="activity-list">
            {[
              [
                CheckCircle2,
                "Visit submitted",
                "Daniel Brooks submitted a follow-up visit",
                "12 min ago",
                "green",
              ],
              [
                UserRound,
                "Inspector assigned",
                "Maya Patel assigned to CS-2026-0148",
                "1 hr ago",
                "blue",
              ],
              [
                Sparkles,
                "AI analysis ready",
                "Draft actions generated for Harbor & Grain",
                "2 hrs ago",
                "purple",
              ],
              [
                Plus,
                "Case created",
                "CS-2026-0148 created by you",
                "Yesterday",
                "amber",
              ],
            ].map(([I, t, d, time, c]) => (
              <div className="activity-item">
                <div className={`activity-icon ${c}`}>
                  <I size={15} />
                </div>
                <div>
                  <strong>{t}</strong>
                  <p>{d}</p>
                  <small>{time}</small>
                </div>
              </div>
            ))}
          </div>
        </section>
      </div>
      <div className="bottom-grid">
        <section className="panel">
          <div className="panel-head">
            <div>
              <h2>Follow-up schedule</h2>
              <p>Upcoming visits and deadlines</p>
            </div>
            <button className="text-link" onClick={() => go("My inspections")}>
              Open schedule <ArrowRight size={14} />
            </button>
          </div>
          <div className="schedule-row">
            <div className="date-tile">
              <b>02</b>
              <small>DEC</small>
            </div>
            <div className="schedule-info">
              <strong>Harbor & Grain Kitchen</strong>
              <span>Scheduled follow-up · Maya Patel</span>
            </div>
            <Badge tone="amber">High priority</Badge>
          </div>
          <div className="schedule-row">
            <div className="date-tile">
              <b>03</b>
              <small>DEC</small>
            </div>
            <div className="schedule-info">
              <strong>West Loop Noodle House</strong>
              <span>Follow-up visit · Daniel Brooks</span>
            </div>
            <Badge tone="blue">In progress</Badge>
          </div>
        </section>
        <section className="panel insight-card">
          <div className="insight-title">
            <div className="stat-icon purple">
              <Sparkles size={18} />
            </div>
            <span>AI INSIGHT</span>
            <Badge tone="purple">Advisory</Badge>
          </div>
          <h3>Temperature control is a recurring concern</h3>
          <p>
            Across your recent cases, temperature-control violations appear
            repeatedly. Consider prioritizing verification of holding
            temperatures during upcoming visits.
          </p>
          <button className="text-link" onClick={() => go("Analytics")}>
            Explore violation trends <ArrowRight size={14} />
          </button>
        </section>
      </div>
    </>
  );
}
function CasesPage({
  cases,
  query,
  setQuery,
  statusFilter,
  setStatusFilter,
  setSelectedCase,
  go,
  openCreate,
}) {
  return (
    <>
      <PageHeader
        eyebrow="CASE MANAGEMENT"
        title="Compliance cases"
        desc="Create, assign, and monitor corrective-action workflows."
      >
        <Button icon={Plus} onClick={openCreate}>
          Create case
        </Button>
      </PageHeader>
      <div className="toolbar">
        <div className="searchbox">
          <Search size={17} />
          <input
            placeholder="Search by case, establishment or inspector..."
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
        </div>
        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
        >
          <option>All cases</option>
          {[
            "Draft checklist",
            "Awaiting visit",
            "In progress",
            "Under review",
            "Closed",
          ].map((x) => (
            <option>{x}</option>
          ))}
        </select>
        <Button kind="secondary" icon={SlidersHorizontal}>
          Filters
        </Button>
      </div>
      <div className="panel">
        <div className="panel-head">
          <div>
            <h2>
              All cases <span className="count">{cases.length}</span>
            </h2>
            <p>Operational cases created by authorized department users</p>
          </div>
          <Button kind="ghost" icon={Download} small>
            Export
          </Button>
        </div>
        <div className="table-wrap">
          <table className="wide-table">
            <thead>
              <tr>
                <th>CASE ID</th>
                <th>ESTABLISHMENT</th>
                <th>PRIORITY</th>
                <th>STATUS</th>
                <th>ASSIGNED INSPECTOR</th>
                <th>ACTION ITEMS</th>
                <th>DUE DATE</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              {cases.map((c) => (
                <tr
                  onClick={() => {
                    setSelectedCase(c);
                    go("Case detail");
                  }}
                >
                  <td>
                    <strong className="linkish">{c.id}</strong>
                    <small>{c.updated}</small>
                  </td>
                  <td>
                    <strong>{c.establishment}</strong>
                    <small>{c.address}</small>
                  </td>
                  <td>
                    <Badge
                      tone={
                        c.priority === "High"
                          ? "red"
                          : c.priority === "Medium"
                            ? "amber"
                            : "gray"
                      }
                    >
                      {c.priority}
                    </Badge>
                  </td>
                  <td>
                    <Badge
                      tone={
                        c.status === "Closed"
                          ? "green"
                          : c.status === "Under review"
                            ? "purple"
                            : c.status === "In progress"
                              ? "blue"
                              : "amber"
                      }
                    >
                      {c.status}
                    </Badge>
                  </td>
                  <td>{c.inspector}</td>
                  <td>
                    <div className="progress-cell">
                      <span>
                        {c.done}/{c.actions || "—"}
                      </span>
                      <div className="progress">
                        <i
                          style={{
                            width: `${c.actions ? (c.done / c.actions) * 100 : 0}%`,
                          }}
                        />
                      </div>
                    </div>
                  </td>
                  <td>{c.due}</td>
                  <td>
                    <ChevronRight size={16} className="muted" />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          {cases.length === 0 && (
            <div className="empty">No cases match your search.</div>
          )}
        </div>
        <div className="table-footer">
          Showing {cases.length} cases <span>Updated just now</span>
        </div>
      </div>
    </>
  );
}
function EstablishmentsPage({ items, query, setQuery, setSelectedEst, go }) {
  return (
    <>
      <PageHeader
        eyebrow="HISTORICAL DATA"
        title="Establishments"
        desc="Search Chicago food establishments and review their inspection history."
      />
      <div className="toolbar">
        <div className="searchbox">
          <Search size={17} />
          <input
            placeholder="Search name, address or establishment ID..."
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
        </div>
        <Button kind="secondary" icon={Filter}>
          Filters
        </Button>
      </div>
      <div className="panel">
        <div className="panel-head">
          <div>
            <h2>
              Search results <span className="count">{items.length}</span>
            </h2>
            <p>Historical inspection records · July 2018 onward</p>
          </div>
        </div>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>ESTABLISHMENT</th>
                <th>TYPE</th>
                <th>RISK INDICATOR</th>
                <th>LAST INSPECTION</th>
                <th>LAST RESULT</th>
                <th>INSPECTIONS</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              {items.map((e) => (
                <tr
                  onClick={() => {
                    setSelectedEst(e);
                    go("Establishment profile");
                  }}
                >
                  <td>
                    <strong className="linkish">{e.name}</strong>
                    <small>
                      {e.id} · {e.address}
                    </small>
                  </td>
                  <td>{e.type}</td>
                  <td>
                    <Risk score={e.score} label={e.risk} />
                  </td>
                  <td>{e.last}</td>
                  <td>
                    <Badge tone={e.result === "Fail" ? "red" : "green"}>
                      {e.result}
                    </Badge>
                  </td>
                  <td>{e.inspections}</td>
                  <td>
                    <ChevronRight size={16} className="muted" />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div className="table-footer">
          Historical records are not evidence of a currently unresolved
          violation.
        </div>
      </div>
    </>
  );
}
function Risk({ score, label }) {
  return (
    <div className="risk">
      <span className={`risk-dot ${label.toLowerCase()}`} />
      <span>{label}</span>
      <small>{score}/100</small>
    </div>
  );
}
function EstablishmentProfile({ est, go, openCreate }) {
  return (
    <>
      <button className="back-link" onClick={() => go("Establishments")}>
        <ArrowLeft size={15} /> Back to establishments
      </button>
      <PageHeader
        eyebrow={est.id}
        title={est.name}
        desc={
          <>
            <MapPin size={14} /> {est.address}
          </>
        }
      >
        <Button kind="secondary" icon={Download}>
          Export history
        </Button>
        <Button icon={Plus} onClick={openCreate}>
          Create compliance case
        </Button>
      </PageHeader>
      <div className="profile-stats">
        <div className="panel profile-stat">
          <span>Historical risk indicator</span>
          <Risk score={est.score} label={est.risk} />
          <small>Based on available historical records</small>
        </div>
        <div className="panel profile-stat">
          <span>Total inspections</span>
          <b>{est.inspections}</b>
          <small>Since July 2018</small>
        </div>
        <div className="panel profile-stat">
          <span>Last inspection</span>
          <b>{est.last}</b>
          <small>
            <Badge tone={est.result === "Fail" ? "red" : "green"}>
              {est.result}
            </Badge>
          </small>
        </div>
        <div className="panel profile-stat">
          <span>Recorded violations</span>
          <b>{est.violations}</b>
          <small>Across historical inspections</small>
        </div>
      </div>
      <div className="two-col">
        <section className="panel">
          <div className="panel-head">
            <div>
              <h2>Inspection history</h2>
              <p>Historical outcomes from Chicago Food Inspections dataset</p>
            </div>
          </div>
          {[
            ["Oct 22, 2026", "Canvass", "Fail", "6 violations"],
            ["May 14, 2026", "Canvass", "Pass", "1 violation"],
            ["Nov 08, 2025", "Canvass", "Pass", "0 violations"],
            ["Aug 19, 2025", "Canvass", "Fail", "3 violations"],
          ].map((x) => (
            <div className="history-row">
              <div className="history-date">
                <History size={16} />
                <strong>{x[0]}</strong>
              </div>
              <span>{x[1]}</span>
              <Badge tone={x[2] === "Fail" ? "red" : "green"}>{x[2]}</Badge>
              <small>{x[3]}</small>
              <button className="icon-btn">
                <ChevronRight size={16} />
              </button>
            </div>
          ))}
        </section>
        <section className="panel">
          <div className="panel-head">
            <div>
              <h2>Historical context</h2>
              <p>Patterns to review before creating a case</p>
            </div>
            <Badge tone="purple">AI advisory</Badge>
          </div>
          <div className="ai-summary">
            <Sparkles size={17} />
            <p>
              Recent records show repeated concerns related to temperature
              control and food handling. Review the underlying inspection
              reports before determining whether a new operational case is
              appropriate.
            </p>
          </div>
          <div className="mini-metric">
            <span>Most frequent category</span>
            <strong>Temperature control</strong>
          </div>
          <div className="mini-metric">
            <span>Recent repeat pattern</span>
            <strong>2 occurrences in 12 months</strong>
          </div>
          <small className="disclaimer">
            Historical patterns do not establish current non-compliance.
          </small>
        </section>
      </div>
    </>
  );
}
function CaseDetail({
  item,
  actions,
  updateAction,
  setModal,
  go,
  notify,
  setTab,
  tab,
}) {
  return (
    <>
      <button className="back-link" onClick={() => go("Compliance cases")}>
        <ArrowLeft size={15} /> Back to cases
      </button>
      <div className="case-heading">
        <div>
          <div className="eyebrow">
            {item.id} <span className="dot-sep">·</span>{" "}
            <Badge tone={item.status === "Closed" ? "green" : "blue"}>
              {item.status}
            </Badge>
          </div>
          <h1>{item.establishment}</h1>
          <p>
            <MapPin size={14} /> {item.address}, Chicago, IL
          </p>
        </div>
        <div className="header-buttons">
          <Button
            kind="secondary"
            icon={Download}
            onClick={() => notify("Checklist PDF prepared")}
          >
            Download checklist
          </Button>
          <Button
            kind="secondary"
            icon={Printer}
            onClick={() => notify("Print view opened")}
          >
            Print
          </Button>
          <Button icon={Plus} onClick={() => setModal("visit")}>
            Record follow-up visit
          </Button>
        </div>
      </div>
      <div className="case-meta-grid">
        <div>
          <span>Assigned inspector</span>
          <strong>
            <div className="avatar tiny">MP</div>
            {item.inspector}
          </strong>
        </div>
        <div>
          <span>Priority</span>
          <strong>
            <Badge tone={item.priority === "High" ? "red" : "amber"}>
              {item.priority}
            </Badge>
          </strong>
        </div>
        <div>
          <span>Target follow-up</span>
          <strong>
            <CalendarDays size={15} /> {item.due}
          </strong>
        </div>
        <div>
          <span>Action completion</span>
          <strong>
            {actions.filter((a) => a.status === "Completed").length} of{" "}
            {actions.length} completed
          </strong>
        </div>
      </div>
      <div className="tabs">
        {[
          "Overview",
          "Corrective actions",
          "Visit history",
          "AI analysis",
          "Audit trail",
        ].map((t) => (
          <button
            className={tab === t ? "selected" : ""}
            onClick={() => setTab(t)}
          >
            {t}
          </button>
        ))}
      </div>
      {tab === "Overview" && (
        <div className="two-col">
          <section className="panel">
            <div className="panel-head">
              <div>
                <h2>Case progress</h2>
                <p>Current operational status</p>
              </div>
            </div>
            <div className="case-progress">
              <div className="big-progress">
                <b>
                  {Math.round(
                    (actions.filter((a) => a.status === "Completed").length /
                      actions.length) *
                      100,
                  )}
                  %
                </b>
                <span>actions completed</span>
              </div>
              <div className="progress large">
                <i
                  style={{
                    width: `${(actions.filter((a) => a.status === "Completed").length / actions.length) * 100}%`,
                  }}
                />
              </div>
              <div className="progress-legend">
                <span>
                  <i className="green-dot" /> Completed
                </span>
                <span>
                  <i className="amber-dot" /> In progress
                </span>
                <span>
                  <i className="gray-dot" /> Outstanding
                </span>
              </div>
            </div>
            <h3 className="subheading">Case timeline</h3>
            <div className="timeline">
              <div>
                <i />
                <strong>Case created</strong>
                <small>Nov 26, 2026 · Maya Patel</small>
              </div>
              <div>
                <i />
                <strong>Inspector assigned</strong>
                <small>Nov 26, 2026 · Maya Patel</small>
              </div>
              <div>
                <i />
                <strong>AI draft checklist generated</strong>
                <small>Nov 26, 2026 · Reviewed by supervisor</small>
              </div>
            </div>
          </section>
          <section className="panel">
            <div className="panel-head">
              <div>
                <h2>Case information</h2>
                <p>Assignment and follow-up details</p>
              </div>
              <button
                className="text-link"
                onClick={() => notify("Edit case details coming soon")}
              >
                Edit details
              </button>
            </div>
            <div className="detail-list">
              <div>
                <span>Case reason</span>
                <strong>
                  Repeated critical temperature-control violations
                </strong>
              </div>
              <div>
                <span>Source inspection</span>
                <strong>Oct 22, 2026 · Failed inspection</strong>
              </div>
              <div>
                <span>Created by</span>
                <strong>Maya Patel</strong>
              </div>
              <div>
                <span>Last updated</span>
                <strong>{item.updated}</strong>
              </div>
            </div>
            <div className="notice">
              <AlertCircle size={16} />
              <p>
                Historical inspection findings are context for this case. The
                current status of each corrective action must be verified during
                a follow-up visit.
              </p>
            </div>
          </section>
        </div>
      )}
      {tab === "Corrective actions" && (
        <section className="panel">
          <div className="panel-head">
            <div>
              <h2>Corrective-action checklist</h2>
              <p>Review each action and its current verification status</p>
            </div>
            <Button
              kind="secondary"
              icon={Download}
              onClick={() => notify("Checklist PDF prepared")}
            >
              Download / print
            </Button>
          </div>
          <div className="action-table">
            {actions.map((a) => (
              <div className="action-row">
                <div className="action-num">
                  {String(a.id).padStart(2, "0")}
                </div>
                <div className="action-main">
                  <strong>{a.title}</strong>
                  <small>
                    {a.category} · {a.source}
                  </small>
                  {a.note && <p className="action-note">{a.note}</p>}
                </div>
                <Badge
                  tone={
                    a.status === "Completed"
                      ? "green"
                      : a.status === "Partially Completed"
                        ? "amber"
                        : a.status === "Not Verified"
                          ? "gray"
                          : "red"
                  }
                >
                  {a.status}
                </Badge>
              </div>
            ))}
          </div>
        </section>
      )}
      {tab === "Visit history" && (
        <section className="panel">
          <div className="panel-head">
            <div>
              <h2>Visit history</h2>
              <p>Each visit retains its own outcomes and observations</p>
            </div>
            <Button icon={Plus} onClick={() => setModal("visit")}>
              Record visit
            </Button>
          </div>
          <div className="empty-state">
            <CalendarDays size={28} />
            <strong>No submitted follow-up visits yet</strong>
            <span>
              Scheduled and surprise visits will appear here after submission.
            </span>
          </div>
        </section>
      )}
      {tab === "AI analysis" && (
        <section className="panel">
          <div className="panel-head">
            <div>
              <h2>AI-assisted case analysis</h2>
              <p>Generated from historical inspection findings</p>
            </div>
            <Badge tone="purple">Advisory only</Badge>
          </div>
          <div className="ai-summary">
            <Sparkles size={18} />
            <p>
              Recurring temperature-control observations appear in the
              establishment's recent history. Prioritize verification of holding
              temperatures and thermometer availability during the next visit.
            </p>
          </div>
          <h3 className="subheading">Suggested verification focus</h3>
          <ul className="suggestion-list">
            <li>Observe hot and cold holding practices at time of visit.</li>
            <li>Verify thermometer availability and calibration process.</li>
            <li>
              Review corrective steps with the establishment representative.
            </li>
          </ul>
          <div className="notice">
            <ShieldCheck size={16} />
            <p>
              AI-generated content is advisory. An authorized inspector or
              supervisor must review and approve all actions and decisions.
            </p>
          </div>
        </section>
      )}
      {tab === "Audit trail" && (
        <section className="panel">
          <div className="panel-head">
            <div>
              <h2>Audit trail</h2>
              <p>Key business events recorded for this case</p>
            </div>
          </div>
          {["case_created", "case_assigned", "ai_checklist_generated"].map(
            (x, i) => (
              <div className="history-row">
                <div className="history-date">
                  <Activity size={16} />
                  <strong>{x}</strong>
                </div>
                <small>
                  {
                    [
                      "Nov 26, 2026 09:14",
                      "Nov 26, 2026 09:22",
                      "Nov 26, 2026 09:31",
                    ][i]
                  }
                </small>
                <Badge tone="green">Recorded</Badge>
              </div>
            ),
          )}
        </section>
      )}
      <div className="case-bottom-actions">
        <span>
          <Clock3 size={14} /> Last updated {item.updated}
        </span>
        <div>
          <Button
            kind="secondary"
            onClick={() => notify("Escalation flagged for supervisor review")}
          >
            Escalate case
          </Button>
          <Button kind="secondary" onClick={() => setModal("close")}>
            Close case
          </Button>
        </div>
      </div>
    </>
  );
}
function MyInspections({ cases, setSelectedCase, go, setModal }) {
  return (
    <>
      <PageHeader
        eyebrow="INSPECTOR WORKSPACE"
        title="My inspections"
        desc="Prepare for visits, verify corrective actions, and submit inspection outcomes."
      />
      <div className="stat-grid compact">
        {[
          ["Assigned cases", "08"],
          ["Visits this week", "04"],
          ["Awaiting submission", "02"],
          ["Overdue follow-ups", "01"],
        ].map(([a, b]) => (
          <div className="stat-card">
            <div className="stat-top">
              <span>{a}</span>
            </div>
            <div className="stat-value">{b}</div>
          </div>
        ))}
      </div>
      <div className="panel">
        <div className="panel-head">
          <div>
            <h2>Assigned to me</h2>
            <p>Cases requiring inspector action</p>
          </div>
        </div>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>CASE / ESTABLISHMENT</th>
                <th>STATUS</th>
                <th>FOLLOW-UP DUE</th>
                <th>CHECKLIST</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              {cases
                .filter((c) => c.status !== "Closed")
                .map((c) => (
                  <tr
                    onClick={() => {
                      setSelectedCase(c);
                      go("Case detail");
                    }}
                  >
                    <td>
                      <strong>{c.id}</strong>
                      <span>{c.establishment}</span>
                    </td>
                    <td>
                      <Badge tone="blue">{c.status}</Badge>
                    </td>
                    <td>{c.due}</td>
                    <td>
                      {c.done}/{c.actions} completed
                    </td>
                    <td>
                      <ChevronRight size={16} />
                    </td>
                  </tr>
                ))}
            </tbody>
          </table>
        </div>
      </div>
    </>
  );
}
function Analytics() {
  return (
    <>
      <PageHeader
        eyebrow="DATA INTELLIGENCE"
        title="Inspection insights"
        desc="Explore historical outcomes, violation patterns, and establishment risk indicators."
      />
      <div className="stat-grid">
        <div className="stat-card">
          <div className="stat-top">
            <span>Inspections analyzed</span>
            <div className="stat-icon blue">
              <ClipboardCheck size={18} />
            </div>
          </div>
          <div className="stat-value">138,050</div>
          <div className="stat-foot">Historical dataset</div>
        </div>
        <div className="stat-card">
          <div className="stat-top">
            <span>Failure rate</span>
            <div className="stat-icon red">
              <TrendingUp size={18} />
            </div>
          </div>
          <div className="stat-value">18.6%</div>
          <div className="stat-foot">Illustrative UI value</div>
        </div>
        <div className="stat-card">
          <div className="stat-top">
            <span>Repeat violation patterns</span>
            <div className="stat-icon amber">
              <Activity size={18} />
            </div>
          </div>
          <div className="stat-value">12</div>
          <div className="stat-foot">Categories detected</div>
        </div>
        <div className="stat-card">
          <div className="stat-top">
            <span>High-risk indicators</span>
            <div className="stat-icon purple">
              <AlertCircle size={18} />
            </div>
          </div>
          <div className="stat-value">34</div>
          <div className="stat-foot">Establishments</div>
        </div>
      </div>
      <div className="two-col">
        <section className="panel">
          <div className="panel-head">
            <div>
              <h2>Inspection outcomes</h2>
              <p>Illustrative distribution · replace with API data</p>
            </div>
          </div>
          <div className="bar-chart">
            {[
              ["Pass", 78, "green"],
              ["Pass with conditions", 13, "amber"],
              ["Fail", 9, "red"],
            ].map(([l, v, c]) => (
              <div className="bar-row">
                <span>{l}</span>
                <div className="bar-track">
                  <i className={c} style={{ width: v + "%" }} />
                </div>
                <strong>{v}%</strong>
              </div>
            ))}
          </div>
        </section>
        <section className="panel">
          <div className="panel-head">
            <div>
              <h2>Recurring violation categories</h2>
              <p>Most frequently observed patterns</p>
            </div>
          </div>
          {[
            ["Temperature control", 86],
            ["Food handling", 68],
            ["Sanitation", 54],
            ["Pest control", 39],
            ["Food storage", 27],
          ].map(([l, v]) => (
            <div className="metric-bar">
              <div>
                <span>{l}</span>
                <b>{v}</b>
              </div>
              <div className="bar-track">
                <i style={{ width: v + "%" }} />
              </div>
            </div>
          ))}
        </section>
      </div>
      <p className="disclaimer">
        Analytics values in this starter UI are placeholders for layout
        demonstration. Connect them to your Gold datasets or analytics APIs
        before presenting as factual results.
      </p>
    </>
  );
}
function UsersPage() {
  return (
    <>
      <PageHeader
        eyebrow="ADMINISTRATION"
        title="Users & roles"
        desc="Manage internal application users and role-based access."
      />
      <div className="panel">
        <div className="panel-head">
          <div>
            <h2>Department users</h2>
            <p>Restaurant owners do not have application accounts.</p>
          </div>
          <Button icon={Plus}>Add user</Button>
        </div>
        {[
          [
            "Maya Patel",
            "maya.patel@foodsafety.gov",
            "Inspection Supervisor",
            "Active",
          ],
          [
            "Daniel Brooks",
            "daniel.brooks@foodsafety.gov",
            "Food Safety Inspector",
            "Active",
          ],
          [
            "Ethan Chen",
            "ethan.chen@foodsafety.gov",
            "Food Safety Inspector",
            "Active",
          ],
          [
            "Admin User",
            "admin@foodsafety.gov",
            "Department Administrator",
            "Active",
          ],
        ].map(([n, e, r, s]) => (
          <div className="user-row">
            <div className="avatar">
              {n
                .split(" ")
                .map((x) => x[0])
                .join("")}
            </div>
            <div>
              <strong>{n}</strong>
              <small>{e}</small>
            </div>
            <span>{r}</span>
            <Badge tone="green">{s}</Badge>
            <button className="icon-btn">
              <MoreHorizontal size={17} />
            </button>
          </div>
        ))}
      </div>
    </>
  );
}
function SettingsPage() {
  return (
    <>
      <PageHeader
        eyebrow="ADMINISTRATION"
        title="Application settings"
        desc="Configure operational defaults and application preferences."
      />
      <div className="panel settings-panel">
        <h2>Workflow settings</h2>
        {[
          [
            "Require observations for partial completion",
            "Inspectors must describe completed and outstanding work.",
          ],
          [
            "AI output requires human approval",
            "AI-generated checklists and summaries remain drafts until reviewed.",
          ],
          [
            "Enable audit history",
            "Record key case and visit activities for traceability.",
          ],
          [
            "Allow surprise follow-up visits",
            "Surprise inspections are visit types within an existing case.",
          ],
        ].map(([a, b]) => (
          <div className="setting-row">
            <div>
              <strong>{a}</strong>
              <small>{b}</small>
            </div>
            <input type="checkbox" defaultChecked />
          </div>
        ))}
      </div>
    </>
  );
}
function Modal({ title, onClose, children, wide }) {
  return (
    <div
      className="overlay"
      onMouseDown={(e) => e.target === e.currentTarget && onClose()}
    >
      <div className={`modal ${wide ? "wide" : ""}`}>
        <div className="modal-head">
          <h2>{title}</h2>
          <button className="icon-btn" onClick={onClose}>
            <X size={18} />
          </button>
        </div>
        {children}
      </div>
    </div>
  );
}
createRoot(document.getElementById("root")).render(<App />);
