import { useState } from "react";
import type { Schemas } from "../api/client";
import { describeError } from "../api/errors";
import { useBars, usePlaceOrder, usePortfolio } from "../api/hooks";
import { Button } from "../components/ui/Button";
import { Card } from "../components/ui/Card";
import { Field } from "../components/ui/Field";
import { Select } from "../components/ui/Select";
import { useToast } from "../components/ui/Toast";
import { formatMoney, formatQuantity } from "../lib/format";

type Session = Schemas["SessionOut"];
type Asset = Schemas["AssetOut"];
type Side = "buy" | "sell";

const QTY = /^\d+(\.\d{1,4})?$/;
const PRICE = /^\d+(\.\d{1,4})?$/;

/** Buy or sell one session stock. Orders fill at the open of the first bar that starts after them. */
export function OrderTicket({ session, assets, assetId, onAssetChange }: {
  session: Session;
  assets: Asset[];
  assetId: number | null;
  onAssetChange: (id: number) => void;
}) {
  const [side, setSide] = useState<Side>("buy");
  const [type, setType] = useState<"market" | "limit">("market");
  const [quantity, setQuantity] = useState("");
  const [limit, setLimit] = useState("");
  const [touched, setTouched] = useState(false);
  const place = usePlaceOrder(session.id);
  const portfolio = usePortfolio(session.id);
  const bars = useBars(session.id, assetId, session.bar_timeframe);
  const toast = useToast();

  const last = bars.data?.[bars.data.length - 1]?.close;
  const held = portfolio.data?.positions.find((p) => p.asset_id === assetId)?.net_qty ?? "0";
  const asset = assets.find((a) => a.id === assetId);
  const closed = session.status === "finished";
  const qtyError = touched && !QTY.test(quantity) ? "Enter a positive amount, up to 4 decimals." : undefined;
  const qtyZero = QTY.test(quantity) && Number(quantity) === 0;
  const limitError = touched && type === "limit" && !PRICE.test(limit) ? "Enter a price, up to 4 decimals." : undefined;
  const price = type === "limit" && PRICE.test(limit) ? Number(limit) : last ? Number(last) : null;
  const estimate = price !== null && QTY.test(quantity) ? price * Number(quantity) : null;

  const submit = (event: React.FormEvent) => {
    event.preventDefault();
    setTouched(true);
    if (assetId === null || !QTY.test(quantity) || qtyZero || (type === "limit" && !PRICE.test(limit))) return;
    place.mutate(
      { asset_id: assetId, side, quantity, order_type: type, limit_price: type === "limit" ? limit : null },
      {
        onSuccess: () => {
          toast.show(`${side === "buy" ? "Buy" : "Sell"} order for ${formatQuantity(quantity)} ${asset?.symbol ?? ""} placed. ` +
            "It fills at the next bar's open.", "success");
          setQuantity("");
          setTouched(false);
        },
        onError: (error) => toast.show(describeError(error), "error"),
      },
    );
  };

  return (
    <Card title="Order ticket">
      <form className="flex flex-col gap-3" onSubmit={submit} noValidate>
        <Select
          label="Stock"
          value={assetId ?? ""}
          onChange={(e) => onAssetChange(Number(e.target.value))}
          options={assets.map((a) => ({ value: String(a.id), label: `${a.symbol} — ${a.name}` }))}
        />
        <div role="radiogroup" aria-label="Side" className="grid grid-cols-2 gap-1 rounded-md bg-paper p-1">
          {(["buy", "sell"] as const).map((s) => (
            <button
              key={s}
              type="button"
              role="radio"
              aria-checked={side === s}
              onClick={() => setSide(s)}
              className={`min-h-9 cursor-pointer rounded text-sm font-medium capitalize ${
                side === s ? (s === "buy" ? "bg-gain text-white" : "bg-loss text-white") : "text-muted hover:text-ink"
              }`}
            >
              {s}
            </button>
          ))}
        </div>
        <Select
          label="Order type"
          value={type}
          onChange={(e) => setType(e.target.value as "market" | "limit")}
          options={[
            { value: "market", label: "Market — next bar's open" },
            { value: "limit", label: "Limit — only at this price or better" },
          ]}
        />
        <Field
          label="Quantity"
          inputMode="decimal"
          value={quantity}
          onChange={(e) => setQuantity(e.target.value.trim())}
          error={qtyError ?? (touched && qtyZero ? "Quantity must be more than 0." : undefined)}
          hint={side === "sell" ? `You hold ${formatQuantity(held)}.` : undefined}
        />
        {type === "limit" && (
          <Field label="Limit price" inputMode="decimal" value={limit} onChange={(e) => setLimit(e.target.value.trim())}
            error={limitError} />
        )}
        <dl className="grid grid-cols-2 gap-x-3 gap-y-1 text-sm">
          <dt className="text-muted">Last close</dt>
          <dd className="text-right tabular-nums">{last ? formatMoney(last) : "—"}</dd>
          <dt className="text-muted">Estimated value</dt>
          <dd className="text-right tabular-nums">{estimate !== null ? formatMoney(estimate) : "—"}</dd>
          <dt className="text-muted">Cash</dt>
          <dd className="text-right tabular-nums">{portfolio.data ? formatMoney(portfolio.data.cash) : "—"}</dd>
        </dl>
        <Button type="submit" busy={place.isPending} disabled={closed || assetId === null}
          variant={side === "sell" ? "danger" : "primary"}>
          {closed ? "Session finished" : `Place ${side} order`}
        </Button>
      </form>
    </Card>
  );
}
