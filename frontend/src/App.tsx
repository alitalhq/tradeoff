import { MutationCache, QueryCache, QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { signalUnauthorized } from "./api/client";
import { AuthEvents } from "./auth/AuthEvents";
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
  return (
    <QueryClientProvider client={queryClient}>
      <ActiveSessionProvider>
        <AuthEvents />
        <ToastProvider>
          <RouterProvider router={router} />
        </ToastProvider>
      </ActiveSessionProvider>
    </QueryClientProvider>
  );
}
