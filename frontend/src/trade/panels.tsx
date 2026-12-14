import { useEffect, useMemo, useRef, useState } from "react";
import type { Bar, Schemas } from "../api/client";
import { describeError, describeReason } from "../api/errors";
import { useBars, useOrders, usePlaceOrder, useResetAccount } from "../api/hooks";
import { PriceChart, type TradeMarker } from "../components/PriceChart";
import { Button } from "../components/ui/Button";
import { Card } from "../components/ui/Card";
import { Field } from "../components/ui/Field";
import { Modal } from "../components/ui/Modal";
import { ErrorNotice, Spinner } from "../components/ui/States";
import { Table } from "../components/ui/Table";
import { useToast } from "../components/ui/Toast";
import { formatChange, formatMoney, formatPrice, formatQuantity } from "../lib/format";
import { change24h, type Holding, nextForming, quantityFor, withForming } from "./live";

type Session = Schemas["SessionOut"];
type Quote = Schemas["QuoteOut"];
type Order = Schemas["OrderOut"];

const tone = (n: number) => (n > 0 ? "text-gain" : n < 0 ? "text-loss" : "text-muted");
const localTime = new Intl.DateTimeFormat(undefined, { hour: "2-digit", minute: "2-digit", second: "2-digit" });
const localDay = new Intl.DateTimeFormat(undefined, { day: "numeric", month: "short" });

function signedMoney(n: number) {
  return `${n > 0 ? "+" : n < 0 ? "−" : ""}${formatMoney(Math.abs(n))}`;
}

/** Total value against the starting cash, and how far along the goal of doubling it is. */
export function AccountSummary({ session, cash, holdings }: { session: Session; cash: number; holdings: Holding[] }) {
  const [confirm, setConfirm] = useState(false);
  const reset = useResetAccount();
  const toast = useToast();
  const start = Number(session.initial_cash);
  const invested = holdings.reduce((sum, h) => sum + h.value, 0);
  const total = cash + invested;
  const profit = total - start;
  const goal = start * 2;
  const progress = Math.min(100, Math.max(0, (profit / start) * 100));

  return (
    <section className="grid gap-4 rounded-lg border border-rule bg-raised p-4 sm:grid-cols-[1fr_auto] sm:items-end">
      <div className="flex flex-wrap items-end gap-x-8 gap-y-3">
        <div>
          <p className="text-sm text-muted">Total value</p>
          <p className="text-3xl font-semibold tabular-nums tracking-tight">{formatMoney(total)}</p>
          <p className={`text-sm tabular-nums ${tone(profit)}`}>
            {signedMoney(profit)} ({formatChange(profit / start)}) since you started with {formatMoney(start)}
          </p>
        </div>
        <dl className="flex gap-8 text-sm">
          <div>
            <dt className="text-muted">Cash</dt>
            <dd className="font-medium tabular-nums">{formatMoney(cash)}</dd>
          </div>
          <div>
            <dt className="text-muted">In coins</dt>
            <dd className="font-medium tabular-nums">{formatMoney(invested)}</dd>
          </div>
        </dl>
      </div>
      <div className="flex min-w-60 flex-col gap-1.5">
        <div className="flex items-baseline justify-between text-sm">
          <span className="text-muted">Goal: double it to {formatMoney(goal)}</span>
          <span className="tabular-nums">{Math.round(progress)}%</span>
        </div>
        <div role="progressbar" aria-label="Progress to the goal" aria-valuemin={0} aria-valuemax={100}
          aria-valuenow={Math.round(progress)} className="h-2 rounded-full bg-rule">
          <div className="h-full rounded-full bg-gain transition-[width] duration-500" style={{ width: `${progress}%` }} />
        </div>
        <button type="button" onClick={() => setConfirm(true)}
          className="self-end cursor-pointer text-xs text-muted hover:text-ink hover:underline">
          Start over
        </button>
      </div>
      <Modal open={confirm} title="Start over?" onClose={() => setConfirm(false)} footer={
        <>
          <Button variant="quiet" onClick={() => setConfirm(false)}>Cancel</Button>
          <Button variant="danger" busy={reset.isPending} onClick={() => reset.mutate(undefined, {
            onSuccess: () => { setConfirm(false); toast.show(`New account opened with ${formatMoney(start)}.`, "success"); },
            onError: (e) => toast.show(describeError(e), "error"),
          })}>Start over</Button>
        </>
      }>
        <p className="text-sm">
          Your coins and history are put aside and you get a fresh {formatMoney(start)} to trade with.
        </p>
      </Modal>
    </section>
  );
}

