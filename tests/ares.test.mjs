import test from 'node:test';
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { readFileSync, readdirSync, mkdtempSync, rmSync } from 'node:fs';
import { spawnSync } from 'node:child_process';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const readJson = (relative) => JSON.parse(readFileSync(path.join(ROOT, relative), 'utf8'));
const sha256 = (relative) => createHash('sha256').update(readFileSync(path.join(ROOT, relative))).digest('hex');
const run = (command, args, env = {}) => {
  const result = spawnSync(command, args, { cwd: ROOT, encoding: 'utf8', env: { ...process.env, ...env }, timeout: 30_000, maxBuffer: 16 * 1024 * 1024 });
  if (result.error) throw result.error;
  return result;
};

test('evidencia completa: 1 584 episodios, cero discrepancias y fuentes trazables', () => {
  const evidence = readJson('docs/evidencias/paridad-python-cpp.json');
  assert.equal(evidence.schema, 'magata-ares-parity/1');
  assert.equal(evidence.suite, 'full');
  assert.equal(evidence.episodes, 1584);
  assert.deepEqual(evidence.variants, { frontier: 288, density: 144, ares: 648, adaptive: 504 });
  assert.equal(evidence.policy_calls, 116806);
  assert.equal(evidence.selected, 115222);
  assert.equal(evidence.no_candidate_calls, 1584);
  assert.equal(evidence.max_abs_numeric_error, 0);
  assert.equal(evidence.total_failures, 0);
  assert.deepEqual(evidence.failures_sample, []);
  for (const source of ['firmware/include/ares/kernel.hpp', 'firmware/src/kernel.cpp', 'host/main.cpp', 'oracle/referencia/puntuacion_maxima/politicas_normativas.py', 'oracle/referencia/puntuacion_maxima/simulador_normativo.py', 'oracle/referencia/puntuacion_maxima/modelo_puntuacion.py', 'oracle/referencia/simulaciones/explorador_laberintos.py']) {
    assert.equal(evidence.hashes[source], sha256(source), `hash histórico distinto para ${source}`);
  }
  assert.match(evidence.host_executable_sha256, /^[a-f0-9]{64}$/);
  // El anexo se conserva junto a la especificación, sin afirmar que su contenido sea normativo.
  assert.ok(readdirSync(path.join(ROOT, 'docs/especificacion')).includes('anexo_valores_de_referencia.json'));
});

test('paridad vigente: humo Python↔C++ con el binario actual', () => {
  const result = run('python', ['tools/parity.py', '--suite', 'smoke']);
  assert.equal(result.status, 0, result.stderr);
  const evidence = JSON.parse(result.stdout.trim().split(/\r?\n/).at(-1));
  assert.equal(evidence.schema, 'magata-ares-parity/1');
  assert.equal(evidence.suite, 'smoke');
  assert.equal(evidence.episodes, 26);
  assert.equal(evidence.policy_calls, 1638);
  assert.equal(evidence.selected, 1612);
  assert.equal(evidence.no_candidate_calls, 26);
  assert.equal(evidence.total_failures, 0);
  assert.equal(evidence.max_abs_numeric_error, 0);
  assert.equal(evidence.hashes['firmware/src/kernel.cpp'], sha256('firmware/src/kernel.cpp'));
  assert.equal(evidence.hashes['host/main.cpp'], sha256('host/main.cpp'));
  assert.equal(evidence.host_executable_sha256, sha256('build/ares_host.exe'));
});

test('exportador determinista: el mapa de práctica versionado coincide con el oráculo', () => {
  const temp = mkdtempSync(path.join(os.tmpdir(), 'magata-export-'));
  try {
    const output = path.join(temp, 'map.json');
    const result = run('python', ['tools/export_twin_map.py', '--width=7', '--height=7', '--seed=2027', '--family=perfecto', '--scenario=mixto', `--output=${output}`]);
    assert.equal(result.status, 0, result.stderr);
    assert.deepEqual(JSON.parse(readFileSync(output, 'utf8')), readJson('twin/maps/ares-practica-7x7.json'));
  } finally {
    rmSync(temp, { recursive: true, force: true });
  }
});

