"""Pruebas de contabilidad y reglas del banco normativo Rescue Maze 2027.

Ejecutar: python -m unittest investigacion/puntuacion_maxima/test_normativa_v2.py
(desde la raíz del workspace con el directorio en sys.path), o directamente
``python investigacion/puntuacion_maxima/test_normativa_v2.py``.
"""
from __future__ import annotations

import random
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from modelo_puntuacion import (  # noqa: E402
    BASE_ID, DWELL_S, LibroPuntuacion, Victima, clasificar_cognitiva,
    puntuacion_kits,
)
from simulador_normativo import (  # noqa: E402
    CampoNormativo, SimuladorNormativo, clasificar_topologia,
    generar_campo_normativo, seguidor_de_pared,
)
from politicas_normativas import (  # noqa: E402
    AgenteARESAdaptativoNormativo, AgenteARESNormativo, POLITICAS_N,
)


def victima(tipo="sonriente", geom="lineal", estado="stable", i=0, nodo=1):
    return Victima(f"v{i}", nodo, tipo, geom, estado)


class PruebasTablaOficial(unittest.TestCase):
    def test_tabla_identificacion(self):
        self.assertEqual(BASE_ID[("sonriente", "lineal")], 5)
        self.assertEqual(BASE_ID[("sonriente", "flotante")], 15)
        self.assertEqual(BASE_ID[("cognitiva", "lineal")], 10)
        self.assertEqual(BASE_ID[("cognitiva", "flotante")], 30)

    def test_anillos(self):
        self.assertEqual(clasificar_cognitiva([1, 1, 0, 0, 0]), "harmed")
        self.assertEqual(clasificar_cognitiva([2, -2, 1, 0, 0]), "stable")
        self.assertEqual(clasificar_cognitiva([2, -2, 0, 0, 0]), "unharmed")
        self.assertIsNone(clasificar_cognitiva([2, 2, 2, 2, 2]))
        with self.assertRaises(ValueError):
            clasificar_cognitiva([1, 1])

    def test_kits_maximos(self):
        for estado in ("harmed", "stable", "unharmed"):
            v = victima(estado=estado)
            if estado == "harmed":
                self.assertEqual([puntuacion_kits(v, n) for n in range(4)],
                                 [(0, 0), (10, 10), (30, 20), (30, 20)])
                self.assertEqual(v.kits_que_puntuan, 2)
            elif estado == "stable":
                self.assertEqual([puntuacion_kits(v, n) for n in range(4)],
                                 [(0, 0), (10, 10), (10, 10), (10, 10)])
                self.assertEqual(v.kits_que_puntuan, 1)
            else:
                self.assertEqual([puntuacion_kits(v, n) for n in range(4)],
                                 [(0, 0)] * 4)
                self.assertEqual(v.kits_que_puntuan, 0)

    def test_valor_maximo_incluye_fiabilidad_y_salida(self):
        # harmed lineal sonriente: id5 + kits30 base + Rel id10+kits20 + Exit id10.
        self.assertEqual(victima(estado="harmed").valor_maximo, 5 + 30 + 30 + 10)
        self.assertEqual(victima(estado="stable").valor_maximo, 5 + 10 + 20 + 10)
        self.assertEqual(victima(estado="unharmed").valor_maximo, 5 + 0 + 10 + 10)

    def test_libro_identified_kits_exit(self):
        vs = [victima("cognitiva", "lineal", "harmed", 0),
              victima("sonriente", "lineal", "stable", 1),
              victima("sonriente", "flotante", "unharmed", 2)]
        L = LibroPuntuacion()
        for v in vs:
            L.registrar_victima(v)
            L.identificar(0, v)
        for v, k in zip(vs, (2, 1, 0)):
            v.identificada = True
            L.desplegar(0, v, k)
        self.assertEqual(L.base, 10 + 30 + 5 + 10 + 15)
        self.assertEqual(L.reliability, 10 * (3 + 3))  # V=3, K=2+1+0=3
        self.assertFalse(L.salio)
        self.assertEqual(L.exit_bonus, 0)
        L.salir(10)
        self.assertEqual(L.exit_bonus, 10 * 3)
        self.assertEqual(L.total, L.base + L.reliability + L.exit_bonus)

    def test_lop_solo_reliability_y_suelo(self):
        L = LibroPuntuacion()
        v = victima("cognitiva", "flotante", "harmed", 0)
        L.registrar_victima(v)
        L.identificar(0, v)
        L.desplegar(1, v, 2)
        L.registrar_lop(2)
        self.assertEqual(L.base, 30 + 30)
        self.assertEqual(L.reliability, 10 + 20 - 15)
        for _ in range(20):
            L.registrar_lop(3)
        self.assertEqual(L.reliability, 0)
        self.assertEqual(L.total, L.base)

    def test_misid_directo_y_suelo_cero(self):
        L = LibroPuntuacion()
        L.registrar_misidentificacion(0)
        self.assertEqual(L.total, 0)
        L.visitar_plateada(0, 1)
        L.registrar_misidentificacion(1)
        # 10 base - 10 penalización directa = 0, no negativo.
        self.assertEqual(L.total, 0)

    def test_rampas_escaleras_base_y_salida(self):
        L = LibroPuntuacion()
        L.cobrar_rampa(0, 1)
        L.cobrar_escalera(0, 2)
        L.cobrar_rampa(0, 1)  # cada elemento puntúa una vez
        self.assertEqual(L.base, 20)
        self.assertEqual(L.reliability, 0)
        L.salir(1)
        self.assertEqual(L.exit_bonus, 10)
        self.assertEqual(L.total, 30)

    def test_resalto_solo_suma_base_cinco(self):
        # PDF oficial §6.7.2.4 y §6.8.2: el resalto aporta 5 base; no es
        # rampa/escalera ni multiplica Reliability o Exit.
        L = LibroPuntuacion()
        L.superar_resalto(0, 1)
        L.superar_resalto(0, 1)  # una sola vez por resalto
        L.superar_resalto(0, 2)
        L.salir(1)
        self.assertEqual(L.base, 10)
        self.assertEqual(L.reliability, 0)
        self.assertEqual(L.exit_bonus, 0)
        self.assertEqual(L.total, 10)

    def test_azules_degradacion_sucesiva_y_bonos(self):
        L = LibroPuntuacion()
        for i in range(1, 7):
            L.visitar_azul(7, i)
            L.servir_azul(8 + i, i)
        self.assertEqual(L.base_azules, 6 * 30)
        self.assertEqual(len(L.azules_servidas), 6)
        self.assertEqual(L.reliability, 6 * 10)
        L.salir(9)
        self.assertEqual(L.exit_bonus, 6 * 10)
        # Una azul ya puntuada se revisita tres veces: 30→20→10→0.
        for _ in range(3):
            L.visitar_azul(10, 1)
            L.servir_azul(11, 1)
        self.assertEqual(L.base_azules, 5 * 30 + 0)
        self.assertEqual(L.reliability, 5 * 10)
        self.assertEqual(L.exit_bonus, 5 * 10)
        # Una segunda pasada por la misma no vuelve a restar.
        self.assertEqual(L.base_azules, 150)


