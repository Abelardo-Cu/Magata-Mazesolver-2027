// Adaptador de laboratorio ARES-P2 ↔ Rescue Maze Digital Twin (v0.4 legacy API).
//
// El planificador es el binario C++ nativo real (build/ares_host.exe), no un
// port JavaScript. El piloto construye su grafo con las lecturas ToF y el
// tipo de baldosa que expone la API del gemelo. Para la guía de bajo nivel usa
// la pose de banco del gemelo; por tanto esto es co-simulación de laboratorio,
// no firmware autónomo para el robot físico ni una simulación del Anexo G.
import { spawnSync } from 'node:child_process';
import { existsSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const HOST = process.env.ARES_HOST_EXE || path.resolve(HERE, '..', 'build', 'ares_host.exe');
const POLICY = process.env.ARES_POLICY || 'ares';
const EXTRA = process.env.ARES_PARAMS ? JSON.parse(process.env.ARES_PARAMS) : {};
const MAX_TIME = Math.max(1, Number(process.env.ARES_TIME_LIMIT || 120));
// Coste medio de una arista observado en el banco (llegada + giro + frenado).
// Es una calibración del gemelo, no un dato de fábrica ni del reglamento.
const MOVE_TIME = Math.max(0.01, Number(process.env.ARES_MOVE_TIME || 4.2));
const TILE = 0.3;
const WIDTH = 7;
const HEIGHT = 7;
const KIND_ID = { normal: 1, start: 2, blue: 3, silver: 4, black: 5, red: 6 };
const wrap = (x) => Math.atan2(Math.sin(x), Math.cos(x));
const clamp = (x, lo, hi) => Math.min(hi, Math.max(lo, x));

/** Registros de las instancias creadas en este proceso, para el runner y los tests. */
export const pilotRecords = [];

function callAres(request) {
  if (!existsSync(HOST)) throw new Error(`Falta el anfitrión C++ nativo: ${HOST}. Compila con tools/build_host.ps1.`);
  const run = spawnSync(HOST, [], {
    input: `${JSON.stringify(request)}\n`, encoding: 'utf8', windowsHide: true, timeout: 10_000,
    maxBuffer: 4 * 1024 * 1024,
  });
  if (run.error) throw run.error;
  if (run.status !== 0) throw new Error(`ares_host (${run.status}): ${(run.stderr || '').trim()}`);
  const rows = String(run.stdout || '').trim().split(/\r?\n/).filter(Boolean);
  if (rows.length !== 1) throw new Error(`ares_host devolvió ${rows.length} respuestas para una consulta.`);
  const answer = JSON.parse(rows[0]);
  if (answer.id !== request.id) throw new Error('ares_host respondió con otro id.');
  return answer;
}

/**
 * Factory que entiende el cargador de programas del gemelo.
 * Entrena sólo con la observación del gemelo; no recibe el mapa ni el puntaje.
 */
export default function createAresPilot(robot) {
  const cells = Array.from({ length: WIDTH * HEIGHT }, () => ({
    kind: 0, agenda_value: 0, open_mask: 0, visited: false, blue_visits: 0,
  }));
  const visitedOrder = [];
  const blueVisits = new Map();
  const trace = [];
  const pathLog = [];
  let route = [];
  let mode = 'think';
  let dwellTicks = 0;
  let steps = 0;
  let decisions = 0;
  let active = true;
  let lastCell = null;
  let stoppedAtExit = false;
  let lastDecision = null;
  const config = { kind: POLICY, ...EXTRA };

  function headingIndex(h) {
    const q = Math.round(h / (Math.PI / 2));
    return ((q % 4) + 4) % 4; // 0=E,1=S,2=W,3=N
  }

  /** Máscara observada con los cuatro ToF del banco a partir de la pose de banco. */
  function measuredMask(h) {
    const k = headingIndex(h);
    const bit = (side) => ({ front: (k + 1) % 4, right: (k + 2) % 4, back: (k + 3) % 4, left: k })[side];
    let mask = 0;
    for (const side of ['front', 'right', 'back', 'left']) {
      // En el centro, muro cerrado ≈ 0.065 m; arista abierta ≥ 0.165 m.
      if (robot.ranges[side] > 0.15) mask |= 1 << bit(side);
    }
    return mask;
  }

  function actualKind() {
    if (robot.onBump) return 7; // Bump
    return KIND_ID[robot.tileKind] ?? 1;
  }

  function snapshot() {
    const samples = [];
    for (const u of visitedOrder) {
      const c = cells[u];
      // Este campo de práctica no tiene víctimas; inicio y lisa aportan muestra
      // observada con ceros, igual que el libro del adaptador O.
      if (c.kind === 1 || c.kind === 2) samples.push({ observed_value: 0, has_victim: false, scoring_kits: 0 });
    }
    return {
      width: WIDTH, height: HEIGHT, start: 0, position: lastCell, cells,
      visited_order: visitedOrder, lisa_samples: samples,
      mission_time: robot.time, pending_kit_cost: 0,
    };
  }

  function observeHere() {
    const col = robot.tileCol, row = robot.tileRow;
    const u = row * WIDTH + col;
    if (!Number.isInteger(col) || col < 0 || col >= WIDTH || row < 0 || row >= HEIGHT) return null;
    const mask = measuredMask(robot.heading);
    const firstVisit = !cells[u].visited;
    cells[u].kind = actualKind();
    cells[u].open_mask = mask;
    cells[u].visited = true;
    if (firstVisit) visitedOrder.push(u);
    cells[u].blue_visits = blueVisits.get(u) || 0;
    // Una frontera sólo se percibe como adyacente abierta; su contenido aún no
    // se conoce. Se planifica con prior lisa, nunca con el tipo del mapa oculto.
    for (let d = 0; d < 4; d++) {
      if (!((mask >> d) & 1)) continue;
      const nc = col + [0, 1, 0, -1][d], nr = row + [-1, 0, 1, 0][d];
      if (nc < 0 || nc >= WIDTH || nr < 0 || nr >= HEIGHT) continue;
      const v = nr * WIDTH + nc;
      if (cells[v].visited) continue;
      cells[v].kind = 1;
      // La única arista que el robot puede avanzar a conocer es la de regreso
      // al nodo visitado que acaba de descubrir esta frontera.
      cells[v].open_mask |= 1 << ((d + 2) % 4);
      cells[v].agenda_value = 0;
    }
    lastCell = u;
    return u;
  }

  function think() {
    const u = observeHere();
    if (u === null) throw new Error('El robot salió de la cuadrícula de integración.');
    const id = `twin-${decisions}`;
    const request = {
      id, state: snapshot(), config,
      profile: { move_time: MOVE_TIME, kit_time: 1.0, time_limit: MAX_TIME, max_victims_per_cell: 3 },
    };
    const answer = callAres(request);
    lastDecision = answer;
    decisions += 1;
    trace.push({
      t: +robot.time.toFixed(3), cell: u, observedVisited: visitedOrder.length,
      found: answer.decision.found, target: answer.decision.found ? answer.decision.selected.u : null,
      selected: answer.decision.found ? answer.decision.selected : null, exit: answer.exit,
    });
    if (answer.decision.found) {
      route = [...answer.decision.selected.path];
      mode = 'move';
      pathLog.push({ t: +robot.time.toFixed(3), from: u, to: answer.decision.selected.u, cells: [...route] });
    } else if (answer.exit.route.length) {
      route = [...answer.exit.route];
      mode = 'return';
    } else {
      mode = 'done';
      robot.stop();
    }
  }

  function nextCell() {
    if (!route.length) return null;
    const u = route[0];
    return { u, col: u % WIDTH, row: Math.floor(u / WIDTH) };
  }

  function driveTo(col, row) {
    const tx = (col + 0.5) * TILE, ty = (row + 0.5) * TILE;
    const dx = tx - robot.x, dy = ty - robot.y;
    const dist = Math.hypot(dx, dy);
    const want = Math.atan2(dy, dx);
    const err = wrap(want - robot.heading);
    // Al llegar debe estar alineado con los ejes para que los ToF midan aristas.
    const aligned = Math.abs(wrap(robot.heading - Math.round(robot.heading / (Math.PI / 2)) * (Math.PI / 2)));
    if (dist < 0.035 && aligned < 0.085) return true;
    if (dist < 0.035 && aligned >= 0.085) {
      const quarter = Math.round(robot.heading / (Math.PI / 2)) * (Math.PI / 2);
      robot.drive(0, clamp(2.5 * wrap(quarter - robot.heading), -0.8, 0.8));
      return false;
    }
    if (Math.abs(err) > 0.32) {
      robot.drive(0, clamp(2.6 * err, -1.35, 1.35));
    } else {
      const v = clamp(0.72 * dist, 0.018, 0.115);
      robot.drive(v * Math.max(0, Math.cos(err)), clamp(3.2 * err, -1.5, 1.5));
    }
    return false;
  }

  function tick() {
    steps += 1;
    if (!active || mode === 'done') { robot.stop(); return; }

    if (mode === 'dwell') {
      robot.stop();
      dwellTicks -= 1;
      if (dwellTicks <= 0) { mode = 'think'; }
      return;
    }
    if (mode === 'think') {
      think();
      if (mode === 'done') return;
    }

    const next = nextCell();
    if (!next) {
      if (mode === 'return') {
        // La salida física se deja al programa de aplicación. Aquí sólo se
        // registra que ARES propuso una ruta completa de regreso.
        mode = 'done'; stoppedAtExit = true; robot.stop(); return;
      }
      mode = 'think';
      return;
    }
    if (!driveTo(next.col, next.row)) return;

    // Llegada confirmada al centro de la siguiente celda.
    route.shift();
    const wasReturn = mode === 'return';
    if (wasReturn && route.length === 0) {
      mode = 'done'; stoppedAtExit = true; robot.stop(); return;
    }
    // El ToF sólo se muestrea cuando el robot está centrado; toda arista nueva
    // se registra al entrar, incluso si era un nodo intermedio del plan.
    const u = observeHere();
    if (u === null) return;
    actualEntry(u, wasReturn);
  }

  function actualEntry(u, wasReturn) {
    // Re-observar tras llegar (cabecera ya consumida).
    observeHere();
    if (robot.tileKind === 'blue') {
      blueVisits.set(u, (blueVisits.get(u) || 0) + 1);
      cells[u].blue_visits = blueVisits.get(u);
      dwellTicks = 104; // 5.2 s a 20 Hz; el gemelo exige 5 s inmóvil.
      mode = 'dwell';
      robot.stop();
      return;
    }
    if (route.length) {
      mode = wasReturn ? 'return' : 'move';
    } else {
      mode = wasReturn ? 'done' : 'think';
      if (mode === 'done') { stoppedAtExit = true; robot.stop(); }
    }
  }

const instance = {
  get trace() { return trace; }, get pathLog() { return pathLog; }, get decisions() { return decisions; },
  get mode() { return mode; }, get visitedOrder() { return [...visitedOrder]; },
  get lastDecision() { return lastDecision; }, get stoppedAtExit() { return stoppedAtExit; },
  get cells() { return cells; }, get steps() { return steps; },
  get settings() { return { policy: POLICY, params: { ...EXTRA }, timeLimit: MAX_TIME, moveTime: MOVE_TIME }; },
};
  pilotRecords.push(instance);
  return Object.assign(tick, instance);
}
