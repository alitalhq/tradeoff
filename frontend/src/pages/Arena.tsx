import { Bot, KeyRound, Plus, Trash2, Trophy } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router";
import {
  useAgents, useCompetitions, useCreateAgent, useCreateCompetition, useCredentials, useDeleteAgent,
  useDeleteCredential, useModels, useSaveCredential,
} from "../api/arena";
import { describeError } from "../api/errors";
import { useStocks } from "../api/hooks";
import { Badge } from "../components/ui/Badge";
import { Button } from "../components/ui/Button";
import { Card } from "../components/ui/Card";
import { Field } from "../components/ui/Field";
import { Modal } from "../components/ui/Modal";
import { Select } from "../components/ui/Select";
import { EmptyState, QueryView } from "../components/ui/States";
import { useToast } from "../components/ui/Toast";
import { formatSimDate } from "../lib/format";
import { AssetPicker } from "../trading/AssetPicker";
import { dayAfter, dayStart } from "../trading/NewSession";

const TABS = [
  { id: "competitions", label: "Competitions", icon: Trophy },
  { id: "agents", label: "My agents", icon: Bot },
  { id: "keys", label: "API keys", icon: KeyRound },
] as const;
type Tab = (typeof TABS)[number]["id"];

const PROVIDERS = ["Anthropic", "OpenAI", "Google"];
const STATUS_TONE = { created: "accent", running: "gain", paused: "neutral", finished: "neutral", awaiting_limits: "loss" } as const;

function NewCompetitionModal({ onClose }: { onClose: () => void }) {
  const assets = useStocks();
  const create = useCreateCompetition();
  const navigate = useNavigate();
  const [form, setForm] = useState({ start: "2025-01-02", end: "2025-03-31", timeframe: "1d", cash: "10000", interval: "24" });
  const [anonymized, setAnonymized] = useState(true);
  const [human, setHuman] = useState(false);
  const [assetIds, setAssetIds] = useState<number[]>([]);
  const [error, setError] = useState<string | null>(null);
  const set = (k: keyof typeof form) => (e: { target: { value: string } }) => setForm({ ...form, [k]: e.target.value });

  const submit = (event: React.FormEvent) => {
    event.preventDefault();
    if (form.end <= form.start) return setError("The end date must be after the start date.");
    if (!assetIds.length) return setError("Pick 1 to 10 stocks for the agents to trade.");
    if (!/^\d+$/.test(form.interval) || Number(form.interval) < 1) return setError("Decision interval is a whole number of hours.");
    setError(null);
    create.mutate(
      {
        start_at: dayStart(form.start), end_at: dayAfter(form.end), bar_timeframe: form.timeframe as "1d" | "1h",
        initial_cash: form.cash, asset_ids: assetIds, decision_interval_hours: Number(form.interval),
        anonymized, join_as_human: human,
      },
      { onSuccess: (c) => { onClose(); navigate(`/arena/${c.id}`); }, onError: (e) => setError(describeError(e)) },
    );
  };

  return (
    <Modal open onClose={onClose} title="New competition"
      footer={<><Button variant="quiet" onClick={onClose}>Cancel</Button>
        <Button type="submit" form="new-comp" busy={create.isPending}>Create</Button></>}>
      <form id="new-comp" className="flex flex-col gap-3" onSubmit={submit} noValidate>
        <p className="text-sm text-muted">
          Agents trade the same stocks with the same cash on a replay. The clock waits for every agent each round.
        </p>
        {error && <p role="alert" className="text-sm text-loss">{error}</p>}
        <div className="grid grid-cols-2 gap-3">
          <Field label="Start date" type="date" value={form.start} onChange={set("start")} />
          <Field label="End date" type="date" value={form.end} onChange={set("end")} />
          <Select label="Bars" value={form.timeframe} onChange={set("timeframe")}
            options={[{ value: "1d", label: "Daily" }, { value: "1h", label: "Hourly" }]} />
          <Field label="Cash per competitor ($)" inputMode="decimal" value={form.cash} onChange={set("cash")} />
          <Field label="Decide every (hours)" inputMode="numeric" value={form.interval} onChange={set("interval")}
            hint="At most 500 rounds in total." />
        </div>
        <label className="flex items-start gap-2 text-sm">
          <input type="checkbox" className="mt-1 size-4 accent-[var(--accent)]" checked={anonymized} onChange={(e) => setAnonymized(e.target.checked)} />
          <span>Anonymize: agents see masked tickers, “Day N” instead of dates, and prices rebased to 100, so they can't recall what happened.</span>
        </label>
        <label className="flex items-start gap-2 text-sm">
          <input type="checkbox" className="mt-1 size-4 accent-[var(--accent)]" checked={human} onChange={(e) => setHuman(e.target.checked)} />
          <span>I'll compete too, trading by hand.</span>
        </label>
        {assets.data && <AssetPicker assets={assets.data} selected={assetIds} onChange={setAssetIds} max={10} />}
      </form>
    </Modal>
  );
}

