import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, vi } from "vitest";

import { AuthProvider } from "../auth/AuthContext";
import { LoginPage } from "./LoginPage";

const me = { id: 1, username: "demo_csi", full_name: "Priya Sharma", email: "", role: "csi_member", role_display: "CSI Coordinator (Member)", program: null, university: null, permissions: ["manage_courses"] };

function respond(body: unknown, status = 200) {
  const text = typeof body === "string" ? body : JSON.stringify(body);
  return Promise.resolve({
    status,
    ok: status < 400,
    text: () => Promise.resolve(text),
    json: () => Promise.resolve(typeof body === "string" ? JSON.parse(body) : body),
  });
}

afterEach(() => vi.unstubAllGlobals());

describe("LoginPage", () => {
  it("lists demo accounts and signs in with one click", async () => {
    const fetchMock = vi.fn((url: string) => {
      if (url.endsWith("/auth/demo-users/")) {
        return respond({ password: "demo1234", users: [{ username: "demo_csi", full_name: "Priya Sharma", role_display: "CSI & Infra Coordinator", university_code: null }] });
      }
      if (url.endsWith("/auth/login/")) return respond({ token: "tok", user: me });
      if (url.endsWith("/meta/")) return respond({ enums: {}, csi_head_review_statuses: [], workflows: { rollout: [] } });
      return respond({}, 404);
    });
    vi.stubGlobal("fetch", fetchMock);

    render(
      <MemoryRouter>
        <AuthProvider>
          <LoginPage />
        </AuthProvider>
      </MemoryRouter>,
    );

    fireEvent.click(await screen.findByText("Priya Sharma"));
    await waitFor(() => expect(localStorage.getItem("course-adaptation-token")).toBe("tok"));
    const loginCall = fetchMock.mock.calls.find(([url]) => url.endsWith("/auth/login/"));
    expect(JSON.parse((loginCall as unknown as [string, RequestInit])[1].body as string)).toEqual({ username: "demo_csi", password: "demo1234" });
  });

  it("shows an error for invalid credentials", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn((url: string) => (url.endsWith("/auth/login/") ? respond({ detail: "Invalid username or password." }, 400) : respond({}, 403))),
    );
    render(
      <MemoryRouter>
        <AuthProvider>
          <LoginPage />
        </AuthProvider>
      </MemoryRouter>,
    );
    fireEvent.change(screen.getByLabelText("Username"), { target: { value: "x" } });
    fireEvent.change(screen.getByLabelText("Password"), { target: { value: "y" } });
    fireEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Invalid username or password.");
  });
});
