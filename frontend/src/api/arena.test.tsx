import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, renderHook } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, expect, test, vi } from "vitest";
import { arenaKeys, useJoinCompetition, useSaveCredential } from "./arena";
import { api } from "./client";

function wrapper() {
  const client = new QueryClient({ defaultOptions: { mutations: { retry: false } } });
  return {
    client,
    wrapper: ({ children }: { children: ReactNode }) => (
      <QueryClientProvider client={client}>{children}</QueryClientProvider>
    ),
  };
}

const ok = (data: unknown) => ({ data, error: undefined, response: new Response(null, { status: 200 }) }) as never;

afterEach(() => vi.restoreAllMocks());

test("joining stores the updated competition", async () => {
  const competition = { id: 3, competitors: [{ competitor_id: 9 }] };
  const post = vi.spyOn(api, "POST").mockResolvedValue(ok(competition));
  const { client, wrapper: w } = wrapper();
  const { result } = renderHook(() => useJoinCompetition(3), { wrapper: w });
  await act(() => result.current.mutateAsync(5));
  expect(post).toHaveBeenCalledWith("/api/competitions/{competition_id}/join", {
    params: { path: { competition_id: 3 } },
    body: { agent_id: 5 },
  });
  expect(client.getQueryData(arenaKeys.competition(3))).toEqual(competition);
});

test("saving a key sends it only in the body", async () => {
  const put = vi.spyOn(api, "PUT").mockResolvedValue(ok({ provider: "Anthropic", key_last4: "1234" }));
  const { wrapper: w } = wrapper();
  const { result } = renderHook(() => useSaveCredential(), { wrapper: w });
  await act(() => result.current.mutateAsync({ provider: "anthropic", apiKey: "sk-abc-1234" }));
  expect(put).toHaveBeenCalledWith("/api/credentials/{provider}", {
    params: { path: { provider: "anthropic" } },
    body: { api_key: "sk-abc-1234" },
  });
});
