import { useEffect, useRef, useState } from "react";
import { signalUnauthorized } from "./client";
import type { WsSchema } from "./ws-types";

export type ServerMessage = WsSchema;
export type SocketStatus = "connecting" | "open" | "closed";

const BASE_DELAY_MS = 1_000;
const MAX_DELAY_MS = 30_000;
const POLICY_VIOLATION = 1008;

function socketUrl(sessionId: number): string {
  const { protocol, host } = window.location;
  const scheme = protocol === "https:" ? "wss" : "ws";
  return `${scheme}://${host}/ws/sessions/${sessionId}`;
}

/** Subscribe to a session's live messages; reconnects with 1s, 2s, 4s… backoff capped at 30s. */
export function useSessionSocket(
  sessionId: number,
  onMessage: (message: ServerMessage) => void,
): { status: SocketStatus } {
  const [status, setStatus] = useState<SocketStatus>("connecting");
  const handler = useRef(onMessage);
  handler.current = onMessage;

  useEffect(() => {
    let socket: WebSocket | null = null;
    let timer: ReturnType<typeof setTimeout> | undefined;
    let attempt = 0;
    let disposed = false;

    const connect = () => {
      setStatus("connecting");
      socket = new WebSocket(socketUrl(sessionId));
      socket.onopen = () => {
        attempt = 0;
        setStatus("open");
      };
      socket.onmessage = (event) => handler.current(JSON.parse(event.data) as ServerMessage);
      socket.onclose = (event?: CloseEvent) => {
        if (disposed) return;
        setStatus("closed");
        // 1008: no valid session or no access. Retrying cannot fix that, so stop and re-check login.
        if (event?.code === POLICY_VIOLATION) {
          signalUnauthorized();
          return;
        }
        const delay = Math.min(BASE_DELAY_MS * 2 ** attempt, MAX_DELAY_MS);
        attempt += 1;
        timer = setTimeout(connect, delay);
      };
    };

    connect();
    return () => {
      disposed = true;
      clearTimeout(timer);
      socket?.close();
    };
  }, [sessionId]);

  return { status };
}
