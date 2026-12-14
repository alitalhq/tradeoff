import { QueryClient } from "@tanstack/react-query";
import { describe, expect, test } from "vitest";
import type { Bar } from "../api/client";
import { queryKeys } from "../api/hooks";
import { applyMessage, mergeBar } from "./stream";

const bar = (start: string, close = "1.0000"): Bar => ({
  asset_id: 1, timeframe: "1d", bar_start: start, bar_end: start, open: close, high: close, low: close, close, volume: 1,
});

describe("mergeBar", () => {
  test("appends a newer bar and replaces one with the same start", () => {
    const a = bar("2025-01-02T14:30:00Z");
    const b = bar("2025-01-03T14:30:00Z");
    expect(mergeBar([a], b)).toEqual([a, b]);
    const revised = bar("2025-01-03T14:30:00Z", "2.0000");
    expect(mergeBar([a, b], revised)).toEqual([a, revised]);
  });

  test("keeps order for a late bar and ignores duplicates", () => {
    const a = bar("2025-01-02T14:30:00Z");
    const b = bar("2025-01-03T14:30:00Z");
    const c = bar("2025-01-06T14:30:00Z");
    expect(mergeBar([a, c], b)).toEqual([a, b, c]);
    expect(mergeBar([a, b, c], b)).toEqual([a, b, c]);
  });

  test("leaves an unloaded series alone", () => {
    expect(mergeBar(undefined, bar("2025-01-02T14:30:00Z"))).toBeUndefined();
  });
});

describe("applyMessage", () => {
  test("clock messages move the cached session", () => {
    const client = new QueryClient();
    client.setQueryData(queryKeys.session(7), { id: 7, sim_time: "2025-01-02T21:00:00Z", status: "running" });
    applyMessage(client, 7, { type: "clock", sim_time: "2025-01-03T21:00:00Z", status: "paused" } as never);
    expect(client.getQueryData(queryKeys.session(7))).toMatchObject({ sim_time: "2025-01-03T21:00:00Z", status: "paused" });
  });

  test("bar messages extend only the matching timeframe", () => {
    const client = new QueryClient();
    const first = bar("2025-01-02T14:30:00Z");
    client.setQueryData(queryKeys.bars(7, 1, "1d"), [first]);
    client.setQueryData(queryKeys.bars(7, 1, "1h"), []);
    const next = bar("2025-01-03T14:30:00Z");
    applyMessage(client, 7, { type: "bar", asset_id: 1, bar: next } as never);
    expect(client.getQueryData(queryKeys.bars(7, 1, "1d"))).toEqual([first, next]);
    expect(client.getQueryData(queryKeys.bars(7, 1, "1h"))).toEqual([]);
  });

  test("news is prepended once to the unfiltered feed", () => {
    const client = new QueryClient();
    const old = { id: 1, headline: "old" };
    client.setQueryData(queryKeys.news(7, null), [old]);
    const item = { id: 2, headline: "new" };
    applyMessage(client, 7, { type: "news", item } as never);
    applyMessage(client, 7, { type: "news", item } as never);
    expect(client.getQueryData(queryKeys.news(7, null))).toEqual([item, old]);
  });

  test("fills mark orders and the portfolio stale", () => {
    const client = new QueryClient();
    client.setQueryData(queryKeys.orders(7), []);
    client.setQueryData(queryKeys.portfolio(7), { cash: "1" });
    applyMessage(client, 7, { type: "fill" } as never);
    expect(client.getQueryState(queryKeys.orders(7))?.isInvalidated).toBe(true);
    expect(client.getQueryState(queryKeys.portfolio(7))?.isInvalidated).toBe(true);
  });
});

describe("quote messages", () => {
  const quotes = () => [
    { asset_id: 1, symbol: "BTC", name: "Bitcoin", price: "100.0000", open_24h: "90.0000", quoted_at: "2026-12-14T15:00:01Z" },
    { asset_id: 2, symbol: "ETH", name: "Ethereum", price: null, open_24h: null, quoted_at: null },
  ];

  test("update that coin's price and leave the others", () => {
    const client = new QueryClient();
    client.setQueryData(queryKeys.quotes, quotes());
    applyMessage(client, 7, { type: "quote", asset_id: 2, price: "5.0000", open_24h: "4.0000",
      quoted_at: "2026-12-14T15:00:02Z" } as never);
    const [btc, eth] = client.getQueryData<ReturnType<typeof quotes>>(queryKeys.quotes)!;
    expect(btc.price).toBe("100.0000");
    expect(eth).toMatchObject({ price: "5.0000", open_24h: "4.0000" });
  });

  test("never replace a newer price with an older one", () => {
    const client = new QueryClient();
    client.setQueryData(queryKeys.quotes, quotes());
    applyMessage(client, 7, { type: "quote", asset_id: 1, price: "99.0000", open_24h: "90.0000",
      quoted_at: "2026-12-14T15:00:00Z" } as never);
    expect(client.getQueryData<ReturnType<typeof quotes>>(queryKeys.quotes)![0].price).toBe("100.0000");
  });
});
