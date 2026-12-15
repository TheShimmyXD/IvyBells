"""Ajustes del motor remoto: si se usa y dónde está (clave `remote_engine` de los ajustes)."""

from __future__ import annotations

from dataclasses import dataclass

# La sobremesa vista desde la máquina virtual (puente de libvirt).
DEFAULT_REMOTE_HOST = "192.168.122.1"
DEFAULT_REMOTE_PORT = 47615


@dataclass(frozen=True, slots=True)
class RemoteEngineConfig:
    """
    Motor remoto elegido en Configuración; con `enabled` en falso se usa el local.

    El token lo imprime el servidor al arrancar y se copia aquí (el archivo de ajustes
    está fuera de Git).
    """

    enabled: bool = False
    host: str = DEFAULT_REMOTE_HOST
    port: int = DEFAULT_REMOTE_PORT
    token: str = ""

    @classmethod
    def from_dict(cls, data: object) -> RemoteEngineConfig:
        if not isinstance(data, dict):
            return cls()
        host = data.get("host")
        port = data.get("port")
        token = data.get("token")
        return cls(
            enabled=data.get("enabled") is True,
            host=host.strip() if isinstance(host, str) and host.strip() else DEFAULT_REMOTE_HOST,
            port=port
            if isinstance(port, int) and not isinstance(port, bool) and 0 < port < 65536
            else DEFAULT_REMOTE_PORT,
            token=token.strip() if isinstance(token, str) else "",
        )

    @property
    def is_usable(self) -> bool:
        """Elegido y con token: solo entonces la escucha va al servidor."""
        return self.enabled and bool(self.token)
