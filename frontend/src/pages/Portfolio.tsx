import { Sparkles } from "lucide-react";
import { useEffect, useState } from "react";
import { Link } from "react-router";
import { useCredentials, useModels } from "../api/arena";
import type { Schemas } from "../api/client";
import { describeError } from "../api/errors";
import { useCommentary, useEquity, useReport, useSessions } from "../api/hooks";
import { EquityChart } from "../components/EquityChart";
import { Badge } from "../components/ui/Badge";
import { Button } from "../components/ui/Button";
import { Card } from "../components/ui/Card";
import { Select } from "../components/ui/Select";
import { EmptyState, QueryView } from "../components/ui/States";
import { formatMoney, formatQuantity, formatSimDate } from "../lib/format";
import { useActiveSession } from "../session/ActiveSession";
import { sessionLabel } from "../trading/SessionBar";
import { PositionsTable } from "../trading/Tables";

type Report = Schemas["ReportOut"];

function Stat({ label, value, tone, note }: { label: string; value: string; tone?: "gain" | "loss"; note?: string }) {
  return (
    <div className="rounded-lg border border-rule bg-raised px-4 py-3">
      <p className="text-xs text-muted">{label}</p>
      <p className={`text-xl font-semibold tabular-nums ${tone === "gain" ? "text-gain" : tone === "loss" ? "text-loss" : ""}`}>
        {value}
      </p>
      {note && <p className="text-xs text-muted">{note}</p>}
    </div>
  );
}

const signed = (v: string | number) => `${Number(v) > 0 ? "+" : ""}${Number(v).toFixed(2)}%`;
const toneOf = (v: string | number | null | undefined) => (v == null ? undefined : Number(v) > 0 ? "gain" : Number(v) < 0 ? "loss" : undefined);

function Scorecard({ report }: { report: Report }) {
  const sc = report.scorecard;
  return (
    <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
      <Stat label="Equity" value={formatMoney(sc.equity)} note={`from ${formatMoney(sc.initial_cash)}`} />
      <Stat label="Return" value={signed(sc.return_pct)} tone={toneOf(sc.return_pct)}
        note={report.benchmark_pct != null ? `buy & hold ${signed(report.benchmark_pct)}` : undefined} />
      <Stat label="Realized P&L" value={formatMoney(sc.realized_pnl)} tone={toneOf(sc.realized_pnl)}
        note={Number(sc.dividends) ? `+ ${formatMoney(sc.dividends)} dividends` : undefined} />
      <Stat label="Win rate" value={sc.win_rate_pct != null ? `${Number(sc.win_rate_pct).toFixed(0)}%` : "—"}
        note={`${sc.wins} won · ${sc.losses} lost`} />
      <Stat label="Max drawdown" value={`${Number(sc.max_drawdown_pct).toFixed(2)}%`} tone={Number(sc.max_drawdown_pct) > 0 ? "loss" : undefined} />
      <Stat label="Orders" value={String(sc.orders_placed)} note={`${sc.orders_filled} filled · ${sc.orders_rejected} rejected`} />
    </div>
  );
}

function Commentary({ sessionId, report }: { sessionId: number; report: Report }) {
  const models = useModels();
  const credentials = useCredentials();
  const commentary = useCommentary(sessionId);
  const [modelId, setModelId] = useState<string>("");
  const [language, setLanguage] = useState<"en" | "tr">("en");
  const providers = new Set((credentials.data ?? []).map((c) => c.provider));
  const usable = (models.data ?? []).filter((m) => providers.has(m.provider));
  const chosen = modelId || (usable[0] ? String(usable[0].id) : "");

  return (
    <Card title="AI coach" actions={report.comment && <Badge tone="accent">{report.comment.model_code}</Badge>}>
      <div className="flex flex-col gap-3">
        {report.comment ? (
          <div>
            <p className="whitespace-pre-line text-sm">{report.comment.body}</p>
            <p className="mt-1 text-xs text-muted">Written as of {formatSimDate(report.comment.as_of_sim).date}, with nothing after it.</p>
          </div>
        ) : (
          <p className="text-sm text-muted">
            An AI model can comment on your decisions using only what you could see at the time.
          </p>
        )}
        {usable.length === 0 ? (
          <p className="text-sm">
            Add an API key in the <Link to="/arena?tab=keys" className="text-accent underline-offset-4 hover:underline">Arena</Link> first; the call runs on your own key.
          </p>
        ) : (
          <div className="flex flex-wrap items-end gap-2">
            <Select label="Model" className="min-w-48" value={chosen} onChange={(e) => setModelId(e.target.value)}
              options={usable.map((m) => ({ value: String(m.id), label: `${m.provider} · ${m.model_code}` }))} />
            <Select label="Language" value={language} onChange={(e) => setLanguage(e.target.value as "en" | "tr")}
              options={[{ value: "en", label: "English" }, { value: "tr", label: "Türkçe" }]} />
            <Button busy={commentary.isPending} disabled={!report.trades.length}
              onClick={() => commentary.mutate({ model_id: Number(chosen), language })}>
              <Sparkles aria-hidden className="size-4" /> {report.comment ? "Ask again" : "Get feedback"}
            </Button>
          </div>
        )}
        {commentary.isError && <p role="alert" className="text-sm text-loss">{describeError(commentary.error)}</p>}
      </div>
    </Card>
  );
}

