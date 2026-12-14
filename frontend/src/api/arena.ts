import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, type Schemas } from "./client";
import { unwrap } from "./hooks";

export const arenaKeys = {
  models: ["llm-models"] as const,
  credentials: ["credentials"] as const,
  agents: ["agents"] as const,
  competitions: ["competitions"] as const,
  competition: (id: number) => ["competitions", id] as const,
  standings: (id: number) => ["competitions", id, "standings"] as const,
  decisions: (id: number, competitorId: number) => ["competitions", id, "decisions", competitorId] as const,
};

export function useModels() {
  return useQuery({ queryKey: arenaKeys.models, queryFn: () => unwrap(api.GET("/api/llm-models")) });
}

export function useCredentials() {
  return useQuery({ queryKey: arenaKeys.credentials, queryFn: () => unwrap(api.GET("/api/credentials")) });
}

export function useSaveCredential() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ provider, apiKey }: { provider: string; apiKey: string }) =>
      unwrap(api.PUT("/api/credentials/{provider}", { params: { path: { provider } }, body: { api_key: apiKey } })),
    onSuccess: () => client.invalidateQueries({ queryKey: arenaKeys.credentials }),
  });
}

export function useDeleteCredential() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (provider: string) => unwrap(api.DELETE("/api/credentials/{provider}", { params: { path: { provider } } })),
    onSuccess: () => client.invalidateQueries({ queryKey: arenaKeys.credentials }),
  });
}

export function useAgents() {
  return useQuery({ queryKey: arenaKeys.agents, queryFn: () => unwrap(api.GET("/api/agents")) });
}

export function useCreateAgent() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: Schemas["AgentIn"]) => unwrap(api.POST("/api/agents", { body })),
    onSuccess: () => client.invalidateQueries({ queryKey: arenaKeys.agents }),
  });
}

export function useDeleteAgent() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (agentId: number) =>
      unwrap(api.DELETE("/api/agents/{agent_id}", { params: { path: { agent_id: agentId } } })),
    onSuccess: () => client.invalidateQueries({ queryKey: arenaKeys.agents }),
  });
}

export function useCompetitions() {
  return useQuery({ queryKey: arenaKeys.competitions, queryFn: () => unwrap(api.GET("/api/competitions")) });
}

export function useCompetition(id: number) {
  return useQuery({
    queryKey: arenaKeys.competition(id),
    queryFn: () =>
      unwrap(api.GET("/api/competitions/{competition_id}", { params: { path: { competition_id: id } } })),
  });
}

export function useCreateCompetition() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: Schemas["CompetitionCreate"]) => unwrap(api.POST("/api/competitions", { body })),
    onSuccess: (competition) => {
      client.setQueryData(arenaKeys.competition(competition.id), competition);
      client.invalidateQueries({ queryKey: arenaKeys.competitions, exact: true });
    },
  });
}

export function useJoinCompetition(id: number) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (agentId: number) =>
      unwrap(
        api.POST("/api/competitions/{competition_id}/join", {
          params: { path: { competition_id: id } },
          body: { agent_id: agentId },
        }),
      ),
    onSuccess: (competition) => client.setQueryData(arenaKeys.competition(id), competition),
  });
}

function useCompetitionAction(id: number, action: "start" | "pause") {
  const client = useQueryClient();
  return useMutation({
    mutationFn: () =>
      unwrap(api.POST(`/api/competitions/{competition_id}/${action}`, { params: { path: { competition_id: id } } })),
    onSuccess: (competition) => client.setQueryData(arenaKeys.competition(id), competition),
  });
}

export const useStartCompetition = (id: number) => useCompetitionAction(id, "start");
export const usePauseCompetition = (id: number) => useCompetitionAction(id, "pause");

export function useStandings(id: number) {
  return useQuery({
    queryKey: arenaKeys.standings(id),
    queryFn: () =>
      unwrap(api.GET("/api/competitions/{competition_id}/standings", { params: { path: { competition_id: id } } })),
  });
}

export function useDecisions(id: number, competitorId: number) {
  return useQuery({
    queryKey: arenaKeys.decisions(id, competitorId),
    queryFn: () =>
      unwrap(
        api.GET("/api/competitions/{competition_id}/decisions", {
          params: { path: { competition_id: id }, query: { competitor_id: competitorId } },
        }),
      ),
  });
}
