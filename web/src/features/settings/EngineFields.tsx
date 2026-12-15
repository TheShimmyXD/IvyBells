// Direccion, puerto y token del servidor del motor. Cada campo se guarda al salir de el o con
// Enter, si lo escrito cambio y es valido; si no, dice por que debajo.
import { useState } from "react";
import type { EngineData, EngineRequest } from "../../api/types";
import {
  formChanged,
  formFromEngine,
  formProblem,
  requestFrom,
  type EngineForm,
} from "./engineView";

interface EngineFieldsProps {
  /** Lo guardado; quien pinta los campos les pone `key` con estos valores. */
  data: EngineData;
  onSave: (engine: EngineRequest) => void;
}

const FIELDS: readonly { key: keyof EngineForm; label: string; hint: string; secret?: true }[] = [
  { key: "host", label: "Dirección", hint: "IP o nombre de la máquina con GPU" },
  { key: "port", label: "Puerto", hint: "47615" },
  { key: "token", label: "Token", hint: "El que imprime el servidor", secret: true },
];

export default function EngineFields({ data, onSave }: EngineFieldsProps) {
  const [form, setForm] = useState<EngineForm>(() => formFromEngine(data));
  const problem = formProblem(form);

  const commit = () => {
    if (problem === null && formChanged(form, data)) {
      onSave(requestFrom(data.enabled, form));
    }
  };

  return (
    <div className="engine-fields">
      {FIELDS.map((field) => (
        <label key={field.key} className="settings-account-field" data-field={field.key}>
          <span className="settings-caption">{field.label}</span>
          <input
            className="settings-account-input"
            type={field.secret ? "password" : "text"}
            inputMode={field.key === "port" ? "numeric" : undefined}
            value={form[field.key]}
            placeholder={field.hint}
            spellCheck={false}
            autoComplete="off"
            onChange={(event) => setForm({ ...form, [field.key]: event.target.value })}
            onBlur={commit}
            onKeyDown={(event) => event.key === "Enter" && commit()}
          />
        </label>
      ))}
      {problem !== null && (
        <p role="alert" className="engine-problem">
          {problem}
        </p>
      )}
    </div>
  );
}
