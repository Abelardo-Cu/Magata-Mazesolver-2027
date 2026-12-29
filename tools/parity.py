#!/usr/bin/env python3
"""Paridad reproducible: oráculo normativo Python O vs. kernel ARES C++17.

Cada snapshot contiene únicamente el libro observado por el agente O y las
fronteras que ve desde celdas visitadas. Las celdas interiores no observadas se
envían como Unknown; el kernel no recibe el mapa oculto ni el estado del juez.
Se comparan política, candidato, costos, salvaguarda, valor esperado, salida y
el resultado contable de cada episodio.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
ORACLE = ROOT / "oracle" / "referencia" / "puntuacion_maxima"
sys.path.insert(0, str(ORACLE))
import modelo_puntuacion as mp  # noqa: E402
import politicas_normativas as pn  # noqa: E402
import simulador_normativo as sn  # noqa: E402

TILE_ID = {"lisa": 1, "azul": 3, "plateada": 4, "negra": 5, "resalto": 7}
POLICY_ID = {"frontier": "frontera_cercana", "density": "densidad_adaptativa", "ares": "ares", "adaptive": "ares_adaptativo"}
DX, DY = (0, 1, 0, -1), (-1, 0, 1, 0)


def variants():
    return [
        ("frontier", {}, pn.FronteraCercanaN),
        ("density", {}, pn.DensidadNormativa),
        ("density", dict(strength=1.0, mu_prior=48.0, p_prior=0.25, kits_prior=0.30), pn.DensidadNormativa),
        ("ares", {}, pn.AgenteARESNormativo),
        ("ares", dict(lambda_=0.0), pn.AgenteARESNormativo),
        ("ares", dict(lambda_=25.0), pn.AgenteARESNormativo),
        ("ares", dict(risk=0.0), pn.AgenteARESNormativo),
        ("ares", dict(risk=2.5, victim_bonus=12.0), pn.AgenteARESNormativo),
        ("ares", dict(strength=1.0, mu_prior=50.0, p_prior=0.25, kits_prior=0.30, lambda_=9.0), pn.AgenteARESNormativo),
        ("adaptive", {}, pn.AgenteARESAdaptativoNormativo),
        ("adaptive", dict(lambda_=0.0, slope=0.0), pn.AgenteARESAdaptativoNormativo),
        ("adaptive", dict(lambda_=40.0, slope=2500.0), pn.AgenteARESAdaptativoNormativo),
        ("adaptive", dict(threshold=0.0, p_prior=0.5, mu_prior=40.0, kits_prior=0.55, strength=1.0), pn.AgenteARESAdaptativoNormativo),
    ]


def make_policy(kind, kw):
    names = {"lambda_": "lam", "strength": "fuerza", "risk": "riesgo", "victim_bonus": "bono_victima",
             "threshold": "umbral", "slope": "pendiente"}
    args = {names.get(k, k): v for k, v in kw.items()}
    return (pn.FronteraCercanaN() if kind == "frontier" else pn.DensidadNormativa(**args) if kind == "density"
            else pn.AgenteARESNormativo(**args) if kind == "ares" else pn.AgenteARESAdaptativoNormativo(**args))


def snapshot(sim, kind, kw, profile, visible_agenda):
    """Estado O sin fuga: libro interno + tipos de fronteras adyacentes visibles."""
    c = sim.c
    n = c.W * c.H
    visited = set(sim.visited_order)
    frontier = set()
    for v in visited:
        if c.fichas[v] == "negra":
            continue
        for d in range(4):
            if not ((c.masks[v] >> d) & 1):
                continue
            x, y = v % c.W + DX[d], v // c.W + DY[d]
            if 0 <= x < c.W and 0 <= y < c.H:
                u = y * c.W + x
                if not sim.visited[u]:
                    frontier.add(u)
    cells = []
    for u in range(n):
        known = u in visited or u in frontier
        if u == c.start:
            tile = 2  # Start es Normal para costes; el tipo distingue el inicio.
        elif known:
            tile = TILE_ID[c.fichas[u]]
        else:
            tile = 0  # Unknown: no se filtra el contenido del mapa oculto.
        cells.append({"kind": tile, "agenda_value": visible_agenda.get(u, 0.0) if u in frontier else 0.0,
                      "open_mask": c.masks[u] if known else 0, "visited": bool(sim.visited[u]),
                      "blue_visits": sim.ledger.azules_visitas.get(u, 0) if sim.visited[u] else 0})
    samples = []
    for u in sim.visited_order:
        # El oráculo contabiliza la celda de inicio como lisa visitada, aunque
        # no sea candidata. El registro del libro debe conservar esa muestra.
        if c.fichas[u] != "lisa":
            continue
        victims = c.victimas.get(u, ())
        samples.append({"observed_value": sum(v.valor_maximo for v in victims), "has_victim": bool(victims),
                        "scoring_kits": sum(v.kits_que_puntuan for v in victims)})
    state = {"width": c.W, "height": c.H, "start": c.start, "position": sim.pos, "cells": cells,
             "visited_order": list(sim.visited_order), "lisa_samples": samples,
             "mission_time": sim.t, "pending_kit_cost": sim.pending_kit_cost}
    config = {"kind": POLICY_ID[kind]}
    for k, v in kw.items():
        config["lambda" if k == "lambda_" else k] = v
    return {"state": state, "profile": profile, "config": config}


def expected_metrics(policy, sim, cand, kind):
    """Índices analíticos de referencia; el oráculo original elige el candidato."""
    est = pn.EstadisticaLisas(sim, *policy.args) if kind != "frontier" else None
    tile = sim.c.fichas[cand.u]
    obs, service = cand.valor_observable, 0.0
    if kind == "frontier":
        return dict(net_value=obs, expected_service=0.0, expected_time=cand.costo_ida, objective=-cand.costo_ida)
    if kind == "density":
        value = est.mu if tile == "lisa" else obs
        service = est.servicio() if tile == "lisa" else 0.0
        net = value - cand.perdida_azul
        return dict(net_value=net, expected_service=service, expected_time=cand.costo_ida + service,
                    objective=net / max(cand.costo_ida + service, 1e-9))
    if kind == "ares":
        value = (est.mu + policy.bono_victima * est.prob) if tile == "lisa" else obs
        service = est.servicio() if tile == "lisa" else 0.0
        net = value - policy.riesgo * cand.perdida_azul
        return dict(net_value=net, expected_service=service, expected_time=cand.costo_ida + service,
                    objective=net - policy.lam * (cand.costo_ida + service))
    alpha = max(0.0, min(50.0, 50.0 - policy.pendiente * max(0.0, est.prob - policy.umbral)))
    value = est.mu if tile == "lisa" else alpha if tile == "azul" else obs
    service = est.servicio() if tile == "lisa" else 0.0
    net = value - cand.perdida_azul
    return dict(net_value=net, expected_service=service, expected_time=cand.costo_ida + service,
                objective=net - policy.lam * (cand.costo_ida + service), adaptive_alpha=alpha)


def exit_expected(sim):
    c = sim.c
    route_found, route, travel = True, [], 0.0
    if sim.pos != c.start:
        dist, parent = sim._dijkstra_desde(sim.pos)
        if dist[c.start] == sn.INF:
            route_found = False
        else:
            route = sim._camino(parent, sim.pos, c.start)
            travel = dist[c.start] + sim.pending_kit_cost
    finish = sim.t + travel + mp.DWELL_S
    return {"route_found": route_found, "within_time": route_found and finish <= sim.limit + 1e-9,
            "travel_time": travel, "finish_time": finish, "route": route}


def close(a, b):
    return math.isclose(a, b, rel_tol=2e-12, abs_tol=1e-9)


def build_cases(suite):
    small = [(7, 7, 1), (7, 7, 2), (7, 9, 17), (9, 9, 31)]
    medium = [(11, 9, 3), (11, 11, 23), (13, 11, 101)]
    large = [(15, 13, 7), (17, 13, 41)]
    if suite == "smoke":
        fields = [(7, 7, 1, "perfecto", "mixto"), (9, 9, 31, "trenzado_50", "senalizacion")]
        cases = [(f, kw, kind, ctor, {"move_time": 1, "kit_time": 1, "time_limit": 480, "max_victims_per_cell": 3})
                 for f in fields for kind, kw, ctor in variants()]
    else:
        fields = [(w, h, seed, fam, scen) for w, h, seed in small for fam in ("perfecto", "trenzado_50", "trenzado_100")
                  for scen in sn.PERFILES]
        fields += [(w, h, seed, fam, scen) for w, h, seed in medium for fam in ("perfecto", "trenzado_100")
                   for scen in sn.PERFILES]
        fields += [(w, h, seed, fam, scen) for w, h, seed in large for fam in ("perfecto", "trenzado_50", "trenzado_100")
                   for scen in sn.PERFILES]
        cases = []
        for w, h, seed, fam, scen in fields:
            profile = {"move_time": 1, "kit_time": 1, "time_limit": 480, "max_victims_per_cell": 3}
            for kind, kw, ctor in variants():
                cases.append(((w, h, seed, fam, scen), kw, kind, ctor, profile))
            for kind, kw, ctor in (variants()[0], variants()[3], variants()[9]):
                for alternative in ({"move_time": 0.65, "kit_time": 1.7, "time_limit": 75, "max_victims_per_cell": 3},
                                    {"move_time": 1.25, "kit_time": 3.0, "time_limit": 18, "max_victims_per_cell": 3},
                                    {"move_time": 1.0, "kit_time": 1.0, "time_limit": 480, "max_victims_per_cell": 2}):
                    cases.append(((w, h, seed, fam, scen), kw, kind, ctor, alternative))
    return cases


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--suite", choices=("smoke", "full"), default="smoke")
    ap.add_argument("--exe", type=Path, default=ROOT / "build" / "ares_host.exe")
    ap.add_argument("--output", type=Path)
    ap.add_argument("--save-inputs", type=Path, help="Guarda los snapshots centinela de esta ejecución.")
    args = ap.parse_args()
    if not args.exe.exists():
        ap.error("falta el ejecutable nativo; constrúyelo con tools/build_host.ps1")
    cases = build_cases(args.suite)
    cache, generated, requests, claims = {}, [], [], []
    t0 = time.perf_counter()
    for case_index, (key, kw, kind, ctor, profile) in enumerate(cases):
        w, h, seed, fam, scen = key
        if key not in cache:
            cache[key] = sn.generar_campo_normativo(w, h, seed, fam, scen)
        cam = cache[key]
        cam.max_victimas_por_celda = profile["max_victims_per_cell"]
        sim = sn.SimuladorNormativo(cam, move_time=profile["move_time"], kit_time=profile["kit_time"], time_limit=profile["time_limit"])
        policy = make_policy(kind, kw)
        original = policy.elegir
        indices = []
        def captured():
            cand = original()
            rid = str(len(requests))
            agenda = {c.u: c.valor_observable for c in sim.candidatos()}
            snap = snapshot(sim, kind, kw, profile, agenda)
            n_feasible = sum(c.factible for c in sim.candidatos())
            if cand is not None and not cand.factible:
                raise AssertionError("el oráculo devolvió un candidato no factible")
            exp = expected_metrics(policy, sim, cand, kind) if cand is not None else None
            requests.append({"id": rid, **snap})
            claims.append({"id": rid, "case": case_index, "kind": kind, "kw": kw, "candidate": cand,
                           "metrics": exp, "count": n_feasible, "exit": exit_expected(sim)})
            indices.append(rid)
            return cand
        policy.elegir = captured
        result = sim.ejecutar(policy)
        generated.append({"case": case_index, "field": key, "result": result, "decision_ids": indices})
    t1 = time.perf_counter()
    payload = "\n".join(json.dumps(r, ensure_ascii=False, separators=(",", ":"), allow_nan=False) for r in requests) + "\n"
    if args.save_inputs:
        args.save_inputs.parent.mkdir(parents=True, exist_ok=True)
        args.save_inputs.write_text(payload, encoding="utf-8")
    run = subprocess.run([str(args.exe)], input=payload, encoding="utf-8", capture_output=True, timeout=180)
    t2 = time.perf_counter()
    if run.returncode != 0:
        print(run.stderr[:4000], file=sys.stderr)
        raise SystemExit(f"ares_host salió con {run.returncode}")
    rows = {}
    for line in run.stdout.splitlines():
        if line.strip():
            row = json.loads(line)
            rows[row["id"]] = row
    failures, max_abs = [], 0.0
    for claim in claims:
        rid, kind, kw, cand, exp, exit_exp = (claim[k] for k in ("id", "kind", "kw", "candidate", "metrics", "exit"))
        row = rows.get(rid)
        if row is None:
            failures.append({"id": rid, "errors": ["missing output"]}); continue
        dec, errors = row["decision"], []
        if row.get("id") != rid or dec.get("policy") != POLICY_ID[kind]: errors.append("identity/policy")
        if dec.get("feasible_candidates") != claim["count"]: errors.append("feasible_candidates")
        if cand is None:
            if dec.get("found"): errors.append("unexpected selection")
        else:
            sel = dec.get("selected")
            if sel is None or not dec.get("found"):
                errors.append("missing selection")
            else:
                for out_key, oracle_key in [("u", "u"), ("via", "via"), ("path", "camino"), ("steps", "pasos"),
                                            ("travel_cost", "costo_ida"), ("return_cost", "retorno_costo"),
                                            ("worst_extra_service", "t_servicio_peor"), ("observable_value", "valor_observable"),
                                            ("blue_loss", "perdida_azul")]:
                    if sel[out_key] != getattr(cand, oracle_key): errors.append("selected." + out_key)
                if sel.get("expected_extra_service") != 0.0: errors.append("selected.expected_extra_service")
                for k, v in exp.items():
                    if not close(dec[k], v): errors.append(k)
                    else: max_abs = max(max_abs, abs(dec[k] - v))
        ex = row["exit"]
        if ex["route_found"] != exit_exp["route_found"] or ex["route"] != exit_exp["route"]: errors.append("exit.route")
        for k in ("travel_time", "finish_time"):
            if not close(ex[k], exit_exp[k]): errors.append("exit." + k)
            else: max_abs = max(max_abs, abs(ex[k] - exit_exp[k]))
        if ex["within_time"] != exit_exp["within_time"]: errors.append("exit.within_time")
        if errors:
            failures.append({"id": rid, "case": claim["case"], "kind": kind, "kw": kw, "errors": sorted(set(errors)),
                             "got": {k: dec.get(k) for k in ("net_value", "expected_service", "objective", "adaptive_alpha")},
                             "expected": exp})
    t3 = time.perf_counter()
    def digest(rel):
        return hashlib.sha256((ROOT / rel).read_bytes()).hexdigest()
    summary = {
        "schema": "magata-ares-parity/1", "suite": args.suite, "episodes": len(cases), "fields": len(cache),
        "variants": {p: sum(1 for c in cases if c[2] == p) for p in POLICY_ID},
        "policy_calls": len(claims), "selected": sum(c["candidate"] is not None for c in claims),
        "no_candidate_calls": sum(c["candidate"] is None for c in claims), "exit_plans_checked": len(claims),
        "max_abs_numeric_error": max_abs, "oracle_seconds": round(t1 - t0, 3), "host_seconds": round(t2 - t1, 3),
        "comparison_seconds": round(t3 - t2, 3),
        "hashes": {"firmware/include/ares/kernel.hpp": digest("firmware/include/ares/kernel.hpp"),
                   "firmware/src/kernel.cpp": digest("firmware/src/kernel.cpp"), "host/main.cpp": digest("host/main.cpp"),
                   "oracle/referencia/puntuacion_maxima/politicas_normativas.py": digest("oracle/referencia/puntuacion_maxima/politicas_normativas.py"),
                   "oracle/referencia/puntuacion_maxima/simulador_normativo.py": digest("oracle/referencia/puntuacion_maxima/simulador_normativo.py"),
                   "oracle/referencia/puntuacion_maxima/modelo_puntuacion.py": digest("oracle/referencia/puntuacion_maxima/modelo_puntuacion.py"),
                   "oracle/referencia/simulaciones/explorador_laberintos.py": digest("oracle/referencia/simulaciones/explorador_laberintos.py")},
        "host_executable_sha256": digest(args.exe.relative_to(ROOT)) if args.exe.is_relative_to(ROOT) else hashlib.sha256(args.exe.read_bytes()).hexdigest(),
        "total_failures": len(failures), "failures_sample": failures[:20],
    }
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False))
    raise SystemExit(0 if not failures else 1)


if __name__ == "__main__":
    main()
