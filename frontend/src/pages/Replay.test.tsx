import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, test, vi } from "vitest";
import { ASSETS, BAR, Reply, fakeApi, renderApp, session } from "../test/fakeApi";

vi.mock("lightweight-charts", () => ({
  CandlestickSeries: {},
  AreaSeries: {},
  createChart: () => ({
    addSeries: () => ({ setData: vi.fn() }),
    applyOptions: vi.fn(),
    timeScale: () => ({ fitContent: vi.fn(), setVisibleLogicalRange: vi.fn() }),
    remove: vi.fn(),
  }),
  createSeriesMarkers: () => ({ setMarkers: vi.fn() }),
}));

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

const summary = { id: 7, mode: "replay", bar_timeframe: "1d", start_at: "2025-01-02T05:00:00Z", end_at: "2025-03-01T05:00:00Z",
  sim_time: "2025-01-10T21:00:00Z", status: "paused", initial_cash: "10000.00", cash: "10000.00", asset_count: 2,
  created_at: "2026-12-14T10:00:00Z" };

function workspaceRoutes(extra: Record<string, unknown> = {}) {
  return {
    "GET /api/assets": ASSETS,
    "GET /api/sessions": [summary],
    "GET /api/sessions/{session_id}": session(),
    "GET /api/sessions/{session_id}/bars": [BAR],
    "GET /api/sessions/{session_id}/orders": [],
    "GET /api/sessions/{session_id}/portfolio": { cash: "10000.00", positions: [] },
    "GET /api/sessions/{session_id}/news": [{ id: 1, headline: "Alfa beats estimates", summary: null, source: "Demo",
      url: "https://example.com/n/1", published_at: "2025-01-09T12:00:00Z" }],
    ...extra,
  };
}

describe("Time Machine", () => {
  test("without sessions it offers to create one", async () => {
    fakeApi({ "GET /api/assets": ASSETS, "GET /api/sessions": [] });
    renderApp("/replay");
    expect(await screen.findByRole("button", { name: "Create your first session" })).toBeInTheDocument();
  });

  test("without market data it explains how to load it", async () => {
    fakeApi({ "GET /api/assets": [], "GET /api/sessions": [] });
    renderApp("/replay");
    expect(await screen.findByText("python -m app.ingest demo")).toBeInTheDocument();
  });

  test("opens the newest session with chart, news and controls", async () => {
    fakeApi(workspaceRoutes());
    renderApp("/replay");
    expect(await screen.findByText("Alfa beats estimates")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Play/ })).toBeEnabled();
    expect(await screen.findByRole("heading", { name: "Trade ALFA" })).toBeInTheDocument();
    expect(screen.getByRole("combobox", { name: "Stock" })).toHaveDisplayValue("ALFA — Alfa Teknoloji");
    expect(localStorage.getItem("tradeoff.activeSessionId")).toBe("7");
  });

  test("the ticket trades the stock picked on the chart", async () => {
    fakeApi(workspaceRoutes());
    renderApp("/replay");
    await screen.findByRole("heading", { name: "Trade ALFA" });
    const user = userEvent.setup();
    await user.selectOptions(screen.getByRole("combobox", { name: "Stock" }), "2");
    expect(screen.getByRole("heading", { name: "Trade BETA" })).toBeInTheDocument();
  });

  test("the ticket validates the quantity before sending", async () => {
    const spies = fakeApi(workspaceRoutes());
    renderApp("/replay");
    await screen.findByRole("heading", { name: "Trade ALFA" });
    const user = userEvent.setup();
    await user.type(screen.getByLabelText("Quantity"), "abc");
    await user.click(screen.getByRole("button", { name: "Place buy order" }));
    expect(screen.getByText("Enter a positive amount, up to 4 decimals.")).toBeInTheDocument();
    expect(spies.POST).not.toHaveBeenCalled();
  });

  test("placing an order sends the decimal quantity as text", async () => {
    const spies = fakeApi(workspaceRoutes({
      "POST /api/sessions/{session_id}/orders": { id: 1, asset_id: 1, side: "sell", order_type: "market", quantity: "2.5000",
        limit_price: null, placed_at_sim: "2025-01-10T21:00:00Z", status: "pending", reject_reason: null },
    }));
    renderApp("/replay");
    await screen.findByRole("heading", { name: "Trade ALFA" });
    const user = userEvent.setup();
    await user.click(screen.getByRole("radio", { name: "Sell" }));
    await user.type(screen.getByLabelText("Quantity"), "2.5");
    await user.click(screen.getByRole("button", { name: "Place sell order" }));
    await waitFor(() => expect(spies.POST).toHaveBeenCalledWith("/api/sessions/{session_id}/orders", {
      params: { path: { session_id: 7 } },
      body: { asset_id: 1, side: "sell", quantity: "2.5", order_type: "market", limit_price: null },
    }));
    expect(await screen.findByText(/placed\. It fills at the next bar's open/)).toBeInTheDocument();
  });

  test("play refused for missing limits opens the limits dialog", async () => {
    const withPeriod = session({ periods: [{ period_no: 1, starts_at: "2025-01-02T05:00:00Z", ends_at: "2025-02-01T05:00:00Z",
      max_buy_amount: null, max_sell_amount: null, max_orders: null, limits_set_at_sim: null }] });
    fakeApi(workspaceRoutes({
      "GET /api/sessions/{session_id}": withPeriod,
      "POST /api/sessions/{session_id}/play": new Reply(409, { detail: { reason: "limits_required" } }),
    }));
    renderApp("/replay");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: /Play/ }));
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByText("Limits for period 1 of 1")).toBeInTheDocument();
  });
});
