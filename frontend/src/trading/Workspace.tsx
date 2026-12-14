import { useState, type ReactNode } from "react";
import { useAssets, useSession, useStocks } from "../api/hooks";
import { QueryView } from "../components/ui/States";
import { ChartPanel } from "./ChartPanel";
import { NewsPanel } from "./NewsPanel";
import { OrderTicket } from "./OrderTicket";
import { OrdersTable, PositionsTable } from "./Tables";
import type { Schemas } from "../api/client";

/** Chart, news, ticket, positions and orders of one session. Socket updates arrive via the layout. */
export function Workspace({ sessionId, controls }: {
  sessionId: number;
  controls?: (session: Schemas["SessionOut"]) => ReactNode;
}) {
  const session = useSession(sessionId);
  const assets = useAssets();
  const stocks = useStocks();
  const [assetId, setAssetId] = useState<number | null>(null);

  return (
    <QueryView query={session}>
      {(s) => {
        const all = assets.data ?? [];
        const universe = s.asset_ids.length ? all.filter((a) => s.asset_ids.includes(a.id)) : (stocks.data ?? []);
        const selected = assetId ?? universe[0]?.id ?? null;
        return (
          <div className="flex flex-col gap-4">
            {controls?.(s)}
            <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_22rem]">
              <div className="flex min-w-0 flex-col gap-4">
                <ChartPanel session={s} assets={universe} assetId={selected} onAssetChange={setAssetId} />
                <OrdersTable sessionId={s.id} assets={all} />
              </div>
              <div className="flex min-w-0 flex-col gap-4">
                {s.status !== "finished" && <OrderTicket session={s} assets={universe} assetId={selected} />}
                <PositionsTable sessionId={s.id} />
                <NewsPanel sessionId={s.id} />
              </div>
            </div>
          </div>
        );
      }}
    </QueryView>
  );
}
