import { useQueryClient } from "@tanstack/react-query";
import { useEffect } from "react";
import { fetchMe, meKey } from "../api/auth";
import { authEvents } from "../api/client";
import { useActiveSession } from "../session/ActiveSession";

/** Reacts to auth signals from API calls and sockets; RequireAuth then redirects when me is null. */
export function AuthEvents() {
  const client = useQueryClient();
  const { setSessionId } = useActiveSession();

  useEffect(() => {
    // An HTTP 401 only comes from a missing or expired session cookie.
    const expire = () => {
      if (client.getQueryData(meKey) === null) return;
      client.clear();
      setSessionId(null);
      client.setQueryData(meKey, null);
    };
    // A refused socket may only mean no access to that session, so ask the server who we are.
    const recheck = () => {
      client.fetchQuery({ queryKey: meKey, queryFn: fetchMe, staleTime: 0 }).catch(() => {});
    };
    authEvents.addEventListener("unauthorized", expire);
    authEvents.addEventListener("socket-refused", recheck);
    return () => {
      authEvents.removeEventListener("unauthorized", expire);
      authEvents.removeEventListener("socket-refused", recheck);
    };
  }, [client, setSessionId]);

  return null;
}
