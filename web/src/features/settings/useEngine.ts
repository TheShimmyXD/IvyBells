// Estado y pedidos de la pestana Motor: lee el motor elegido al abrir, guarda cada cambio
// (la API lo escribe en app_settings.json) y prueba la conexion con el servidor.
import { useCallback, useEffect, useState } from "react";
import { engineApi } from "../../api/client";
import { errorMessage } from "../../api/follow";
import type { ApiSession, EngineData, EngineProbe, EngineRequest } from "../../api/types";

export interface EngineSettings {
  data: EngineData | null;
  /** La ultima prueba; se borra al guardar otro cambio. */
  probe: EngineProbe | null;
  probing: boolean;
  /** Por que fallo el ultimo pedido; null si todo va bien. */
  error: string | null;
  save: (engine: EngineRequest) => void;
  runProbe: () => void;
}

/** Lo que pinta la captura sin API (?demo=1&module=config&tab=engine). */
export interface EngineSeed {
  data: EngineData;
  probe: EngineProbe | null;
}

export function useEngine(
  session: ApiSession | null,
  seed: EngineSeed | null = null,
): EngineSettings {
  const [data, setData] = useState<EngineData | null>(seed?.data ?? null);
  const [probe, setProbe] = useState<EngineProbe | null>(seed?.probe ?? null);
  const [probing, setProbing] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (session === null) {
      return;
    }
    let alive = true;
    engineApi
      .get(session)
      .then((loaded) => alive && setData(loaded))
      .catch((reason: unknown) => alive && setError(errorMessage(reason)));
    return () => {
      alive = false;
    };
  }, [session]);

  const save = useCallback(
    (engine: EngineRequest) => {
      if (session === null) {
        return;
      }
      setError(null);
      engineApi
        .save(session, engine)
        .then((saved) => {
          setData(saved);
          setProbe(null);
        })
        .catch((reason: unknown) => setError(errorMessage(reason)));
    },
    [session],
  );

  const runProbe = useCallback(() => {
    if (session === null) {
      return;
    }
    setError(null);
    setProbing(true);
    engineApi
      .probe(session)
      .then(setProbe)
      .catch((reason: unknown) => setError(errorMessage(reason)))
      .finally(() => setProbing(false));
  }, [session]);

  return { data, probe, probing, error, save, runProbe };
}
