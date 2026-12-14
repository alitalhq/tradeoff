import { describe, expect, test } from "vitest";
import type { Bar } from "../api/client";
import { holdings, nextForming, quantityFor, withForming } from "./live";

const closed = (start: string, close = "100"): Bar => ({
  asset_id: 1, timeframe: "1m", bar_start: start, bar_end: new Date(Date.parse(start) + 60_000).toISOString(),
  open: close, high: close, low: close, close, volume: 5,
});

describe("forming candle", () => {
  const last = closed("2026-12-14T15:00:00.000Z", "100");

  test("opens where the last closed minute ended and follows the price", () => {
    let f = nextForming(null, [last], 1, "101", "2026-12-14T15:01:05Z");
    expect(f).toMatchObject({ bar_start: "2026-12-14T15:01:00.000Z", open: "100", high: "101", low: "100", close: "101" });
    f = nextForming(f, [last], 1, "99.5", "2026-12-14T15:01:30Z");
    expect(f).toMatchObject({ open: "100", high: "101", low: "99.5", close: "99.5" });
  });

  test("a new minute starts a new candle", () => {
    const f = nextForming(nextForming(null, [last], 1, "101", "2026-12-14T15:01:05Z"), [last], 1, "102", "2026-12-14T15:02:01Z");
    expect(f).toMatchObject({ bar_start: "2026-12-14T15:02:00.000Z", open: "102", close: "102" });
  });

  test("a quote from a minute that has already closed changes nothing", () => {
    expect(nextForming(null, [last], 1, "101", "2026-12-14T15:00:30Z")).toBeNull();
  });

  test("is drawn after the closed bars, and dropped once its minute arrives closed", () => {
    const f = nextForming(null, [last], 1, "101", "2026-12-14T15:01:05Z")!;
    expect(withForming([last], f)).toEqual([last, f]);
    const arrived = closed("2026-12-14T15:01:00.000Z", "101");
    expect(withForming([last, arrived], f)).toEqual([last, arrived]);
  });
});

describe("holdings", () => {
  test("are valued at the live price, else the server's last price", () => {
    const positions = [
      { asset_id: 1, symbol: "BTC", net_qty: "0.5000", avg_cost: "100.0000", last_price: "110.0000" },
      { asset_id: 2, symbol: "ETH", net_qty: "2.0000", avg_cost: "10.0000", last_price: "9.0000" },
    ];
    const quotes = [{ asset_id: 1, symbol: "BTC", name: "Bitcoin", price: "120.0000", open_24h: "100.0000", quoted_at: "x" }];
    expect(holdings(positions, quotes).map((h) => [h.symbol, h.value, h.profit])).toEqual([["BTC", 60, 10], ["ETH", 18, -2]]);
  });
});

describe("quantityFor", () => {
  test("rounds down to four decimals so the cost never exceeds the amount", () => {
    expect(quantityFor(100, 46610.28)).toBe(0.0021);
    expect(quantityFor(10, 3)).toBe(3.3333);
    expect(quantityFor(0, 3)).toBe(0);
    expect(quantityFor(1, 0)).toBe(0);
  });
});
