import type { QueryClient } from "@tanstack/react-query";
import type { Bar, NewsItem, Schemas } from "../api/client";
import { queryKeys } from "../api/hooks";
import type { ServerMessage } from "../api/ws";

const MAX_NEWS = 200;

/** Insert or replace a bar in a chart series kept oldest first. */
export function mergeBar(bars: Bar[] | undefined, bar: Bar): Bar[] | undefined {
  if (!bars) return bars;
  const last = bars[bars.length - 1];
  if (!last || bar.bar_start > last.bar_start) return [...bars, bar];
  if (bar.bar_start === last.bar_start) return [...bars.slice(0, -1), bar];
  if (bars.some((b) => b.bar_start === bar.bar_start)) return bars;
  return [...bars, bar].sort((a, b) => a.bar_start.localeCompare(b.bar_start));
}

function prependNews(items: NewsItem[] | undefined, item: NewsItem): NewsItem[] | undefined {
  if (!items || items.some((n) => n.id === item.id)) return items;
  return [item, ...items].slice(0, MAX_NEWS);
}

/**
 * Fold one socket message into the cached queries of a session, so every screen showing that session
 * stays current without polling. Ledger changes (fills, splits) refetch, since only the server knows
 * the resulting balances.
 */
export function applyMessage(client: QueryClient, sessionId: number, message: ServerMessage): void {
  switch (message.type) {
    case "clock": {
      client.setQueryData<Schemas["SessionOut"]>(queryKeys.session(sessionId), (current) =>
        current ? { ...current, sim_time: message.sim_time, status: message.status } : current,
      );
      if (message.status === "finished") client.invalidateQueries({ queryKey: queryKeys.sessions });
      // Positions are valued at the latest visible close, which moves with the clock.
      client.invalidateQueries({ queryKey: queryKeys.portfolio(sessionId) });
      break;
    }
    case "bar": {
      for (const timeframe of ["1m", "1h", "1d"] as const) {
        if (timeframe !== message.bar.timeframe) continue;
        client.setQueryData<Bar[]>(queryKeys.bars(sessionId, message.asset_id, timeframe), (bars) =>
          mergeBar(bars, message.bar as Bar),
        );
      }
      break;
    }
    case "quote": {
      client.setQueryData<Schemas["QuoteOut"][]>(queryKeys.quotes, (quotes) =>
        quotes?.map((q) =>
          q.asset_id === message.asset_id && (!q.quoted_at || q.quoted_at <= message.quoted_at)
            ? { ...q, price: message.price, open_24h: message.open_24h, quoted_at: message.quoted_at }
            : q,
        ),
      );
      break;
    }
    case "news": {
      // The message doesn't say which stocks it mentions: extend the unfiltered feed, refetch the rest.
      const item = message.item as NewsItem;
      client.setQueryData<NewsItem[]>(queryKeys.news(sessionId, null), (items) => prependNews(items, item));
      client.invalidateQueries({
        predicate: (q) => q.queryKey[0] === "session" && q.queryKey[1] === sessionId && q.queryKey[2] === "news"
          && q.queryKey[3] !== null,
      });
      break;
    }
    case "fill":
    case "adjustment":
      client.invalidateQueries({ queryKey: queryKeys.orders(sessionId) });
      client.invalidateQueries({ queryKey: queryKeys.portfolio(sessionId) });
      client.invalidateQueries({ queryKey: queryKeys.report(sessionId) });
      client.invalidateQueries({ queryKey: queryKeys.equity(sessionId) });
      break;
    case "period":
      client.invalidateQueries({ queryKey: queryKeys.session(sessionId), exact: true });
      break;
    case "decision":
      client.invalidateQueries({ queryKey: ["competitions"] });
      break;
  }
}
