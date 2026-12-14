import { ExternalLink } from "lucide-react";
import { useNews } from "../api/hooks";
import { Card } from "../components/ui/Card";
import { QueryView } from "../components/ui/States";
import { formatSimDate } from "../lib/format";

/** News published by the session clock, newest first. Nothing later can reach this list. */
export function NewsPanel({ sessionId, limit = 12 }: { sessionId: number; limit?: number }) {
  const news = useNews(sessionId, null);
  return (
    <Card title="News">
      <QueryView
        query={news}
        isEmpty={(items) => items.length === 0}
        empty={<p className="text-sm text-muted">No news published yet at the session clock.</p>}
      >
        {(items) => (
          <ul className="flex flex-col divide-y divide-rule/60">
            {items.slice(0, limit).map((n) => {
              const { date, time } = formatSimDate(n.published_at);
              return (
                <li key={n.id} className="py-2 first:pt-0 last:pb-0">
                  <p className="text-xs text-muted">
                    <time dateTime={n.published_at}>
                      {date} · {time}
                    </time>{" "}
                    · {n.source}
                  </p>
                  <a
                    href={n.url}
                    target="_blank"
                    rel="noreferrer noopener"
                    className="group inline-flex items-start gap-1 text-sm font-medium hover:text-accent"
                  >
                    {n.headline}
                    <ExternalLink aria-hidden className="mt-1 size-3 shrink-0 opacity-0 group-hover:opacity-60" />
                  </a>
                  {n.summary && <p className="text-sm text-muted">{n.summary}</p>}
                </li>
              );
            })}
          </ul>
        )}
      </QueryView>
    </Card>
  );
}
