"""Políticas online para el banco normativo v2.

Importante: todas leen únicamente el grafo ya visitado, las fichas visibles y
las víctimas encontradas. La recompensa oculta de una lisa se estima con las
lisas ya observadas de la ronda. Las azules visitadas pueden recorrerse de
nuevo; su coste de 5 s ya está en el trayecto y su pérdida de valor se descuenta
en el índice cuando la política es consciente de ella.
"""
from __future__ import annotations

from typing import Optional

from modelo_puntuacion import DWELL_S
from simulador_normativo import SimuladorNormativo, CandidatoNormativo


class PoliticaNormativa:
    nombre = "base_n"

    def __init__(self) -> None:
        self.sim: SimuladorNormativo

    def al_inicio(self) -> None:
        pass

    def elegir(self) -> Optional[CandidatoNormativo]:
        return None

    def factibles(self) -> list[CandidatoNormativo]:
        return [c for c in self.sim.candidatos() if c.factible]


class FronteraCercanaN(PoliticaNormativa):
    """Vecino más próximo según tiempo real de viaje, no número de aristas."""

    nombre = "frontera_cercana"

    def elegir(self) -> Optional[CandidatoNormativo]:
        cs = self.factibles()
        if not cs:
            return None
        return min(cs, key=lambda c: (c.costo_ida, -c.valor_observable, c.u))


class EstadisticaLisas:
    """Posterior Gamma-Poisson/Normal compuesto para recompensa de una lisa.

    ``mu``: valor máximo medio por lisa visitada (incluye ceros).
    ``prob``: probabilidad de que una lisa contenga ≥1 víctima.
    ``kits_por_lisa``: kits puntuables esperados por lisa.
    El coste de servicio esperado es ``prob*5 + kits_por_lisa*kit_time``.
    """

    def __init__(self, sim: SimuladorNormativo, fuerza: float = 4.0,
                 mu_prior: float = 30.0, p_prior: float = 0.08,
                 kits_prior: float = 0.09) -> None:
        self.sim = sim
        self.fuerza = fuerza
        self.mu_prior = mu_prior
        self.p_prior = p_prior
        self.kits_prior = kits_prior
        self.n = 0
        self.valor_obs = 0.0
        self.con_victima = 0
        self.kits_obs = 0
        for u in sim.visited_order:
            if sim.c.fichas[u] != "lisa":
                continue
            self.n += 1
            vs = sim.c.victimas.get(u, ())
            if vs:
                self.con_victima += 1
            for v in vs:
                self.valor_obs += v.valor_maximo
                self.kits_obs += v.kits_que_puntuan
        w = fuerza
        self.mu = (w * mu_prior + self.valor_obs) / (w + self.n)
        self.prob = (w * p_prior + self.con_victima) / (w + self.n)
        self.kits_por_lisa = (w * kits_prior + self.kits_obs) / (w + self.n)

    def servicio(self) -> float:
        return self.prob * DWELL_S + self.kits_por_lisa * self.sim.kit_time


class DensidadNormativa(PoliticaNormativa):
    """Recompensa neta esperada / tiempo esperado (incluye riesgo azul)."""

    nombre = "densidad_adaptativa"

    def __init__(self, fuerza: float = 4.0, mu_prior: float = 30.0,
                 p_prior: float = 0.08, kits_prior: float = 0.09) -> None:
        super().__init__()
        self.args = (fuerza, mu_prior, p_prior, kits_prior)

    def elegir(self) -> Optional[CandidatoNormativo]:
        cs = self.factibles()
        if not cs:
            return None
        sim = self.sim
        est = EstadisticaLisas(sim, *self.args)
        mejor = None
        mejor_clave = None
        for c in cs:
            tile = sim.c.fichas[c.u]
            if tile == "lisa":
                valor = est.mu
                servicio = est.servicio()
            else:
                valor = c.valor_observable
                servicio = 0.0
            valor_neto = valor - c.perdida_azul
            tiempo = c.costo_ida + servicio
            densidad = valor_neto / max(tiempo, 1e-9)
            clave = (-densidad, c.costo_ida, -valor, c.u)
            if mejor_clave is None or clave < mejor_clave:
                mejor_clave, mejor = clave, c
        return mejor


