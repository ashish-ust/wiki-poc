import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Route, Routes } from "react-router";
import { AuthProvider } from "../auth/AuthContext";
import { LoginPage } from "./LoginPage";
import { mockFetch, renderWithProviders } from "../test/utils";

describe("LoginPage", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("signs in with email and password and sends the CSRF header", async () => {
    let loggedIn = false;
    const fetchMock = mockFetch((url, init) => {
      if (url.pathname === "/api/v1/config")
        return Response.json({
          auth: "local",
          models: ["extractive"],
          default_model: "extractive",
          max_attachment_mb: 50,
        });
      if (url.pathname === "/api/v1/auth/me")
        return loggedIn
          ? Response.json({ id: "u1", email: "a@example.com", name: "A", is_admin: false })
          : Response.json({ error: { code: "unauthorized", message: "sign in" } }, { status: 401 });
      if (url.pathname === "/api/v1/auth/login" && init?.method === "POST") {
        loggedIn = true;
        return Response.json({ id: "u1", email: "a@example.com", name: "A", is_admin: false });
      }
      return undefined;
    });
    renderWithProviders(
      <AuthProvider>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route path="/" element={<div>home</div>} />
        </Routes>
      </AuthProvider>,
      { route: "/login" },
    );
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText("Email"), "a@example.com");
    await user.type(screen.getByLabelText("Password"), "correct horse battery");
    await user.click(screen.getByRole("button", { name: "Sign in" }));
    await waitFor(() => expect(screen.getByText("home")).toBeInTheDocument());
    const login = fetchMock.mock.calls.find(
      ([input]) => input instanceof Request && input.url.endsWith("/auth/login"),
    );
    expect((login?.[0] as Request).headers.get("X-Requested-With")).toBe("wiki");
  });

  it("shows the API error message on bad credentials", async () => {
    mockFetch((url) => {
      if (url.pathname === "/api/v1/config")
        return Response.json({
          auth: "local",
          models: [],
          default_model: "extractive",
          max_attachment_mb: 50,
        });
      if (url.pathname === "/api/v1/auth/me") return Response.json({}, { status: 401 });
      if (url.pathname === "/api/v1/auth/login")
        return Response.json(
          { error: { code: "unauthorized", message: "invalid email or password" } },
          { status: 401 },
        );
      return undefined;
    });
    renderWithProviders(
      <AuthProvider>
        <LoginPage />
      </AuthProvider>,
      { route: "/login" },
    );
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText("Email"), "a@example.com");
    await user.type(screen.getByLabelText("Password"), "wrong password!");
    await user.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("invalid email or password");
  });
});
