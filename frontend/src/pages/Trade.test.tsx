import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, test, vi } from "vitest";
import { Reply, fakeApi, renderApp, session } from "../test/fakeApi";

vi.mock("lightweight-charts", () => ({
  CandlestickSeries: {},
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

const account = session({ id: 11, mode: "live", bar_timeframe: "1m", end_at: null, status: "running", is_main: true,
  sim_time: "2026-12-14T15:00:00Z", start_at: "2026-12-14T10:00:00Z", asset_ids: [21, 22] });
const QUOTES = [
  { asset_id: 21, symbol: "BTC", name: "Bitcoin", price: "50000.0000", open_24h: "40000.0000", quoted_at: "2026-12-14T15:00:00Z" },
  { asset_id: 22, symbol: "ETH", name: "Ethereum", price: "2000.0000", open_24h: "2100.0000", quoted_at: "2026-12-14T15:00:00Z" },
];
const MINUTE = { asset_id: 21, timeframe: "1m", bar_start: "2026-12-14T14:58:00Z", bar_end: "2026-12-14T14:59:00Z",
  open: "49900.0000", high: "50100.0000", low: "49800.0000", close: "50000.0000", volume: 10 };

function routes(extra: Record<string, unknown> = {}) {
  return {
    "GET /api/account": account,
    "GET /api/market/quotes": QUOTES,
    "GET /api/sessions/{session_id}": account,
    "GET /api/sessions/{session_id}/portfolio": { cash: "9000.00", positions: [
      { asset_id: 21, symbol: "BTC", net_qty: "0.0200", avg_cost: "40000.0000", last_price: "49000.0000" }] },
    "GET /api/sessions/{session_id}/orders": [],
    "GET /api/sessions/{session_id}/bars": [MINUTE],
    ...extra,
  };
}

describe("Trade", () => {
  test("the home screen is the live account with its value and the markets", async () => {
    fakeApi(routes());
    renderApp("/");
    // 9000 cash + 0.02 BTC at the live 50,000 = 10,000.
    expect(await screen.findByText("$10,000.00")).toBeInTheDocument();
    expect(screen.getByText("Goal: double it to $20,000.00")).toBeInTheDocument();
    const markets = screen.getByRole("list");
    expect(within(markets).getByRole("button", { name: /BTC.*Bitcoin.*\$50,000\.00.*25\.00%/ })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Trade BTC" })).toBeInTheDocument();
    // Holdings: bought at 40,000, now 50,000.
    expect(screen.getByText("+$200.00")).toBeInTheDocument();
    expect(localStorage.getItem("tradeoff.activeSessionId")).toBe("11");
  });

  test("picking a coin switches the chart and the trade box", async () => {
    fakeApi(routes());
    renderApp("/trade");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: /ETH/ }));
    expect(screen.getByRole("heading", { name: "Trade ETH" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: /Ethereum/ })).toBeInTheDocument();
  });

  test("buying a dollar amount sends the coin quantity it buys", async () => {
    const spies = fakeApi(routes({
      "POST /api/sessions/{session_id}/orders": { id: 5, asset_id: 21, side: "buy", order_type: "market",
        quantity: "0.0100", limit_price: null, placed_at_sim: "2026-12-14T15:00:00Z", status: "pending", reject_reason: null },
    }));
    renderApp("/trade");
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText("Amount (USD)"), "500");
    expect(screen.getByText("0.01 BTC")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Buy BTC" }));
    await waitFor(() => expect(spies.POST).toHaveBeenCalled());
    expect(spies.POST.mock.calls[0][1]).toMatchObject({
      body: { asset_id: 21, side: "buy", quantity: "0.0100", order_type: "market", limit_price: null },
    });
  });

  test("more than the cash is caught before sending", async () => {
    const spies = fakeApi(routes());
    renderApp("/trade");
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText("Amount (USD)"), "9500");
    expect(screen.getByText("That is more than your cash.")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Buy BTC" }));
    expect(spies.POST).not.toHaveBeenCalled();
  });

  test("Max on the sell side sells the whole holding", async () => {
    const spies = fakeApi(routes({ "POST /api/sessions/{session_id}/orders": new Reply(409, { detail: { reason: "insufficient_position" } }) }));
    renderApp("/trade");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("radio", { name: "Sell" }));
    await user.click(screen.getByRole("button", { name: "Max" }));
    await user.click(screen.getByRole("button", { name: "Sell BTC" }));
    await waitFor(() => expect(spies.POST).toHaveBeenCalled());
    expect(spies.POST.mock.calls[0][1]).toMatchObject({ body: { side: "sell", quantity: "0.0200" } });
    expect(await screen.findByText("You don't hold enough to sell that many.")).toBeInTheDocument();
  });

  test("starting over asks first, then opens a new account", async () => {
    const spies = fakeApi(routes({ "POST /api/account/reset": { ...account, id: 12 } }));
    renderApp("/trade");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Start over" }));
    const dialog = screen.getByRole("dialog", { name: "Start over?" });
    await user.click(within(dialog).getByRole("button", { name: "Start over" }));
    await waitFor(() => expect(spies.POST).toHaveBeenCalledWith("/api/account/reset"));
  });
});

describe("Leaderboard", () => {
  test("ranks traders and marks the user", async () => {
    fakeApi({ "GET /api/leaderboard": [
      { rank: 1, display_name: "Ada", equity: "12500.00", return_pct: "25.00", is_me: true },
      { rank: 2, display_name: "Bilal", equity: "9800.00", return_pct: "-2.00", is_me: false },
    ] });
    renderApp("/leaderboard");
    expect(await screen.findByText("Ada (you)")).toBeInTheDocument();
    expect(screen.getByText("▼ 2.00%")).toBeInTheDocument();
  });
});
