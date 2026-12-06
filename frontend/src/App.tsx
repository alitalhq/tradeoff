import { MutationCache, QueryCache, QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useEffect } from "react";
import { meKey } from "./api/auth";
import { authEvents, signalUnauthorized } from "./api/client";
import { RouterProvider, createBrowserRouter } from "react-router";
import { ApiError } from "./api/errors";
import { ToastProvider } from "./components/ui/Toast";
import { routes } from "./routes";
import { ActiveSessionProvider } from "./session/ActiveSession";

function onError(error: unknown) {
  if (error instanceof ApiError && error.status === 401) signalUnauthorized();
}

const queryClient = new QueryClient({
  queryCache: new QueryCache({ onError }),
  mutationCache: new MutationCache({ onError }),
  defaultOptions: {
    queries: {
      // Client errors will not fix themselves on retry; network and 5xx errors might.
      retry: (failures, error) => !(error instanceof ApiError && error.status < 500) && failures < 2,
      refetchOnWindowFocus: false,
    },
  },
});
const router = createBrowserRouter(routes);

export function App() {
  // An expired session anywhere sends the user back to login (RequireAuth reacts to me = null).
  useEffect(() => {
    const expire = () => {
      if (queryClient.getQueryData(meKey)) {
        queryClient.clear();
        queryClient.setQueryData(meKey, null);
      }
    };
    authEvents.addEventListener("unauthorized", expire);
    return () => authEvents.removeEventListener("unauthorized", expire);
  }, []);

  return (
    <QueryClientProvider client={queryClient}>
      <ActiveSessionProvider>
        <ToastProvider>
          <RouterProvider router={router} />
        </ToastProvider>
      </ActiveSessionProvider>
    </QueryClientProvider>
  );
}
