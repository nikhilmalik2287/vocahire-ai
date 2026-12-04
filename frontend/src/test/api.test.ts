import { api, ApiError, tokenStore } from "@/lib/api";

describe("api client", () => {
  afterEach(() => { vi.restoreAllMocks(); tokenStore.set(null); });

  it("attaches the bearer token and parses JSON", async () => {
    tokenStore.set({ access_token: "a1", refresh_token: "r1", expires_in: 60 });
    const f = vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response(JSON.stringify({ ok: 1 }), { status: 200 }));
    expect(await api("/api/x")).toEqual({ ok: 1 });
    expect((f.mock.calls[0][1]!.headers as Headers).get("Authorization")).toBe("Bearer a1");
  });

  it("refreshes once on 401 and retries", async () => {
    tokenStore.set({ access_token: "old", refresh_token: "r1", expires_in: 60 });
    const f = vi.spyOn(globalThis, "fetch")
      .mockResolvedValueOnce(new Response("{}", { status: 401 }))
      .mockResolvedValueOnce(new Response(JSON.stringify({ access_token: "new", refresh_token: "r2", expires_in: 60 }), { status: 200 }))
      .mockResolvedValueOnce(new Response(JSON.stringify({ ok: 2 }), { status: 200 }));
    expect(await api("/api/y")).toEqual({ ok: 2 });
    expect(f).toHaveBeenCalledTimes(3);
    expect(tokenStore.get()?.access_token).toBe("new");
  });

  it("surfaces structured engine errors", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response(JSON.stringify({ detail: { code: "busy", message: "Still processing" } }), { status: 409 }));
    await expect(api("/api/z")).rejects.toMatchObject({ status: 409, code: "busy", message: "Still processing" } satisfies Partial<ApiError>);
  });

  it("reports network failures clearly", async () => {
    vi.spyOn(globalThis, "fetch").mockRejectedValue(new TypeError("fail"));
    await expect(api("/api/z")).rejects.toMatchObject({ status: 0 });
  });
});
