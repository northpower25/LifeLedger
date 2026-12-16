import { invoke, isTauri } from "@tauri-apps/api/core";

export type FhirResource = {
  resourceType: string;
  id: string;
  [key: string]: unknown;
};

const API = "http://127.0.0.1:8765/api/v1";
const SESSION_EXPIRED_EVENT = "lifeledger:session-expired";

function requestError(body: Record<string, unknown>, status: number): Error {
  const validation = Array.isArray(body?.validation_errors)
    ? body.validation_errors
      .filter((item): item is { field: string; reason: string } =>
        typeof item === "object" && item !== null
      )
      .map((item) => `${item.field}: ${item.reason}`)
      .join(", ")
    : "";
  const base = typeof body?.detail === "string" ? body.detail : `request_failed_${status}`;
  const correlation = typeof body?.correlation_id === "string"
    ? ` [${body.correlation_id}]`
    : "";
  const detail = `${validation ? `${base} (${validation})` : base}${correlation}`;
  if (detail === "session_expired" || detail === "session_required") {
    window.dispatchEvent(new CustomEvent(SESSION_EXPIRED_EVENT));
  }
  return new Error(detail);
}

function parseReplyBody(body: string): Record<string, unknown> {
  if (!body) return {};
  try {
    const parsed = JSON.parse(body);
    return typeof parsed === "object" && parsed !== null
      ? parsed as Record<string, unknown>
      : {};
  } catch {
    return {};
  }
}

export async function api<T>(
  path: string,
  options: RequestInit = {},
  token?: string,
): Promise<T> {
  const headers = new Headers(options.headers);
  if (options.body) headers.set("Content-Type", "application/json");
  if (token) headers.set("Authorization", `Bearer ${token}`);
  if (isTauri()) {
    const reply = await invoke<{ status: number; body: string }>("api_request", {
      request: {
        method: options.method ?? "GET",
        path: `/api/v1${path}`,
        body: typeof options.body === "string" ? options.body : undefined,
        authorization: headers.get("Authorization") ?? undefined,
      },
    });
    if (reply.status < 200 || reply.status >= 300) {
      const body = parseReplyBody(reply.body);
      throw requestError(body, reply.status);
    }
    if (reply.status === 204) return undefined as T;
    return JSON.parse(reply.body) as T;
  }

  const response = await fetch(`${API}${path}`, { ...options, headers });
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw requestError(body, response.status);
  }
  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}
