import type { ReactNode } from "react";
import { ThemeToggle } from "../layout/ThemeToggle";

// A past trading day: the line is drawn up to the session clock and nothing after it exists yet.
const SEEN = [62, 58, 60, 54, 57, 49, 52, 46, 48, 41, 44, 38];
const STEP = 24;
const CLOCK_X = (SEEN.length - 1) * STEP;

function ClockedChart() {
  const points = SEEN.map((y, i) => `${i * STEP},${y}`).join(" ");
  return (
    <figure className="flex flex-col gap-3">
      <svg viewBox={`-4 0 ${CLOCK_X + 132} 96`} className="w-full max-w-md" aria-hidden>
        <line x1="0" y1="88" x2={CLOCK_X + 128} y2="88" className="stroke-rule" strokeWidth="1" />
        <polyline points={points} fill="none" className="stroke-accent" strokeWidth="2" strokeLinejoin="round" />
        <circle cx={CLOCK_X} cy={SEEN.at(-1)} r="3.5" className="fill-accent" />
        <line x1={CLOCK_X} y1="6" x2={CLOCK_X} y2="88" className="stroke-ink" strokeWidth="1" strokeDasharray="3 3" />
        <rect x={CLOCK_X + 6} y="8" width="118" height="80" className="fill-rule/40" />
      </svg>
      <figcaption className="max-w-sm text-sm text-muted">
        Every session runs on its own clock. You see prices and news up to it, never past it, and so
        do the agents you compete against.
      </figcaption>
    </figure>
  );
}

/** Shared frame for login and register: the form on the left, what TradeOff is about on the right. */
export function AuthLayout({ title, intro, children }: { title: string; intro: ReactNode; children: ReactNode }) {
  return (
    <div className="grid min-h-dvh md:grid-cols-[minmax(22rem,30rem)_1fr]">
      <main id="main" className="flex flex-col bg-raised px-6 py-6 sm:px-10">
        <div className="flex items-center justify-between">
          <span className="text-base font-semibold tracking-tight">TradeOff</span>
          <ThemeToggle />
        </div>
        <div className="flex flex-1 flex-col justify-center py-10">
          <h1 className="text-2xl font-semibold tracking-tight">{title}</h1>
          <div className="mt-2 text-sm text-muted">{intro}</div>
          <div className="mt-8">{children}</div>
        </div>
      </main>
      <aside className="hidden flex-col justify-center gap-8 border-l border-rule bg-paper px-12 md:flex">
        <p className="max-w-md text-xl font-medium leading-snug text-balance">
          Trade the past one bar at a time, live markets as they move, or an arena of AI agents.
        </p>
        <ClockedChart />
      </aside>
    </div>
  );
}