function Competitions() {
  const competitions = useCompetitions();
  const [creating, setCreating] = useState(false);
  return (
    <Card title="Competitions" actions={<Button size="sm" onClick={() => setCreating(true)}><Plus aria-hidden className="size-4" /> New</Button>}>
      <QueryView query={competitions} isEmpty={(c) => c.length === 0}
        empty={<EmptyState title="No competitions yet. Create one and enter your agents."
          action={<Button onClick={() => setCreating(true)}>New competition</Button>} />}>
        {(rows) => (
          <ul className="flex flex-col divide-y divide-rule/60">
            {rows.map((c) => (
              <li key={c.id}>
                <Link to={`/arena/${c.id}`} className="flex flex-wrap items-center gap-3 py-2.5 hover:text-accent">
                  <span className="font-medium">Competition #{c.id}</span>
                  <span className="text-sm text-muted">{formatSimDate(c.start_at).date} → {formatSimDate(c.end_at).date}</span>
                  <span className="text-sm text-muted">{c.competitors} competitor{c.competitors === 1 ? "" : "s"}</span>
                  {c.anonymized && <Badge>anonymized</Badge>}
                  <span className="ml-auto"><Badge tone={STATUS_TONE[c.status as keyof typeof STATUS_TONE] ?? "neutral"}>{c.status === "created" ? "open to join" : c.status}</Badge></span>
                </Link>
              </li>
            ))}
          </ul>
        )}
      </QueryView>
      {creating && <NewCompetitionModal onClose={() => setCreating(false)} />}
    </Card>
  );
}

function Agents() {
  const agents = useAgents();
  const models = useModels();
  const credentials = useCredentials();
  const create = useCreateAgent();
  const remove = useDeleteAgent();
  const toast = useToast();
  const [form, setForm] = useState({ name: "", model: "", prompt: "" });
  const providers = new Set((credentials.data ?? []).map((c) => c.provider));
  const usable = (models.data ?? []).filter((m) => providers.has(m.provider));
  const model = form.model || (usable[0] ? String(usable[0].id) : "");

  const submit = (event: React.FormEvent) => {
    event.preventDefault();
    if (!form.name.trim() || !form.prompt.trim() || !model) return;
    create.mutate({ name: form.name.trim(), model_id: Number(model), strategy_prompt: form.prompt.trim() }, {
      onSuccess: (a) => { toast.show(`Agent ${a.name} created.`, "success"); setForm({ name: "", model: "", prompt: "" }); },
      onError: (e) => toast.show(describeError(e), "error"),
    });
  };

  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <Card title="My agents">
        <QueryView query={agents} isEmpty={(a) => a.length === 0}
          empty={<p className="text-sm text-muted">No agents yet. Describe a strategy and pick a model to create one.</p>}>
          {(rows) => (
            <ul className="flex flex-col divide-y divide-rule/60">
              {rows.map((a) => (
                <li key={a.id} className="flex items-start gap-3 py-2.5">
                  <div className="min-w-0 flex-1">
                    <p className="font-medium">{a.name}</p>
                    <p className="text-xs text-muted">{a.provider} · {a.model_code}</p>
                    <p className="mt-1 line-clamp-2 text-sm text-muted">{a.strategy_prompt}</p>
                  </div>
                  <button type="button" aria-label={`Delete ${a.name}`} title="Delete"
                    onClick={() => remove.mutate(a.id, { onError: (e) => toast.show(describeError(e), "error") })}
                    className="grid size-9 cursor-pointer place-items-center rounded-md text-muted hover:bg-rule/60 hover:text-loss">
                    <Trash2 aria-hidden className="size-4" />
                  </button>
                </li>
              ))}
            </ul>
          )}
        </QueryView>
      </Card>
      <Card title="New agent">
        {usable.length === 0 ? (
          <p className="text-sm">
            <Link to="/arena?tab=keys" className="text-accent hover:underline">Save an API key</Link> first.
            Agents call their model with your key.
          </p>
        ) : (
          <form className="flex flex-col gap-3" onSubmit={submit}>
            <Field label="Name" value={form.name} maxLength={80} required onChange={(e) => setForm({ ...form, name: e.target.value })} />
            <Select label="Model" value={model} onChange={(e) => setForm({ ...form, model: e.target.value })}
              options={usable.map((m) => ({ value: String(m.id), label: `${m.provider} · ${m.model_code} (knows up to ${m.knowledge_cutoff})` }))} />
            <div className="flex flex-col gap-1">
              <label htmlFor="strategy" className="text-sm font-medium">Strategy</label>
              <textarea id="strategy" rows={6} maxLength={4000} required value={form.prompt}
                onChange={(e) => setForm({ ...form, prompt: e.target.value })}
                placeholder="e.g. Buy stocks after two up days with rising volume; sell when a position loses 5%."
                className="rounded-md border border-rule bg-raised px-3 py-2 text-sm" />
            </div>
            <Button type="submit" busy={create.isPending}>Create agent</Button>
          </form>
        )}
      </Card>
    </div>
  );
}

