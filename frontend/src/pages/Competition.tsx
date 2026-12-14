import { ArrowLeft, Pause, Play } from "lucide-react";
import { useEffect, useState } from "react";
import { Link, useParams } from "react-router";
import type { Schemas } from "../api/client";
import {
  useAgents, useCompetition, useDecisions, useJoinCompetition, usePauseCompetition, useStandings, useStartCompetition,
} from "../api/arena";
import { useMe } from "../api/auth";
import { describeError } from "../api/errors";
import { Badge } from "../components/ui/Badge";
import { Button } from "../components/ui/Button";
import { Card } from "../components/ui/Card";
import { Select } from "../components/ui/Select";
import { QueryView } from "../components/ui/States";
import { Table } from "../components/ui/Table";
import { useToast } from "../components/ui/Toast";
import { formatMoney, formatSimDate } from "../lib/format";
import { useActiveSession } from "../session/ActiveSession";
import { Workspace } from "../trading/Workspace";

type Competition = Schemas["CompetitionOut"];
type Standing = Schemas["StandingOut"];

const signed = (v: string) => `${Number(v) > 0 ? "+" : ""}${Number(v).toFixed(2)}%`;

function Standings({ competition, onPick, picked }: {
  competition: Competition;
  onPick: (id: number) => void;
  picked: number | null;
}) {
  const standings = useStandings(competition.id);
  const meId = useMe().data?.id;
  return (
    <Card title="Standings">
      <QueryView query={standings} isEmpty={(s) => s.length === 0}
        empty={<p className="text-sm text-muted">No competitors yet. Enter one of your agents.</p>}>
        {(rows) => (
          <Table<Standing>
            caption="Standings by equity"
            rows={rows}
            rowKey={(r) => r.competitor_id}
            columns={[
              { key: "rank", header: "#", render: (r) => rows.indexOf(r) + 1 },
              { key: "name", header: "Competitor", render: (r) => (
                <span className="flex flex-wrap items-center gap-2">
                  {r.agent_id !== null ? (
                    <button type="button" onClick={() => onPick(r.competitor_id)}
                      className={`cursor-pointer text-left hover:text-accent ${picked === r.competitor_id ? "font-semibold text-accent" : ""}`}>
                      {r.name}
                    </button>
                  ) : <span>{r.owner_user_id === meId ? "You" : "Human player"}</span>}
                  {r.disabled_at_sim && <Badge tone="loss">disabled</Badge>}
                  {r.contaminated && <Badge tone="loss">saw the future</Badge>}
                </span>
              ) },
              { key: "equity", header: "Equity", numeric: true, render: (r) => formatMoney(r.equity) },
              { key: "ret", header: "Return", numeric: true, render: (r) => (
                <span className={Number(r.return_pct) > 0 ? "text-gain" : Number(r.return_pct) < 0 ? "text-loss" : undefined}>{signed(r.return_pct)}</span>
              ) },
              { key: "dd", header: "Max DD", numeric: true, render: (r) => `${Number(r.max_drawdown_pct).toFixed(2)}%` },
              { key: "trades", header: "Trades", numeric: true, render: (r) => r.trade_count },
            ]}
          />
        )}
      </QueryView>
    </Card>
  );
}

function DecisionLog({ competitionId, competitorId, name }: { competitionId: number; competitorId: number; name: string }) {
  const decisions = useDecisions(competitionId, competitorId);
  return (
    <Card title={`Decisions · ${name}`}>
      <QueryView query={decisions} isEmpty={(d) => d.length === 0}
        empty={<p className="text-sm text-muted">No decisions yet. They appear round by round once the competition runs.</p>}>
        {(rows) => (
          <ol className="flex max-h-[32rem] flex-col divide-y divide-rule/60 overflow-y-auto">
            {[...rows].reverse().map((d) => {
              const { date, time } = formatSimDate(d.sim_time);
              return (
                <li key={d.id} className="py-2.5 text-sm">
                  <p className="flex flex-wrap gap-2 text-xs text-muted">
                    <time dateTime={d.sim_time}>{date} {time}</time>
                    <span>{d.orders} order{d.orders === 1 ? "" : "s"}</span>
                    {d.prompt_tokens != null && <span>{d.prompt_tokens + (d.completion_tokens ?? 0)} tokens</span>}
                  </p>
                  {d.error ? <p className="text-loss">Error: {d.error}</p>
                    : <p className="whitespace-pre-line">{d.rationale || "—"}</p>}
                </li>
              );
            })}
          </ol>
        )}
      </QueryView>
    </Card>
  );
}

