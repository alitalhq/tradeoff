import { useMemo } from "react";
import type { Schemas } from "../api/client";
import { useBars, useOrders } from "../api/hooks";
import { PriceChart, type TradeMarker } from "../components/PriceChart";
import { Card } from "../components/ui/Card";
import { Select } from "../components/ui/Select";
import { ErrorNotice, Spinner } from "../components/ui/States";
import { formatChange, formatMoney } from "../lib/format";

type Session = Schemas["SessionOut"];
type Asset = Schemas["AssetOut"];

/** Candles of one session stock as of the session clock, with the user's fills marked on them. */
export function ChartPanel({ session, assets, assetId, onAssetChange }: {
  session: Session;
  assets: Asset[];
  assetId: number | null;
  onAssetChange: (id: number) => void;
}) {
  const bars = useBars(session.id, assetId, session.bar_timeframe);
  const orders = useOrders(session.id);
  const markers = useMemo<TradeMarker[]>(
    () =>
      (orders.data ?? [])
        .filter((o) => o.asset_id === assetId && o.status === "filled" && o.fill_price && o.filled_at_sim)
        .map((o) => ({ time: o.filled_at_sim!, side: o.side as "buy" | "sell", price: Number(o.fill_price).toFixed(2) })),
    [orders.data, assetId],
  );
  const data = bars.data ?? [];
  const last = data[data.length - 1];
  const prev = data[data.length - 2];
  const change = last && prev ? Number(last.close) / Number(prev.close) - 1 : 0;
  const asset = assets.find((a) => a.id === assetId);

  return (
    <Card>
      <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
        {assets.length > 1 ? (
          <Select
            label="Stock"
            className="w-64 [&>label]:sr-only"
            value={assetId ?? ""}
            onChange={(e) => onAssetChange(Number(e.target.value))}
            options={assets.map((a) => ({ value: String(a.id), label: `${a.symbol} — ${a.name}` }))}
          />
        ) : (
          <h2 className="text-sm font-semibold">{asset ? `${asset.symbol} — ${asset.name}` : "Chart"}</h2>
        )}
        {last && (
          <p className="flex items-baseline gap-2" title={`Last ${session.bar_timeframe} close`}>
            <span className="text-2xl font-semibold tabular-nums">{formatMoney(last.close)}</span>
            {prev && (
              <span className={`text-sm tabular-nums ${change > 0 ? "text-gain" : change < 0 ? "text-loss" : "text-muted"}`}>
                {formatChange(change)}
              </span>
            )}
          </p>
        )}
      </div>
      {bars.isPending && assetId !== null ? (
        <Spinner />
      ) : bars.isError ? (
        <ErrorNotice error={bars.error} onRetry={() => bars.refetch()} />
      ) : data.length === 0 ? (
        <p className="py-16 text-center text-sm text-muted">
          No closed {session.bar_timeframe} bars yet for this stock at the session clock.
        </p>
      ) : (
        <PriceChart bars={data} markers={markers} />
      )}
    </Card>
  );
}