test('integración real: el kernel nativo pilota el gemelo y decide regresar dentro del plazo', () => {
  const temp = mkdtempSync(path.join(os.tmpdir(), 'magata-twin-'));
  try {
    const output = path.join(temp, 'run.json');
    const args = ['twin/run_integration.mjs', '--policy=ares', '--max-time=180', '--move-time=4.2', '--seed=2027', `--out=${output}`];
    const result = run(process.execPath, args);
    assert.equal(result.status, 0, result.stderr);
    const report = JSON.parse(readFileSync(output, 'utf8'));
    assert.equal(report.schema, 'magata-ares-twin-integration/1');
    assert.equal(report.twin.version, readJson('../Robocup/Categorias/Rescue Maze/digital twin/package.json').version);
    assert.equal(report.twin.modified, false);
    assert.equal(report.map.sha256, sha256('twin/maps/ares-practica-7x7.json'));
    assert.deepEqual(report.pilot.settings, { policy: 'ares', params: {}, timeLimit: 180, moveTime: 4.2 });
    assert.equal(report.kernelHostSha256, sha256('build/ares_host.exe'));
    assert.equal(report.pilotModuleSha256, sha256('twin/ares-pilot.mjs'));
    assert.equal(report.pilot.decisions, 20);
    assert.equal(report.pilot.controlTicks, 3600);
    assert.deepEqual(report.pilot.visitedOrder, [0, 1, 2, 3, 10, 17, 16, 15, 8, 7, 14, 21, 22, 29, 30, 23, 24, 31]);
    assert.equal(report.pilot.stoppedAtExit, true);
    assert.equal(report.summary.status, 'ended');
    assert.equal(report.summary.time, 180);
    assert.equal(report.summary.score.lop, 0);
    assert.equal(report.summary.score.totalPoints, 50);
    assert.equal(report.summary.score.blue, 40);
    assert.equal(report.summary.score.silver, 10);
    assert.equal(report.summary.score.bumps, 0);
    assert.ok(Math.hypot(report.summary.pose.x - 0.15, report.summary.pose.y - 0.15) < 0.04);
    const last = report.pilot.trace.at(-1);
    assert.equal(last.found, false);
    assert.equal(last.exit.route_found, true);
    assert.equal(last.exit.within_time, true);
    assert.deepEqual(last.exit.route, [0]);
    const cells = report.pilot.finalObservedCells;
    assert.equal(cells[0].kind, 2); // Inicio: único identificado como tal al visitarlo.
    assert.equal(cells[1].kind, 3); // Azul.
    assert.equal(cells[21].kind, 4); // Plateada.
    assert.equal(cells[30].kind, 3); // Segunda azul.
    // Las fronteras sólo exponen el regreso conocido; no reciben el tipo oculto.
    assert.deepEqual([cells[9].visited, cells[9].kind, cells[9].open_mask], [false, 1, 8]);
    assert.deepEqual([cells[38].visited, cells[38].kind, cells[38].open_mask], [false, 1, 1]);
  } finally {
    rmSync(temp, { recursive: true, force: true });
  }
});

test('las cuatro políticas nativas respetan el mismo presupuesto en el fixture', () => {
  for (const policy of ['frontier', 'density', 'adaptive']) {
    const result = run(process.execPath, ['twin/run_integration.mjs', `--policy=${policy}`, '--max-time=180', '--move-time=4.2', '--seed=2027']);
    assert.equal(result.status, 0, result.stderr);
    assert.match(result.stdout, /estado=ended\/time tiempo=180\.00 s/);
    assert.match(result.stdout, /práctica del gemelo: 50 pts · LoP=0 · azules=2 \(40 pts\)/);
    assert.match(result.stdout, /regreso_al_inicio=true/);
  }
});

test('presupuesto insuficiente: el kernel no promete una salida físicamente tardía', () => {
  const result = run(process.execPath, ['twin/run_integration.mjs', '--policy=ares', '--max-time=120', '--move-time=4.2', '--seed=2027']);
  assert.equal(result.status, 0, result.stderr);
  assert.match(result.stdout, /regreso_al_inicio=true/);
  assert.match(result.stdout, /práctica del gemelo: 30 pts · LoP=0 · azules=1 \(20 pts\)/);
});

test('el adaptador rechaza mapas de otro tamaño en lugar de simular una cuadrícula incorrecta', () => {
  const temp = mkdtempSync(path.join(os.tmpdir(), 'magata-map-'));
  try {
    const mapPath = path.join(temp, '8x7.json');
    const exported = run('python', ['tools/export_twin_map.py', '--width=8', '--height=7', `--output=${mapPath}`]);
    assert.equal(exported.status, 0, exported.stderr);
    const result = run(process.execPath, ['twin/run_integration.mjs', `--map=${mapPath}`, '--max-time=5']);
    assert.notEqual(result.status, 0);
    assert.match(result.stderr, /sólo admite el mapa de práctica 7×7/);
  } finally {
    rmSync(temp, { recursive: true, force: true });
  }
});