/** Every coin with its live price; picking one shows it on the chart and in the trade box. */
export function MarketList({ quotes, selected, onSelect }: {
  quotes: Quote[];
  selected: number | null;
  onSelect: (assetId: number) => void;
}) {
  return (
    <Card title="Markets" className="[&>div]:p-1.5">
      <ul className="flex flex-col">
        {quotes.map((q) => {
          const change = change24h(q);
          const active = q.asset_id === selected;
          return (
            <li key={q.asset_id}>
              <button type="button" aria-pressed={active} onClick={() => onSelect(q.asset_id)}
                className={`grid w-full cursor-pointer grid-cols-[1fr_auto] items-center gap-x-3 rounded-md px-2.5 py-2 text-left ${
                  active ? "bg-accent/10" : "hover:bg-rule/50"}`}>
                <span className="flex flex-col">
                  <span className={`text-sm font-semibold ${active ? "text-accent" : ""}`}>{q.symbol}</span>
                  <span className="text-xs text-muted">{q.name}</span>
                </span>
                <span className="flex flex-col items-end">
                  <span className="text-sm tabular-nums">{q.price ? formatPrice(q.price) : "—"}</span>
                  {change !== null && <span className={`text-xs tabular-nums ${tone(change)}`}>{formatChange(change)}</span>}
                </span>
              </button>
            </li>
          );
        })}
      </ul>
    </Card>
  );
}

/** One-minute candles; the last one moves with every quote. */
export function LiveChart({ session, quote, orders }: { session: Session; quote: Quote; orders: Order[] }) {
  const bars = useBars(session.id, quote.asset_id, "1m");
  const [forming, setForming] = useState<Bar | null>(null);
  const closed = useMemo(() => bars.data ?? [], [bars.data]);

  useEffect(() => {
    if (quote.price && quote.quoted_at) {
      setForming((prev) => nextForming(prev, closed, quote.asset_id, quote.price!, quote.quoted_at!));
    }
  }, [quote.price, quote.quoted_at, quote.asset_id, closed]);

  const data = useMemo(() => withForming(closed, forming?.asset_id === quote.asset_id ? forming : null),
    [closed, forming, quote.asset_id]);
  const markers = useMemo<TradeMarker[]>(() => orders
    .filter((o) => o.asset_id === quote.asset_id && o.status === "filled" && o.fill_price && o.filled_at_sim)
    .map((o) => ({ time: o.filled_at_sim!, side: o.side as "buy" | "sell", price: "" })), // prices are in Recent trades
  [orders, quote.asset_id]);
  const change = change24h(quote);

  return (
    <Card>
      <div className="mb-3 flex flex-wrap items-baseline justify-between gap-3">
        <h2 className="text-lg font-semibold">
          {quote.name} <span className="text-sm font-normal text-muted">{quote.symbol}/USD</span>
        </h2>
        <p className="flex items-baseline gap-2">
          <span className="text-2xl font-semibold tabular-nums">{quote.price ? formatPrice(quote.price) : "—"}</span>
          {change !== null && <span className={`text-sm tabular-nums ${tone(change)}`}>{formatChange(change)} 24h</span>}
        </p>
      </div>
      {bars.isPending ? <Spinner /> : bars.isError ? (
        <ErrorNotice error={bars.error} onRetry={() => bars.refetch()} />
      ) : data.length === 0 ? (
        <p className="py-16 text-center text-sm text-muted">Waiting for the first prices…</p>
      ) : (
        <PriceChart key={quote.asset_id} bars={data} markers={markers} intraday height={380} />
      )}
    </Card>
  );
}

