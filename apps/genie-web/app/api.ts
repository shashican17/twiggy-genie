export type Line = { dish_id: string; name: string; quantity: number; unit_price_paise: number };
export type Bill = {
  items: Line[];
  subtotal_paise: number;
  delivery_fee_paise: number;
  tax_paise: number;
  total_paise: number;
  restaurant_name?: string;
  eta_minutes?: number;
};
export type Preview = Bill & { confirmation_id: string; high_value: boolean };
export type Step = { tool: string; ok: boolean; ms: number; result?: any };
export type Turn = { role: "user" | "genie"; text: string; trace?: Step[]; orderId?: string };

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

export type Session = { access: string; refresh?: string };
export type AgentEvent = { type: string; [key: string]: any };

export const readSession = (): Session | null =>
  JSON.parse(sessionStorage.getItem("session") ?? "null");
export const saveSession = (s: Session | null) =>
  s ? sessionStorage.setItem("session", JSON.stringify(s)) : sessionStorage.removeItem("session");

// Shared so parallel 401s refresh once: replaying a refresh token revokes the session.
let refreshing: Promise<void> | null = null;

async function refresh(token: string) {
  const res = await send("/api/v1/auth/refresh", undefined, { refresh_token: token });
  if (!res.ok) return saveSession(null);
  const data = await res.json();
  saveSession({ access: data.access_token, refresh: data.refresh_token });
}

const send = (url: string, token?: string, body?: unknown, method?: string) =>
  fetch(url, {
    method: method ?? (body ? "POST" : "GET"),
    headers: {
      "content-type": "application/json",
      ...(token && { authorization: `Bearer ${token}` }),
    },
    body: body ? JSON.stringify(body) : undefined,
  });

async function request(url: string, token?: string, body?: unknown, method?: string) {
  let res = await send(url, token && (readSession()?.access ?? token), body, method);
  const stored = token ? readSession()?.refresh : undefined;
  if (res.status === 401 && stored) {
    refreshing ??= refresh(stored).finally(() => (refreshing = null));
    await refreshing;
    res = await send(url, readSession()?.access, body, method);
  }
  if (!res.ok) {
    const data = await res.json().catch(() => null);
    throw new ApiError(res.status, data?.error?.message ?? "Request failed. Try again.");
  }
  return res;
}

export async function call<T>(
  url: string,
  token?: string,
  body?: unknown,
  method?: string,
): Promise<T> {
  return (await request(url, token, body, method)).json();
}

export async function stream(
  url: string,
  token: string,
  body: unknown,
  onEvent: (e: AgentEvent) => void,
  signal: AbortSignal,
) {
  const reader = (await request(url, token, body)).body!
    .pipeThrough(new TextDecoderStream())
    .getReader();
  // Cancelling closes the connection, which cancels the turn on the server.
  signal.addEventListener("abort", () => reader.cancel());
  let buffer = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) return;
    const events = (buffer + value).split("\n\n");
    buffer = events.pop()!;
    for (const e of events) if (e.startsWith("data: ")) onEvent(JSON.parse(e.slice(6)));
  }
}

export const rupees = (paise: number) => `₹${(paise / 100).toFixed(2)}`;
