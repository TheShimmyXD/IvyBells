// La ventana de Tauri solo carga fuentes de 'self': Vite no debe incrustarlas en data:.
import { describe, expect, it } from "vitest";
import { inlineAsset } from "./fontAssets";

describe("inlineAsset", () => {
  it("nunca incrusta las fuentes, aunque pesen menos de 4 KB", () => {
    expect(inlineAsset("/repo/resources/web/phosphor-ui.woff2")).toBe(false);
    expect(inlineAsset("/repo/resources/web/IvyBellsSans-Regular.WOFF2")).toBe(false);
    expect(inlineAsset("/repo/fuente.ttf")).toBe(false);
  });

  it("deja el resto al limite de Vite", () => {
    expect(inlineAsset("/repo/web/src/logo.svg")).toBeUndefined();
  });
});