class PruebasMotor(unittest.TestCase):
    def test_campo_bien_formado(self):
        for fam in ("perfecto", "trenzado_50", "trenzado_100"):
            for seed in (1, 7, 101):
                c = generar_campo_normativo(15, 15, seed, fam, "mixto")
                self.assertEqual(len(c.masks), 225)
                self.assertFalse(c.fichas[0] in {"negra", "azul"})
                self.assertTrue(all(x.nodo in c.alcanzables for vs in c.victimas.values() for x in vs))
                self.assertEqual(len(c.lineales) + len(c.flotantes), len(c.alcanzables))
                for v in range(225):
                    for d in range(4):
                        if (c.masks[v] >> d) & 1:
                            u = v + (-15, 1, 15, -1)[d]
                            self.assertTrue((c.masks[u] >> ((d + 2) % 4)) & 1)

    def test_seguidor_en_corredor_simple_vuelve(self):
        # Rejilla 1×3: A—B—C. El seguidor debe recorrer las tres y volver a A.
        masks = [2, 10, 8]  # A este, B oeste+este, C oeste
        for h in range(4):
            for mano in ("derecha", "izquierda"):
                ok, celdas = seguidor_de_pared(masks, 3, 1, 0, h, mano)
                self.assertTrue(ok)
                self.assertEqual(celdas, frozenset({0, 1, 2}))

    def test_puntuacion_identificada_en_sitio_no_es_misid(self):
        # Campo 1×2: inicio liso 0, lisa 1. Una sonriente estable en 1.
        c = CampoNormativo(2, 1, [2, 8], 0, 1, "perfecto", "mixto",
                           ["lisa", "lisa"], {1: [victima(estado="stable", nodo=1)]})
        c.lineales = c.alcanzables = frozenset({0, 1})
        s = SimuladorNormativo(c, move_time=1, kit_time=1, time_limit=50)

        class Ir:
            nombre = "ir"
            def al_inicio(self): pass
            def elegir(self): return next((x for x in self.sim.candidatos() if x.factible), None)
        r = s.ejecutar(Ir())
        # id5 + kit base10 + Rel(id10+kit10) + Exit(id10) = 45.
        self.assertEqual(r["score"], 45)
        self.assertEqual(r["misid"], 0)
        self.assertEqual(r["kits_deployed"], 1)
        self.assertTrue(r["exited"])

    def test_azul_espera_cinco_y_puntua_al_salir(self):
        c = CampoNormativo(4, 1, [2, 10, 10, 8], 0, 1, "circular", "mixto",
                           ["lisa", "azul", "lisa", "plateada"])
        c.alcanzables = frozenset(range(4)); c.lineales = c.alcanzables
        s = SimuladorNormativo(c, move_time=1, kit_time=1, time_limit=100)
        self.assertTrue(s._mover(1))
        self.assertEqual(s.t, 1 + DWELL_S)
        self.assertEqual(s.pending_blue, 1)
        self.assertEqual(s.ledger.base_azules, 0)
        self.assertTrue(s._mover(2))
        self.assertEqual(s.t, 1 + DWELL_S + 1)
        self.assertEqual(s.ledger.base_azules, 30)
        self.assertEqual(s.ledger.reliability, 10)
        self.assertTrue(s._mover(1))   # revisita: cinco segundos más
        self.assertEqual(s.t, 1 + DWELL_S + 1 + 1 + DWELL_S)
        self.assertTrue(s._mover(2))
        self.assertEqual(s.ledger.base_azules, 20)
        self.assertEqual(s.ledger.reliability, 0)
        self.assertTrue(s._mover(1))
        self.assertTrue(s._mover(2))
        self.assertTrue(s._mover(1))
        self.assertTrue(s._mover(2))
        self.assertEqual(s.ledger.base_azules, 0)

    def test_plateada_revisitada_es_checkpoint(self):
        # 0 lisa — 1 plateada — 2 plateada — 3 lisa.
        c = CampoNormativo(4, 1, [2, 10, 10, 8], 0, 1, "circular", "mixto",
                           ["lisa", "plateada", "plateada", "lisa"])
        c.alcanzables = frozenset(range(4)); c.lineales = c.alcanzables
        s = SimuladorNormativo(c, time_limit=50)
        for u in (1, 2, 1):
            self.assertTrue(s._mover(u))
        self.assertEqual(s.last_checkpoint, 1)
        self.assertEqual(len(s.ledger.plateadas), 2)
        self.assertEqual(s.ledger.base, 20)

    def test_resalto_puntua_en_siguiente_sin_resalto(self):
        c = CampoNormativo(4, 1, [2, 10, 10, 8], 0, 1, "circular", "mixto",
                           ["lisa", "resalto", "lisa", "resalto"])
        c.alcanzables = frozenset(range(4)); c.lineales = c.alcanzables
        s = SimuladorNormativo(c, time_limit=50)
        self.assertTrue(s._mover(1))               # resalto: aún no puntúa
        self.assertIsNotNone(s.pending_bump)
        self.assertTrue(s._mover(2))               # lisa: puntúa el 1
        self.assertEqual(s.ledger.base, 5)
        self.assertTrue(s._mover(3))               # otro resalto: pendiente 3
        self.assertTrue(s._mover(2))               # sin resalto: puntúa el 3
        self.assertEqual(s.ledger.base, 10)
        self.assertEqual(len(s.ledger.resaltos), 2)

    def test_peor_caso_tres_harmed(self):
        vs = [victima("cognitiva", "flotante", "harmed", i, 1) for i in range(3)]
        c = CampoNormativo(2, 1, [2, 8], 0, 1, "perfecto", "mixto",
                           ["lisa", "lisa"], {1: vs})
        c.alcanzables = frozenset({0, 1}); c.lineales = frozenset({0}); c.flotantes = frozenset({1})
        s = SimuladorNormativo(c, move_time=1, kit_time=1, time_limit=480)
        cand = s.candidatos()[0]
        # viaje1 + identificación5 + 6 kits + retorno1 + exit5 = 18 s.
        self.assertEqual(cand.costo_ida, 1)
        self.assertEqual(cand.t_servicio_peor, 5 + 2 * 3)
        self.assertEqual(cand.retorno_costo, 1)
        self.assertTrue(cand.factible)
        r = SimuladorNormativo(c).ejecutar(type("P", (), {
            "nombre": "p", "al_inicio": lambda self: None,
            "elegir": lambda self: next((x for x in self.sim.candidatos() if x.factible), None)})())
        self.assertEqual(r["time"], 18.0)
        self.assertEqual(r["victims_identified"], 3)
        self.assertEqual(r["kits_deployed"], 6)
        self.assertEqual(r["base"], 3 * 30 + 3 * 30)
        self.assertEqual(r["reliability"], 30 + 60)
        self.assertEqual(r["exit_bonus"], 30)
        self.assertEqual(r["score"], 180 + 90 + 30)

    def test_ares_adaptativo_registrado_y_alpha_acotado(self):
        self.assertIs(POLITICAS_N["ares_adaptativo"], AgenteARESAdaptativoNormativo)
        agente = AgenteARESAdaptativoNormativo()
        self.assertEqual((agente.lam, agente.args), (16.0, (4.0, 15.0, 0.10, 0.11)))
        self.assertEqual(agente.nombre, "ares_adaptativo")
        c = generar_campo_normativo(15, 15, 1, "trenzado_100", "mixto")
        r = SimuladorNormativo(c).ejecutar(agente)
        self.assertTrue(0.0 <= agente.ultimo_alpha <= 50.0)
        self.assertTrue(r["exited"])
        self.assertEqual(r["score"], r["base"] + r["reliability"] + r["exit_bonus"])
        self.assertEqual(r["policy"], "ares_adaptativo")

    def test_ares_fijo_nombre_y_puntuacion_contable(self):
        agente = AgenteARESNormativo(lam=16)
        c = generar_campo_normativo(15, 15, 1, "trenzado_50", "rescate_intensivo")
        r = SimuladorNormativo(c).ejecutar(agente)
        self.assertTrue(r["exited"])
        self.assertEqual(r["score"], r["base"] + r["reliability"] + r["exit_bonus"])
        self.assertEqual(r["policy"], "ares_l16")


if __name__ == "__main__":
    unittest.main(verbosity=2)
