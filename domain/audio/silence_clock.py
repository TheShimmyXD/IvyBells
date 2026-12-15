"""
Reloj de silencio: cuántos ceros faltan para que la captura vaya al ritmo del tiempo real.

WASAPI no entrega paquetes mientras el parlante calla. Si nadie rellena ese hueco, el
motor recibe menos audio que el tiempo transcurrido y las marcas de tiempo se corren.
"""

from __future__ import annotations

from dataclasses import dataclass, field

# Retraso que se tolera antes de rellenar: los paquetes de WASAPI llegan cada ~10 ms y
# un poco tarde no es silencio.
DEFAULT_MAX_LAG_S = 0.15


@dataclass(slots=True)
class SilenceClock:
    """Lleva las muestras entregadas y las compara con las que el reloj dice que van."""

    sample_rate: int
    max_lag_s: float = DEFAULT_MAX_LAG_S
    delivered: int = 0
    padded: int = field(default=0)

    def add(self, count: int) -> None:
        """Anota `count` muestras reales entregadas."""
        if count < 0:
            raise ValueError("El número de muestras no puede ser negativo")
        self.delivered += count

    def missing(self, elapsed_s: float) -> int:
        """
        Ceros que hay que entregar ya, contados desde el inicio de la captura.

        Si el atraso pasa de `max_lag_s`, se rellena hasta alcanzar el reloj; los ceros
        devueltos ya quedan anotados. Un adelanto (audio que llegó en ráfaga) no se corrige.
        """
        expected = int(elapsed_s * self.sample_rate)
        lag = expected - self.delivered
        if lag <= int(self.max_lag_s * self.sample_rate):
            return 0
        self.delivered += lag
        self.padded += lag
        return lag
