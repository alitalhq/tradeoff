import type { Schemas } from "../api/client";
import { describeError, ApiError } from "../api/errors";
import { useOrders, usePortfolio } from "../api/hooks";
import { Badge } from "../components/ui/Badge";
import { Card } from "../components/ui/Card";
import { QueryView } from "../components/ui/States";
import { Table } from "../components/ui/Table";
import { formatChange, formatMoney, formatQuantity, formatSimDate } from "../lib/format";

type Asset = Schemas["AssetOut"];
type Order = Schemas["OrderOut"];
type Position = Schemas["PositionOut"];

const STATUS_TONE = { filled: "gain", rejected: "loss", cancelled: "neutral", pending: "accent" } as const;

function symbolOf(assets: Asset[], id: number) {
  return assets.find((a) => a.id === id)?.symbol ?? `#${id}`;
}

function reason(code: string) {
  return describeError(new ApiError(409, code, null));
}

export function OrdersTable({ sessionId, assets }: { sessionId: number; assets: Asset[] }) {
  const orders = useOrders(sessionId);
  return (
    <Card title="Orders">
      <QueryView query={orders} isEmpty={(o) => o.length === 0}
        empty={<p className="text-sm text-muted">No orders yet. Use the order ticket to place one.</p>}>
        {(rows) => (
          <Table<Order>
            caption="Orders, newest first"
            rows={[...rows].reverse()}
            rowKey={(o) => o.id}
            columns={[
              { key: "time", header: "Placed", render: (o) => {
                const { date, time } = formatSimDate(o.placed_at_sim);
                return <time dateTime={o.placed_at_sim} className="whitespace-nowrap">{date} {time}</time>;
              } },
              { key: "symbol", header: "Stock", render: (o) => <span className="font-mono text-xs">{symbolOf(assets, o.asset_id)}</span> },
              { key: "side", header: "Side", render: (o) => <span className={o.side === "buy" ? "text-gain" : "text-loss"}>{o.side}</span> },
              { key: "qty", header: "Qty", numeric: true, render: (o) => formatQuantity(o.quantity) },
              { key: "type", header: "Type", render: (o) => (o.order_type === "limit" ? `limit ${formatMoney(o.limit_price!)}` : "market") },
              { key: "fill", header: "Fill", numeric: true, render: (o) => (o.fill_price ? formatMoney(o.fill_price) : "—") },
              { key: "status", header: "Status", render: (o) => (
                <span title={o.reject_reason ? reason(o.reject_reason) : undefined}>
                  <Badge tone={STATUS_TONE[o.status as keyof typeof STATUS_TONE] ?? "neutral"}>{o.status}</Badge>
                </span>
              ) },
            ]}
          />
        )}
      </QueryView>
    </Card>
  );
}

export function PositionsTable({ sessionId, title = "Positions" }: { sessionId: number; title?: string }) {
  const portfolio = usePortfolio(sessionId);
  return (
    <Card title={title}>
      <QueryView query={portfolio}>
        {(p) => {
          const value = p.positions.reduce((sum, pos) => sum + Number(pos.net_qty) * Number(pos.last_price ?? 0), 0);
          return (
            <div className="flex flex-col gap-3">
              <dl className="grid grid-cols-3 gap-2 text-sm">
                <div><dt className="text-muted">Cash</dt><dd className="tabular-nums font-medium">{formatMoney(p.cash)}</dd></div>
                <div><dt className="text-muted">Holdings</dt><dd className="tabular-nums font-medium">{formatMoney(value)}</dd></div>
                <div><dt className="text-muted">Equity</dt><dd className="tabular-nums font-medium">{formatMoney(Number(p.cash) + value)}</dd></div>
              </dl>
              {p.positions.length === 0 ? (
                <p className="text-sm text-muted">No open positions.</p>
              ) : (
                <Table<Position>
                  caption="Open positions"
                  rows={p.positions}
                  rowKey={(pos) => pos.asset_id}
                  columns={[
                    { key: "symbol", header: "Stock", render: (pos) => <span className="font-mono text-xs">{pos.symbol}</span> },
                    { key: "qty", header: "Qty", numeric: true, render: (pos) => formatQuantity(pos.net_qty) },
                    { key: "cost", header: "Avg cost", numeric: true, render: (pos) => formatMoney(pos.avg_cost) },
                    { key: "last", header: "Last", numeric: true, render: (pos) => (pos.last_price ? formatMoney(pos.last_price) : "—") },
                    { key: "pnl", header: "Unrealized", numeric: true, render: (pos) => {
                      if (!pos.last_price) return "—";
                      const ratio = Number(pos.last_price) / Number(pos.avg_cost) - 1;
                      const amount = (Number(pos.last_price) - Number(pos.avg_cost)) * Number(pos.net_qty);
                      return (
                        <span className={ratio > 0 ? "text-gain" : ratio < 0 ? "text-loss" : undefined}>
                          {formatMoney(amount)} <span className="text-xs">{formatChange(ratio)}</span>
                        </span>
                      );
                    } },
                  ]}
                />
              )}
            </div>
          );
        }}
      </QueryView>
    </Card>
  );
}
