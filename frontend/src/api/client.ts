import createClient, { type Middleware } from "openapi-fetch";
import type { components, paths } from "./schema";

/** Every API type by name: S["QuoteOut"]. Generated from the backend; run `pnpm types` after changing it. */
export type S = components["schemas"];

export const API_BASE = (import.meta.env.VITE_API_BASE_URL ?? "").replace(/\/$/, "");
const TOKEN_KEY = "fp-token";
const BACK_KEY = "fp-token-back";

export const session = {
  get: () => localStorage.getItem(TOKEN_KEY),
  set: (token: string) => localStorage.setItem(TOKEN_KEY, token),
  clear: () => { localStorage.removeItem(TOKEN_KEY); localStorage.removeItem(BACK_KEY); },
  /** Work in another company. The page loads again, so nothing of the last one stays on screen or in memory. */
  enter: (token: string) => {
    session.set(token);
    window.location.assign("/");
  },
  /** Look into a client's workspace, and remember the way back. */
  visit: (token: string) => {
    localStorage.setItem(BACK_KEY, session.get() ?? "");
    session.enter(token);
  },
  /** Back from a visit. False if this was not one. */
  leave: () => {
    const back = localStorage.getItem(BACK_KEY);
    localStorage.removeItem(BACK_KEY);
    if (!back) return false;
    session.set(back);
    window.location.assign("/clients");
    return true;
  },
};

export class ApiError extends Error {
  readonly status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

function describe(status: number, body: unknown): string {
  const detail = (body as { detail?: unknown } | undefined)?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail) && detail.length) {
    const first = detail[0] as { loc?: (string | number)[]; msg?: string };
    const field = first.loc?.filter((p) => p !== "body").join(" ").replace(/_/g, " ");
    return field ? `Check ${field}: ${first.msg?.toLowerCase()}` : (first.msg ?? "Something in the form is not right");
  }
  return status >= 500 ? "The server hit a problem. Try again in a moment." : "That did not work. Try again.";
}

const auth: Middleware = {
  onRequest({ request }) {
    const token = session.get();
    if (token && !request.url.includes("/public/")) request.headers.set("Authorization", `Bearer ${token}`);
    return request;
  },
  async onResponse({ request, response }) {
    // Only if it was this session that was refused: a slow answer to an old one must not end a new one.
    if (response.status === 401 && request.headers.get("Authorization") === `Bearer ${session.get()}` && !request.url.includes("/auth/") && !request.url.includes("/public/")) {
      if (session.leave()) return;
      session.clear();
      window.dispatchEvent(new Event("fp-signed-out"));
    }
  },
};

export const client = createClient<paths>({ baseUrl: API_BASE });
client.use(auth);

type Result<T> = { data?: T; error?: unknown; response: Response };

/** Data, or a thrown ApiError whose message can be shown as is. */
export async function call<T>(request: Promise<Result<T>>): Promise<T> {
  let result: Result<T>;
  try {
    result = await request;
  } catch {
    throw new ApiError(0, "Can't reach the server. Check your connection.");
  }
  if (!result.response.ok) throw new ApiError(result.response.status, describe(result.response.status, result.error));
  return result.data as T;
}

/** File uploads: openapi-fetch needs telling how to turn the body into multipart. */
export function form(fields: Record<string, string | number | Blob | undefined | null>) {
  return {
    body: fields as never,
    bodySerializer: () => {
      const data = new FormData();
      for (const [key, value] of Object.entries(fields))
        if (value != null) data.append(key, value instanceof Blob ? value : String(value));
      return data;
    },
  };
}

export const fileUrl = (file: { url?: string | null }, download = false) =>
  file.url ? `${API_BASE}${file.url}${download ? "&download=true" : ""}` : undefined;
