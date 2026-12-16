import type { Bar, Schemas } from "../api/client";

type Quote = Schemas["QuoteOut"];
type Position = Schemas["PositionOut"];

const MINUTE = 60_000;

/**
 * The minute still forming, drawn from quotes. The server sends a bar only once its minute has
 * closed, so without this the last candle would lag up to a minute behind the price shown.
 */
export function nextForming(prev: Bar | null, closed: Bar[], assetId: number, price: string, at: string): Bar | null {
  const start = Math.floor(Date.parse(at) / MINUTE) * MINUTE;
  const last = closed[closed.length - 1];
  if (last && start < Date.parse(last.bar_end)) return prev; // that minute has already closed
  const p = Number(price);
  if (prev && prev.asset_id === assetId && Date.parse(prev.bar_start) === start) {
    return {
      ...prev,
      high: String(Math.max(Number(prev.high), p)),
      low: String(Math.min(Number(prev.low), p)),
      close: price,
    };
  }
  // A new minute opens where the last one closed, so the candles join up.
  const open = last && Date.parse(last.bar_end) === start ? last.close : price;
  return {
    asset_id: assetId,
    timeframe: "1m",
    bar_start: new Date(start).toISOString(),
    bar_end: new Date(start + MINUTE).toISOString(),
    open,
    high: String(Math.max(Number(open), p)),
    low: String(Math.min(Number(open), p)),
    close: price,
    volume: 0,
  };
}

/** Closed bars plus the forming one, when it is newer than all of them. */
export function withForming(closed: Bar[], forming: Bar | null): Bar[] {
  const last = closed[closed.length - 1];
  if (!forming || (last && forming.bar_start <= last.bar_start)) return closed;
  return [...closed, forming];
}

export function priceOf(quotes: Quote[] | undefined, assetId: number): number | null {
  const price = quotes?.find((q) => q.asset_id === assetId)?.price;
  return price ? Number(price) : null;
}

/** When the newest price of any coin arrived; null before the feed has delivered one. */
export function newestQuote(quotes: Quote[] | undefined): string | null {
  const times = (quotes ?? []).flatMap((q) => (q.quoted_at ? [q.quoted_at] : []));
  return times.length ? times.reduce((a, b) => (Date.parse(a) > Date.parse(b) ? a : b)) : null;
}

export function change24h(quote: Quote | undefined): number | null {
  if (!quote?.price || !quote.open_24h) return null;
  return Number(quote.price) / Number(quote.open_24h) - 1;
}

export interface Holding {
  assetId: number;
  symbol: string;
  quantity: number;
  avgCost: number;
  price: number;
  value: number;
  profit: number;
}

/** Positions valued at the live price (the server's last price until a quote arrives). */
export function holdings(positions: Position[], quotes: Quote[] | undefined): Holding[] {
  return positions.map((p) => {
    const quantity = Number(p.net_qty);
    const avgCost = Number(p.avg_cost);
    const price = priceOf(quotes, p.asset_id) ?? Number(p.last_price ?? p.avg_cost);
    return {
      assetId: p.asset_id, symbol: p.symbol, quantity, avgCost, price,
      value: quantity * price, profit: quantity * (price - avgCost),
    };
  });
}

/** The quantity a dollar amount buys, rounded down to the 4 decimals orders carry. */
export function quantityFor(amount: number, price: number): number {
  if (!(amount > 0) || !(price > 0)) return 0;
  return Math.floor((amount / price) * 10_000 + 1e-9) / 10_000;
}
