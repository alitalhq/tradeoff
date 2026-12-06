import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, type Schemas } from "./client";
import { unwrap } from "./hooks";

export type User = Schemas["UserOut"];
export const meKey = ["me"] as const;

/** The logged-in user, or null when there is no valid session. */
export function useMe() {
  return useQuery({
    queryKey: meKey,
    queryFn: async (): Promise<User | null> => {
      const { data, response } = await api.GET("/api/auth/me");
      if (response.status === 401) return null;
      return unwrap(Promise.resolve({ data, response }));
    },
    staleTime: Infinity,
  });
}

function useSignIn<T>(call: (body: T) => Promise<User>) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: call,
    onSuccess: (user) => {
      // Drop anything cached for a previous account before showing this one.
      client.removeQueries({ predicate: (q) => q.queryKey[0] !== meKey[0] });
      client.setQueryData(meKey, user);
    },
  });
}

export function useLogin() {
  return useSignIn((body: Schemas["LoginIn"]) => unwrap(api.POST("/api/auth/login", { body })));
}

export function useRegister() {
  return useSignIn((body: Schemas["RegisterIn"]) => unwrap(api.POST("/api/auth/register", { body })));
}

export function useLogout() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: () => unwrap(api.POST("/api/auth/logout")),
    onSettled: () => {
      client.clear();
      client.setQueryData(meKey, null);
    },
  });
}
