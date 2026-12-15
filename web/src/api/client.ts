// El unico lugar que habla con el Python (web_frontend.md, seccion 5).
import { SseReader } from "./sse";
import type {
  AgentBrief,
  AgentEvent,
  AgentMark,
  AgentMode,
  AgentSnapshot,
  ApiSession,
  ChatBrief,
  ChatEvent,
  ChatSnapshot,
  EngineData,
  EngineProbe,
  EngineRequest,
  ListeningEvent,
  ListeningSnapshot,
  Prefs,
  ProfileChange,
  ProfilesData,
  ContextChange,
  ContextsData,
  ProfileText,
  SettingsConfig,
  SettingsEvent,
  SettingsSnapshot,
  SourceId,
  SourceMenus,
  StartAnswer,
  StatePayload,
  ViewPrefKey,
} from "./types";

/** Un error de la API, ya en espanol para la pantalla. */
export class ApiError extends Error {
  /** El codigo HTTP de la respuesta (0 si el error no vino de la API). */
  constructor(
    message: string,
    readonly status = 0,
  ) {
    super(message);
  }
}

const STATUS_MESSAGES: Record<number, string> = {
  401: "La API rechazó el token de esta sesión.",
  403: "La API rechazó el origen de la ventana.",
};

export function messageForStatus(status: number): string {
  return STATUS_MESSAGES[status] ?? `La API respondió con el código ${status}.`;
}

function url(session: ApiSession, path: string): string {
  if (session.port === null) {
    throw new ApiError(session.error ?? "La API de Python no está lista.");
  }
  return `http://127.0.0.1:${session.port}${path}`;
}

/** El motivo que la API ya escribe en espanol (``detail`` de FastAPI) o, si no hay, el codigo. */
async function errorFor(response: Response): Promise<ApiError> {
  if (response.status !== 401 && response.status !== 403) {
    try {
      const body = (await response.json()) as { detail?: unknown };
      if (typeof body.detail === "string") {
        return new ApiError(body.detail, response.status);
      }
    } catch {
      // Sin cuerpo JSON: queda el mensaje por codigo.
    }
  }
  return new ApiError(messageForStatus(response.status), response.status);
}

function authHeaders(session: ApiSession, init: HeadersInit = {}): Headers {
  const headers = new Headers(init);
  headers.set("Authorization", `Bearer ${session.token}`);
  return headers;
}

async function request<T>(session: ApiSession, path: string, init: RequestInit = {}): Promise<T> {
  const headers = authHeaders(session, init.headers);
  const response = await fetch(url(session, path), { ...init, headers });
  if (!response.ok) {
    throw await errorFor(response);
  }
  return (await response.json()) as T;
}

