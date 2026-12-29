"""Libro verificable de puntuación de Rescue Maze 2027 (revisión normativa v2).

Fuente primaria: PDF oficial completo archivado en
``investigacion/reglamento/fuentes/RCJRescueMaze2027-final_LastUpdated-2026-12-18.pdf``
(síntesis trazable en ``investigacion/reglamento/reglamento-2027.md``).
Las cuantías de identificación, kits, azules, reliability, salida, penalizaciones
y las duraciones de 5 s son las del pliego. Los parámetros de ejecución (tiempo
de movimiento, por kit, identificación y densidad de fichas) son hipótesis del
banco y se declaran en ``simulador_normativo.py``; no son reglas oficiales.

La capa de puntos es compatible con la norma; el simulador idealiza robot
puntual, despliegue automático y entrega. Véase ``dictamen_compatibilidad.md``.
"""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Optional

TOTAL_TIME_S = 480.0
DWELL_S = 5.0

# (tipo, ficha) -> puntos base de identificación.
BASE_ID = {
    ("sonriente", "lineal"): 5,
    ("sonriente", "flotante"): 15,
    ("cognitiva", "lineal"): 10,
    ("cognitiva", "flotante"): 30,
}
# Suma de los cinco anillos -> estado. Cualquier otra suma es señuelo.
ANILLOS_A_ESTADO = {2: "harmed", 1: "stable", 0: "unharmed"}
# Expresión -> estado de una sonriente.
CARA_A_ESTADO = {"triste": "harmed", "neutra": "stable", "feliz": "unharmed"}


def clasificar_cognitiva(valores_anillos: list[int] | tuple[int, ...]) -> Optional[str]:
    """Valores permitidos: -2 negro, -1 rojo, 0 amarillo, +1 verde, +2 azul.

    La suma debe ser 2, 1 o 0. Cualquier otra suma identifica un señuelo.
    """
    if len(valores_anillos) != 5 or any(v not in (-2, -1, 0, 1, 2) for v in valores_anillos):
        raise ValueError("Se esperaban exactamente cinco anillos con valores -2..+2")
    return ANILLOS_A_ESTADO.get(sum(valores_anillos))


@dataclass
class Victima:
    id: str
    nodo: int
    tipo: str              # 'sonriente' | 'cognitiva'
    geometria: str         # 'lineal' | 'flotante'
    estado: str            # 'harmed' | 'stable' | 'unharmed'
    identificada: bool = False

    def __post_init__(self) -> None:
        if (self.tipo, self.geometria) not in BASE_ID:
            raise ValueError("tipo/geometría inválidos")
        if self.estado not in ("harmed", "stable", "unharmed"):
            raise ValueError("estado inválido")

    @property
    def base_identificacion(self) -> int:
        return BASE_ID[(self.tipo, self.geometria)]

    @property
    def kits_que_puntuan(self) -> int:
        return {"harmed": 2, "stable": 1, "unharmed": 0}[self.estado]

    @property
    def valor_maximo(self) -> int:
        """Aportación total con identificación, kits completos, Reliability y Exit."""
        ident = self.base_identificacion + 10 + 10
        kits = {0: 0, 1: 20, 2: 50}[self.kits_que_puntuan]
        return ident + kits


def puntuacion_kits(victima: Victima, kits_desplegados: int) -> tuple[int, int]:
    """Devuelve (base, aportación_a_Reliability) de los kits de una víctima.

    En harmed, un solo kit vale 10 base +10 Reliability; el par vale 30 base
    (no 40) +20 Reliability. En stable el primer kit vale 10 base +10. En
    unharmed, y para un tercer kit, no hay premio publicado.
    """
    n = kits_desplegados
    if victima.estado == "harmed":
        if n <= 0:
            return 0, 0
        if n == 1:
            return 10, 10
        return 30, 20
    if victima.estado == "stable":
        return (10, 10) if n >= 1 else (0, 0)
    return 0, 0


