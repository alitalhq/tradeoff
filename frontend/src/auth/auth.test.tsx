import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { RouterProvider, createMemoryRouter } from "react-router";
import { afterEach, describe, expect, test, vi } from "vitest";
import { meKey } from "../api/auth";
import { api } from "../api/client";
import { routes } from "../routes";
import { ActiveSessionProvider } from "../session/ActiveSession";
import { safeNext } from "./safeNext";

const ADA = { id: 1, email: "ada@example.com", display_name: "Ada" };
const reply = (status: number, data: unknown, error?: unknown) =>
  ({ data, error, response: new Response(null, { status }) }) as never;

function renderAt(path: string, me: typeof ADA | null) {
  const router = createMemoryRouter(routes, { initialEntries: [path] });
  const client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  client.setQueryData(meKey, me);
  render(
    <QueryClientProvider client={client}>
      <ActiveSessionProvider>
        <RouterProvider router={router} />
      </ActiveSessionProvider>
    </QueryClientProvider>,
  );
  return { router, client };
}

afterEach(() => vi.restoreAllMocks());

describe("safeNext", () => {
  test.each([
    ["/arena?x=1", "/arena?x=1"],
    [null, "/replay"],
    ["https://evil.example", "/replay"],
    ["//evil.example", "/replay"],
    ["/\\evil.example", "/replay"],
    ["/login", "/replay"],
    ["/\t/evil.example", "/replay"],
    ["/\n/evil.example", "/replay"],
    ["/%09/evil.example", "/%09/evil.example"],
    ["/arena#top", "/arena#top"],
    ["/.//evil.example", "/replay"],
    ["/a/..//evil.example", "/replay"],
  ])("%s -> %s", (next, expected) => expect(safeNext(next)).toBe(expected));
});

describe("auth screens", () => {
  test("a logged out visitor is sent to login and remembers where they were going", async () => {
    const { router } = renderAt("/arena", null);
    expect(await screen.findByRole("heading", { name: "Log in to TradeOff" })).toBeInTheDocument();
    expect(router.state.location.pathname).toBe("/login");
    expect(router.state.location.search).toBe("?next=%2Farena");
  });

  test("logging in posts the form and returns to the page", async () => {
    vi.spyOn(api, "GET").mockResolvedValue(reply(200, []));
    const post = vi.spyOn(api, "POST").mockResolvedValue(reply(200, ADA));
    const { router } = renderAt("/login?next=%2Fportfolio", null);
    await userEvent.type(screen.getByLabelText("Email"), "ada@example.com");
    await userEvent.type(screen.getByLabelText("Password"), "correct horse");
    await userEvent.click(screen.getByRole("button", { name: "Log in" }));
    expect(post).toHaveBeenCalledWith("/api/auth/login", {
      body: { email: "ada@example.com", password: "correct horse" },
    });
    await waitFor(() => expect(router.state.location.pathname).toBe("/portfolio"));
  });

  test("logging in forgets a replay session left by a previous account", async () => {
    localStorage.setItem("tradeoff.activeSessionId", "42");
    vi.spyOn(api, "GET").mockResolvedValue(reply(200, []));
    vi.spyOn(api, "POST").mockResolvedValue(reply(200, ADA));
    renderAt("/login", null);
    await userEvent.type(screen.getByLabelText("Email"), "ada@example.com");
    await userEvent.type(screen.getByLabelText("Password"), "correct horse");
    await userEvent.click(screen.getByRole("button", { name: "Log in" }));
    await waitFor(() => expect(localStorage.getItem("tradeoff.activeSessionId")).toBeNull());
  });

  test("wrong credentials are announced and focused", async () => {
    vi.spyOn(api, "POST").mockResolvedValue(reply(401, undefined, { detail: { reason: "invalid_credentials" } }));
    renderAt("/login", null);
    await userEvent.type(screen.getByLabelText("Email"), "ada@example.com");
    await userEvent.type(screen.getByLabelText("Password"), "wrong pass");
    await userEvent.click(screen.getByRole("button", { name: "Log in" }));
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("Email or password is incorrect.");
    expect(alert).toHaveFocus();
  });

  test("a taken email is explained next to the field", async () => {
    vi.spyOn(api, "POST").mockResolvedValue(reply(409, undefined, { detail: { reason: "email_taken" } }));
    renderAt("/register", null);
    await userEvent.type(screen.getByLabelText("Name"), "Ada");
    await userEvent.type(screen.getByLabelText("Email"), "ada@example.com");
    await userEvent.type(screen.getByLabelText("Password"), "correct horse");
    await userEvent.click(screen.getByRole("button", { name: "Create account" }));
    expect(await screen.findByText("An account with this email already exists. Log in instead.")).toBeInTheDocument();
    expect(screen.getByLabelText("Email")).toHaveAttribute("aria-invalid", "true");
  });

  test("the password can be shown for checking", async () => {
    renderAt("/login", null);
    const toggle = screen.getByRole("button", { name: "Show password" });
    expect(screen.getByLabelText("Password")).toHaveAttribute("type", "password");
    await userEvent.click(toggle);
    expect(toggle).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByLabelText("Password")).toHaveAttribute("type", "text");
  });

  test("a logged in user skips the login page", async () => {
    vi.spyOn(api, "GET").mockResolvedValue(reply(200, []));
    const { router } = renderAt("/login?next=%2Farena", ADA);
    await waitFor(() => expect(router.state.location.pathname).toBe("/arena"));
  });

  test("logging out clears the user and returns to login", async () => {
    vi.spyOn(api, "GET").mockResolvedValue(reply(200, []));
    vi.spyOn(api, "POST").mockResolvedValue(reply(204, undefined));
    const { router, client } = renderAt("/replay", ADA);
    await userEvent.click(screen.getByRole("button", { name: "Log out" }));
    await waitFor(() => expect(router.state.location.pathname).toBe("/login"));
    expect(client.getQueryData(meKey)).toBeNull();
  });
});
