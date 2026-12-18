import { afterEach, vi } from "vitest";

import { api, ApiError, buildQuery, tokenStore, toFormData } from "./client";

function mockFetch(status: number, body: unknown) {
  const raw = typeof body === "string" ? body : JSON.stringify(body);
  const fetchMock = vi.fn().mockResolvedValue({
    status,
    ok: status >= 200 && status < 300,
    json: () => Promise.resolve(body),
    text: () => Promise.resolve(raw),
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

afterEach(() => vi.unstubAllGlobals());

describe("api client", () => {
  it("builds queries skipping empty values and joining lists", () => {
    expect(buildQuery({ status: ["logged", "on_hold"], term: "", owner: "me", open: undefined })).toBe("?status=logged%2Con_hold&owner=me");
    expect(buildQuery({})).toBe("");
  });

  it("sends the auth token", async () => {
    tokenStore.set("abc");
    const fetchMock = mockFetch(200, []);
    await api.get("/rollouts/");
    expect(fetchMock.mock.calls[0][1].headers.Authorization).toBe("Token abc");
  });

  it("surfaces domain errors with their code", async () => {
    mockFetch(400, { detail: "A reason is required.", code: "reason_required" });
    await expect(api.post("/rollouts/x/transition/", { action: "close" })).rejects.toMatchObject({
      status: 400,
      code: "reason_required",
      message: "A reason is required.",
    });
  });

  it("formats field validation errors with human-readable labels", async () => {
    mockFetch(400, { prod_sequence_url: ["Enter a valid URL."] });
    const error = await api.post("/rollouts/", {}).catch((err: ApiError) => err);
    expect(error).toBeInstanceOf(ApiError);
    expect((error as ApiError).message).toBe("Prod Sequence Google Sheet URL: Enter a valid URL.");
  });

  it("clears the token on 401", async () => {
    tokenStore.set("expired");
    mockFetch(401, { detail: "Invalid token." });
    await expect(api.get("/auth/me/")).rejects.toBeInstanceOf(ApiError);
    expect(tokenStore.get()).toBeNull();
  });

  it("serializes form data with repeated list keys and skips blanks", () => {
    const form = toFormData({ contact_ids: ["a", "b"], body: "hi", empty: "", file: new Blob(["x"]) });
    expect(form.getAll("contact_ids")).toEqual(["a", "b"]);
    expect(form.get("body")).toBe("hi");
    expect(form.has("empty")).toBe(false);
    expect(form.get("file")).toBeInstanceOf(Blob);
  });
});
