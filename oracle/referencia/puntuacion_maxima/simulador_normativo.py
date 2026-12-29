"""Banco normativo v2 de Rescue Maze 2027: topología, azules internas y revisitas.

Fuente normativa primaria: PDF final del 2026-12-18 depositado en
``investigacion/reglamento/fuentes``. El banco v1 (``simulador_mision.py``) se
conserva como archivo histórico; no debe usarse para las conclusiones vigentes.

Alcance del grafo de agenda:
* Rejilla con paredes completas, orientación y odometría perfectas.
* Fichas: lisa, azul, negra, plateada y resalto. No se generan rampas,
  escaleras ni Hazard Zone en el núcleo confirmatorio, porque un grafo plano no
  representa su geometría ni su cinemática. La contabilidad de esos premios sí
  existe en ``modelo_puntuacion.py`` y se prueba por separado.
* Azules y negras pueden ocupar cualquier celda alcanzable distinta del inicio.
  Se permite cruzar una azul ya visitada, aplicando cada regla de la visita.
* La etiqueta lineal/flotante se obtiene ejecutando seguimiento de paredes,
  no sorteando una probabilidad. Es una operacionalización reproducible del
  glosario; el procedimiento exacto del juez no viene especificado como código.
* Las tasas de fichas, los estados de víctimas y los tiempos por movimiento o
  kit son parámetros experimentales, no frecuencias publicadas por el comité.
"""
from __future__ import annotations

from collections import Counter, deque
from dataclasses import dataclass, field
import heapq
import math
import random
import sys
from pathlib import Path
from typing import Optional

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent / "simulaciones"))
from explorador_laberintos import generate_perfect, braid, neighbor, DX, DY  # noqa: E402
from modelo_puntuacion import (TOTAL_TIME_S, DWELL_S, Victima, LibroPuntuacion)  # noqa: E402

INF = float("inf")


# ---------------------------------------------------------------------------
# Topología observada por el seguimiento de paredes
# ---------------------------------------------------------------------------
def seguidor_de_pared(masks: list[int], W: int, H: int, start: int,
                       heading: int, mano: str = "derecha") -> tuple[bool, frozenset[int]]:
    """Recorrido determinista que conserva una mano en la pared.

    Estado = (celda, dirección de llegada). En cada celda prueba girar a la
    derecha, seguir, girar a la izquierda y dar media vuelta (o el orden
    espejo). Recorre hasta repetir un estado y devuelve si pasó al menos una vez
    por la celda de inicio y las celdas visitadas. ``heading`` es la dirección
    de llegada inicial al inicio. El reglamento habla de la ``starting tile``;
    no exige que coincida la orientación de llegada.
    """
    if mano not in ("derecha", "izquierda"):
        raise ValueError("mano inválida")
    giros = (1, 0, 3, 2) if mano == "derecha" else (3, 0, 1, 2)
    c, d = start, heading
    vistos: set[tuple[int, int]] = set()
    celdas: set[int] = set()
    volvio_al_inicio = False
    for _ in range(20 * W * H + 5):
        estado = (c, d)
        if estado in vistos:
            break
        vistos.add(estado)
        celdas.add(c)
        for giro in giros:
            nd = (d + giro) % 4
            if (masks[c] >> nd) & 1:
                c, d = neighbor(c, nd, W), nd
                break
        else:
            raise ValueError("celda sin movimiento ni pared de retroceso")
        if c == start:
            volvio_al_inicio = True
    # El glosario dice "led back the starting tile", no exige conservar la
    # misma orientación de llegada. En trenzados el seguidor puede pasar por
    # inicio con otra dirección y seguir hasta un ciclo; esa trayectoria SÍ
    # volvió a la casilla inicial. Se contabiliza toda la celda recorrida.
    return volvio_al_inicio, frozenset(celdas)


