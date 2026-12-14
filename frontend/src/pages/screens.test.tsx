import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, test, vi } from "vitest";
import { ASSETS, Reply, fakeApi, renderApp, session } from "../test/fakeApi";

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
  sim_time: "2025-02-10T21:00:00Z", status: "paused", initial_cash: "10000.00", cash: "10500.00", asset_count: 2,
  created_at: "2026-12-14T10:00:00Z" };

const report = {
  as_of: "2025-02-10T21:00:00Z",
  benchmark_pct: "3.10",
  scorecard: {
    initial_cash: "10000.00", cash: "10500.00", market_value: "0.00", equity: "10500.00", return_pct: "5.00",
    realized_pnl: "500.00", dividends: "0.00", closed_trades: 1, wins: 1, losses: 0, win_rate_pct: "100.00",
    avg_win: "500.00", avg_loss: null, profit_factor: null, max_drawdown_pct: "1.20", orders_placed: 2,
    orders_filled: 2, orders_rejected: 0, fees: "0.00",
  },
  summary: [{ code: "benchmark", text: "You beat buy-and-hold by 1.90 points." }],
  trades: [{
    id: 1, asset_id: 1, symbol: "ALFA", name: "Alfa Teknoloji", opened_at: "2025-01-06T21:00:00Z",
    closed_at: "2025-02-03T21:00:00Z", quantity: "10.0000", exit_price: "150.0000", pnl: "500.00", post_move_pct: "-2.00",
    findings: [{ code: "result", text: "Closed with a $500.00 gain." }, { code: "good_exit", text: "The price fell after you sold." }],
    comment: null, news: [],
  }],
  comment: null,
};

describe("Portfolio", () => {
  test("shows the scorecard, rule findings and closed trades", async () => {
    fakeApi({
      "GET /api/sessions": [summary],
      "POST /api/sessions/{session_id}/report/refresh": report,
      "GET /api/sessions/{session_id}/equity": [],
      "GET /api/sessions/{session_id}/portfolio": { cash: "10500.00", positions: [] },
      "GET /api/llm-models": [{ id: 1, provider: "Anthropic", model_code: "claude-x", knowledge_cutoff: "2025-01-01" }],
      "GET /api/credentials": [],
    });
    renderApp("/portfolio");
    expect(await screen.findByText("+5.00%")).toBeInTheDocument();
    expect(screen.getByText("buy & hold +3.10%")).toBeInTheDocument();
    expect(screen.getByText("You beat buy-and-hold by 1.90 points.")).toBeInTheDocument();
    expect(screen.getByText("Closed with a $500.00 gain.")).toBeInTheDocument();
    expect(screen.getByText("The price fell after you sold.")).toBeInTheDocument();
    // No key saved: the coach points to the Arena instead of offering a model.
    expect(await screen.findByText(/Add an API key in the/)).toBeInTheDocument();
    expect(screen.getAllByRole("link", { name: "Arena" }).some((a) => a.getAttribute("href") === "/arena?tab=keys")).toBe(true);
  });

  test("asks the AI coach with the chosen model and shows the failure reason", async () => {
    const spies = fakeApi({
      "GET /api/sessions": [summary],
      "POST /api/sessions/{session_id}/report/refresh": report,
      "GET /api/sessions/{session_id}/equity": [],
      "GET /api/sessions/{session_id}/portfolio": { cash: "10500.00", positions: [] },
      "GET /api/llm-models": [{ id: 4, provider: "Anthropic", model_code: "claude-x", knowledge_cutoff: "2025-01-01" }],
      "GET /api/credentials": [{ id: 1, provider: "Anthropic", key_last4: "abcd", created_at: "2026-12-14T10:00:00Z" }],
      "POST /api/sessions/{session_id}/report/commentary": new Reply(502, { detail: { reason: "llm_error" } }),
    });
    renderApp("/portfolio");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: /Get feedback/ }));
    await waitFor(() => expect(spies.POST).toHaveBeenCalledWith("/api/sessions/{session_id}/report/commentary", {
      params: { path: { session_id: 7 } }, body: { model_id: 4, language: "en" },
    }));
    expect(await screen.findByText(/The AI provider returned an error/)).toBeInTheDocument();
  });

  test("without sessions it points to the Time Machine", async () => {
    fakeApi({ "GET /api/sessions": [] });
    renderApp("/portfolio");
    expect(await screen.findByRole("link", { name: "Open the Time Machine" })).toBeInTheDocument();
  });
});