function TradeReviews({ report }: { report: Report }) {
  if (!report.trades.length) return null;
  return (
    <Card title={`Closed trades (${report.trades.length})`}>
      <ol className="flex flex-col divide-y divide-rule/60">
        {report.trades.map((t) => {
          const [result, ...findings] = t.findings;
          return (
            <li key={t.id} className="flex flex-col gap-1.5 py-3 first:pt-0 last:pb-0">
              <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
                <span className="font-mono text-sm font-semibold">{t.symbol}</span>
                <span className="text-sm text-muted">{t.name}</span>
                <span className="text-xs text-muted">
                  {formatSimDate(t.opened_at).date} → {formatSimDate(t.closed_at).date} · sold {formatQuantity(t.quantity)} at {formatMoney(t.exit_price)}
                </span>
                <span className={`ml-auto text-sm font-medium tabular-nums ${Number(t.pnl) > 0 ? "text-gain" : Number(t.pnl) < 0 ? "text-loss" : ""}`}>
                  {Number(t.pnl) > 0 ? "▲ " : Number(t.pnl) < 0 ? "▼ " : ""}{formatMoney(t.pnl)}
                </span>
              </div>
              {result && <p className="text-sm">{result.text}</p>}
              <ul className="ml-4 list-disc text-sm text-muted">
                {findings.map((f) => <li key={f.code}>{f.text}</li>)}
              </ul>
              {t.news.length > 0 && (
                <ul className="ml-4 text-xs">
                  {t.news.map((n) => (
                    <li key={n.id}>
                      <a href={n.url} target="_blank" rel="noreferrer noopener" className="text-accent hover:underline">{n.headline}</a>
                      <span className="text-muted"> · {formatSimDate(n.published_at).date}</span>
                    </li>
                  ))}
                </ul>
              )}
              {t.comment && (
                <p className="rounded-md bg-accent/8 px-3 py-2 text-sm"><Sparkles aria-hidden className="mr-1 inline size-3.5 text-accent" />{t.comment}</p>
              )}
            </li>
          );
        })}
      </ol>
    </Card>
  );
}

export function SessionReport({ sessionId }: { sessionId: number }) {
  const report = useReport(sessionId);
  const equity = useEquity(sessionId);
  return (
    <QueryView query={report}>
      {(r) => (
        <div className="flex flex-col gap-4">
          <Scorecard report={r} />
          <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_24rem]">
            <div className="flex min-w-0 flex-col gap-4">
              <Card title="Equity">
                {equity.data && equity.data.length > 1 ? <EquityChart points={equity.data} />
                  : <p className="py-10 text-center text-sm text-muted">The curve fills in as the session clock moves.</p>}
              </Card>
              <TradeReviews report={r} />
            </div>
            <div className="flex min-w-0 flex-col gap-4">
              <Card title="Report card">
                <ul className="flex flex-col gap-2 text-sm">
                  {r.summary.map((f) => <li key={f.code}>{f.text}</li>)}
                </ul>
                <p className="mt-3 text-xs text-muted">As of {formatSimDate(r.as_of).date}; exits are judged on the 5 bars after each sale.</p>
              </Card>
              <Commentary sessionId={sessionId} report={r} />
              <PositionsTable sessionId={sessionId} title="Open positions" />
            </div>
          </div>
        </div>
      )}
    </QueryView>
  );
}

export function PortfolioPage() {
  const sessions = useSessions();
  const { sessionId, setSessionId } = useActiveSession();
  const list = sessions.data ?? [];
  const current = list.some((s) => s.id === sessionId) ? sessionId : null;

  useEffect(() => {
    if (current === null && list.length > 0) setSessionId(list[0].id);
  }, [current, list, setSessionId]);

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <h1 className="text-xl font-semibold tracking-tight">Portfolio & report card</h1>
        {list.length > 0 && (
          <label className="flex items-center gap-2 text-sm text-muted">
            Session
            <select value={current ?? ""} onChange={(e) => setSessionId(Number(e.target.value))}
              className="min-h-10 max-w-[min(28rem,80vw)] cursor-pointer rounded-md border border-rule bg-raised px-2 text-sm text-ink">
              {list.map((s) => <option key={s.id} value={s.id}>{s.mode === "live" ? "Live" : "Replay"} {sessionLabel(s)}</option>)}
            </select>
          </label>
        )}
      </div>
      <QueryView query={sessions}>
        {() => current === null ? (
          <EmptyState title="Your portfolio and report card appear once you have a session."
            action={<Link to="/replay" className="text-sm text-accent underline-offset-4 hover:underline">Open the Time Machine</Link>} />
        ) : <SessionReport key={current} sessionId={current} />}
      </QueryView>
    </div>
  );
}
