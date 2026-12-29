#!/usr/bin/env node
// Ejecuta el planificador C++ nativo dentro de una sesión real de Simulation
// del gemelo. No modifica el gemelo ni usa su firmware 0.5: emplea la API
// pública heredada de programas .mjs, con telemetría del banco.
import { createHash } from 'node:crypto';
import { readFile, writeFile, mkdir } from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const REPO = path.resolve(HERE, '..');
const args = Object.fromEntries(process.argv.slice(2).map((x) => {
  const m = /^--([^=]+)=?(.*)$/.exec(x);
  if (!m) throw new Error(`Argumento no reconocido: ${x}`);
  return [m[1], m[2] || 'true'];
}));
const twinRoot = path.resolve(args.twin || process.env.MAGATA_TWIN_ROOT || path.resolve(REPO, '..', 'Robocup', 'Categorias', 'Rescue Maze', 'digital twin'));
const policy = args.policy || 'ares';
const maxTime = Math.max(1, Number(args['max-time'] || 120));
const moveTime = Math.max(0.01, Number(args['move-time'] || 4.2));
const seed = Number(args.seed || 2027) >>> 0;
const mapPath = path.resolve(args.map || path.join(HERE, 'maps', 'ares-practica-7x7.json'));
process.env.ARES_POLICY = policy;
process.env.ARES_TIME_LIMIT = String(maxTime);
process.env.ARES_MOVE_TIME = String(moveTime);
if (args.params) process.env.ARES_PARAMS = args.params;
else delete process.env.ARES_PARAMS;

const twin = await import(pathToFileURL(path.join(twinRoot, 'src', 'core', 'index.js')).href);
const { default: factory, pilotRecords } = await import(pathToFileURL(path.join(HERE, 'ares-pilot.mjs')).href);
const rawMap = JSON.parse(await readFile(mapPath, 'utf8'));
const validation = twin.validateMap(rawMap);
if (!validation.ok) throw new Error(`Mapa inválido para el gemelo: ${validation.errors?.join('; ')}`);
const model = twin.normalizeMap(rawMap);
if (model.cols !== 7 || model.rows !== 7) throw new Error('El adaptador actual sólo admite el mapa de práctica 7×7.');
const sim = new twin.Simulation(model, { factory, seed, maxTime, noise: args.noise ? { range: Number(args.noise) } : undefined });
const t0 = performance.now();
sim.run();
const wallMs = performance.now() - t0;
const pilot = pilotRecords.at(-1);
const summary = sim.summary();
const sha = async (p) => createHash('sha256').update(await readFile(p)).digest('hex');
const pkg = JSON.parse(await readFile(path.join(twinRoot, 'package.json'), 'utf8'));
const host = path.resolve(process.env.ARES_HOST_EXE || path.join(REPO, 'build', 'ares_host.exe'));
const report = {
  schema: 'magata-ares-twin-integration/1',
  generatedAt: new Date().toISOString(),
  scope: 'Co-simulación de laboratorio. ARES es el C++ nativo; la guía usa telemetría de pose del banco legacy del gemelo. No es firmware 0.5, robot físico ni puntuación oficial.',
  policy,
  params: args.params ? JSON.parse(args.params) : {},
  map: { file: path.basename(mapPath), id: rawMap.id, sha256: await sha(mapPath), validation: { ok: validation.ok, warnings: validation.warnings } },
  twin: { version: pkg.version, engine: 'Simulation JS determinista', api: 'programa .mjs heredado', modified: false },
  kernelHostSha256: await sha(host),
  pilotModuleSha256: await sha(path.join(HERE, 'ares-pilot.mjs')),
  seed, maxTime, wallMs: +wallMs.toFixed(2),
  summary,
  pilot: pilot ? {
    settings: pilot.settings,
    decisions: pilot.decisions, controlTicks: pilot.steps, visitedOrder: pilot.visitedOrder,
    stoppedAtExit: pilot.stoppedAtExit, trace: pilot.trace, pathLog: pilot.pathLog,
    finalObservedCells: pilot.cells,
  } : null,
};
const text = `${JSON.stringify(report, null, 2)}\n`;
if (args.out) {
  const dest = path.resolve(args.out);
  await mkdir(path.dirname(dest), { recursive: true });
  await writeFile(dest, text, 'utf8');
}
const s = summary;
console.log(`ARES-P2 ↔ gemelo · ${policy} · ${rawMap.id} · semilla ${seed} · ${maxTime} s`);
console.log(`estado=${s.status}/${s.endReason || '—'} tiempo=${s.time.toFixed(2)} s física=${s.physicsSteps} pasos decisiones=${pilot?.decisions ?? 0} visitadas=${pilot?.visitedOrder.length ?? 0} pared=${wallMs.toFixed(1)} ms`);
console.log(`práctica del gemelo: ${s.score.totalPoints} pts · LoP=${s.score.lop} · azules=${s.score.counts.blue} (${s.score.blue} pts) · plateadas=${s.score.counts.silver} · resaltos=${s.score.counts.bumps}`);
if (pilot) console.log(`trayectoria=(${(s.pose?.x ?? NaN).toFixed(3)}, ${(s.pose?.y ?? NaN).toFixed(3)}) · regreso_al_inicio=${pilot.stoppedAtExit}`);
if (s.status === 'error' || s.error) console.error(s.error);
