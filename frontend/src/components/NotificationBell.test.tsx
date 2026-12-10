import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, vi } from "vitest";

import { NotificationBell } from "./NotificationBell";

const actor = { id: 1, username: "demo_csi", full_name: "Priya Sharma", email: "", role: "csi_coordinator" };
const unread = { id: "n1", title: "CR-0006 is waiting for your approval to send", actor, rollout: "r1", change_request: "c1", read_at: null, created_at: new Date().toISOString() };

function respond(body: unknown) {
  return Promise.resolve({ status: 200, ok: true, json: () => Promise.resolve(body) });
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
          <Route path="/requests/:id" element={<p>Request page</p>} />
        </Routes>
      </MemoryRouter>,
    );

    fireEvent.click(await screen.findByRole("button", { name: "Notifications, 1 unread" }));
    fireEvent.click(screen.getByText(unread.title));
    expect(await screen.findByText("Request page")).toBeInTheDocument();
    await waitFor(() => {
      const readCall = fetchMock.mock.calls.find(([url]) => url.endsWith("/notifications/read/"));
      expect(JSON.parse((readCall as unknown as [string, RequestInit])[1].body as string)).toEqual({ ids: ["n1"] });
    });
  });
});
