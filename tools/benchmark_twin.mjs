#!/usr/bin/env node
// Banco reproducible de las cuatro políticas nativas en el único fixture 7×7.
// Produce informes completos por política y un resumen compacto. No es un
// estudio estadístico ni una comparación con el puntaje oficial del reglamento.
import { spawnSync } from 'node:child_process';
import { createHash } from 'node:crypto';
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const argv = Object.fromEntries(process.argv.slice(2).map((x) => {
  const m = /^--([^=]+)=?(.*)$/.exec(x);
  if (!m) throw new Error(`Argumento no reconocido: ${x}`);
  return [m[1], m[2] || 'true'];
}));
const maxTime = Number(argv['max-time'] || 180);
const moveTime = Number(argv['move-time'] || 4.2);
const seed = Number(argv.seed || 2027);
const evidenceDir = path.resolve(argv['evidence-dir'] || path.join(ROOT, 'docs', 'evidencias'));
mkdirSync(evidenceDir, { recursive: true });
const policies = ['frontier', 'density', 'ares', 'adaptive'];
const rows = [];
for (const policy of policies) {
  const out = path.join(evidenceDir, `gemelo-${policy}-7x7-s${seed}.json`);
  const result = spawnSync(process.execPath, [path.join(ROOT, 'twin', 'run_integration.mjs'), `--policy=${policy}`, `--seed=${seed}`, `--max-time=${maxTime}`, `--move-time=${moveTime}`, `--out=${out}`], { cwd: ROOT, encoding: 'utf8', timeout: 30_000 });
  if (result.error) throw result.error;
  if (result.status !== 0) throw new Error(`${policy}: ${result.stderr || result.stdout}`);
  const r = JSON.parse(readFileSync(out, 'utf8'));
  const s = r.summary;
  const last = r.pilot.trace.at(-1);
  rows.push({
    policy,
    decisions: r.pilot.decisions,
    uniqueVisited: r.pilot.visitedOrder.length,
    status: s.status,
    endReason: s.endReason,
    simulatedTime: s.time,
    wallMs: r.wallMs,
    stoppedAtExit: r.pilot.stoppedAtExit,
    practiceScore: s.score.totalPoints,
    practiceBreakdown: { blue: s.score.blue, silver: s.score.silver, bumps: s.score.bumps, ramps: s.score.ramps, stairs: s.score.stairs, victims: s.score.victimsPoints },
    lop: s.score.lop,
    finalPose: s.pose,
    lastPlan: { found: last.found, exitRouteFound: last.exit.route_found, exitWithinTime: last.exit.within_time, exitRouteLength: last.exit.route.length },
  });
  process.stdout.write(`${result.stdout}\n`);
}
const sourceHash = (p) => createHash('sha256').update(readFileSync(path.join(ROOT, p))).digest('hex');
const signature = (row) => JSON.stringify([row.decisions, row.uniqueVisited, row.stoppedAtExit, row.practiceScore, row.practiceBreakdown, row.lop, row.finalPose]);
const report = {
  schema: 'magata-ares-twin-benchmark/1',
  generatedAt: new Date().toISOString(),
  scope: 'Comparación de práctica en un único campo sintético 7×7. El adaptador usa telemetría de pose y la API heredada; no es evidencia de rendimiento físico ni de supremacía estadística.',
  conditions: { maxTime, moveTime, seed, map: 'twin/maps/ares-practica-7x7.json', twinVersion: '0.5.0-alpha.3' },
  hashes: {
    map: sourceHash('twin/maps/ares-practica-7x7.json'), pilot: sourceHash('twin/ares-pilot.mjs'), runner: sourceHash('twin/run_integration.mjs'),
    kernel: sourceHash('firmware/src/kernel.cpp'), host: sourceHash('host/main.cpp'), hostExecutable: sourceHash('build/ares_host.exe'),
  },
  results: rows,
  observations: {
    identicalOutcomeAcrossPolicies: new Set(rows.map(signature)).size === 1,
    interpretation: 'En este fixture sin víctimas ni rangos diferenciados y con coste de arista calibrado, las cuatro políticas producen el mismo recorrido. El experimento comprueba integración y presupuesto de regreso; no demuestra ventaja de ARES.',
  },
};
const summaryPath = path.join(evidenceDir, `benchmark-gemelo-7x7-s${seed}.json`);
writeFileSync(summaryPath, `${JSON.stringify(report, null, 2)}\n`, 'utf8');
console.log(`Resumen: ${path.relative(ROOT, summaryPath)} · resultados idénticos=${report.observations.identicalOutcomeAcrossPolicies}`);
