import { QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { AppRoutes, makeQueryClient } from "../App";
import { ToastProvider } from "../components/ui";
import { api, ApiError, qs } from "../lib/api";
import { isHappy } from "../lib/i18n";

const json = (body: unknown, status = 200) => Promise.resolve(new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } }));

function renderAt(path: string) {
  render(
    <QueryClientProvider client={makeQueryClient()}>
      <ToastProvider><MemoryRouter initialEntries={[path]}><AppRoutes /></MemoryRouter></ToastProvider>
    </QueryClientProvider>,
  );
  return userEvent.setup();
}

let fetchMock: ReturnType<typeof vi.fn>;
beforeEach(() => {
  fetchMock = vi.fn();
  vi.stubGlobal("fetch", fetchMock);
});
afterEach(() => vi.unstubAllGlobals());

describe("owner workflows", () => {
  it("redirects to sign-in when not authenticated", async () => {
    fetchMock.mockImplementation(() => json({ detail: "Not signed in" }, 401));
    renderAt("/app/b/abc/overview");
    expect(await screen.findByRole("heading", { name: "Sign in" })).toBeInTheDocument();
  });

  it("signs in; a client without a shop sees a clear message", async () => {
    fetchMock.mockImplementation((url: string) => {
      if (url === "/api/v1/auth/me") return json({ detail: "Not signed in" }, 401);
      if (url === "/api/v1/auth/login") return json({ id: "u1", email: "a@b.co", name: "Asha", is_admin: false });
      if (url === "/api/v1/businesses") return json([]);
      return json({}, 404);
    });
    const user = renderAt("/login");
    await user.type(await screen.findByLabelText("Username or email"), "a@b.co");
    await user.type(screen.getByLabelText("Password"), "password-123");
    await user.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByText(/no shop linked to this login/i)).toBeInTheDocument();
    const login = fetchMock.mock.calls.find(([u]) => u === "/api/v1/auth/login")!;
    expect(login[1].method).toBe("POST");
    expect(login[1].headers["X-Requested-With"]).toBe("fetch");
  });

  it("shows the server's error message on failed sign-in", async () => {
    fetchMock.mockImplementation((url: string) =>
      url === "/api/v1/auth/login" ? json({ detail: "Incorrect email or password" }, 401) : json({ detail: "x" }, 401));
    const user = renderAt("/login");
    await user.type(await screen.findByLabelText("Username or email"), "a@b.co");
    await user.type(screen.getByLabelText("Password"), "wrong-pass");
    await user.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByText("Incorrect email or password")).toBeInTheDocument();
  });

  it("sends the admin to the admin panel", async () => {
    fetchMock.mockImplementation((url: string) => {
      if (url === "/api/v1/auth/me") return json({ id: "a", email: "admin@local.invalid", name: "Admin", is_admin: true });
      if (url === "/api/v1/admin/businesses") return json([]);
      return json({}, 404);
    });
    renderAt("/app");
    expect(await screen.findByText(/no businesses yet/i)).toBeInTheDocument();
  });
});

describe("api helpers", () => {
  it("builds query strings with repeated keys and skips empties", () => {
    expect(qs({ rating: [1, 2], q: "", sentiment: undefined, page: 2 })).toBe("?rating=1&rating=2&page=2");
    expect(qs({})).toBe("");
  });

  it("turns validation errors into readable messages", async () => {
    vi.stubGlobal("fetch", vi.fn(() => json({ detail: [{ loc: ["body", "google_review_url"], msg: "Value error, Must be an https Google review link" }] }, 422)));
    await expect(api.business("x")).rejects.toEqual(new ApiError(422, "google review url: Must be an https Google review link"));
  });

  it("reports network failures clearly", async () => {
    vi.stubGlobal("fetch", vi.fn(() => Promise.reject(new TypeError("Failed to fetch"))));
    await expect(api.me()).rejects.toMatchObject({ status: 0, message: expect.stringMatching(/internet/) });
  });

  it("treats only 4-5 stars as happy", () => {
    expect([1, 2, 3, 4, 5].map(isHappy)).toEqual([false, false, false, true, true]);
  });
});
