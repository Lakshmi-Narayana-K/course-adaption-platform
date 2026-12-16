const TOKEN_KEY = "course-adaptation-token";
const API_BASE = import.meta.env.VITE_API_BASE ?? "/api/v1";

export class ApiError extends Error {
  status: number;
  code?: string;
  fieldErrors?: Record<string, string[]>;

  constructor(status: number, message: string, code?: string, fieldErrors?: Record<string, string[]>) {
    super(message);
    this.status = status;
    this.code = code;
    this.fieldErrors = fieldErrors;
  }
}

export const tokenStore = {
  get: () => localStorage.getItem(TOKEN_KEY),
  set: (token: string) => localStorage.setItem(TOKEN_KEY, token),
  clear: () => localStorage.removeItem(TOKEN_KEY),
};

type Query = Record<string, string | number | boolean | undefined | null | string[]>;

export function buildQuery(query?: Query): string {
  if (!query) return "";
  const params = new URLSearchParams();
  Object.entries(query).forEach(([key, value]) => {
    if (value === undefined || value === null || value === "") return;
    if (Array.isArray(value)) {
      if (value.length) params.set(key, value.join(","));
      return;
    }
    params.set(key, String(value));
  });
  const text = params.toString();
  return text ? `?${text}` : "";
}

function messageFrom(body: unknown, status: number): { message: string; code?: string; fields?: Record<string, string[]> } {
  if (body && typeof body === "object") {
    const data = body as Record<string, unknown>;
    const nested = data.error;
    if (nested && typeof nested === "object") {
      const err = nested as Record<string, unknown>;
      const msg = typeof err.message === "string" ? err.message : `Request failed (${status})`;
      return { message: msg, code: typeof err.code === "string" ? err.code : undefined };
    }
    if (typeof data.detail === "string") {
      return { message: data.detail, code: typeof data.code === "string" ? data.code : undefined };
    }
    const fields = data as Record<string, string[]>;
    const first = Object.entries(fields)[0];
    if (first) {
      const [field, errors] = first;
      const text = Array.isArray(errors) ? errors.join(" ") : String(errors);
      return { message: field === "non_field_errors" ? text : `${field}: ${text}`, fields };
    }
  }
  if (typeof body === "string" && body.trim()) {
    return { message: body.trim().slice(0, 240) };
  }
  return { message: `Request failed (${status})` };
}

async function request<T>(method: string, path: string, body?: unknown, query?: Query): Promise<T> {
  const headers: Record<string, string> = { Accept: "application/json" };
  const token = tokenStore.get();
  if (token) headers.Authorization = `Token ${token}`;
  let payload: BodyInit | undefined;
  if (body instanceof FormData) {
    payload = body;
  } else if (body !== undefined) {
    headers["Content-Type"] = "application/json";
    payload = JSON.stringify(body);
  }
  const response = await fetch(`${API_BASE}${path}${buildQuery(query)}`, { method, headers, body: payload });
  if (response.status === 204) return undefined as T;
  const text = await response.text();
  let data: unknown = null;
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      data = text;
    }
  }
  if (!response.ok) {
    if (response.status === 401 && token) {
      tokenStore.clear();
      window.dispatchEvent(new CustomEvent("session-expired"));
    }
    const { message, code, fields } = messageFrom(data, response.status);
    throw new ApiError(response.status, message, code, fields);
  }
  if (data === null || data === undefined) return undefined as T;
  return data as T;
}

export const api = {
  get: <T>(path: string, query?: Query) => request<T>("GET", path, undefined, query),
  post: <T>(path: string, body?: unknown) => request<T>("POST", path, body),
  put: <T>(path: string, body?: unknown) => request<T>("PUT", path, body),
  patch: <T>(path: string, body: unknown) => request<T>("PATCH", path, body),
  delete: (path: string) => request<void>("DELETE", path),
};

/** Fetches a protected file (``/api/v1/...`` URL from the API) with the session token. */
export async function fetchFile(url: string): Promise<Blob> {
  const token = tokenStore.get();
  const response = await fetch(url, { headers: token ? { Authorization: `Token ${token}` } : {} });
  if (!response.ok) throw new ApiError(response.status, response.status === 404 ? "This file is not available to you." : `Could not load the file (${response.status}).`);
  return response.blob();
}

export async function downloadFile(url: string, filename: string): Promise<void> {
  const objectUrl = URL.createObjectURL(await fetchFile(url));
  const link = document.createElement("a");
  link.href = objectUrl;
  link.download = filename;
  link.click();
  URL.revokeObjectURL(objectUrl);
}

export function toFormData(values: Record<string, unknown>): FormData {
  const form = new FormData();
  Object.entries(values).forEach(([key, value]) => {
    if (value === undefined || value === null || value === "") return;
    if (Array.isArray(value)) {
      value.forEach((item) => form.append(key, String(item)));
    } else if (value instanceof Blob) {
      form.append(key, value);
    } else {
      form.append(key, String(value));
    }
  });
  return form;
}
