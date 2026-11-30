// Demo fixtures only. Replace with real FastAPI responses when the backend is ready.
const establishments = [
  {
    id: "EST-DEMO-001",
    name: "Harbor & Grain Kitchen",
    address: "1842 N Damen Ave, Chicago, IL 60647",
    risk: "High",
    latest_result: "Fail",
  },
  {
    id: "EST-DEMO-002",
    name: "Juniper Street Cafe",
    address: "721 W Randolph St, Chicago, IL 60661",
    risk: "Medium",
    latest_result: "Pass",
  },
  {
    id: "EST-DEMO-003",
    name: "Lakeview Market & Deli",
    address: "935 W Belmont Ave, Chicago, IL 60657",
    risk: "Low",
    latest_result: "Pass",
  },
];
const cases = [
  {
    id: "CASE-DEMO-0148",
    establishment_id: "EST-DEMO-001",
    establishment_name: "Harbor & Grain Kitchen",
    status: "Awaiting visit",
    priority: "High",
    assigned_inspector: "Maya Patel",
    due_date: "2026-12-03",
    action_count: 6,
    completed_count: 2,
  },
  {
    id: "CASE-DEMO-0147",
    establishment_id: "EST-DEMO-002",
    establishment_name: "Juniper Street Cafe",
    status: "In progress",
    priority: "Medium",
    assigned_inspector: "Daniel Brooks",
    due_date: "2026-12-05",
    action_count: 4,
    completed_count: 2,
  },
];
const clone = (value) => JSON.parse(JSON.stringify(value));
const delay = () => new Promise((resolve) => setTimeout(resolve, 120));

export const mockApi = {
  async searchEstablishments(search = "") {
    await delay();
    const q = search.trim().toLowerCase();
    return clone(
      establishments.filter((x) =>
        `${x.name} ${x.id} ${x.address}`.toLowerCase().includes(q),
      ),
    );
  },
  async getEstablishment(id) {
    await delay();
    return clone(establishments.find((x) => x.id === id) || null);
  },
  async getInspectionHistory(establishmentId) {
    await delay();
    // No synthetic inspection history is returned: add fixtures only when clearly labelled.
    return { items: [], establishment_id: establishmentId, demo: true };
  },
  async listCases() {
    await delay();
    return clone(cases);
  },
  async getCase(caseId) {
    await delay();
    return clone(cases.find((x) => x.id === caseId) || null);
  },
  async createCase(payload) {
    await delay();
    const created = {
      id: `CASE-DEMO-${Date.now()}`,
      status: "Draft",
      ...payload,
    };
    cases.unshift(created);
    return clone(created);
  },
  async assignInspector(caseId, payload) {
    await delay();
    const item = cases.find((x) => x.id === caseId);
    if (!item) throw new Error("Demo case not found");
    Object.assign(item, payload);
    return clone(item);
  },
  async getActions(caseId) {
    await delay();
    return { case_id: caseId, items: [], demo: true };
  },
  async generateActionDraft(caseId) {
    await delay();
    return {
      case_id: caseId,
      status: "draft",
      items: [],
      advisory: true,
      demo: true,
    };
  },
  async submitVisit(caseId, payload) {
    await delay();
    return {
      id: `VISIT-DEMO-${Date.now()}`,
      case_id: caseId,
      status: "submitted",
      ...payload,
      demo: true,
    };
  },
  async closeCase(caseId, payload) {
    await delay();
    return { case_id: caseId, status: "closed", ...payload, demo: true };
  },
  async getAnalyticsOverview() {
    await delay();
    return {
      demo: true,
      message:
        "Connect this view to approved Gold aggregates or an analytics endpoint.",
    };
  },
};