/** Buy or sell a dollar amount of one coin, at the next live price. */
export function TradeBox({ session, quote, cash, holding }: {
  session: Session;
  quote: Quote;
  cash: number;
  holding: Holding | undefined;
}) {
  const [side, setSide] = useState<"buy" | "sell">("buy");
  const [amount, setAmount] = useState("");
  const [all, setAll] = useState(false); // sell everything: send the exact holding, not a rounded amount
  const [waiting, setWaiting] = useState<number | null>(null);
  const place = usePlaceOrder(session.id);
  const orders = useOrders(session.id);
  const toast = useToast();
  const price = quote.price ? Number(quote.price) : 0;
  const held = holding?.quantity ?? 0;
  const available = side === "buy" ? cash : held * price;
  const quantity = side === "sell" && all ? held : quantityFor(Number(amount), price);
  const value = Number(amount);
  const problem =
    amount === "" ? null
      : !(value > 0) ? "Enter an amount in dollars."
      : quantity <= 0 ? `That is less than the smallest amount (0.0001 ${quote.symbol}).`
      : side === "buy" && value > cash + 0.005 ? "That is more than your cash."
      : side === "sell" && quantity > held ? `You only have ${formatQuantity(held)} ${quote.symbol}.`
      : null;

  // Report the result once the order fills; that takes about a second.
  const settled = useRef<number | null>(null);
  useEffect(() => {
    const order = orders.data?.find((o) => o.id === waiting);
    if (!order || order.status === "pending" || settled.current === order.id) return;
    settled.current = order.id;
    setWaiting(null);
    if (order.status === "filled") {
      toast.show(`${order.side === "buy" ? "Bought" : "Sold"} ${formatQuantity(order.quantity)} ${quote.symbol} at ` +
        `${formatPrice(order.fill_price!)}.`, "success");
    } else {
      toast.show(describeReason(order.reject_reason), "error");
    }
  }, [orders.data, waiting, quote.symbol, toast]);

  const pick = (share: number) => {
    setAll(side === "sell" && share === 1);
    setAmount(available > 0 ? (Math.floor(available * share * 100) / 100).toFixed(2) : "");
  };

  const submit = (event: React.FormEvent) => {
    event.preventDefault();
    if (amount === "" || problem || price <= 0) return;
    place.mutate(
      { asset_id: quote.asset_id, side, quantity: quantity.toFixed(4), order_type: "market", limit_price: null },
      {
        onSuccess: (order) => { setWaiting(order.id); setAmount(""); setAll(false); },
        onError: (e) => toast.show(describeError(e), "error"),
      },
    );
  };

  return (
    <Card title={`Trade ${quote.symbol}`}>
      <form className="flex flex-col gap-3" onSubmit={submit} noValidate>
        <div role="radiogroup" aria-label="Side" className="grid grid-cols-2 gap-1 rounded-md bg-paper p-1">
          {(["buy", "sell"] as const).map((s) => (
            <button key={s} type="button" role="radio" aria-checked={side === s}
              onClick={() => { setSide(s); setAmount(""); setAll(false); }}
              className={`min-h-10 cursor-pointer rounded text-sm font-semibold ${side === s
                ? (s === "buy" ? "bg-gain text-white" : "bg-loss text-white") : "text-muted hover:text-ink"}`}>
              {s === "buy" ? "Buy" : "Sell"}
            </button>
          ))}
        </div>
        <Field label="Amount (USD)" inputMode="decimal" placeholder="0.00" value={amount} error={problem ?? undefined}
          onChange={(e) => { setAmount(e.target.value.replace(",", ".").trim()); setAll(false); }} />
        <div className="grid grid-cols-4 gap-1">
          {[0.25, 0.5, 0.75, 1].map((share) => (
            <button key={share} type="button" onClick={() => pick(share)} disabled={available <= 0}
              className="min-h-8 cursor-pointer rounded-md border border-rule text-xs text-muted hover:text-ink disabled:cursor-not-allowed disabled:opacity-50">
              {share === 1 ? "Max" : `${share * 100}%`}
            </button>
          ))}
        </div>
        <dl className="grid grid-cols-2 gap-y-1 text-sm">
          <dt className="text-muted">You get</dt>
          <dd className="text-right tabular-nums">
            {side === "buy" ? `${formatQuantity(quantity)} ${quote.symbol}` : formatMoney(quantity * price)}
          </dd>
          <dt className="text-muted">{side === "buy" ? "Cash" : "You have"}</dt>
          <dd className="text-right tabular-nums">
            {side === "buy" ? formatMoney(cash) : `${formatQuantity(held)} ${quote.symbol}`}
          </dd>
        </dl>
        <Button type="submit" busy={place.isPending || waiting !== null} disabled={price <= 0}
          variant={side === "sell" ? "danger" : "primary"} className={side === "buy" ? "!bg-gain !text-white" : ""}>
          {waiting !== null ? "Filling…" : `${side === "buy" ? "Buy" : "Sell"} ${quote.symbol}`}
        </Button>
        <p className="text-xs text-muted">Fills at the next live price, usually within a second.</p>
      </form>
    </Card>
  );
}

