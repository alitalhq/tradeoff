import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, waitFor } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { meKey } from "../api/auth";
import { api, signalSocketRefused, signalUnauthorized } from "../api/client";
import { ActiveSessionProvider } from "../session/ActiveSession";
import { AuthEvents } from "./AuthEvents";

const ADA = { id: 1, email: "ada@example.com", display_name: "Ada" };
const reply = (status: number, data: unknown) => ({ data, response: new Response(null, { status }) }) as never;

function mount() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  client.setQueryData(meKey, ADA);
  render(
    <QueryClientProvider client={client}>
      <ActiveSessionProvider>
        <AuthEvents />
      </ActiveSessionProvider>
    </QueryClientProvider>,
  );
  return client;
}

afterEach(() => vi.restoreAllMocks());

test("a refused socket with a valid session keeps the user logged in", async () => {
  const get = vi.spyOn(api, "GET").mockResolvedValue(reply(200, ADA));
  const client = mount();
  signalSocketRefused();
  await waitFor(() => expect(get).toHaveBeenCalledWith("/api/auth/me"));
  expect(client.getQueryData(meKey)).toEqual(ADA);
});

test("a refused socket after the session expired logs the user out", async () => {
  vi.spyOn(api, "GET").mockResolvedValue(reply(401, undefined));
  const client = mount();
  signalSocketRefused();
  await waitFor(() => expect(client.getQueryData(meKey)).toBeNull());
});

test("an expired session forgets the active replay session", async () => {
  localStorage.setItem("tradeoff.activeSessionId", "42");
  const client = mount();
  signalUnauthorized();
  await waitFor(() => expect(client.getQueryData(meKey)).toBeNull());
  expect(localStorage.getItem("tradeoff.activeSessionId")).toBeNull();
});