def clasificar_topologia(masks: list[int], W: int, H: int, start: int = 0) -> tuple[frozenset[int], frozenset[int]]:
    """Devuelve ``(lineales, flotantes)`` según recorridos que vuelven al inicio.

    Para no inventar una orientación inicial única, se prueban las cuatro
    direcciones de llegada y ambas manos. Una celda pertenece a ``lineales`` si
    aparece en al menos un recorrido cerrado del seguidor. Las celdas del
    laberinto que no aparecen en ninguno se consideran flotantes. Ésta es una
    definición operativa del banco, no una cita textual del procedimiento del
    juez; por eso los resultados de geometría se informan como dependientes de
    esta operacionalización.
    """
    lineales: set[int] = set()
    for h in range(4):
        for mano in ("derecha", "izquierda"):
            ok, celdas = seguidor_de_pared(masks, W, H, start, h, mano)
            if ok:
                lineales.update(celdas)
    todas = frozenset(range(W * H))
    return frozenset(lineales), frozenset(todas - lineales)


def _componente_alcanzable(masks: list[int], W: int, N: int, start: int = 0,
                           prohibidas: Optional[set[int]] = None) -> set[int]:
    block = prohibidas or set()
    vistos = {start}
    cola = deque([start])
    while cola:
        v = cola.popleft()
        for d in range(4):
            if not ((masks[v] >> d) & 1):
                continue
            u = neighbor(v, d, W)
            if u not in vistos and u not in block:
                vistos.add(u)
                cola.append(u)
    return vistos


def _mascaras_con_negras_como_muro(masks: list[int], W: int, negras: set[int]) -> list[int]:
    m = list(masks)
    for v in negras:
        m[v] = 0
    for v in range(len(m)):
        if v in negras:
            continue
        for d in range(4):
            if (m[v] >> d) & 1 and neighbor(v, d, W) in negras:
                m[v] &= ~(1 << d)
    return m


# ---------------------------------------------------------------------------
# Campo y generador
# ---------------------------------------------------------------------------
@dataclass
class CampoNormativo:
    W: int
    H: int
    masks: list[int]
    start: int
    seed: int
    family: str
    scenario: str
    fichas: list[str]
    victimas: dict[int, list[Victima]] = field(default_factory=dict)
    lineales: frozenset[int] = frozenset()
    flotantes: frozenset[int] = frozenset()
    alcanzables: frozenset[int] = frozenset()
    max_victimas_por_celda: int = 3

    def vecinos(self, v: int) -> list[int]:
        return [neighbor(v, d, self.W) for d in range(4) if (self.masks[v] >> d) & 1]

    def resumen(self) -> dict:
        c = Counter(self.fichas)
        return {"W": self.W, "H": self.H, "N": self.W * self.H, "family": self.family,
                "scenario": self.scenario, "seed": self.seed, "fichas": dict(c),
                "victimas": sum(len(x) for x in self.victimas.values()),
                "lineales": len(self.lineales), "flotantes": len(self.flotantes),
                "alcanzables": len(self.alcanzables)}

    def techo_de_puntuacion(self) -> int:
        """Suma de premios máximos del campo, condicionada a una salida válida.

        Azul: 30 base + 10 Reliability + 10 Exit sólo con visita única.
        Plateada: 10 base. Resalto: 5 base. Víctima: valor máximo de tabla.
        Es una cota superior aritmética, no una cota alcanzable bajo 480 s.
        """
        valor = sum(v.valor_maximo for vs in self.victimas.values() for v in vs)
        valor += 50 * sum(t == "azul" for t in self.fichas)
        valor += 10 * sum(t == "plateada" for t in self.fichas)
        valor += 5 * sum(t == "resalto" for t in self.fichas)
        return valor


