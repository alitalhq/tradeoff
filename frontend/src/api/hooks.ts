import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, type Schemas } from "./client";
import { ApiError } from "./errors";

type Result<T> = { data?: T; error?: unknown; response: Response };

/** Turn an openapi-fetch result into data or a thrown ApiError. */
export async function unwrap<T>(call: Promise<Result<T>>): Promise<T> {
  const { data, error, response } = await call;
  if (!response.ok) throw ApiError.from(response.status, error ?? null);
  return data as T;
}

export const queryKeys = {
  account: ["account"] as const,
  quotes: ["quotes"] as const,
  leaderboard: ["leaderboard"] as const,
  assets: ["assets"] as const,
  sessions: ["sessions"] as const,
  report: (id: number) => ["session", id, "report"] as const,
  equity: (id: number) => ["session", id, "equity"] as const,
  session: (id: number) => ["session", id] as const,
  portfolio: (id: number) => ["session", id, "portfolio"] as const,
  orders: (id: number) => ["session", id, "orders"] as const,
  bars: (id: number, assetId: number, timeframe: string) => ["session", id, "bars", assetId, timeframe] as const,
  news: (id: number, assetId: number | null) => ["session", id, "news", assetId] as const,
};

/** The user's main account: a live crypto session, opened on first visit with the starting cash. */
export function useAccount() {
  return useQuery({ queryKey: queryKeys.account, queryFn: () => unwrap(api.GET("/api/account")) });
}

export function useResetAccount() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: () => unwrap(api.POST("/api/account/reset")),
    onSuccess: (session) => {
      client.setQueryData(queryKeys.account, session);
      client.invalidateQueries({ queryKey: queryKeys.sessions });
      client.invalidateQueries({ queryKey: queryKeys.leaderboard });
    },
  });
}

/** Coin prices; kept current by the account's socket, refetched now and then in case it drops. */
export function useQuotes(enabled = true) {
  return useQuery({
    enabled,
    queryKey: queryKeys.quotes,
    queryFn: () => unwrap(api.GET("/api/market/quotes")),
    refetchInterval: 30_000,
  });
}

export function useLeaderboard() {
  return useQuery({
    queryKey: queryKeys.leaderboard,
    queryFn: () => unwrap(api.GET("/api/leaderboard")),
    refetchInterval: 15_000,
  });
}

export function useAssets() {
  return useQuery({ queryKey: queryKeys.assets, queryFn: () => unwrap(api.GET("/api/assets")) });
}

/** Stocks only: the coins trade live on the main account and have no long history to replay. */
export function useStocks() {
  return useQuery({
    queryKey: queryKeys.assets,
    queryFn: () => unwrap(api.GET("/api/assets")),
    select: (assets) => assets.filter((a) => a.sector !== "Crypto"),
  });
}

export function useSessions() {
  return useQuery({ queryKey: queryKeys.sessions, queryFn: () => unwrap(api.GET("/api/sessions")) });
}

export function useSession(sessionId: number | null) {
  return useQuery({
    queryKey: queryKeys.session(sessionId ?? 0),
    queryFn: () => unwrap(api.GET("/api/sessions/{session_id}", { params: { path: { session_id: sessionId! } } })),
    enabled: sessionId !== null,
  });
}

export function usePortfolio(sessionId: number) {
  return useQuery({
    queryKey: queryKeys.portfolio(sessionId),
    queryFn: () =>
      unwrap(api.GET("/api/sessions/{session_id}/portfolio", { params: { path: { session_id: sessionId } } })),
  });
}

export function useOrders(sessionId: number) {
  return useQuery({
    queryKey: queryKeys.orders(sessionId),
    queryFn: () => unwrap(api.GET("/api/sessions/{session_id}/orders", { params: { path: { session_id: sessionId } } })),
  });
}

