import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, vi } from "vitest";

import { NotificationBell } from "./NotificationBell";

const actor = { id: 1, username: "demo_csi", full_name: "Priya Sharma", email: "", role: "csi_member" };
const unread = { id: "n1", title: "UA requested edits on PY101 Python", actor, rollout: "r1", course: "c1", read_at: null, created_at: new Date().toISOString() };

function respond(body: unknown) {
  const raw = JSON.stringify(body);
  return Promise.resolve({
    status: 200,
    ok: true,
    json: () => Promise.resolve(body),
    text: () => Promise.resolve(raw),
  });
}

afterEach(() => vi.unstubAllGlobals());

describe("NotificationBell", () => {
  it("shows the unread count and opens the item after marking it read", async () => {
    const fetchMock = vi.fn((url: string) => (url.endsWith("/notifications/read/") ? respond({ marked_read: 1 }) : respond({ unread_count: 1, results: [unread] })));
    vi.stubGlobal("fetch", fetchMock);

    render(
      <MemoryRouter initialEntries={["/rollouts"]}>
        <Routes>
          <Route path="/rollouts" element={<NotificationBell />} />
          <Route path="/rollouts/:id" element={<p>Rollout page</p>} />
        </Routes>
      </MemoryRouter>,
    );

    fireEvent.click(await screen.findByRole("button", { name: "Notifications, 1 unread" }));
    fireEvent.click(screen.getByText(unread.title));
    expect(await screen.findByText("Rollout page")).toBeInTheDocument();
    await waitFor(() => {
      const readCall = fetchMock.mock.calls.find(([url]) => url.endsWith("/notifications/read/"));
      expect(JSON.parse((readCall as unknown as [string, RequestInit])[1].body as string)).toEqual({ ids: ["n1"] });
    });
  });
});