PERFILES: dict[str, dict] = {
    # Perfiles sintéticos de estrés. No son frecuencias del reglamento.
    "mixto": dict(negra=.035, azul=.055, plateada=.060, resalto=.050, victimas_por_lisa=.115),
    "rescate_intensivo": dict(negra=.025, azul=.035, plateada=.035, resalto=.025, victimas_por_lisa=.180),
    "senalizacion": dict(negra=.030, azul=.065, plateada=.090, resalto=.070, victimas_por_lisa=.055),
}


def _poisson(rng: random.Random, lam: float) -> int:
    """Poisson por transformada de Knuth; λ pequeño en este banco."""
    limite = math.exp(-lam)
    k, p = 0, 1.0
    while p > limite:
        k += 1
        p *= rng.random()
    return k - 1


def generar_campo_normativo(W: int, H: int, seed: int, family: str = "perfecto",
                            scenario: str = "mixto") -> CampoNormativo:
    """Campo oculto reproducible con azules/negras en cualquier celda alcanzable.

    Orden de colocación: negras, azules, plateadas, resaltos, víctimas. Cada
    celda no inicio recibe a lo sumo una clase de ficha; las víctimas se
    distribuyen en las lisas restantes mediante Poisson truncada a 3. Una
    misma lisa puede alojar varias víctimas, todas cubiertas por un solo
    patrón de identificación de 5 s, como permite la regla de áreas.
    """
    if scenario not in PERFILES:
        raise ValueError(scenario)
    if W < 3 or H < 3:
        raise ValueError("se requiere una rejilla de al menos 3×3")
    rng = random.Random(seed)
    base = generate_perfect(W, H, random.Random(rng.getrandbits(63)), family=family, maze_id=seed)
    if family == "trenzado_50":
        m = braid(base, 0.5, random.Random(rng.getrandbits(63)))
    elif family == "trenzado_100":
        m = braid(base, 1.0, random.Random(rng.getrandbits(63)))
    elif family == "perfecto":
        m = base
    else:
        raise ValueError(family)
    N = W * H
    masks = list(m.masks)
    perfil = PERFILES[scenario]

    # Primero negras: el glosario manda tratarlas como muro antes de clasificar.
    candidatos = [v for v in range(1, N)]
    rng.shuffle(candidatos)
    # Las negras no se limitan a hojas en trenzados, pero sí a vértices cuya
    # pérdida de progreso no aísle una componente entera. Un robot que reinicia
    # en su último checkpoint no puede atravesar una negra; poner una en un
    # cuello de botella convertiría el campo en uno trivial. Los campos reales
    # podrían contener ese caso, que se documenta como fuera de esta muestra.
    seguras = [v for v in candidatos
               if len(_componente_alcanzable(masks, W, N, 0, {v})) == N - 1]
    k_negra = min(len(seguras), int(round(perfil["negra"] * N)))
    negras = set(seguras[:k_negra])
    reach = _componente_alcanzable(masks, W, N, 0, negras)
    utiles = [v for v in candidatos if v in reach and v not in negras]
    fichas = ["lisa"] * N
    for v in negras:
        fichas[v] = "negra"

    def colocar(tipo: str, tasa: float) -> None:
        k = min(len(utiles), int(round(tasa * N)))
        for _ in range(k):
            fichas[utiles.pop()] = tipo

    # Las azules NO se restringen a hojas ni a vértices no articulares.
    colocar("azul", perfil["azul"])
    colocar("plateada", perfil["plateada"])
    colocar("resalto", perfil["resalto"])

    masks_muro = _mascaras_con_negras_como_muro(masks, W, negras)
    lineales, flotantes = clasificar_topologia(masks_muro, W, H, 0)
    lineales_acc = frozenset(v for v in lineales if v in reach)
    flotantes_acc = frozenset(v for v in flotantes if v in reach)

    victimas: dict[int, list[Victima]] = {}
    lisas = [v for v in utiles if v not in negras]
    vid = 0
    for v in sorted(lisas):
        n = min(3, _poisson(rng, perfil["victimas_por_lisa"]))
        if n <= 0:
            continue
        geom = "lineal" if v in lineales_acc else "flotante"
        for _ in range(n):
            tipo = "sonriente" if rng.random() < .60 else "cognitiva"
            estado = rng.choices(["harmed", "stable", "unharmed"], weights=[.40, .35, .25])[0]
            victimas.setdefault(v, []).append(Victima(f"v{vid:04d}", v, tipo, geom, estado))
            vid += 1
    return CampoNormativo(W, H, masks, 0, seed, family, scenario, fichas, victimas,
                          lineales_acc, flotantes_acc, frozenset(reach), 3)


