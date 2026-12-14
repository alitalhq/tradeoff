import { Pause, Play, SkipForward, SlidersHorizontal } from "lucide-react";
import { Link } from "react-router";
import { useState } from "react";
import type { Schemas } from "../api/client";
import { ApiError, describeError } from "../api/errors";
import { usePause, usePlay, useSetPeriodLimit, useSetSpeed, useStep } from "../api/hooks";
import { Badge } from "../components/ui/Badge";
import { Button } from "../components/ui/Button";
import { Field } from "../components/ui/Field";
import { Modal } from "../components/ui/Modal";
import { useToast } from "../components/ui/Toast";
import { formatSimDate } from "../lib/format";

type Session = Schemas["SessionOut"];

const SPEEDS = ["0.5", "1", "2", "5", "10", "20"];
const STATUS = {
  created: ["Ready", "neutral"],
  running: ["Running", "accent"],
  paused: ["Paused", "neutral"],
  awaiting_limits: ["Waiting for limits", "loss"],
  finished: ["Finished", "gain"],
} as const;

/** The period that contains the clock, or the one starting at it. */
export function currentPeriod(session: Session) {
  const now = Date.parse(session.sim_time);
  return session.periods.find((p) => now >= Date.parse(p.starts_at) && now < Date.parse(p.ends_at)) ?? null;
}

const AMOUNT = /^\d+(\.\d{1,2})?$/;

export function LimitsModal({ session, open, onClose, onSaved }: {
  session: Session;
  open: boolean;
  onClose: () => void;
  onSaved?: () => void;
}) {
  const period = currentPeriod(session);
  const save = useSetPeriodLimit(session.id);
  const toast = useToast();
  const [values, setValues] = useState({ buy: "", sell: "", orders: "" });
  const [error, setError] = useState<string | null>(null);
  if (!period) return null;
  const { date: from } = formatSimDate(period.starts_at);
  const { date: to } = formatSimDate(period.ends_at);

  const submit = (event: React.FormEvent) => {
    event.preventDefault();
    const bad = (v: string, re: RegExp) => v !== "" && !re.test(v);
    if (bad(values.buy, AMOUNT) || bad(values.sell, AMOUNT) || bad(values.orders, /^\d+$/)) {
      setError("Use whole dollars or cents for amounts and a whole number for orders.");
      return;
    }
    setError(null);
    save.mutate(
      {
        periodNo: period.period_no,
        max_buy_amount: values.buy || null,
        max_sell_amount: values.sell || null,
        max_orders: values.orders ? Number(values.orders) : null,
      },
      {
        onSuccess: () => {
          toast.show(`Limits set for period ${period.period_no}.`, "success");
          onSaved?.();
          onClose();
        },
        onError: (e) => setError(describeError(e)),
      },
    );
  };

  return (
    <Modal open={open} onClose={onClose} title={`Limits for period ${period.period_no} of ${session.periods.length}`}
      footer={<>
        <Button variant="quiet" onClick={onClose}>Cancel</Button>
        <Button type="submit" form="limits-form" busy={save.isPending}>Save limits</Button>
      </>}>
      <form id="limits-form" className="flex flex-col gap-3" onSubmit={submit} noValidate>
        <p className="text-sm text-muted">
          {from} – {to}. Decide your limits before the period starts; the clock waits until you do. Leave a field
          empty for no limit.
        </p>
        {error && <p role="alert" className="text-sm text-loss">{error}</p>}
        <Field label="Most you'll spend on buys ($)" inputMode="decimal" value={values.buy}
          onChange={(e) => setValues({ ...values, buy: e.target.value.trim() })} />
        <Field label="Most you'll sell ($)" inputMode="decimal" value={values.sell}
          onChange={(e) => setValues({ ...values, sell: e.target.value.trim() })} />
        <Field label="Most orders" inputMode="numeric" value={values.orders}
          onChange={(e) => setValues({ ...values, orders: e.target.value.trim() })} />
      </form>
    </Modal>
  );
}

export function ReplayControls({ session }: { session: Session }) {
  const play = usePlay(session.id);
  const pause = usePause(session.id);
  const step = useStep(session.id);
  const speed = useSetSpeed(session.id);
  const toast = useToast();
  const [limitsOpen, setLimitsOpen] = useState(false);
  // Play was refused for missing limits: once they're saved, carry on playing.
  const [playAfterLimits, setPlayAfterLimits] = useState(false);
  const [label, tone] = STATUS[session.status as keyof typeof STATUS] ?? ["", "neutral"];
  const running = session.status === "running";
  const finished = session.status === "finished";
  const busy = play.isPending || pause.isPending || step.isPending;

  const onError = (error: unknown) => {
    if (error instanceof ApiError && error.reason === "limits_required") {
      setPlayAfterLimits(true);
      setLimitsOpen(true);
    } else toast.show(describeError(error), "error");
  };

  if (finished) {
    return (
      <div className="flex flex-wrap items-center gap-3 rounded-lg border border-rule bg-raised px-3 py-2 text-sm">
        <Badge tone={tone}>{label}</Badge>
        <span className="text-muted">This session has reached its end date.</span>
        <Link to="/portfolio" className="ml-auto font-medium text-accent hover:underline">See the report card →</Link>
      </div>
    );
  }

  return (
    <div className="flex flex-wrap items-center gap-2 rounded-lg border border-rule bg-raised px-3 py-2">
      {running ? (
        <Button size="sm" variant="quiet" busy={pause.isPending} onClick={() => pause.mutate(undefined, { onError })}>
          <Pause aria-hidden className="size-4" /> Pause
        </Button>
      ) : (
        <Button size="sm" disabled={finished || busy} onClick={() => play.mutate(undefined, { onError })}>
          <Play aria-hidden className="size-4" /> {session.status === "created" ? "Start" : "Play"}
        </Button>
      )}
      <Button size="sm" variant="quiet" disabled={running || finished || busy}
        onClick={() => step.mutate(undefined, { onError })} title="Move to the next bar close">
        <SkipForward aria-hidden className="size-4" /> Step
      </Button>
      <label className="flex items-center gap-2 text-sm text-muted">
        Speed
        <select
          value={String(Number(session.speed))}
          disabled={finished}
          onChange={(e) => speed.mutate(e.target.value, { onError })}
          className="min-h-8 cursor-pointer rounded-md border border-rule bg-raised px-2 text-sm text-ink"
        >
          {SPEEDS.map((s) => (
            <option key={s} value={s}>{s} bar/s</option>
          ))}
        </select>
      </label>
      {session.periods.length > 0 && !finished && (
        <Button size="sm" variant="quiet" onClick={() => setLimitsOpen(true)} disabled={!currentPeriod(session)}>
          <SlidersHorizontal aria-hidden className="size-4" /> Limits
        </Button>
      )}
      <span className="ml-auto"><Badge tone={tone}>{label}</Badge></span>
      {session.status === "awaiting_limits" && !limitsOpen && (
        <Button size="sm" onClick={() => setLimitsOpen(true)}>Set limits to continue</Button>
      )}
      {limitsOpen && (
        <LimitsModal session={session} open
          onClose={() => { setLimitsOpen(false); setPlayAfterLimits(false); }}
          onSaved={() => { if (playAfterLimits && session.status !== "awaiting_limits") play.mutate(undefined, { onError }); }} />
      )}
    </div>
  );
}
