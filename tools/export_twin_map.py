"""Exporta un campo normativo a la geometría de práctica de Rescue Maze Digital Twin.

El mapa exportado sirve para una prueba de integración en el gemelo. El gemelo
no usa este archivo para planificar: la política recibe únicamente su grafo
observado. No se exportan víctimas ni se afirma equivalencia de puntuación entre
los dos bancos.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "oracle/referencia/puntuacion_maxima"))
import simulador_normativo as sn  # noqa: E402

SIDES = ("N", "E", "S", "W")
KINDS = {"lisa": "normal", "azul": "blue", "plateada": "silver", "negra": "black"}


def exportar(width: int, height: int, seed: int, family: str, scenario: str) -> dict:
    field = sn.generar_campo_normativo(width, height, seed, family, scenario)
    cells = []
    for v in range(width * height):
        tile = field.fichas[v]
        cell = {"kind": "start" if v == field.start else KINDS.get(tile, "normal")}
        cell["walls"] = [side for bit, side in enumerate(SIDES) if not ((field.masks[v] >> bit) & 1)]
        if tile == "resalto":
            cell["bump"] = {"height": 0.01, "orientation": "NS"}
        cells.append(cell)
    return {
        "schema": "rescue-maze-digital-twin/map@1",
        "id": f"ares-integracion-{width}x{height}-s{seed}",
        "name": f"Campo ARES de integración · {width}×{height}",
        "description": (
            "Mapa de práctica importado del generador normativo para una prueba de co-simulación. "
            "No incluye víctimas ni pretende reproducir el puntaje del banco Python. "
            "Los resaltos se orientan NS en esta exportación geométrica."
        ),
        "source": (
            "Exportación de práctica desde oracle/referencia/puntuacion_maxima/simulador_normativo.py "
            f"(familia={family}, escenario={scenario}, semilla={seed}); no es mapa oficial ni incluye víctimas."
        ),
        "tile": {"width": 0.3, "height": 0.3},
        "start": {"cell": [field.start % width, field.start // width], "headingDeg": 0},
        "cells": [cells[y * width : (y + 1) * width] for y in range(height)],
        "victims": [],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--width", type=int, default=7)
    parser.add_argument("--height", type=int, default=7)
    parser.add_argument("--seed", type=int, default=2027)
    parser.add_argument("--family", default="perfecto")
    parser.add_argument("--scenario", default="mixto")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    document = exportar(args.width, args.height, args.seed, args.family, args.scenario)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(document, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{args.output}: {args.width}×{args.height}, {sum(len(r) for r in document['cells'])} celdas")


if __name__ == "__main__":
    main()
