import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { demoEngine } from "./demo";
import EngineTab from "./EngineTab";
import type { EngineSettings } from "./useEngine";

function fakeEngine(search: string, overrides: Partial<EngineSettings> = {}): EngineSettings {
  const seed = demoEngine(search);
  return {
    data: seed.data,
    probe: seed.probe,
    probing: false,
    error: null,
    save: vi.fn(),
    runProbe: vi.fn(),
    ...overrides,
  };
}

function renderTab(engine: EngineSettings) {
  if (engine.data === null) {
    throw new Error("sin datos");
  }
  return render(<EngineTab data={engine.data} engine={engine} />);
}

describe("EngineTab", () => {
  it("elegir Remoto guarda con lo que ya estaba", () => {
    const engine = fakeEngine("?engine=local");
    renderTab(engine);
    fireEvent.click(screen.getByRole("radio", { name: /otra máquina con GPU/ }));
    expect(engine.save).toHaveBeenCalledWith({
      enabled: true,
      host: "192.168.122.1",
      port: 47615,
      token: "example-token",
    });
  });

  it("un campo se guarda al salir solo si cambio y es valido", () => {
    const engine = fakeEngine("?engine=remote");
    renderTab(engine);
    const port = screen.getByPlaceholderText("47615");
    fireEvent.blur(port);
    expect(engine.save).not.toHaveBeenCalled();
    fireEvent.change(port, { target: { value: "99999" } });
    fireEvent.blur(port);
    expect(screen.getByRole("alert").textContent).toContain("puerto");
    expect(engine.save).not.toHaveBeenCalled();
    fireEvent.change(port, { target: { value: "9000" } });
    fireEvent.keyDown(port, { key: "Enter" });
    expect(engine.save).toHaveBeenCalledWith({
      enabled: true,
      host: "192.168.122.1",
      port: 9000,
      token: "example-token",
    });
  });

  it("Probar pide la prueba y la insignia dice el resultado", () => {
    const engine = fakeEngine("?engine=ok");
    renderTab(engine);
    expect(screen.getByRole("status").textContent).toContain("listo en 14 ms");
    fireEvent.click(screen.getByRole("button", { name: "Probar conexión" }));
    expect(engine.runProbe).toHaveBeenCalledTimes(1);
  });

  it("sin token Probar queda apagado y avisa que se usa el local", () => {
    const seed = demoEngine("?engine=remote");
    const engine = fakeEngine("?engine=remote", {
      data: { ...seed.data, token: "", usable: false },
    });
    renderTab(engine);
    expect(screen.getByRole("button", { name: "Probar conexión" })).toHaveProperty(
      "disabled",
      true,
    );
    expect(screen.getByRole("status").textContent).toContain("motor local");
  });
});