describe("Live", () => {
  test("explains the missing Alpaca keys", async () => {
    fakeApi({
      "GET /api/live/status": { configured: false, feed: "iex", streams: {} },
      "GET /api/sessions": [],
      "GET /api/assets": ASSETS,
    });
    renderApp("/live");
    expect(await screen.findByText("Live data isn't set up")).toBeInTheDocument();
  });

  test("a running live session can be ended", async () => {
    const live = { ...summary, id: 9, mode: "live", bar_timeframe: "1m", end_at: null, status: "running" };
    const spies = fakeApi({
      "GET /api/live/status": { configured: true, feed: "iex", streams: { bars: { connected: true, symbols: ["ALFA"], last_message_at: null, error: null } } },
      "GET /api/sessions": [live],
      "GET /api/assets": ASSETS,
      "GET /api/sessions/{session_id}": session({ id: 9, mode: "live", bar_timeframe: "1m", end_at: null, status: "running" }),
      "GET /api/sessions/{session_id}/bars": [],
      "GET /api/sessions/{session_id}/orders": [],
      "GET /api/sessions/{session_id}/portfolio": { cash: "10000.00", positions: [] },
      "GET /api/sessions/{session_id}/news": [],
      "POST /api/sessions/{session_id}/stop": session({ id: 9, mode: "live", status: "finished" }),
    });
    renderApp("/live");
    expect(await screen.findByText("streaming 1 stock")).toBeInTheDocument();
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: /End session/ }));
    await waitFor(() => expect(spies.POST).toHaveBeenCalledWith("/api/sessions/{session_id}/stop", {
      params: { path: { session_id: 9 } },
    }));
  });
});

describe("Arena", () => {
  test("lists competitions and switches to the keys tab", async () => {
    fakeApi({
      "GET /api/competitions": [{ id: 3, created_by: 1, anonymized: true, status: "created", start_at: "2025-01-02T05:00:00Z",
        end_at: "2025-03-01T05:00:00Z", competitors: 2 }],
      "GET /api/credentials": [],
    });
    renderApp("/arena");
    const link = await screen.findByRole("link", { name: /Competition #3/ });
    expect(link).toHaveAttribute("href", "/arena/3");
    expect(within(link).getByText("open to join")).toBeInTheDocument();
    await userEvent.setup().click(screen.getByRole("tab", { name: /API keys/ }));
    expect(await screen.findByLabelText("Anthropic API key")).toBeInTheDocument();
  });

  test("saving a key sends it to the provider's route", async () => {
    const spies = fakeApi({
      "GET /api/credentials": [],
      "PUT /api/credentials/{provider}": { id: 1, provider: "OpenAI", key_last4: "7890", created_at: "2026-12-14T10:00:00Z" },
    });
    renderApp("/arena?tab=keys");
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText("OpenAI API key"), "sk-test-1234567890");
    const row = screen.getByLabelText("OpenAI API key").closest("form")!;
    await user.click(within(row).getByRole("button", { name: "Save" }));
    await waitFor(() => expect(spies.PUT).toHaveBeenCalledWith("/api/credentials/{provider}", {
      params: { path: { provider: "openai" } }, body: { api_key: "sk-test-1234567890" },
    }));
  });

  test("a competition page shows standings and the decision log", async () => {
    fakeApi({
      "GET /api/competitions/{competition_id}": {
        id: 3, session_id: 20, created_by: 1, anonymized: false, contaminated: false, decision_interval_hours: 24,
        start_at: "2025-01-02T05:00:00Z", end_at: "2025-03-01T05:00:00Z", sim_time: "2025-01-10T21:00:00Z", status: "running",
        assets: [{ asset_id: 1, symbol: "ALFA" }],
        competitors: [{ competitor_id: 5, agent_id: 2, name: "Momentum", owner_user_id: 1, is_human: false, disabled_at_sim: null }],
      },
      "GET /api/competitions/{competition_id}/standings": [{ competitor_id: 5, agent_id: 2, name: "Momentum", owner_user_id: 1,
        equity: "10250.00", return_pct: "2.50", max_drawdown_pct: "0.80", trade_count: 3, contaminated: false, disabled_at_sim: null }],
      "GET /api/competitions/{competition_id}/decisions": [{ id: 1, sim_time: "2025-01-03T21:00:00Z", rationale: "Bought ALFA on momentum.",
        orders: 1, error: null, prompt_tokens: 900, completion_tokens: 100 }],
    });
    renderApp("/arena/3");
    expect(await screen.findByText("+2.50%")).toBeInTheDocument();
    expect(await screen.findByText("Bought ALFA on momentum.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Pause/ })).toBeInTheDocument();
  });
});
