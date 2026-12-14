import { useLeaderboard } from "../api/hooks";
import { Card } from "../components/ui/Card";
import { QueryView } from "../components/ui/States";
import { Table } from "../components/ui/Table";
import { formatChange, formatMoney } from "../lib/format";
import type { Schemas } from "../api/client";

type Row = Schemas["LeaderboardRow"];

/** Everyone who trades, ranked by what their account is worth now. */
export function LeaderboardPage() {
  const rows = useLeaderboard();
  return (
    <div className="mx-auto flex max-w-3xl flex-col gap-4">
      <div>
        <h1 className="text-xl font-semibold tracking-tight">Leaderboard</h1>
        <p className="text-sm text-muted">Everyone starts with the same cash. Whose account is worth the most right now?</p>
      </div>
      <Card>
        <QueryView query={rows} isEmpty={(r) => r.length === 0}
          empty={<p className="text-sm text-muted">Nobody has traded yet.</p>}>
          {(data) => (
            <Table<Row>
              caption="Leaderboard"
              rows={data}
              rowKey={(r) => `${r.rank}-${r.display_name}`}
              columns={[
                { key: "rank", header: "#", render: (r) => <span className="tabular-nums text-muted">{r.rank}</span> },
                { key: "name", header: "Trader", render: (r) => (
                  <span className={r.is_me ? "font-semibold text-accent" : ""}>{r.display_name}{r.is_me && " (you)"}</span>) },
                { key: "equity", header: "Account value", numeric: true, render: (r) => formatMoney(r.equity) },
                { key: "ret", header: "Return", numeric: true, render: (r) => {
                  const n = Number(r.return_pct) / 100;
                  return <span className={n > 0 ? "text-gain" : n < 0 ? "text-loss" : "text-muted"}>{formatChange(n)}</span>;
                } },
              ]}
            />
          )}
        </QueryView>
      </Card>
    </div>
  );
}
