import { Navigate, type RouteObject } from "react-router";
import { RequireAuth } from "./auth/RequireAuth";
import { AppLayout } from "./layout/AppLayout";
import { ArenaPage } from "./pages/Arena";
import { CompetitionPage } from "./pages/Competition";
import { LivePage } from "./pages/Live";
import { LoginPage } from "./pages/Login";
import { NotFoundPage } from "./pages/NotFound";
import { PortfolioPage } from "./pages/Portfolio";
import { RegisterPage } from "./pages/Register";
import { ReplayPage } from "./pages/Replay";

export const routes: RouteObject[] = [
  { path: "/login", element: <LoginPage /> },
  { path: "/register", element: <RegisterPage /> },
  {
    path: "/",
    element: (
      <RequireAuth>
        <AppLayout />
      </RequireAuth>
    ),
    children: [
      { index: true, element: <Navigate to="/replay" replace /> },
      { path: "live", element: <LivePage /> },
      { path: "replay", element: <ReplayPage /> },
      { path: "arena", element: <ArenaPage /> },
      { path: "arena/:competitionId", element: <CompetitionPage /> },
      { path: "portfolio", element: <PortfolioPage /> },
      { path: "*", element: <NotFoundPage /> },
    ],
  },
];
