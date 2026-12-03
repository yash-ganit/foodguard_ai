import { getStoredKey, clearStoredKey } from "./keyStore.js";

const API_BASE_URL = (
  import.meta.env.VITE_API_BASE_URL || "http://localhost:8000/api"
).replace(/\/$/, "");

export class ApiError extends Error {
  constructor(message, status, detail) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
  }
}

export class UnauthorizedError extends ApiError {
  constructor(message = "Unauthorized: a valid API key is required.", detail) {
    super(message, 401, detail);
    this.name = "UnauthorizedError";
  }
}

const unauthorizedHandlers = new Set();

/** Register a handler invoked whenever a request returns 401. */
export function onUnauthorized(handler) {
  unauthorizedHandlers.add(handler);
  return () => unauthorizedHandlers.delete(handler);
}

async function readJson(response) {
  try {
    return await response.json();
  } catch {
    return null;
  }
}

function messageFor(result, status) {
  if (result && typeof result.detail === "string") return result.detail;
  return `API request failed (${status})`;
}

async function request(path, { method = "GET", data } = {}) {
  const apiKey = getStoredKey();
  const headers = {};
  if (data !== undefined) headers["Content-Type"] = "application/json";
  if (apiKey) headers["X-API-Key"] = apiKey;

  const response = await fetch(`${API_BASE_URL}${path}`, {
    method,
    headers,
    body: data === undefined ? undefined : JSON.stringify(data),
  });
  const result = await readJson(response);

  if (!response.ok) {
    if (response.status === 401) {
      clearStoredKey();
      unauthorizedHandlers.forEach((handler) => handler());
      throw new UnauthorizedError(
        (result && typeof result.detail === "string" && result.detail) ||
          undefined,
        result,
      );
    }
    throw new ApiError(messageFor(result, response.status), response.status, result);
  }

  return result;
}

export function apiGet(path) {
  return request(path);
}

export function apiSend(path, method, data) {
  return request(path, { method, data });
}

/** POST /api/auth/login — verifies the key before it is stored. */
export async function apiLogin(apiKey) {
  return request("/auth/login", {
    method: "POST",
    data: { api_key: apiKey },
  });
}

export { API_BASE_URL };
