import { Plus } from "lucide-react";
import type { Schemas } from "../api/client";
import { Button } from "../components/ui/Button";
import { formatMoney, formatSimDate } from "../lib/format";

type Summary = Schemas["SessionSummary"];

export function sessionLabel(s: Summary): string {
  const start = formatSimDate(s.start_at).date;
  const range = s.end_at ? `${start} → ${formatSimDate(s.end_at).date}` : `since ${start}`;
  return `#${s.id} · ${range} · ${formatMoney(s.initial_cash)} · ${s.status}`;
}

/** Pick one of the user's sessions of a mode, or start a new one. */
export function SessionBar({ title, sessions, value, onSelect, onNew, newLabel }: {
  title: string;
  sessions: Summary[];
  value: number | null;
  onSelect: (id: number) => void;
  onNew: () => void;
  newLabel: string;
}) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-3">
      <h1 className="text-xl font-semibold tracking-tight">{title}</h1>
      <div className="flex flex-wrap items-center gap-2">
        {sessions.length > 0 && (
          <label className="flex items-center gap-2 text-sm text-muted">
            Session
            <select
              value={value ?? ""}
              onChange={(e) => onSelect(Number(e.target.value))}
              className="min-h-10 max-w-[min(28rem,80vw)] cursor-pointer rounded-md border border-rule bg-raised px-2 text-sm text-ink"
            >
              {value === null && <option value="">Choose a session</option>}
              {sessions.map((s) => (
                <option key={s.id} value={s.id}>{sessionLabel(s)}</option>
              ))}
            </select>
          </label>
        )}
        <Button onClick={onNew}>
          <Plus aria-hidden className="size-4" /> {newLabel}
        </Button>
      </div>
    </div>
  );
}