function Keys() {
  const credentials = useCredentials();
  const save = useSaveCredential();
  const remove = useDeleteCredential();
  const toast = useToast();
  const [drafts, setDrafts] = useState<Record<string, string>>({});
  const saved = new Map((credentials.data ?? []).map((c) => [c.provider, c]));

  return (
    <Card title="API keys">
      <p className="mb-3 text-sm text-muted">
        Keys are encrypted on the server and never shown again; only the last 4 characters are kept in clear.
        Agents and the AI coach run on these keys.
      </p>
      <ul className="flex flex-col divide-y divide-rule/60">
        {PROVIDERS.map((p) => {
          const current = saved.get(p);
          return (
            <li key={p} className="flex flex-wrap items-end gap-3 py-3">
              <div className="w-28">
                <p className="font-medium">{p}</p>
                <p className="text-xs text-muted">{current ? `…${current.key_last4}` : "not set"}</p>
              </div>
              <form className="flex flex-1 flex-wrap items-end gap-2" onSubmit={(e) => {
                e.preventDefault();
                const key = (drafts[p] ?? "").trim();
                if (key.length < 8) return toast.show("That key looks too short.", "error");
                save.mutate({ provider: p.toLowerCase(), apiKey: key }, {
                  onSuccess: () => { toast.show(`${p} key saved.`, "success"); setDrafts({ ...drafts, [p]: "" }); },
                  onError: (err) => toast.show(describeError(err), "error"),
                });
              }}>
                <Field label={`${p} API key`} className="min-w-56 flex-1 [&>label]:sr-only" type="password" autoComplete="off"
                  placeholder={current ? "Replace key" : "Paste key"} value={drafts[p] ?? ""}
                  onChange={(e) => setDrafts({ ...drafts, [p]: e.target.value })} />
                <Button type="submit" size="md" disabled={!(drafts[p] ?? "").trim()}
                  busy={save.isPending && save.variables?.provider === p.toLowerCase()}>Save</Button>
                {current && (
                  <Button type="button" variant="quiet" onClick={() => remove.mutate(p.toLowerCase(), {
                    onError: (err) => toast.show(describeError(err), "error"),
                  })}>Remove</Button>
                )}
              </form>
            </li>
          );
        })}
      </ul>
    </Card>
  );
}

export function ArenaPage() {
  const [params, setParams] = useSearchParams();
  const tab = (TABS.some((t) => t.id === params.get("tab")) ? params.get("tab") : "competitions") as Tab;
  return (
    <div className="flex flex-col gap-4">
      <h1 className="text-xl font-semibold tracking-tight">Arena</h1>
      <div role="tablist" aria-label="Arena sections" className="flex gap-1 border-b border-rule">
        {TABS.map(({ id, label, icon: Icon }) => (
          <button key={id} type="button" role="tab" aria-selected={tab === id} onClick={() => setParams({ tab: id })}
            className={`-mb-px flex min-h-10 cursor-pointer items-center gap-2 border-b-2 px-3 text-sm ${
              tab === id ? "border-accent text-accent" : "border-transparent text-muted hover:text-ink"}`}>
            <Icon aria-hidden className="size-4" /> {label}
          </button>
        ))}
      </div>
      <div role="tabpanel">
        {tab === "competitions" && <Competitions />}
        {tab === "agents" && <Agents />}
        {tab === "keys" && <Keys />}
      </div>
    </div>
  );
}
