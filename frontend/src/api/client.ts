import createClient from "openapi-fetch";
import type { components, paths } from "./schema";

export type Schemas = components["schemas"];
export type Bar = Schemas["Bar"];
export type NewsItem = Schemas["NewsItem"];

/** Fired when the server says the session cookie is missing or expired. */
export const authEvents = new EventTarget();

export function signalUnauthorized() {
  authEvents.dispatchEvent(new Event("unauthorized"));
}

// The session cookie rides along automatically: same origin, httpOnly, never touched by scripts.
export const api = createClient<paths>({ baseUrl: "/" });
