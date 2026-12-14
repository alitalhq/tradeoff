import { useId, useMemo, useState } from "react";
import type { Schemas } from "../api/client";

type Asset = Schemas["AssetOut"];

const SHOWN = 60;

/** Checkbox list with a search box; the asset list can hold thousands of symbols after an import. */
export function AssetPicker({ assets, selected, onChange, max, label = "Stocks" }: {
  assets: Asset[];
  selected: number[];
  onChange: (ids: number[]) => void;
  max?: number;
  label?: string;
}) {
  const [query, setQuery] = useState("");
  const id = useId();
  const chosen = new Set(selected);
  const matches = useMemo(() => {
    const q = query.trim().toLowerCase();
    const hits = q ? assets.filter((a) => a.symbol.toLowerCase().includes(q) || a.name.toLowerCase().includes(q)) : assets;
    // Selected stocks stay visible at the top whatever the filter.
    return [...assets.filter((a) => chosen.has(a.id)), ...hits.filter((a) => !chosen.has(a.id))].slice(0, SHOWN);
  }, [assets, query, selected]);
  const full = max !== undefined && selected.length >= max;

  const toggle = (assetId: number) =>
    onChange(chosen.has(assetId) ? selected.filter((x) => x !== assetId) : [...selected, assetId]);

  return (
    <fieldset className="flex flex-col gap-2">
      <legend className="text-sm font-medium">
        {label}{" "}
        <span className="font-normal text-muted">
          ({selected.length} selected{max !== undefined ? `, up to ${max}` : ""})
        </span>
      </legend>
      <label htmlFor={id} className="sr-only">
        Search stocks
      </label>
      <input
        id={id}
        type="search"
        placeholder="Search by symbol or name"
        value={query}
        onChange={(e) => setQuery(e.target.value)}
        className="min-h-10 rounded-md border border-rule bg-raised px-3 text-sm"
      />
      <div className="max-h-56 overflow-y-auto rounded-md border border-rule">
        {matches.length === 0 && <p className="px-3 py-2 text-sm text-muted">No stock matches “{query}”.</p>}
        {matches.map((a) => (
          <label
            key={a.id}
            className="flex cursor-pointer items-center gap-3 border-b border-rule/60 px-3 py-2 text-sm last:border-0 hover:bg-paper/60"
          >
            <input
              type="checkbox"
              checked={chosen.has(a.id)}
              disabled={!chosen.has(a.id) && full}
              onChange={() => toggle(a.id)}
              className="size-4 accent-[var(--accent)]"
            />
            <span className="w-14 font-mono text-xs font-medium">{a.symbol}</span>
            <span className="min-w-0 flex-1 truncate">{a.name}</span>
            <span className="hidden text-xs text-muted sm:inline">{a.sector}</span>
          </label>
        ))}
      </div>
    </fieldset>
  );
}
