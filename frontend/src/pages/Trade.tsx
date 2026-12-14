import { useEffect, useMemo, useState } from "react";
import { useAccount, useOrders, usePortfolio, useQuotes } from "../api/hooks";
import { ErrorNotice, Spinner } from "../components/ui/States";
import { useActiveSession } from "../session/ActiveSession";
import { holdings as valueHoldings } from "../trade/live";
import { AccountSummary, HoldingsTable, LiveChart, MarketList, RecentOrders, TradeBox } from "../trade/panels";
import type { Schemas } from "../api/client";

function TradeScreen({ session }: { session: Schemas["SessionOut"] }) {
  const quotes = useQuotes();
  const portfolio = usePortfolio(session.id);
  const orders = useOrders(session.id);
  const [assetId, setAssetId] = useState<number | null>(null);

  const list = quotes.data ?? [];
  const selected = list.find((q) => q.asset_id === assetId) ?? list[0];
  const holdings = useMemo(() => valueHoldings(portfolio.data?.positions ?? [], quotes.data), [portfolio.data, quotes.data]);
  const symbols = useMemo(() => new Map(list.map((q) => [q.asset_id, q.symbol])), [list]);
  const cash = Number(portfolio.data?.cash ?? session.initial_cash);

  if (quotes.isError) return <ErrorNotice error={quotes.error} onRetry={() => quotes.refetch()} />;
  if (!selected || portfolio.isPending) return <Spinner />;

  return (
    <div className="flex flex-col gap-4">
      <AccountSummary session={session} cash={cash} holdings={holdings} />
      <div className="grid gap-4 lg:grid-cols-[15rem_minmax(0,1fr)] xl:grid-cols-[15rem_minmax(0,1fr)_20rem]">
        <MarketList quotes={list} selected={selected.asset_id} onSelect={setAssetId} />
        <LiveChart session={session} quote={selected} orders={orders.data ?? []} />
        <div className="lg:col-span-2 xl:col-span-1">
          <TradeBox session={session} quote={selected} cash={cash}
            holding={holdings.find((h) => h.assetId === selected.asset_id)} />
        </div>
      </div>
      <div className="grid gap-4 xl:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
        <HoldingsTable holdings={holdings} onSelect={setAssetId} />
        <RecentOrders orders={orders.data ?? []} symbols={symbols} />
      </div>
    </div>
  );
}

/** The main screen: the user's live crypto account. */
export function TradePage() {
  const account = useAccount();
  const { setSessionId } = useActiveSession();
  // The header's socket follows this account, which is what keeps prices and fills live.
  useEffect(() => {
    if (account.data) setSessionId(account.data.id);
  }, [account.data, setSessionId]);

  if (account.isPending) return <Spinner />;
  if (account.isError) return <ErrorNotice error={account.error} onRetry={() => account.refetch()} />;
  return <TradeScreen key={account.data.id} session={account.data} />;
}