def cotas_del_campo_normativo(campo: CampoNormativo) -> dict:
    cc = Counter(campo.fichas)
    victimas = [v for vs in campo.victimas.values() for v in vs]
    max_vic = sum(v.valor_maximo for v in victimas)
    max_fichas = 10 * cc["plateada"] + 50 * cc["azul"] + 5 * cc["resalto"]
    return {"victimas": len(victimas), "valor_max_victimas": max_vic,
            "valor_max_fichas": max_fichas, "valor_max_si_todo": max_vic + max_fichas,
            "fichas": dict(cc), "alcanzables": len(campo.alcanzables),
            "lineales": len(campo.lineales), "flotantes": len(campo.flotantes)}


# ---------------------------------------------------------------------------
# Simulador online
# ---------------------------------------------------------------------------
@dataclass
class CandidatoNormativo:
    u: int
    via: int
    camino: list[int]
    pasos: int
    costo_ida: float          # tiempo de movimiento, incluida la espera azul al entrar
    retorno_costo: float      # desde u ya servida hasta inicio; excluye la estancia en u
    t_servicio_est: float     # extra esperado después de llegada (escudo usa el peor caso)
    t_servicio_peor: float    # identificación y kits máximos del banco si u es lisa
    factible: bool
    valor_observable: float
    perdida_azul: float       # caída inmediata de valor causada por reentrar azules visitadas


_VALOR_AZUL_POR_VISITAS = {1: 50.0, 2: 20.0, 3: 10.0}


def _valor_azul(n: int) -> float:
    if n <= 1:
        return 50.0
    return _VALOR_AZUL_POR_VISITAS.get(n, 0.0)


