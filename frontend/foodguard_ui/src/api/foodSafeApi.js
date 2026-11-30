import { request } from "./http";
import { mockApi } from "./mockApi";

const useMock =
  (import.meta.env.VITE_DATA_MODE || "mock").toLowerCase() !== "api";
const api = {
  searchEstablishments: (search = "") =>
    request(`/establishments?search=${encodeURIComponent(search)}`),
  getEstablishment: (id) =>
    request(`/establishments/${encodeURIComponent(id)}`),
  getInspectionHistory: (id) =>
    request(`/establishments/${encodeURIComponent(id)}/inspections`),
  listCases: () => request("/cases"),
  getCase: (id) => request(`/cases/${encodeURIComponent(id)}`),
  createCase: (payload) =>
    request("/cases", { method: "POST", body: JSON.stringify(payload) }),
  assignInspector: (id, payload) =>
    request(`/cases/${encodeURIComponent(id)}/assignment`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  getActions: (id) => request(`/cases/${encodeURIComponent(id)}/actions`),
  generateActionDraft: (id, payload = {}) =>
    request(`/cases/${encodeURIComponent(id)}/actions/generate`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  submitVisit: (id, payload) =>
    request(`/cases/${encodeURIComponent(id)}/visits`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  closeCase: (id, payload) =>
    request(`/cases/${encodeURIComponent(id)}/close`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getAnalyticsOverview: () => request("/analytics/overview"),
};

// The exported facade keeps components independent of the selected data source.
export const foodSafeApi = new Proxy(
  {},
  {
    get(_target, method) {
      if (
        typeof mockApi[method] !== "function" ||
        typeof api[method] !== "function"
      )
        return undefined;
      return (...args) =>
        useMock ? mockApi[method](...args) : api[method](...args);
    },
  },
);
export const dataMode = useMock ? "mock" : "api";
