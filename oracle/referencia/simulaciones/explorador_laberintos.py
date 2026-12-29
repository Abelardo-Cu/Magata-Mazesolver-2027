"""Simulador reproducible de exploracion de laberintos reticulares.

Modelo:
- Rejilla W x H de celdas; cada celda tiene hasta 4 puertas (N,E,S,W).
- El agente conoce su posicion relativa (brujula/odometria perfecta) y, al
  visitar una celda, percibe sus cuatro paredes. No ve celdas no visitadas.
- Cada movimiento a una celda adyacente abierta cuesta 1 paso.
- El objetivo puede ser cualquier celda; se registra el primer instante de
  visita de cada una. La meta uniforme esperada es el promedio de esos tiempos
  y el peor caso (meta adversaria) es el maximo = tiempo de cobertura.

Solo se usa la biblioteca estandar de Python.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass
import random
from typing import Optional

# Direcciones: 0=N, 1=E, 2=S, 3=W.  Opuesta = (d+2)%4.
DX = (0, 1, 0, -1)
DY = (-1, 0, 1, 0)
DIR_NAMES = ("N", "E", "S", "W")


@dataclass
class Maze:
    W: int
    H: int
    masks: list[int]          # mascara de puertas abiertas por celda
    start: int = 0
    family: str = "perfecto"
    maze_id: int = 0

    @property
    def N(self) -> int:
        return self.W * self.H

    def adjacency(self) -> list[tuple[int, ...]]:
        return [neighbors_of(self, v) for v in range(self.N)]


def neighbor(v: int, d: int, W: int) -> int:
    """Vecino en direccion d asumiendo que la puerta existe."""
    if d == 0:
        return v - W
    if d == 1:
        return v + 1
    if d == 2:
        return v + W
    return v - 1


def neighbors_of(m: Maze, v: int) -> tuple[int, ...]:
    mask = m.masks[v]
    W = m.W
    out = []
    # El orden del bucle importa solo como desempate de recorrido, no para el azar.
    for d in range(4):
        if (mask >> d) & 1:
            out.append(neighbor(v, d, W))
    return tuple(out)


def generate_perfect(W: int, H: int, rng: random.Random, family: str = "perfecto", maze_id: int = 0) -> Maze:
    """Laberinto perfecto (arbol de expansion) por backtracking aleatorio."""
    N = W * H
    masks = [0] * N
    seen = [False] * N
    seen[0] = True
    stack = [0]
    while stack:
        v = stack[-1]
        x, y = v % W, v // W
        cand = []
        for d in range(4):
            nx, ny = x + DX[d], y + DY[d]
            if 0 <= nx < W and 0 <= ny < H:
                u = ny * W + nx
                if not seen[u]:
                    cand.append((d, u))
        if not cand:
            stack.pop()
            continue
        d, u = rng.choice(cand)
        masks[v] |= 1 << d
        masks[u] |= 1 << ((d + 2) % 4)
        seen[u] = True
        stack.append(u)
    return Maze(W, H, masks, 0, family, maze_id)


def braid(m: Maze, p: float, rng: random.Random) -> Maze:
    """Abre paredes en callejones sin salida con probabilidad p.

    p=0 no cambia nada; p=1 elimina todos los callejones sin salida
    (laberinto totalmente trenzado). Abre una pared al azar entre las que dan
    al exterior de la celda; las paredes solo se quitan, nunca se anaden.
    """
    if p <= 0:
        return m
    W, H = m.W, m.H
    masks = list(m.masks)
    dead = [v for v in range(m.N) if masks[v].bit_count() == 1]
    rng.shuffle(dead)
    for v in dead:
        if masks[v].bit_count() != 1 or rng.random() > p:
            continue
        x, y = v % W, v // W
        walls = []
        for d in range(4):
            if (masks[v] >> d) & 1:
                continue
            nx, ny = x + DX[d], y + DY[d]
            if 0 <= nx < W and 0 <= ny < H:
                walls.append((d, ny * W + nx))
        if not walls:
            continue
        d, u = rng.choice(walls)
        masks[v] |= 1 << d
        masks[u] |= 1 << ((d + 2) % 4)
    return Maze(W, H, masks, m.start, m.family, m.maze_id)


def _summary(first: list[int], N: int, T: int, steps: int, complete: bool, **extra) -> dict:
    visited = [t for t in first if t >= 0]
    cov = len(visited) / N
    d = {
        "steps": steps,
        "visited": len(visited),
        "coverage": cov,
        "complete": bool(complete),
        "cover_steps": max(visited) if complete else None,
        "mean_hit_time": (sum(visited) / len(visited)) if visited else None,
        # Si la meta no fue visitada se castiga con el limite T (cota inferior
        # del costo real); solo se usa para resumenes de metas uniformes.
        "mean_hit_censored": (sum(t if t >= 0 else T for t in first) / N),
        "worst_visited": max(visited) if visited else None,
    }
    d.update(extra)
    return d


def run_wall_follower(m: Maze, hand: str = "right") -> dict:
    """Regla de la mano derecha (o izquierda): memoria constante, rumbo conocido.

    El estado interno es (celda_actual, rumbo). El simulador detecta un estado
    repetido para declarar ciclo; el robot real no necesita almacenar ese historial.
    """
    masks, W, N = m.masks, m.W, m.N
    first = [-1] * N
    v = m.start
    first[v] = 0
    seen = 1
    h = 1  # rumbo inicial: Este
    steps = 0
    complete = (seen == N)
    states = set()
    while not complete:
        state = (v, h)
        if state in states:
            break
        states.add(state)
        if hand == "right":
            order = ((h + 1) % 4, h, (h - 1) % 4, (h + 2) % 4)
        else:
            order = ((h - 1) % 4, h, (h + 1) % 4, (h + 2) % 4)
        for d in order:
            if (masks[v] >> d) & 1:
                v = neighbor(v, d, W)
                h = d
                steps += 1
                if first[v] < 0:
                    first[v] = steps
                    seen += 1
                break
        if seen == N:
            complete = True
            break
    return _summary(first, N, steps, steps, complete, hand=hand, states_explored=len(states))


def run_dfs(m: Maze, mode: str = "fixed", start_heading: int = 1, visit_mask: bool = False) -> dict:
    """DFS iterativo con mapa de padres (O(n) bits). Modos de orden de puertos.

    mode='fixed': orden global N,E,S,W.
    mode='straight': recto, derecha, izquierda, atras (relativo al rumbo).
    mode='straight_left': recto, izquierda, derecha, atras.
    mode='reverse': W,S,E,N.
    """
    masks, W, N = m.masks, m.W, m.N
    parent = [-2] * N           # -2 no visitado, -1 raiz
    par_dir = [-1] * N          # direccion usada para entrar desde el padre
    tried = [0] * N             # puertas ya examinadas (4 bits/celda)
    start = m.start
    parent[start] = -1
    first = [-1] * N
    first[start] = 0
    seen = 1
    steps = 0
    v = start
    h = start_heading
    depth = 0
    max_depth = 0
    cover_steps = 0 if N == 1 else None
    while True:
        if mode == "fixed":
            order = (0, 1, 2, 3)
        elif mode == "reverse":
            order = (3, 2, 1, 0)
        elif mode == "straight":
            order = (h, (h + 1) % 4, (h - 1) % 4, (h + 2) % 4)
        elif mode == "straight_left":
            order = (h, (h - 1) % 4, (h + 1) % 4, (h + 2) % 4)
        else:
            raise ValueError(mode)
        moved = False
        for d in order:
            bit = 1 << d
            if ((masks[v] >> d) & 1) and not (tried[v] & bit):
                tried[v] |= bit
                u = neighbor(v, d, W)
                if parent[u] == -2:
                    parent[u] = v
                    par_dir[u] = d
                    v = u
                    h = d
                    depth += 1
                    if depth > max_depth:
                        max_depth = depth
                    steps += 1
                    first[v] = steps
                    seen += 1
                    if cover_steps is None and seen == N:
                        cover_steps = steps
                    moved = True
                    break
        if moved:
            if seen == N:
                break
            continue
        if v == start:
            break
        # Retroceso por el camino del arbol DFS.
        h = (par_dir[v] + 2) % 4
        v = parent[v]
        depth -= 1
        steps += 1
    d = _summary(first, N, steps, steps, seen == N, mode=mode, max_depth=max_depth)
    d["cover_steps"] = cover_steps if seen == N else None
    return d


def run_frontier(m: Maze, mode: str = "fixed", start_heading: int = 1) -> dict:
    """Exploracion voraz de frontera mas cercana con mapa conocido.

    En cada celda: si hay una puerta abierta hacia una celda no visitada, entra.
    Si no, recorre la ruta mas corta (BFS) por celdas ya visitadas hasta la
    frontera mas cercana, usando atajos descubiertos. Es completo y deterministico.
    """
    masks, W, N = m.masks, m.W, m.N
    visited = [False] * N
    known = [0] * N
    first = [-1] * N
    start = m.start
    visited[start] = True
    known[start] = masks[start]
    first[start] = 0
    seen = 1
    steps = 0
    v = start
    h = start_heading
    cover_steps = 0 if N == 1 else None
    bfs_calls = 0
    max_bfs_cells = 0
    if seen == N:
        return _summary(first, N, 0, 0, True, mode=mode, bfs_calls=0, max_bfs_cells=0, cover_steps=0)
    while True:
        maskv = known[v]
        if mode == "fixed":
            order = (0, 1, 2, 3)
        elif mode == "straight":
            order = (h, (h + 1) % 4, (h - 1) % 4, (h + 2) % 4)
        elif mode == "straight_left":
            order = (h, (h - 1) % 4, (h + 1) % 4, (h + 2) % 4)
        else:
            raise ValueError(mode)
        chosen = -1
        for d in order:
            if (maskv >> d) & 1:
                u = neighbor(v, d, W)
                if not visited[u]:
                    chosen = d
                    break
        if chosen >= 0:
            v = neighbor(v, chosen, W)
            h = chosen
            steps += 1
            visited[v] = True
            known[v] = masks[v]
            first[v] = steps
            seen += 1
            if cover_steps is None and seen == N:
                cover_steps = steps
            if seen == N:
                break
            continue
        # BFS sobre el grafo visitado hasta la celda de frontera mas cercana.
        prev = [-2] * N
        prev[v] = -1
        q = deque([v])
        target = -1
        expanded = 0
        while q and target < 0:
            a = q.popleft()
            expanded += 1
            # Primero comprobar si esta celda tiene frontera.
            for d in range(4):
                if (known[a] >> d) & 1:
                    b = neighbor(a, d, W)
                    if not visited[b]:
                        target = a
                        break
            if target >= 0:
                break
            for d in range(4):
                if (known[a] >> d) & 1:
                    b = neighbor(a, d, W)
                    if visited[b] and prev[b] == -2:
                        prev[b] = a
                        q.append(b)
        bfs_calls += 1
        if expanded > max_bfs_cells:
            max_bfs_cells = expanded
        if target < 0:
            break  # no deberia ocurrir en un laberinto conexo finito
        path = []
        cur = target
        while cur != v:
            path.append(cur)
            cur = prev[cur]
        for u in reversed(path):
            diff = u - v
            if diff == -W:
                h = 0
            elif diff == 1:
                h = 1
            elif diff == W:
                h = 2
            elif diff == -1:
                h = 3
            else:
                raise RuntimeError("movimiento no adyacente en ruta BFS")
            v = u
            steps += 1
    d = _summary(first, N, steps, steps, seen == N, mode=mode, bfs_calls=bfs_calls, max_bfs_cells=max_bfs_cells)
    d["cover_steps"] = cover_steps if seen == N else None
    return d


def run_random_walk(m: Maze, adjacency: list[tuple[int, ...]], seed: int, cap_factor: int = 200) -> dict:
    """Paseo aleatorio sin memoria: elige uniformemente entre puertas abiertas.

    Generador xorshift64* interno para velocidad y reproducibilidad.
    cap_factor: limite de pasos = cap_factor * N antes de declarar censura.

    El simulador puede detenerse al contar N celdas visitadas porque mantiene
    ese registro fuera del agente. Un paseo sin memoria no sabe por sí mismo
    cuándo ha cubierto el laberinto; aquí se mide el tiempo hasta la cobertura.
    """
    N = m.N
    cap = cap_factor * N
    first = [-1] * N
    v = m.start
    first[v] = 0
    seen = 1
    steps = 0
    state = (seed * 0x9E3779B97F4A7C15 + 0xD1B54A32D192ED03) & 0xFFFFFFFFFFFFFFFF
    if state == 0:
        state = 0x123456789ABCDEF
    MASK64 = 0xFFFFFFFFFFFFFFFF
    first_local = first
    adj = adjacency
    while steps < cap and seen < N:
        state ^= (state << 13) & MASK64
        state ^= state >> 7
        state ^= (state << 17) & MASK64
        nb = adj[v]
        v = nb[state % len(nb)]
        steps += 1
        if first_local[v] < 0:
            first_local[v] = steps
            seen += 1
    complete = seen == N
    d = _summary(first, N, cap, steps, complete, seed=seed, cap=cap)
    d["cover_steps"] = max(first_local) if complete else None
    return d
