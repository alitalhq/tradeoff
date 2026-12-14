import { useState } from "react";
import type { Schemas } from "../api/client";
import { describeError } from "../api/errors";
import { useAssets, useCreateSession } from "../api/hooks";
import { Button } from "../components/ui/Button";
import { Field } from "../components/ui/Field";
import { Modal } from "../components/ui/Modal";
import { Select } from "../components/ui/Select";
import { AssetPicker } from "./AssetPicker";

type Session = Schemas["SessionOut"];

const CASH = /^\d+(\.\d{1,2})?$/;
const MAX_LIVE = 30;

const NEW_YORK = new Intl.DateTimeFormat("en-CA", {
  timeZone: "America/New_York", year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", hourCycle: "h23",
});

/**
 * Calendar dates become midnight in New York (04:00 or 05:00 UTC, by daylight saving time), before the
 * market opens, so the first step shows the first day's close and the end date's bar is still included.
 */
export function dayStart(date: string): string {
  for (const utcHour of ["04", "05"]) {
    const instant = `${date}T${utcHour}:00:00Z`;
    const parts = Object.fromEntries(NEW_YORK.formatToParts(new Date(instant)).map((p) => [p.type, p.value]));
    if (`${parts.year}-${parts.month}-${parts.day}` === date && parts.hour === "00") return instant;
  }
  return `${date}T05:00:00Z`;
}

export function dayAfter(date: string): string {
  const d = new Date(`${date}T00:00:00Z`);
  d.setUTCDate(d.getUTCDate() + 1);
  return dayStart(d.toISOString().slice(0, 10));
}

export function NewReplayModal({ open, onClose, onCreated }: {
  open: boolean;
  onClose: () => void;
  onCreated: (session: Session) => void;
}) {
  const assets = useAssets();
  const create = useCreateSession();
  const [form, setForm] = useState({ start: "2025-01-02", end: "2025-06-30", timeframe: "1d", cash: "10000", period: "", speed: "2" });
  const [assetIds, setAssetIds] = useState<number[]>([]);
  const [error, setError] = useState<string | null>(null);
  const set = (key: keyof typeof form) => (e: { target: { value: string } }) => setForm({ ...form, [key]: e.target.value });

  const submit = (event: React.FormEvent) => {
    event.preventDefault();
    if (!form.start || !form.end || form.end <= form.start) return setError("The end date must be after the start date.");
    if (!CASH.test(form.cash) || Number(form.cash) <= 0) return setError("Starting cash must be a positive amount.");
    if (form.period && !/^\d+$/.test(form.period)) return setError("Period length is a whole number of days.");
    setError(null);
    create.mutate(
      {
        mode: "replay",
        bar_timeframe: form.timeframe as "1d" | "1h",
        start_at: dayStart(form.start),
        end_at: dayAfter(form.end),
        initial_cash: form.cash,
        period_length_days: form.period ? Number(form.period) : null,
        speed: form.speed,
        asset_ids: assetIds.length ? assetIds : null,
      },
      { onSuccess: (s) => { onCreated(s); onClose(); }, onError: (e) => setError(describeError(e)) },
    );
  };

  return (
    <Modal open={open} onClose={onClose} title="New time machine session"
      footer={<>
        <Button variant="quiet" onClick={onClose}>Cancel</Button>
        <Button type="submit" form="new-replay" busy={create.isPending}>Create session</Button>
      </>}>
      <form id="new-replay" className="flex flex-col gap-3" onSubmit={submit} noValidate>
        <p className="text-sm text-muted">
          Trade the past one bar at a time. You only ever see prices and news up to the session clock.
        </p>
        {error && <p role="alert" className="text-sm text-loss">{error}</p>}
        <div className="grid grid-cols-2 gap-3">
          <Field label="Start date" type="date" value={form.start} onChange={set("start")} required />
          <Field label="End date" type="date" value={form.end} onChange={set("end")} required />
          <Select label="Bars" value={form.timeframe} onChange={set("timeframe")}
            options={[{ value: "1d", label: "Daily" }, { value: "1h", label: "Hourly" }]} />
          <Field label="Starting cash ($)" inputMode="decimal" value={form.cash} onChange={set("cash")} />
          <Field label="Period length (days)" inputMode="numeric" value={form.period} onChange={set("period")}
            hint="Optional. Set buy, sell and order limits per period." />
          <Select label="Speed" value={form.speed} onChange={set("speed")}
            options={["0.5", "1", "2", "5", "10", "20"].map((s) => ({ value: s, label: `${s} bar/s` }))} />
        </div>
        {assets.data && (
          <AssetPicker assets={assets.data} selected={assetIds} onChange={setAssetIds}
            label="Stocks (none selected = all)" max={200} />
        )}
      </form>
    </Modal>
  );
}

export function NewLiveModal({ open, onClose, onCreated }: {
  open: boolean;
  onClose: () => void;
  onCreated: (session: Session) => void;
}) {
  const assets = useAssets();
  const create = useCreateSession();
  const [cash, setCash] = useState("10000");
  const [assetIds, setAssetIds] = useState<number[]>([]);
  const [error, setError] = useState<string | null>(null);

  const submit = (event: React.FormEvent) => {
    event.preventDefault();
    if (!assetIds.length) return setError("Pick at least one stock to follow.");
    if (!CASH.test(cash) || Number(cash) <= 0) return setError("Starting cash must be a positive amount.");
    setError(null);
    create.mutate(
      { mode: "live", bar_timeframe: "1m", initial_cash: cash, speed: "1", asset_ids: assetIds },
      { onSuccess: (s) => { onCreated(s); onClose(); }, onError: (e) => setError(describeError(e)) },
    );
  };

  return (
    <Modal open={open} onClose={onClose} title="New live session"
      footer={<>
        <Button variant="quiet" onClick={onClose}>Cancel</Button>
        <Button type="submit" form="new-live" busy={create.isPending}>Start live session</Button>
      </>}>
      <form id="new-live" className="flex flex-col gap-3" onSubmit={submit} noValidate>
        <p className="text-sm text-muted">
          Paper trade today's market on one-minute bars. Orders fill at the next minute's open.
        </p>
        {error && <p role="alert" className="text-sm text-loss">{error}</p>}
        <Field label="Starting cash ($)" inputMode="decimal" value={cash} onChange={(e) => setCash(e.target.value)} />
        {assets.data && (
          <AssetPicker assets={assets.data} selected={assetIds} onChange={setAssetIds} max={MAX_LIVE} />
        )}
      </form>
    </Modal>
  );
}
