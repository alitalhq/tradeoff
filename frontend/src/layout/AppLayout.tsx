import { useQueryClient } from "@tanstack/react-query";
import { BriefcaseBusiness, ChartCandlestick, History, LogOut, Swords, Trophy } from "lucide-react";
import { NavLink, Outlet, useNavigate } from "react-router";
import { useLogout, useMe } from "../api/auth";
import { useQuotes, useSession } from "../api/hooks";
import { useSessionSocket } from "../api/ws";
import { SessionClock, type SessionStatus } from "../components/SessionClock";
import { useActiveSession } from "../session/ActiveSession";
import { applyMessage } from "../session/stream";
import { newestQuote } from "../trade/live";
import { ThemeToggle } from "./ThemeToggle";

const NAV = [
  { to: "/trade", label: "Trade", icon: ChartCandlestick },
  { to: "/leaderboard", label: "Leaderboard", icon: Trophy },
];

// Extras: trading the past, AI agents and the report card of those sessions.
const PRACTICE = [
  { to: "/replay", label: "Time Machine", icon: History },
  { to: "/arena", label: "AI Arena", icon: Swords },
  { to: "/portfolio", label: "Report card", icon: BriefcaseBusiness },
];

/** The one socket for the active session: every pushed message is folded into the query cache. */
function LiveSessionClock({ sessionId }: { sessionId: number }) {
  const client = useQueryClient();
  const session = useSession(sessionId);
  useSessionSocket(sessionId, (message) => applyMessage(client, sessionId, message));
  const data = session.data;
  const quotes = useQuotes(data?.mode === "live");
  return (
    <SessionClock
      simTime={data?.sim_time}
      startAt={data?.start_at}
      endAt={data?.end_at}
      status={data?.status as SessionStatus | undefined}
      periods={data?.periods}
      pricedAt={newestQuote(quotes.data)}
    />
  );
}

function UserMenu() {
  const me = useMe();
  const logout = useLogout();
  const navigate = useNavigate();
  const { setSessionId } = useActiveSession();
  if (!me.data) return null;
  return (
    <div className="flex items-center gap-1">
      <span className="hidden max-w-40 truncate text-sm text-muted sm:inline" title={me.data.email}>
        {me.data.display_name}
      </span>
      <button
        type="button"
        aria-label="Log out"
        title="Log out"
        disabled={logout.isPending}
        onClick={() =>
          logout.mutate(undefined, {
            onSettled: () => {
              setSessionId(null);
              navigate("/login", { replace: true });
            },
          })
        }
        className="flex size-10 cursor-pointer items-center justify-center rounded-md text-muted hover:bg-rule/60 hover:text-ink disabled:opacity-50"
      >
        <LogOut aria-hidden className="size-4" />
      </button>
    </div>
  );
}

function NavItem({ to, label, icon: Icon }: { to: string; label: string; icon: typeof History }) {
  return (
    <NavLink
      to={to}
      className={({ isActive }) =>
        `flex min-h-14 flex-1 flex-col items-center justify-center gap-0.5 text-xs md:min-h-10 md:flex-none md:flex-row md:justify-start md:gap-2.5 md:rounded-md md:px-3 md:text-sm ${
          isActive ? "text-accent md:bg-accent/10" : "text-muted hover:text-ink md:hover:bg-rule/50"
        }`
      }
    >
      <Icon aria-hidden className="size-5 md:size-4" />
      {label}
    </NavLink>
  );
}

export function AppLayout() {
  const { sessionId } = useActiveSession();

  return (
    <div className="flex min-h-dvh flex-col">
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:left-2 focus:top-2 focus:z-50 focus:rounded focus:bg-raised focus:px-3 focus:py-2">
        Skip to content
      </a>
      <header className="sticky top-0 z-30 flex h-16 items-center gap-4 border-b border-rule bg-raised px-4">
        <span className="shrink-0 text-base font-semibold tracking-tight">TradeOff</span>
        <div className="min-w-0 flex-1">
          {sessionId !== null ? <LiveSessionClock sessionId={sessionId} /> : <SessionClock />}
        </div>
        <div className="flex shrink-0 items-center gap-2">
          <UserMenu />
          <ThemeToggle />
        </div>
      </header>

      <div className="flex flex-1">
        <nav
          aria-label="Main"
          className="fixed inset-x-0 bottom-0 z-30 flex border-t border-rule bg-raised md:static md:w-52 md:flex-col md:gap-0.5 md:border-r md:border-t-0 md:p-2"
        >
          {NAV.map((item) => <NavItem key={item.to} {...item} />)}
          <p className="hidden px-3 pb-1 pt-5 text-xs font-medium uppercase tracking-wide text-muted md:block">Practice</p>
          {PRACTICE.map((item) => <NavItem key={item.to} {...item} />)}
        </nav>
        <main id="main" className="min-w-0 flex-1 p-4 pb-20 md:p-6">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
