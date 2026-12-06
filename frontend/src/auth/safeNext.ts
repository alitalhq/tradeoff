/** Only same-site paths may be a post-login destination; anything else would be an open redirect. */
export function safeNext(next: string | null, fallback = "/replay"): string {
  if (!next || !next.startsWith("/") || next.startsWith("//") || next.startsWith("/\\")) return fallback;
  if (next.startsWith("/login") || next.startsWith("/register")) return fallback;
  return next;
}