@dataclass
class LibroPuntuacion:
    """Contabilidad de eventos. Cada elemento puntúa una sola vez salvo la azul,
    cuya base puede degradarse por revisitas. Las visitas a azules se registran
    explícitamente para aplicar la regla de 'visitada una sola vez'.
    """
    identificadas: list[str] = field(default_factory=list)
    kits: dict[str, int] = field(default_factory=dict)
    plateadas: set[int] = field(default_factory=set)
    azules_visitas: dict[int, int] = field(default_factory=dict)
    azules_servidas: set[int] = field(default_factory=set)  # espera completada y salida a otra ficha
    resaltos: set[int] = field(default_factory=set)
    rampas: set[int] = field(default_factory=set)
    escaleras: set[int] = field(default_factory=set)
    lop: int = 0
    misidentificaciones: int = 0
    salio: bool = False
    # Metadatos para inspección; no afectan a las fórmulas.
    eventos: list[tuple[float, str, int]] = field(default_factory=list)

    def registrar(self, t: float, evento: str, puntos: int = 0) -> None:
        self.eventos.append((t, evento, puntos))

    def identificar(self, t: float, v: Victima) -> None:
        if v.identificada:
            return
        v.identificada = True
        self.identificadas.append(v.id)
        self.registrar(t, f"identificacion:{v.id}", v.base_identificacion)

    def desplegar(self, t: float, v: Victima, n: int) -> None:
        self.kits[v.id] = min(3, n)
        self.registrar(t, f"kits:{v.id}:{n}", sum(puntuacion_kits(v, n)))

    def visitar_azul(self, t: float, nodo: int) -> None:
        self.azules_visitas[nodo] = self.azules_visitas.get(nodo, 0) + 1
        if self.azules_visitas[nodo] == 1:
            self.registrar(t, f"azul_espera:{nodo}", 0)
        else:
            self.registrar(t, f"azul_revisita:{nodo}", -10)

    def servir_azul(self, t: float, nodo: int) -> None:
        if nodo not in self.azules_servidas:
            self.azules_servidas.add(nodo)
            self.registrar(t, f"azul_servida:{nodo}", 30)

    def visitar_plateada(self, t: float, nodo: int) -> None:
        if nodo not in self.plateadas:
            self.plateadas.add(nodo)
            self.registrar(t, f"plateada:{nodo}", 10)

    def superar_resalto(self, t: float, nodo: int) -> None:
        if nodo not in self.resaltos:
            self.resaltos.add(nodo)
            self.registrar(t, f"resalto:{nodo}", 5)

    def cobrar_rampa(self, t: float, nodo: int) -> None:
        if nodo not in self.rampas:
            self.rampas.add(nodo)
            self.registrar(t, f"rampa:{nodo}", 10)

    def cobrar_escalera(self, t: float, nodo: int) -> None:
        if nodo not in self.escaleras:
            self.escaleras.add(nodo)
            self.registrar(t, f"escalera:{nodo}", 10)

    def registrar_lop(self, t: float) -> None:
        self.lop += 1
        self.registrar(t, "LoP", -15)

    def registrar_misidentificacion(self, t: float) -> None:
        self.misidentificaciones += 1
        self.registrar(t, "misidentification", -5)

    def salir(self, t: float) -> None:
        if not self.salio:
            self.salio = True
            self.registrar(t, "salida", 0)

    @property
    def base_victimas(self) -> int:
        return sum(v.b for v in self._victimas_por_id.values() if v.identificada)

    # Se inyecta el catálogo de víctimas para poder contabilizar kits.
    _victimas_por_id: dict[str, Victima] = field(default_factory=dict, repr=False)

    def registrar_victima(self, v: Victima) -> None:
        self._victimas_por_id[v.id] = v

    @property
    def base_identificacion(self) -> int:
        return sum(v.base_identificacion for v in self._victimas_por_id.values() if v.identificada)

    @property
    def base_kits(self) -> int:
        return sum(puntuacion_kits(v, self.kits.get(v.id, 0))[0]
                   for v in self._victimas_por_id.values() if v.identificada)

    @property
    def base_azules(self) -> int:
        total = 0
        for nodo in self.azules_servidas:
            # La base se cobra sólo cuando la visita quedó completa: espera de
            # 5 s y llegada posterior a otra ficha. Cada revisita resta 10.
            visitas = self.azules_visitas.get(nodo, 0)
            total += max(0, 30 - 10 * max(0, visitas - 1))
        return total

    @property
    def base(self) -> int:
        return (self.base_identificacion + self.base_kits + self.base_azules
                + 10 * len(self.plateadas) + 5 * len(self.resaltos)
                + 10 * len(self.rampas) + 10 * len(self.escaleras))

    @property
    def reliability_bruta(self) -> int:
        identificadas = len(self.identificadas)
        rel_kits = sum(puntuacion_kits(v, self.kits.get(v.id, 0))[1] for v in self._victimas_por_id.values())
        azules_una_vez = sum(1 for nodo in self.azules_servidas if self.azules_visitas.get(nodo, 0) == 1)
        return 10 * (identificadas + rel_kits // 10 + azules_una_vez)

    @property
    def reliability(self) -> int:
        return max(0, self.reliability_bruta - 15 * self.lop)

    @property
    def exit_bonus(self) -> int:
        if not self.salio:
            return 0
        victimas = 10 * len(self.identificadas)
        azules = 10 * sum(1 for nodo in self.azules_servidas if self.azules_visitas.get(nodo, 0) == 1)
        return victimas + azules + 5 * len(self.rampas) + 5 * len(self.escaleras)

    @property
    def penalizacion_directa(self) -> int:
        return 5 * self.misidentificaciones

    @property
    def total(self) -> int:
        return max(0, self.base + self.reliability + self.exit_bonus - self.penalizacion_directa)
