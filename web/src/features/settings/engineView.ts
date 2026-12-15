// Logica pura de la pestana Motor: el formulario del motor remoto (direccion, puerto y
// token como se escriben), si se puede guardar y la insignia de estado.
import type { EngineData, EngineProbe, EngineRequest } from "../../api/types";
import type { AccountBadge } from "./settingsView";

/** La orden que arranca el servidor en la maquina con GPU (imprime el token). */
export const SERVER_COMMAND = "python main.py --servidor-motor";

export interface EngineForm {
  host: string;
  port: string;
  token: string;
}

export function formFromEngine(data: EngineData): EngineForm {
  return { host: data.host, port: String(data.port), token: data.token };
}

/** Por que no se puede guardar lo escrito; null si se puede. */
export function formProblem(form: EngineForm): string | null {
  if (form.host.trim() === "") {
    return "Falta la dirección del servidor.";
  }
  const port = form.port.trim();
  const value = Number(port);
  if (!/^\d+$/.test(port) || value < 1 || value > 65535) {
    return "El puerto es un número de 1 a 65535.";
  }
  return null;
}

export function requestFrom(enabled: boolean, form: EngineForm): EngineRequest {
  return {
    enabled,
    host: form.host.trim(),
    port: Number(form.port.trim()),
    token: form.token.trim(),
  };
}

/** Si lo escrito difiere de lo guardado (sin contar espacios a los lados). */
export function formChanged(form: EngineForm, data: EngineData): boolean {
  const typed = requestFrom(data.enabled, form);
  return typed.host !== data.host || typed.port !== data.port || typed.token !== data.token;
}

/** La insignia: probando, la ultima prueba, o lo que falta para usar el remoto. */
export function engineBadge(
  data: EngineData,
  probe: EngineProbe | null,
  probing: boolean,
): AccountBadge {
  if (!data.enabled) {
    return { text: "Whisper en esta máquina", tone: "info", busy: false };
  }
  if (probing) {
    return { text: "Probando...", tone: "info", busy: true };
  }
  if (probe !== null) {
    return { text: probe.text, tone: probe.ok ? "ok" : "error", busy: false };
  }
  if (!data.usable) {
    return { text: "Falta el token: sin él se usa el motor local", tone: "warning", busy: false };
  }
  return { text: "Sin probar", tone: "info", busy: false };
}