class AgenteARESNormativo(PoliticaNormativa):
    """ARES corregido y ampliado para el reglamento completo.

    Índice de sombra neto:
        valor_esperado_neto - lambda * tiempo_esperado_marginal

    - ``valor_esperado_neto`` descuenta la pérdida de puntaje por reentrar
      azules ya visitadas (caída de base/Reliability/Exit según visitas).
    - El trayecto incluye todos los giros/pasos del camino más corto ponderado,
      la espera de cada azul que se cruza y el servicio esperado de la lisa.
    - El escudo usa el peor caso del banco: hasta tres víctimas harmed en la
      celda objetivo, todos los kits pendientes y retorno por el camino conocido
      de menor tiempo, incluyendo esperas de azules revisitadas.

    ``riesgo`` ≥ 0: 1 descuenta la pérdida azul ya causada por la ruta; los
    valores mayores son aversión conservadora a esa pérdida; 0 ignora el
    efecto de borde. El valor es una heurística de agenda, no un óptimo global
    demostrado.
    """

    nombre = "ares"

    def __init__(self, lam: float = 6.0, fuerza: float = 4.0, mu_prior: float = 30.0,
                 p_prior: float = 0.08, kits_prior: float = 0.09, riesgo: float = 1.0,
                 bono_victima: float = 0.0) -> None:
        super().__init__()
        if lam < 0:
            raise ValueError("lambda no puede ser negativa")
        self.lam = float(lam)
        self.args = (fuerza, mu_prior, p_prior, kits_prior)
        self.riesgo = float(riesgo)
        self.bono_victima = float(bono_victima)
        self.nombre = f"ares_l{self.lam:g}" if self.riesgo == 1.0 and self.bono_victima == 0 else (
            f"ares_r{self.riesgo:g}_b{self.bono_victima:g}_l{self.lam:g}")

    def elegir(self) -> Optional[CandidatoNormativo]:
        cs = self.factibles()
        if not cs:
            return None
        sim = self.sim
        est = EstadisticaLisas(sim, *self.args)
        mejor = None
        mejor_clave = None
        for c in cs:
            tile = sim.c.fichas[c.u]
            if tile == "lisa":
                valor = est.mu + self.bono_victima * est.prob
                servicio = est.servicio()
            else:
                valor = c.valor_observable
                servicio = 0.0
            valor_neto = valor - self.riesgo * c.perdida_azul
            tiempo = c.costo_ida + servicio
            indice = valor_neto - self.lam * tiempo
            clave = (-indice, c.costo_ida, -valor_neto, c.u)
            if mejor_clave is None or clave < mejor_clave:
                mejor_clave, mejor = clave, c
        return mejor


class AgenteARESAdaptativoNormativo(PoliticaNormativa):
    """ARES con valoración de azul condicionada a la densidad de víctimas.

    El índice base es el de :class:`AgenteARESNormativo`. La diferencia es que
    el valor de agenda de una azul nueva no se fija en 50: parte de 50 y baja
    linealmente con la probabilidad posterior de que una lisa contenga una
    víctima. En campos de rescate denso, reservar el tiempo de una azul lejana
    compite con una lisa que rinde más; en campos de señalización, la azul
    conserva casi todo su valor. La recompensa contable real no se altera: el
    simulador sigue liquidando la regla oficial. Es un parámetro de control.

    Hiperparámetros fijados en desarrollo (semillas 1--10): peso previo 4,
    media previa 15 unidades máx./lisa, prob. previa .10, kits previos .11;
    lambda=16, umbral .08 y pendiente 700 unidades/probabilidad. La validación
    posterior usa semillas distintas; no se recalibran aquí.
    """

    nombre = "ares_adaptativo"

    def __init__(self, lam: float = 16.0, fuerza: float = 4.0,
                 mu_prior: float = 15.0, p_prior: float = 0.10,
                 kits_prior: float = 0.11, umbral: float = 0.08,
                 pendiente: float = 700.0) -> None:
        super().__init__()
        if lam < 0:
            raise ValueError("lambda no puede ser negativa")
        self.lam = float(lam)
        self.args = (fuerza, mu_prior, p_prior, kits_prior)
        self.umbral = float(umbral)
        self.pendiente = float(pendiente)
        self.ultimo_alpha = 50.0

    def elegir(self) -> Optional[CandidatoNormativo]:
        cs = self.factibles()
        if not cs:
            return None
        sim = self.sim
        est = EstadisticaLisas(sim, *self.args)
        alpha = max(0.0, min(50.0, 50.0 - self.pendiente * max(0.0, est.prob - self.umbral)))
        self.ultimo_alpha = alpha
        mejor = None
        mejor_clave = None
        for c in cs:
            tile = sim.c.fichas[c.u]
            if tile == "lisa":
                valor = est.mu
                servicio = est.servicio()
            elif tile == "azul":
                valor = alpha
                servicio = 0.0
            else:
                valor = c.valor_observable
                servicio = 0.0
            valor_neto = valor - c.perdida_azul
            tiempo = c.costo_ida + servicio
            indice = valor_neto - self.lam * tiempo
            clave = (-indice, c.costo_ida, -valor_neto, c.u)
            if mejor_clave is None or clave < mejor_clave:
                mejor_clave, mejor = clave, c
        return mejor


POLITICAS_N = {
    "frontera_cercana": FronteraCercanaN,
    "densidad_adaptativa": DensidadNormativa,
    "ares": AgenteARESNormativo,
    "ares_adaptativo": AgenteARESAdaptativoNormativo,
}


def ejecutar_desde_json() -> None:
    import argparse
    import json
    ap = argparse.ArgumentParser(description="Ejecuta una política normativa v2")
    ap.add_argument("--W", type=int, default=15)
    ap.add_argument("--H", type=int, default=15)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--family", default="perfecto")
    ap.add_argument("--scenario", default="mixto")
    ap.add_argument("--policy", default="ares")
    ap.add_argument("--move", type=float, default=1.0)
    ap.add_argument("--kit", type=float, default=1.0)
    ap.add_argument("--lam", type=float, default=6.0)
    ap.add_argument("--riesgo", type=float, default=1.0)
    a = ap.parse_args()
    from simulador_normativo import generar_campo_normativo
    campo = generar_campo_normativo(a.W, a.H, a.seed, a.family, a.scenario)
    sim = SimuladorNormativo(campo, move_time=a.move, kit_time=a.kit)
    pol = (AgenteARESNormativo(lam=a.lam, riesgo=a.riesgo) if a.policy == "ares"
           else POLITICAS_N[a.policy]())
    print(json.dumps(sim.ejecutar(pol), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    ejecutar_desde_json()
