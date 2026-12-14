import { CircleStop, Wifi, WifiOff } from "lucide-react";
import { useEffect, useState } from "react";
import type { Schemas } from "../api/client";
import { describeError } from "../api/errors";
import { useLiveStatus, useSessions, useStopSession } from "../api/hooks";
import { Badge } from "../components/ui/Badge";
import { Button } from "../components/ui/Button";
import { Card } from "../components/ui/Card";
import { EmptyState } from "../components/ui/States";
import { useToast } from "../components/ui/Toast";
import { useActiveSession } from "../session/ActiveSession";
import { NewLiveModal } from "../trading/NewSession";
import { SessionBar } from "../trading/SessionBar";
import { Workspace } from "../trading/Workspace";

function FeedStatus({ status }: { status: Schemas["LiveStatus"] }) {
  const bars = status.streams.bars;
  const connected = bars?.connected ?? false;
  const Icon = connected ? Wifi : WifiOff;
  return (
    <p className="flex flex-wrap items-center gap-2 text-sm text-muted">
      <Icon aria-hidden className={`size-4 ${connected ? "text-gain" : ""}`} />
      Alpaca {status.feed.toUpperCase()} feed:{" "}
      <Badge tone={connected ? "gain" : "neutral"}>
        {connected ? `streaming ${bars!.symbols.length} stock${bars!.symbols.length === 1 ? "" : "s"}` : "idle"}
      </Badge>
      {bars?.error && <span className="text-loss">Last error: {bars.error}</span>}
    </p>
  );
}

function LiveControls({ session }: { session: Schemas["SessionOut"] }) {
  const stop = useStopSession(session.id);
  const toast = useToast();
  const running = session.status === "running";
  return (
    <div className="flex flex-wrap items-center gap-3 rounded-lg border border-rule bg-raised px-3 py-2 text-sm">
      <Badge tone={running ? "accent" : "gain"}>{running ? "Live" : "Ended"}</Badge>
      <span className="text-muted">
        {running ? "Minute bars appear as each minute closes. Outside market hours nothing moves." : "This session has ended."}
      </span>
      {running && (
        <Button size="sm" variant="quiet" className="ml-auto" busy={stop.isPending}
          onClick={() => stop.mutate(undefined, {
            onSuccess: () => toast.show("Live session ended. Pending orders were cancelled.", "info"),
            onError: (e) => toast.show(describeError(e), "error"),
          })}>
          <CircleStop aria-hidden className="size-4" /> End session
        </Button>
      )}
    </div>
  );
}

export function LivePage() {
  const status = useLiveStatus();
  const sessions = useSessions();
  const { sessionId, setSessionId } = useActiveSession();
  const [creating, setCreating] = useState(false);
  const lives = (sessions.data ?? []).filter((s) => s.mode === "live");
  const current = lives.some((s) => s.id === sessionId) ? sessionId : null;
  const running = lives.find((s) => s.status === "running");

  useEffect(() => {
    if (current === null && running) setSessionId(running.id);
  }, [current, running, setSessionId]);

  const configured = status.data?.configured ?? true;

  return (
    <div className="flex flex-col gap-4">
      <SessionBar title="Live" sessions={lives} value={current} onSelect={setSessionId}
        onNew={() => setCreating(true)} newLabel="New live session" />
      {status.data && configured && <FeedStatus status={status.data} />}
      {!configured ? (
        <Card title="Live data isn't set up">
          <div className="flex flex-col gap-2 text-sm">
            <p>
              Live mode streams real-time prices and news from Alpaca. Add a free Alpaca account's keys to the
              server's <code className="font-mono">.env</code> and restart it:
            </p>
            <pre className="overflow-x-auto rounded-md bg-paper px-3 py-2 font-mono text-xs">
              ALPACA_API_KEY_ID=…{"\n"}ALPACA_API_SECRET_KEY=…
            </pre>
            <p className="text-muted">Until then, the Time Machine and the Arena work on stored data.</p>
          </div>
        </Card>
      ) : current === null ? (
        <EmptyState title="Follow today's market minute by minute with paper money."
          action={<Button onClick={() => setCreating(true)}>Start a live session</Button>} />
      ) : (
        <Workspace key={current} sessionId={current} controls={(s) => <LiveControls session={s} />} />
      )}
      {creating && <NewLiveModal open onClose={() => setCreating(false)} onCreated={(s) => setSessionId(s.id)} />}
    </div>
  );
}
