import { useEffect, useState } from "react";
import { useAssets, useSessions } from "../api/hooks";
import { Card } from "../components/ui/Card";
import { Button } from "../components/ui/Button";
import { EmptyState, QueryView } from "../components/ui/States";
import { useActiveSession } from "../session/ActiveSession";
import { NewReplayModal } from "../trading/NewSession";
import { ReplayControls } from "../trading/ReplayControls";
import { SessionBar } from "../trading/SessionBar";
import { Workspace } from "../trading/Workspace";

export function NoMarketData() {
  return (
    <Card title="No market data yet">
      <div className="flex flex-col gap-2 text-sm">
        <p>Load the fictional demo market (no API keys needed):</p>
        <pre className="overflow-x-auto rounded-md bg-paper px-3 py-2 font-mono text-xs">python -m app.ingest demo</pre>
        <p className="text-muted">
          Or import real prices and news from Alpaca with <code className="font-mono">python -m app.ingest assets</code>,{" "}
          <code className="font-mono">bars</code> and <code className="font-mono">news</code>.
        </p>
      </div>
    </Card>
  );
}

export function ReplayPage() {
  const sessions = useSessions();
  const assets = useAssets();
  const { sessionId, setSessionId } = useActiveSession();
  const [creating, setCreating] = useState(false);
  const replays = (sessions.data ?? []).filter((s) => s.mode === "replay");
  const current = replays.some((s) => s.id === sessionId) ? sessionId : null;

  // Open the newest replay when the header follows nothing (or a live session).
  useEffect(() => {
    if (current === null && replays.length > 0) setSessionId(replays[0].id);
  }, [current, replays, setSessionId]);

  return (
    <div className="flex flex-col gap-4">
      <SessionBar title="Time Machine" sessions={replays} value={current} onSelect={setSessionId}
        onNew={() => setCreating(true)} newLabel="New session" />
      <QueryView query={sessions}>
        {() =>
          assets.data && assets.data.length === 0 ? (
            <NoMarketData />
          ) : current === null ? (
            <EmptyState
              title="Pick a date range and trade it bar by bar, without knowing what comes next."
              action={<Button onClick={() => setCreating(true)}>Create your first session</Button>}
            />
          ) : (
            <Workspace key={current} sessionId={current} controls={(s) => <ReplayControls session={s} />} />
          )
        }
      </QueryView>
      {creating && <NewReplayModal open onClose={() => setCreating(false)} onCreated={(s) => setSessionId(s.id)} />}
    </div>
  );
}