function postJson<T>(session: ApiSession, path: string, body: unknown): Promise<T> {
  return request<T>(session, path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

export function getPrefs(session: ApiSession): Promise<Prefs> {
  return request<Prefs>(session, "/api/prefs");
}

export function savePref(session: ApiSession, key: ViewPrefKey, value: string): Promise<Prefs> {
  return postJson<Prefs>(session, "/api/prefs", { key, value });
}

// -- Escucha en vivo -----------------------------------------------------------------

export const listeningApi = {
  snapshot(session: ApiSession): Promise<ListeningSnapshot> {
    return request<ListeningSnapshot>(session, "/api/listening");
  },
  /** Sin dispositivos: la API usa los recordados si siguen conectados (como Qt). */
  start(session: ApiSession, model: string): Promise<StartAnswer> {
    return postJson<StartAnswer>(session, "/api/listening/start", { model });
  },
  stop(session: ApiSession): Promise<StatePayload> {
    return postJson<StatePayload>(session, "/api/listening/stop", {});
  },
  setSourceOpen(
    session: ApiSession,
    source: SourceId,
    open: boolean,
  ): Promise<{ changed: boolean; closed: SourceId[] }> {
    return postJson(session, `/api/listening/sources/${source}`, { open });
  },
  save(session: ApiSession, path: string): Promise<{ path: string }> {
    return postJson(session, "/api/listening/save", { path });
  },
  sources(session: ApiSession): Promise<SourceMenus> {
    return request<SourceMenus>(session, "/api/listening/sources");
  },
  /** "" vuelve a la predeterminada; la API lo recuerda al momento (como el combo de Qt). */
  chooseDevice(session: ApiSession, source: SourceId, name: string): Promise<SourceMenus> {
    return postJson<SourceMenus>(session, `/api/listening/devices/${source}`, { name });
  },
};

// -- Agente ------------------------------------------------------------------------------

/** La ruta y el cuerpo de una marca; aparte para probar que la web manda lo mismo que Qt. */
export function markRequest(mark: AgentMark): { path: string; body: Omit<AgentMark, "end"> } {
  const path = mark.end ? "/api/agent/mark_end" : "/api/agent/mark_start";
  return { path, body: { phrase: mark.phrase, offset: mark.offset } };
}

export const agentApi = {
  snapshot(session: ApiSession): Promise<AgentSnapshot> {
    return request<AgentSnapshot>(session, "/api/agent");
  },
  mark(session: ApiSession, mark: AgentMark): Promise<AgentBrief> {
    const { path, body } = markRequest(mark);
    return postJson<AgentBrief>(session, path, body);
  },
  /** Cancela el envio en curso o el inicio marcado (Esc). */
  cancel(session: ApiSession): Promise<AgentBrief> {
    return postJson<AgentBrief>(session, "/api/agent/cancel", {});
  },
  setMode(session: ApiSession, mode: AgentMode): Promise<AgentBrief> {
    return postJson<AgentBrief>(session, "/api/agent/mode", { mode });
  },
  setSpeaker(session: ApiSession, source: SourceId): Promise<AgentBrief> {
    return postJson<AgentBrief>(session, "/api/agent/speaker", { source });
  },
};

/**
 * El lector de los eventos de un canal: arma el evento con su tipo si `kind` esta en
 * `kinds` y trae datos; los demas quedan fuera (null).
 */
function eventParser<E extends { kind: string; data: unknown }>(kinds: readonly E["kind"][]) {
  const known = new Set<string>(kinds);
  return (kind: string, data: unknown): E | null =>
    known.has(kind) && typeof data === "object" && data !== null ? ({ kind, data } as E) : null;
}

/** Un evento del canal del Agente con su tipo; los desconocidos quedan fuera (null). */
export const toAgentEvent = eventParser<AgentEvent>(["state", "turns", "marks", "budget", "mode"]);

// -- Chat propio del autor -------------------------------------------------------------

export const chatApi = {
  snapshot(session: ApiSession): Promise<ChatSnapshot> {
    return request<ChatSnapshot>(session, "/api/chat");
  },
  /** sent es false si ya hay un envio en curso o el texto queda vacio. */
  send(session: ApiSession, text: string): Promise<ChatBrief & { sent: boolean }> {
    return postJson(session, "/api/chat/send", { text });
  },
  cancel(session: ApiSession): Promise<ChatBrief> {
    return postJson<ChatBrief>(session, "/api/chat/cancel", {});
  },
  /** Vacia el chat; un envio en curso se cancela. */
  clear(session: ApiSession): Promise<ChatBrief> {
    return postJson<ChatBrief>(session, "/api/chat/clear", {});
  },
  setModel(session: ApiSession, model: string): Promise<ChatBrief> {
    return postJson<ChatBrief>(session, "/api/chat/model", { model });
  },
  setEffort(session: ApiSession, effort: string): Promise<ChatBrief> {
    return postJson<ChatBrief>(session, "/api/chat/effort", { effort });
  },
};

/** Un evento del canal del chat con su tipo; los desconocidos quedan fuera (null). */
export const toChatEvent = eventParser<ChatEvent>(["turns", "sending", "config"]);

// -- Configuracion de Claude ----------------------------------------------------------

export const settingsApi = {
  snapshot(session: ApiSession): Promise<SettingsSnapshot> {
    return request<SettingsSnapshot>(session, "/api/settings");
  },
  setModel(session: ApiSession, value: string): Promise<SettingsConfig> {
    return postJson<SettingsConfig>(session, "/api/settings/model", { value });
  },
  setEffort(session: ApiSession, value: string): Promise<SettingsConfig> {
    return postJson<SettingsConfig>(session, "/api/settings/effort", { value });
  },
  setFallback(session: ApiSession, value: string): Promise<SettingsConfig> {
    return postJson<SettingsConfig>(session, "/api/settings/fallback", { value });
  },
  setTimeout(session: ApiSession, seconds: number): Promise<SettingsConfig> {
    return postJson<SettingsConfig>(session, "/api/settings/timeout", { seconds });
  },
  /** Guarda el correo y lo comprueba; un correo mal escrito responde 422 con el motivo. */
  setAccount(session: ApiSession, value: string): Promise<SettingsConfig> {
    return postJson<SettingsConfig>(session, "/api/settings/account", { value });
  },
  check(session: ApiSession): Promise<{ checking: boolean }> {
    return postJson(session, "/api/settings/account/check", {});
  },
};

// -- Motor de la escucha -------------------------------------------------------------

export const engineApi = {
  get(session: ApiSession): Promise<EngineData> {
    return request<EngineData>(session, "/api/engine");
  },
  /** Guarda lo elegido; rige desde la proxima escucha. Un puerto fuera de rango da 422. */
  save(session: ApiSession, engine: EngineRequest): Promise<EngineData> {
    return postJson<EngineData>(session, "/api/engine", engine);
  },
  /** Saluda al servidor y cierra; tarda hasta 20 s si no responde. */
  probe(session: ApiSession): Promise<EngineProbe> {
    return postJson<EngineProbe>(session, "/api/engine/probe", {});
  },
};

// -- Perfiles del Agente --------------------------------------------------------------

function profilePath(name: string, action = ""): string {
  return `/api/profiles/${encodeURIComponent(name)}${action}`;
}

/** Cada pedido que falla responde 409 con el motivo (perfil de solo lectura, nombre usado). */
export const profilesApi = {
  read(session: ApiSession, name: string): Promise<ProfileText> {
    return request<ProfileText>(session, profilePath(name));
  },
  setActive(session: ApiSession, name: string): Promise<ProfilesData> {
    return postJson<ProfilesData>(session, "/api/profiles/active", { name });
  },
  create(session: ApiSession): Promise<ProfileChange> {
    return postJson<ProfileChange>(session, "/api/profiles", {});
  },
  save(session: ApiSession, name: string, text: string): Promise<ProfileChange> {
    return postJson<ProfileChange>(session, profilePath(name, "/save"), { text });
  },
  duplicate(session: ApiSession, name: string): Promise<ProfileChange> {
    return postJson<ProfileChange>(session, profilePath(name, "/duplicate"), {});
  },
  rename(session: ApiSession, name: string, newName: string): Promise<ProfileChange> {
    return postJson<ProfileChange>(session, profilePath(name, "/rename"), { name: newName });
  },
  remove(session: ApiSession, name: string): Promise<ProfilesData> {
    return postJson<ProfilesData>(session, profilePath(name, "/delete"), {});
  },
};

// -- Contextos del Agente -------------------------------------------------------------

/** Cada pedido que falla responde 409 con el motivo (nombre usado, carpeta que no se abre). */
export const contextsApi = {
  setActive(session: ApiSession, name: string): Promise<ContextsData> {
    return postJson<ContextsData>(session, "/api/contexts/active", { name });
  },
  create(session: ApiSession): Promise<ContextChange> {
    return postJson<ContextChange>(session, "/api/contexts", {});
  },
  rename(session: ApiSession, name: string, newName: string): Promise<ContextChange> {
    const path = `/api/contexts/${encodeURIComponent(name)}/rename`;
    return postJson<ContextChange>(session, path, { name: newName });
  },
  reload(session: ApiSession): Promise<ContextsData> {
    return postJson<ContextsData>(session, "/api/contexts/reload", {});
  },
  openFolder(session: ApiSession): Promise<ContextsData> {
    return postJson<ContextsData>(session, "/api/contexts/open-folder", {});
  },
  openSnapshot(session: ApiSession): Promise<ContextsData> {
    return postJson<ContextsData>(session, "/api/contexts/open-snapshot", {});
  },
};

/** Un evento del canal de la configuracion; los que esta vista aun no usa quedan fuera. */
export const toSettingsEvent = eventParser<SettingsEvent>([
  "config",
  "account",
  "profiles",
  "contexts",
  "context_reloaded",
]);

/** Un evento del canal con su tipo; los que esta vista no usa quedan fuera (null). */
export const toListeningEvent = eventParser<ListeningEvent>([
  "state",
  "phrase",
  "latency",
  "session",
  "sources",
  "saved",
]);

export type EventHandler = (seq: number, kind: string, data: unknown) => void;

/** Lee un canal SSE hasta que la API lo cierra o hasta ``signal``. EventSource no manda
 * Authorization: se lee con fetch. ``after`` pide solo los eventos con numero mayor. */
export async function readEvents(
  session: ApiSession,
  path: string,
  after: number,
  onEvent: EventHandler,
  signal: AbortSignal,
): Promise<void> {
  const headers = authHeaders(session, { Accept: "text/event-stream" });
  if (after > 0) {
    headers.set("Last-Event-ID", String(after));
  }
  const response = await fetch(url(session, path), { headers, signal });
  if (!response.ok) {
    throw await errorFor(response);
  }
  if (response.body === null) {
    throw new ApiError("La API no mandó el canal de eventos.");
  }
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  const sse = new SseReader();
  for (;;) {
    const { done, value } = await reader.read();
    if (done) {
      return;
    }
    for (const event of sse.push(decoder.decode(value, { stream: true }))) {
      onEvent(event.id ?? 0, event.event, parseData(event.data));
    }
  }
}

function parseData(text: string): unknown {
  try {
    return JSON.parse(text) as unknown;
  } catch {
    return text;
  }
}