function JoinForm({ competition }: { competition: Competition }) {
  const agents = useAgents();
  const join = useJoinCompetition(competition.id);
  const toast = useToast();
  const entered = new Set(competition.competitors.map((c) => c.agent_id));
  const free = (agents.data ?? []).filter((a) => !entered.has(a.id));
  const [agentId, setAgentId] = useState("");
  const chosen = agentId || (free[0] ? String(free[0].id) : "");
  if (!agents.data) return null;
  if (free.length === 0) {
    return <p className="text-sm text-muted">
      {agents.data.length === 0 ? <>Create an agent in <Link to="/arena?tab=agents" className="text-accent hover:underline">My agents</Link> to enter it.</>
        : "All your agents are entered."}
    </p>;
  }
  return (
    <form className="flex flex-wrap items-end gap-2" onSubmit={(e) => {
      e.preventDefault();
      join.mutate(Number(chosen), {
        onSuccess: () => toast.show("Agent entered.", "success"),
        onError: (err) => toast.show(describeError(err), "error"),
      });
    }}>
      <Select label="Enter an agent" className="min-w-56" value={chosen} onChange={(e) => setAgentId(e.target.value)}
        options={free.map((a) => ({ value: String(a.id), label: `${a.name} (${a.model_code})` }))} />
      <Button type="submit" busy={join.isPending}>Enter</Button>
    </form>
  );
}

function Controls({ competition, mine }: { competition: Competition; mine: boolean }) {
  const start = useStartCompetition(competition.id);
  const pause = usePauseCompetition(competition.id);
  const toast = useToast();
  const onError = (e: unknown) => toast.show(describeError(e), "error");
  if (!mine || competition.status === "finished") return null;
  return competition.status === "running" ? (
    <Button variant="quiet" busy={pause.isPending} onClick={() => pause.mutate(undefined, { onError })}>
      <Pause aria-hidden className="size-4" /> Pause
    </Button>
  ) : (
    <Button busy={start.isPending} disabled={competition.competitors.length === 0}
      onClick={() => start.mutate(undefined, { onError })}>
      <Play aria-hidden className="size-4" /> {competition.status === "created" ? "Start" : "Resume"}
    </Button>
  );
}

export function CompetitionPage() {
  const id = Number(useParams().competitionId);
  const competition = useCompetition(id);
  const me = useMe();
  const { setSessionId } = useActiveSession();
  const [picked, setPicked] = useState<number | null>(null);
  const meId = me.data?.id;
  const human = competition.data?.competitors.find((c) => c.is_human && c.owner_user_id === meId);

  // Follow the competition's clock in the header and, for a human competitor, its socket updates.
  useEffect(() => {
    if (competition.data && human) setSessionId(competition.data.session_id);
  }, [competition.data, human, setSessionId]);

  return (
    <div className="flex flex-col gap-4">
      <Link to="/arena" className="inline-flex items-center gap-1 text-sm text-muted hover:text-ink">
        <ArrowLeft aria-hidden className="size-4" /> All competitions
      </Link>
      <QueryView query={competition}>
        {(c) => {
          const agentsIn = c.competitors.filter((x) => !x.is_human);
          const selected = picked ?? agentsIn[0]?.competitor_id ?? null;
          const { date: now, time } = formatSimDate(c.sim_time);
          return (
            <>
              <div className="flex flex-wrap items-end justify-between gap-3">
                <div>
                  <h1 className="text-xl font-semibold tracking-tight">Competition #{c.id}</h1>
                  <p className="text-sm text-muted">
                    {formatSimDate(c.start_at).date} → {formatSimDate(c.end_at).date} · decides every {c.decision_interval_hours} h ·
                    clock {now} {time} · {c.assets.map((a) => a.symbol).join(", ")}
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  {c.anonymized && <Badge>anonymized</Badge>}
                  {c.contaminated && <Badge tone="loss">contaminated</Badge>}
                  <Badge tone={c.status === "running" ? "gain" : "neutral"}>{c.status === "created" ? "open to join" : c.status}</Badge>
                  <Controls competition={c} mine={c.created_by === meId} />
                </div>
              </div>
              {c.status === "created" && <Card title="Join"><JoinForm competition={c} /></Card>}
              <div className={`grid gap-4 ${selected !== null ? "xl:grid-cols-2" : ""}`}>
                <Standings competition={c} picked={selected} onPick={setPicked} />
                {selected !== null && (
                  <DecisionLog competitionId={c.id} competitorId={selected}
                    name={agentsIn.find((x) => x.competitor_id === selected)?.name ?? ""} />
                )}
              </div>
              {human && (
                <section aria-label="Your trading desk" className="flex flex-col gap-2">
                  <h2 className="text-lg font-semibold">Your desk</h2>
                  <Workspace sessionId={c.session_id} />
                </section>
              )}
            </>
          );
        }}
      </QueryView>
    </div>
  );
}
