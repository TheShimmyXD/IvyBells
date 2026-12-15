import { describe, expect, it } from "vitest";
import type { EngineData } from "../../api/types";
import { engineBadge, formChanged, formFromEngine, formProblem, requestFrom } from "./engineView";

const REMOTE: EngineData = {
  enabled: true,
  host: "192.168.122.1",
  port: 47615,
  token: "abc",
  usable: true,
};

describe("formProblem", () => {
  it("acepta lo guardado", () => {
    expect(formProblem(formFromEngine(REMOTE))).toBeNull();
  });

  it("pide la direccion", () => {
    expect(formProblem({ host: "  ", port: "1", token: "" })).toMatch(/dirección/);
  });

  it.each(["0", "65536", "12a", "", "-3", "4.5"])("rechaza el puerto %s", (port) => {
    expect(formProblem({ host: "h", port, token: "" })).toMatch(/puerto/);
  });
});

describe("requestFrom y formChanged", () => {
  it("quita espacios y convierte el puerto", () => {
    const form = { host: " h ", port: " 9000 ", token: " t " };
    expect(requestFrom(true, form)).toEqual({ enabled: true, host: "h", port: 9000, token: "t" });
  });

  it("no cuenta los espacios como cambio", () => {
    expect(formChanged({ host: " 192.168.122.1", port: "47615 ", token: "abc" }, REMOTE)).toBe(
      false,
    );
    expect(formChanged({ host: "192.168.122.1", port: "47615", token: "otro" }, REMOTE)).toBe(true);
  });
});

describe("engineBadge", () => {
  it("local", () => {
    expect(engineBadge({ ...REMOTE, enabled: false }, null, false).tone).toBe("info");
  });

  it("remoto sin token avisa que se usa el local", () => {
    const badge = engineBadge({ ...REMOTE, token: "", usable: false }, null, false);
    expect(badge).toMatchObject({ tone: "warning" });
    expect(badge.text).toMatch(/token/);
  });

  it("probando, y luego el resultado", () => {
    expect(engineBadge(REMOTE, null, true)).toMatchObject({ busy: true });
    const ok = { ok: true, text: "Responde", elapsed_ms: 12, device: "cuda" };
    expect(engineBadge(REMOTE, ok, false)).toMatchObject({ tone: "ok", text: "Responde" });
    const bad = { ok: false, text: "ocupado", elapsed_ms: null, device: "" };
    expect(engineBadge(REMOTE, bad, false)).toMatchObject({ tone: "error" });
  });
});
