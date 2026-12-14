import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render } from "@testing-library/react";
import { RouterProvider, createMemoryRouter } from "react-router";
import { vi } from "vitest";
import { meKey } from "../api/auth";
import { api } from "../api/client";
import { ToastProvider } from "../components/ui/Toast";
import { routes } from "../routes";
import { ActiveSessionProvider } from "../session/ActiveSession";

type Options = { params?: { path?: Record<string, unknown>; query?: Record<string, unknown> }; body?: unknown };
type Handler = unknown;
export type Routes = Record<string, Handler>;

/** A reply the handler can return to simulate an HTTP error. */
export class Reply {
  constructor(public status: number, public body: unknown) {}
}

/**
 * Answer openapi-fetch calls from a table keyed "METHOD /path/{param}". Unknown routes answer 404,
 * so a test only lists what the screen should be calling. Returns the spies to assert on.
 */
export function fakeApi(table: Routes) {
  const answer = (method: string) => async (path: string, options: Options = {}) => {
    const key = `${method} ${path}`;
    if (!(key in table)) {
      return { data: undefined, error: { detail: "not found" }, response: new Response(null, { status: 404 }) };
    }
    const entry = table[key];
    const result = typeof entry === "function" ? (entry as (o: Options) => unknown)(options) : entry;
    if (result instanceof Reply) {
      return { data: undefined, error: result.body, response: new Response(null, { status: result.status }) };
    }
    return { data: result, error: undefined, response: new Response(null, { status: 200 }) };
  };
  return {
    GET: vi.spyOn(api, "GET").mockImplementation(answer("GET") as never),
    POST: vi.spyOn(api, "POST").mockImplementation(answer("POST") as never),
    PUT: vi.spyOn(api, "PUT").mockImplementation(answer("PUT") as never),
    DELETE: vi.spyOn(api, "DELETE").mockImplementation(answer("DELETE") as never),
  };
}

/** Sockets never connect in tests; the layout's session socket just sits in "connecting". */
class SilentSocket {
  readyState = 0;
  onopen = null;
  onmessage = null;
  onclose = null;
  onerror = null;
  close() {}
  send() {}
  addEventListener() {}
  removeEventListener() {}
}

export function renderApp(path: string) {
  vi.stubGlobal("WebSocket", SilentSocket);
  const router = createMemoryRouter(routes, { initialEntries: [path] });
  const client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  client.setQueryData(meKey, { id: 1, email: "ada@example.com", display_name: "Ada" });
  render(
    <QueryClientProvider client={client}>
      <ActiveSessionProvider>
        <ToastProvider>
          <RouterProvider router={router} />
        </ToastProvider>
      </ActiveSessionProvider>
    </QueryClientProvider>,
  );
  return { router, client };
}

export const ASSETS = [
  { id: 1, symbol: "ALFA", name: "Alfa Teknoloji", sector: "Technology", exchange: "DEMO" },
  { id: 2, symbol: "BETA", name: "Beta Yazılım", sector: "Technology", exchange: "DEMO" },
];

export function session(overrides: Record<string, unknown> = {}) {
  return {
    id: 7, mode: "replay", bar_timeframe: "1d", start_at: "2025-01-02T05:00:00Z", end_at: "2025-03-01T05:00:00Z",
    sim_time: "2025-01-10T21:00:00Z", status: "paused", speed: "2", initial_cash: "10000.00", portfolio_id: 3,
    periods: [], asset_ids: [1, 2], ...overrides,
  };
}

export const BAR = {
  asset_id: 1, timeframe: "1d", bar_start: "2025-01-10T14:30:00Z", bar_end: "2025-01-10T21:00:00Z",
  open: "100.0000", high: "102.0000", low: "99.0000", close: "101.0000", volume: 1000,
};