export function HoldingsTable({ holdings, onSelect }: { holdings: Holding[]; onSelect: (assetId: number) => void }) {
  return (
    <Card title="Your coins">
      <Table<Holding>
        caption="Your coins"
        rows={holdings}
        rowKey={(h) => h.assetId}
        empty={<p className="text-sm text-muted">No coins yet. Pick one on the left and buy some.</p>}
        columns={[
          { key: "coin", header: "Coin", render: (h) => (
            <button type="button" onClick={() => onSelect(h.assetId)} className="cursor-pointer font-semibold hover:text-accent">
              {h.symbol}
            </button>) },
          { key: "qty", header: "Amount", numeric: true, render: (h) => formatQuantity(h.quantity) },
          { key: "avg", header: "Bought at", numeric: true, render: (h) => formatPrice(h.avgCost) },
          { key: "price", header: "Price now", numeric: true, render: (h) => formatPrice(h.price) },
          { key: "value", header: "Value", numeric: true, render: (h) => formatMoney(h.value) },
          { key: "profit", header: "Profit", numeric: true, render: (h) => (
            <span className={tone(h.profit)}>
              {signedMoney(h.profit)} <span className="text-xs">({formatChange(h.price / h.avgCost - 1)})</span>
            </span>) },
        ]}
      />
    </Card>
  );
}

export function RecentOrders({ orders, symbols }: { orders: Order[]; symbols: Map<number, string> }) {
  const rows = [...orders].sort((a, b) => b.id - a.id).slice(0, 8);
  return (
    <Card title="Recent trades">
      <Table<Order>
        caption="Recent trades"
        rows={rows}
        rowKey={(o) => o.id}
        empty={<p className="text-sm text-muted">Your trades will show up here.</p>}
        columns={[
          { key: "time", header: "Time", render: (o) => {
            const at = new Date(o.filled_at_sim ?? o.placed_at_sim);
            const today = at.toDateString() === new Date().toDateString();
            return <span className="tabular-nums text-muted">{today ? localTime.format(at) : localDay.format(at)}</span>;
          } },
          { key: "what", header: "Trade", render: (o) => (
            <span>
              <span className={o.side === "buy" ? "text-gain" : "text-loss"}>{o.side === "buy" ? "Buy" : "Sell"}</span>{" "}
              {formatQuantity(o.quantity)} {symbols.get(o.asset_id) ?? ""}
            </span>) },
          { key: "price", header: "Price", numeric: true, render: (o) =>
            o.status === "filled" && o.fill_price ? formatPrice(o.fill_price)
              : <span className="text-xs text-muted">{o.status === "pending" ? "filling…" : o.status}</span> },
        ]}
      />
    </Card>
  );
}