class SimuladorNormativo:
    def __init__(self, campo: CampoNormativo, move_time: float = 1.0, kit_time: float = 1.0,
                 time_limit: float = TOTAL_TIME_S):
        self.c = campo
        self.W, self.N = campo.W, campo.W * campo.H
        self.move_time = float(move_time)
        self.kit_time = float(kit_time)
        self.limit = float(time_limit)
        self.t = 0.0
        self.pos = campo.start
        self.visited = [False] * self.N
        self.visited_order: list[int] = []
        self.ledger = LibroPuntuacion()
        for vs in campo.victimas.values():
            for v in vs:
                v.identificada = False
                self.ledger.registrar_victima(v)
        self.pending_kits: list[tuple[Victima, int]] = []
        self.pending_blue: Optional[int] = None
        self.pending_bump: Optional[int] = None
        self.last_checkpoint = campo.start
        self.aborted = False
        self.moves = 0
        self.decisions = 0
        self.policy_name = ""
        self.timeout_phase = ""
        self._marcar_visitado(self.pos)

    @property
    def pending_kit_cost(self) -> float:
        return sum(n for _, n in self.pending_kits) * self.kit_time

    def _marcar_visitado(self, u: int) -> bool:
        if self.visited[u]:
            return False
        self.visited[u] = True
        self.visited_order.append(u)
        return True

    def _gastar(self, dt: float, fase: str = "") -> bool:
        if dt < 0:
            raise ValueError("tiempo negativo")
        if self.t + dt > self.limit + 1e-9:
            self.t = self.limit
            self.aborted = True
            self.timeout_phase = fase
            return False
        self.t += dt
        return True

    def _desplegar_pendientes(self, t_fin: float) -> None:
        for v, n in self.pending_kits:
            self.ledger.desplegar(t_fin, v, n)
        self.pending_kits = []

    def _mover(self, u: int) -> bool:
        """Cruza una arista y ejecuta servicio reglamentario de la celda destino."""
        v = self.pos
        # Validación de adyacencia: el planificador sólo propone aristas abiertas.
        abierta = False
        for d in range(4):
            if ((self.c.masks[v] >> d) & 1) and neighbor(v, d, self.W) == u:
                abierta = True
                break
        if not abierta:
            raise ValueError(f"arista no abierta {v}->{u}")
        tile = self.c.fichas[u]
        dt = self.move_time
        if tile == "azul":
            dt += DWELL_S
        # Los kits de la víctima anterior deben quedar desplegados y detenidos
        # después de salir por completo del semicírculo. Se cronometran al salir.
        dt += self.pending_kit_cost
        if not self._gastar(dt, "movimiento/espera_azul/kit"):
            return False
        self.moves += 1
        if self.pending_kits:
            self._desplegar_pendientes(self.t)
        # La llegada a otra ficha cierra la visita azul anterior.
        if self.pending_blue is not None and u != self.pending_blue and tile != "negra":
            self.ledger.servir_azul(self.t, self.pending_blue)
            self.pending_blue = None
        self.pos = u
        nuevo = self._marcar_visitado(u)
        if tile == "negra":
            # Falta de progreso: pérdida de fiabilidad y retorno al último check point.
            # El reinicio no completa la visita pendiente a una azul ni el
            # requisito de "siguiente ficha sin resalto" de un resalto previo.
            self.pending_blue = None
            self.pending_bump = None
            self.ledger.registrar_lop(self.t)
            self.pos = self.last_checkpoint
            return True
        # Resalto: se cobra en la primera llegada posterior a una ficha sin resalto.
        if self.pending_bump is not None and tile != "resalto":
            self.ledger.superar_resalto(self.t, self.pending_bump)
            self.pending_bump = None
        if tile == "azul":
            # La visita empieza al entrar; la espera de 5 s ya se pagó arriba.
            self.ledger.visitar_azul(self.t, u)
            self.pending_blue = u
            return True
        if tile == "plateada":
            # El último check point visitado es el vigente, aunque ya hubiera
            # puntuado antes y volver a él no otorgue otros 10 puntos.
            self.last_checkpoint = u
            if nuevo:
                self.ledger.visitar_plateada(self.t, u)
            return True
        if tile == "resalto":
            if nuevo:
                self.pending_bump = u
            return True
        if tile == "lisa" and self.c.victimas.get(u):
            pend = [v for v in self.c.victimas[u] if not v.identificada]
            if pend:
                t_inicio = self.t
                if not self._gastar(DWELL_S, "identificacion"):
                    return False
                for v in pend:
                    self.ledger.identificar(self.t, v)
                    k = v.kits_que_puntuan
                    if k:
                        self.pending_kits.append((v, k))
                self.ledger.registrar(t_inicio, f"parpadeo_500/500_5s:{u}", 0)
        return True

    def _recorrer(self, camino: list[int]) -> bool:
        for u in camino:
            if not self._mover(u):
                return False
        return True

    # -- Dijkstra sobre lo ya visitado ---------------------------------------
    def _coste_entrada(self, u: int) -> float:
        return self.move_time + (DWELL_S if self.c.fichas[u] == "azul" else 0.0)

    def _dijkstra_desde(self, src: int) -> tuple[list[float], list[int]]:
        """Camino mínimo desde ``src`` a celdas ya visitadas.

        Se puede entrar a una azul ya visitada pagando sus 5 s de quietud; su
        penalización de puntaje se contabiliza separadamente en el candidato.
        """
        dist = [INF] * self.N
        parent = [-1] * self.N
        dist[src] = 0.0
        pq: list[tuple[float, int]] = [(0.0, src)]
        while pq:
            dv, v = heapq.heappop(pq)
            if dv > dist[v] + 1e-12:
                continue
            for d in range(4):
                if not ((self.c.masks[v] >> d) & 1):
                    continue
                u = neighbor(v, d, self.W)
                if not self.visited[u] or self.c.fichas[u] == "negra":
                    continue
                nd = dv + self._coste_entrada(u)
                if nd + 1e-12 < dist[u]:
                    dist[u] = nd
                    parent[u] = v
                    heapq.heappush(pq, (nd, u))
        return dist, parent

    def _distancias_a_inicio(self) -> list[float]:
        """Coste mínimo desde cada nodo visitado hasta inicio (Dijkstra inverso)."""
        dist = [INF] * self.N
        start = self.c.start
        dist[start] = 0.0
        pq: list[tuple[float, int]] = [(0.0, start)]
        while pq:
            dv, y = heapq.heappop(pq)
            if dv > dist[y] + 1e-12:
                continue
            # Arco original x→y: al entrar a y se paga movimiento y, si y es azul, espera.
            w_xy = self._coste_entrada(y)
            for d in range(4):
                if not ((self.c.masks[y] >> d) & 1):
                    continue
                x = neighbor(y, d, self.W)
                if not self.visited[x] or self.c.fichas[x] == "negra":
                    continue
                nd = dv + w_xy
                if nd + 1e-12 < dist[x]:
                    dist[x] = nd
                    heapq.heappush(pq, (nd, x))
        return dist

    @staticmethod
    def _camino(parent: list[int], src: int, dst: int) -> list[int]:
        if dst == src:
            return []
        out: list[int] = []
        x = dst
        while x != src:
            out.append(x)
            x = parent[x]
            if x < 0:
                raise ValueError("camino inalcanzable")
        out.reverse()
        return out

    def _perdida_azul(self, camino: list[int]) -> float:
        """Caída inmediata de valor si se reentran azules del camino."""
        loss = 0.0
        for u in camino:
            if self.c.fichas[u] == "azul" and self.visited[u]:
                n = self.ledger.azules_visitas.get(u, 0)
                loss += _valor_azul(n) - _valor_azul(n + 1)
        return loss

    def candidatos(self) -> list[CandidatoNormativo]:
        if self.aborted:
            return []
        dist, parent = self._dijkstra_desde(self.pos)
        ds = self._distancias_a_inicio()
        out: dict[int, CandidatoNormativo] = {}
        cm, kt = self.move_time, self.kit_time
        for v in self.visited_order:
            if (not self.visited[v]) or dist[v] == INF or self.c.fichas[v] == "negra":
                continue
            for d in range(4):
                if not ((self.c.masks[v] >> d) & 1):
                    continue
                u = neighbor(v, d, self.W)
                if self.visited[u] or self.c.fichas[u] == "negra":
                    continue
                tile = self.c.fichas[u]
                camino = self._camino(parent, self.pos, v) + [u]
                entrada_u = cm + (DWELL_S if tile == "azul" else 0.0)
                # Los kits pendientes de la víctima anterior se terminan de
                # desplegar durante la primera arista del trayecto.
                costo_ida = dist[v] + entrada_u + self.pending_kit_cost
                if u in out and out[u].costo_ida <= costo_ida + 1e-12:
                    continue
                # ds sólo contiene distancias para nodos visitados. u aún no lo
                # está; tras servirla puede volver por cualquier vecino visiteado.
                retorno = INF
                for d2 in range(4):
                    if not ((self.c.masks[u] >> d2) & 1):
                        continue
                    y = neighbor(u, d2, self.W)
                    if self.visited[y] and self.c.fichas[y] != "negra":
                        retorno = min(retorno, self._coste_entrada(y) + ds[y])
                if tile == "azul":
                    servicio_extra = 0.0       # la espera ya está dentro de costo_ida
                    peor = 0.0
                    valor = 50.0
                elif tile == "lisa":
                    servicio_extra = 0.0       # cada política usa su estimador posterior
                    # Peor caso del banco: hasta 3 víctimas harmed, un solo patrón de 5 s.
                    # Máximo dos kits puntuables por víctima (harmed); en el peor
                    # caso del banco las tres víctimas de la celda son harmed.
                    peor = DWELL_S + 2 * self.c.max_victimas_por_celda * kt
                    valor = 0.0
                else:
                    servicio_extra = 0.0
                    peor = 0.0
                    valor = {"plateada": 10.0, "resalto": 5.0}.get(tile, 0.0)
                perdida = self._perdida_azul(camino)
                worst_time = costo_ida + peor + retorno + DWELL_S
                factible = retorno < INF and self.t + worst_time <= self.limit + 1e-9
                out[u] = CandidatoNormativo(
                    u=u, via=v, camino=camino, pasos=len(camino), costo_ida=costo_ida,
                    retorno_costo=retorno, t_servicio_est=servicio_extra,
                    t_servicio_peor=peor, factible=factible,
                    valor_observable=valor, perdida_azul=perdida)
        return sorted(out.values(), key=lambda c: c.u)

    # -- salida --------------------------------------------------------------
    def intentar_salir(self) -> bool:
        if self.aborted:
            return False
        if self.pos == self.c.start:
            camino: list[int] = []
        else:
            dist, parent = self._dijkstra_desde(self.pos)
            if dist[self.c.start] == INF:
                return False
            camino = self._camino(parent, self.pos, self.c.start)
        if not self._recorrer(camino):
            return False
        if self.t + DWELL_S > self.limit + 1e-9:
            self.timeout_phase = "salida"
            self.aborted = True
            self.t = self.limit
            return False
        self.t += DWELL_S
        self.ledger.salir(self.t)
        return True

    def ejecutar(self, policy) -> dict:
        self.policy_name = policy.nombre
        policy.sim = self
        policy.al_inicio()
        guard = 0
        while not self.aborted and not self.ledger.salio and guard < 20 * self.N + 1000:
            guard += 1
            self.decisions += 1
            cand = policy.elegir()
            if cand is None:
                self.intentar_salir()
                break
            if not self._recorrer(cand.camino):
                break
        return self.resultado()

    def resultado(self) -> dict:
        L = self.ledger
        return {"policy": self.policy_name, "seed": self.c.seed, "family": self.c.family,
                "scenario": self.c.scenario, "W": self.c.W, "H": self.c.H,
                "time": round(self.t, 3), "exited": L.salio, "covered": len(self.visited_order) / self.N,
                "visited": len(self.visited_order), "moves": self.moves,
                "decisions": self.decisions, "victims_identified": len(L.identificadas),
                "victims_total": sum(len(v) for v in self.c.victimas.values()),
                "kits_deployed": sum(L.kits.values()), "silver": len(L.plateadas),
                "blue_served": len(L.azules_servidas),
                "blue_visits": sum(L.azules_visitas.values()),
                "blue_revisits": sum(max(0, n - 1) for n in L.azules_visitas.values()),
                "bumps_scored": len(L.resaltos), "lop": L.lop, "misid": L.misidentificaciones,
                "base": L.base, "reliability": L.reliability, "exit_bonus": L.exit_bonus,
                "score": L.total, "ceiling": self.c.techo_de_puntuacion(),
                "aborted": self.aborted, "timeout_phase": self.timeout_phase}


if __name__ == "__main__":
    for fam in ("perfecto", "trenzado_50", "trenzado_100"):
        c = generar_campo_normativo(15, 15, 101, fam, "mixto")
        print(c.resumen(), "techo", c.techo_de_puntuacion())
        from politicas_normativas import FronteraCercanaN
        print(SimuladorNormativo(c).ejecutar(FronteraCercanaN()))
