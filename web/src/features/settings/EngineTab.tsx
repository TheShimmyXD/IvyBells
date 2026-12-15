// Pestana Motor de la Configuracion: donde corre Whisper, en esta maquina o en el servidor
// del motor de otra con GPU (direccion, puerto y token), con la prueba de conexion. El
// cambio rige desde la proxima escucha.
import type { EngineData } from "../../api/types";
import Icon from "../../shared/Icon";
import type { IconName } from "../../shared/phosphor";
import EngineFields from "./EngineFields";
import { SERVER_COMMAND, engineBadge } from "./engineView";
import type { BadgeTone } from "./settingsView";
import type { EngineSettings } from "./useEngine";
import "./engine.css";

const BADGE_ICONS: Record<BadgeTone, IconName> = {
  info: "info",
  ok: "check-circle",
  warning: "warning-circle",
  error: "x-circle",
};

const CHOICES: readonly { remote: boolean; label: string; help: string }[] = [
  { remote: false, label: "Local", help: "Whisper en esta máquina, en su GPU si la tiene" },
  {
    remote: true,
    label: "Remoto",
    help: "El servidor del motor en otra máquina con GPU; el audio va por la red local",
  },
];

interface EngineTabProps {
  data: EngineData;
  engine: EngineSettings;
}

export default function EngineTab({ data, engine }: EngineTabProps) {
  const badge = engineBadge(data, engine.probe, engine.probing);
  const choose = (remote: boolean) => {
    if (remote !== data.enabled) {
      engine.save({ enabled: remote, host: data.host, port: data.port, token: data.token });
    }
  };
  return (
    <div className="settings-engine">
      <section className="settings-panel" aria-label="Dónde corre el motor">
        <h2 className="settings-title">
          Motor <span className="settings-help">dónde corre Whisper</span>
        </h2>
        <div className="engine-choices" role="radiogroup" aria-label="Motor">
          {CHOICES.map((entry) => (
            <label key={entry.label} className="settings-model">
              <input
                type="radio"
                name="engine"
                className="visually-hidden"
                checked={entry.remote === data.enabled}
                onChange={() => choose(entry.remote)}
              />
              <span className="settings-model-name">
                {entry.label}
                {entry.remote === data.enabled && <Icon name="check-circle" size={16} />}
              </span>
              <span className="settings-model-help">{entry.help}</span>
            </label>
          ))}
        </div>
      </section>
      <section className="settings-panel" aria-label="Servidor del motor">
        {data.enabled && (
          <EngineFields
            key={`${data.host}|${data.port}|${data.token}`}
            data={data}
            onSave={engine.save}
          />
        )}
        <div className="engine-status">
          <span className="settings-badge" data-tone={badge.tone} role="status">
            <Icon name={badge.busy ? "circle-notch" : BADGE_ICONS[badge.tone]} size={14} />
            {badge.text}
          </span>
          {data.enabled && (
            <button
              type="button"
              className="settings-button"
              disabled={engine.probing || !data.usable}
              onClick={engine.runProbe}
            >
              <Icon name="plugs-connected" size={14} />
              Probar conexión
            </button>
          )}
        </div>
        <p className="settings-help">
          {data.enabled ? (
            <>
              En la máquina con GPU corre <code>{SERVER_COMMAND}</code> y copia aquí el token que
              imprime. El cambio rige desde la próxima escucha.
            </>
          ) : (
            "El cambio rige desde la próxima escucha."
          )}
        </p>
      </section>
    </div>
  );
}
