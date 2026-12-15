import { act, renderHook, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { ApiSession, EngineData, EngineProbe } from "../../api/types";
import { useEngine } from "./useEngine";

const SESSION: ApiSession = { port: 4321, token: "t", error: null };
const LOCAL: EngineData = {
  enabled: false,
  host: "192.168.122.1",
  port: 47615,
  token: "",
  usable: false,
};
const PROBE: EngineProbe = { ok: true, text: "Responde", elapsed_ms: 9, device: "cuda" };

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status });
}

function fakeApi() {
  const calls: { path: string; body: unknown }[] = [];
  const fetch = vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
    const path = new URL(String(input)).pathname;
    const body: unknown = init?.body ? JSON.parse(String(init.body)) : null;
    calls.push({ path, body });
    if (path === "/api/engine/probe") {
      return Promise.resolve(json(PROBE));
    }
    if (body !== null && typeof body === "object") {
      return Promise.resolve(json({ ...body, usable: true }));
    }
    return Promise.resolve(json(LOCAL));
  });
  return { fetch, calls };
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("useEngine", () => {
  it("lee el motor, prueba y al guardar borra la prueba", async () => {
    const api = fakeApi();
    vi.stubGlobal("fetch", api.fetch);
    const { result } = renderHook(() => useEngine(SESSION));
    await waitFor(() => expect(result.current.data).toEqual(LOCAL));

    act(() => result.current.runProbe());
    await waitFor(() => expect(result.current.probe).toEqual(PROBE));
    expect(result.current.probing).toBe(false);

    const remote = { enabled: true, host: "h", port: 9000, token: "abc" };
    act(() => result.current.save(remote));
    await waitFor(() => expect(result.current.data?.enabled).toBe(true));
    expect(result.current.probe).toBeNull();
    expect(api.calls.map((call) => call.path)).toEqual([
      "/api/engine",
      "/api/engine/probe",
      "/api/engine",
    ]);
    expect(api.calls[2].body).toEqual(remote);
  });

  it("sin sesion pinta la semilla y no pide nada", () => {
    const api = fakeApi();
    vi.stubGlobal("fetch", api.fetch);
    const { result } = renderHook(() => useEngine(null, { data: LOCAL, probe: PROBE }));
    expect(result.current.data).toEqual(LOCAL);
    expect(result.current.probe).toEqual(PROBE);
    act(() => result.current.runProbe());
    expect(api.fetch).not.toHaveBeenCalled();
  });
});
