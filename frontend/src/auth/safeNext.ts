/** Only same-site paths may be a post-login destination; anything else would be an open redirect. */
export function safeNext(next: string | null, fallback = "/replay"): string {
  // Browsers drop tabs and newlines and read "\" as "/", so "/\t/evil.example" would become "//evil.example".
  if (!next || /[\x00-\x1f\x7f\\]/.test(next) || !next.startsWith("/") || next.startsWith("//")) return fallback;
  let url: URL;
  try {
    url = new URL(next, window.location.origin);
  } catch {
    return fallback;
  }
  if (url.origin !== window.location.origin) return fallback;
  // Dot segments are resolved here, so "/.//evil.example" comes out as "//evil.example": check the result too.
  const path = url.pathname;
  if (path.startsWith("//") || path.startsWith("/login") || path.startsWith("/register")) return fallback;
  return path + url.search + url.hash;
}