export function useBars(sessionId: number, assetId: number | null, timeframe: "1m" | "1h" | "1d" = "1d") {
  return useQuery({
    queryKey: queryKeys.bars(sessionId, assetId ?? 0, timeframe),
    queryFn: () =>
      unwrap(
        api.GET("/api/sessions/{session_id}/bars", {
          params: { path: { session_id: sessionId }, query: { asset_id: assetId!, timeframe, limit: 500 } },
        }),
      ),
    enabled: assetId !== null,
  });
}

export function useNews(sessionId: number, assetId: number | null = null) {
  return useQuery({
    queryKey: queryKeys.news(sessionId, assetId),
    queryFn: () =>
      unwrap(
        api.GET("/api/sessions/{session_id}/news", {
          params: { path: { session_id: sessionId }, query: assetId === null ? {} : { asset_id: assetId } },
        }),
      ),
  });
}

export function useCreateSession() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: Schemas["SessionCreate"]) => unwrap(api.POST("/api/sessions", { body })),
    onSuccess: (session) => {
      client.setQueryData(queryKeys.session(session.id), session);
      client.invalidateQueries({ queryKey: queryKeys.sessions });
    },
  });
}

/** The report card. Rule reviews are refreshed on every load, so this reads through a POST. */
export function useReport(sessionId: number) {
  return useQuery({
    queryKey: queryKeys.report(sessionId),
    queryFn: () =>
      unwrap(api.POST("/api/sessions/{session_id}/report/refresh", { params: { path: { session_id: sessionId } } })),
  });
}

export function useEquity(sessionId: number) {
  return useQuery({
    queryKey: queryKeys.equity(sessionId),
    queryFn: () => unwrap(api.GET("/api/sessions/{session_id}/equity", { params: { path: { session_id: sessionId } } })),
  });
}

export function useCommentary(sessionId: number) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: Schemas["CommentaryIn"]) =>
      unwrap(
        api.POST("/api/sessions/{session_id}/report/commentary", { params: { path: { session_id: sessionId } }, body }),
      ),
    onSuccess: (report) => client.setQueryData(queryKeys.report(sessionId), report),
  });
}

export function usePlaceOrder(sessionId: number) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: Schemas["OrderCreate"]) =>
      unwrap(api.POST("/api/sessions/{session_id}/orders", { params: { path: { session_id: sessionId } }, body })),
    onSuccess: () => {
      client.invalidateQueries({ queryKey: queryKeys.orders(sessionId) });
      // A live order moves the clock to now.
      client.invalidateQueries({ queryKey: queryKeys.session(sessionId), exact: true });
    },
  });
}

export function useSetPeriodLimit(sessionId: number) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ periodNo, ...body }: Schemas["PeriodLimitIn"] & { periodNo: number }) =>
      unwrap(
        api.PUT("/api/sessions/{session_id}/periods/{period_no}/limit", {
          params: { path: { session_id: sessionId, period_no: periodNo } },
          body,
        }),
      ),
    onSuccess: () => client.invalidateQueries({ queryKey: queryKeys.session(sessionId) }),
  });
}

type ReplayAction = "play" | "pause" | "step";

function useReplayAction(sessionId: number, action: ReplayAction) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: () =>
      unwrap(api.POST(`/api/sessions/{session_id}/${action}`, { params: { path: { session_id: sessionId } } })),
    onSuccess: (session) => {
      client.setQueryData(queryKeys.session(sessionId), session);
      // A step can fill orders and apply splits, so everything under the session may be stale.
      if (action === "step") client.invalidateQueries({ queryKey: queryKeys.session(sessionId) });
    },
  });
}

export const usePlay = (sessionId: number) => useReplayAction(sessionId, "play");
export const usePause = (sessionId: number) => useReplayAction(sessionId, "pause");
export const useStep = (sessionId: number) => useReplayAction(sessionId, "step");

export function useSetSpeed(sessionId: number) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (speed: string) =>
      unwrap(api.PUT("/api/sessions/{session_id}/speed", { params: { path: { session_id: sessionId } }, body: { speed } })),
    onSuccess: (session) => client.setQueryData(queryKeys.session(sessionId), session),
  });
}
