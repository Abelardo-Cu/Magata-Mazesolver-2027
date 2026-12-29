import test from 'node:test';
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { mkdtempSync, readFileSync, rmSync } from 'node:fs';
import { spawnSync } from 'node:child_process';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const TWIN = path.resolve(ROOT, '..', 'Robocup', 'Categorias', 'Rescue Maze', 'digital twin');
const wasm = readFileSync(path.join(ROOT, 'build', 'ares.wasm'));
const digest = (text) => createHash('sha256').update(text).digest('hex');

test('WASM es el mismo kernel C++17 compilado que distribuye el gemelo', () => {
  assert.ok(wasm.length > 100_000, 'build/ares.wasm debe ser un reactor real, no un stub');
  assert.equal(digest(wasm), digest(readFileSync(path.join(TWIN, 'vendor', 'ares', 'ares.wasm'))));
  assert.equal(digest(readFileSync(path.join(ROOT, 'twin', 'ares-wasm.mjs'))),
    digest(readFileSync(path.join(TWIN, 'src', 'core', 'ares-wasm.js'))));
});

test('paridad integral: ARES native host ↔ ARES WASM dentro de Simulation 7×7', async () => {
  const temp = mkdtempSync(path.join(os.tmpdir(), 'magata-wasm-'));
  try {
    const output = path.join(temp, 'native.json');
    const native = spawnSync(process.execPath, [
      path.join(ROOT, 'twin', 'run_integration.mjs'), '--policy=ares', '--max-time=180', '--move-time=4.2', '--seed=2027', `--out=${output}`,
    ], { cwd: ROOT, encoding: 'utf8', timeout: 30_000, maxBuffer: 16 * 1024 * 1024 });
    assert.equal(native.status, 0, native.stderr);
    const reference = JSON.parse(readFileSync(output, 'utf8'));

    const twin = await import(pathToFileURL(path.join(TWIN, 'src', 'core', 'index.js')).href);
    const { createAresDriver } = await import(pathToFileURL(path.join(TWIN, 'src', 'core', 'ares-driver.js')).href);
    const { createAresWasm } = await import(pathToFileURL(path.join(ROOT, 'twin', 'ares-wasm.mjs')).href);
    const kernel = await createAresWasm(wasm);
    const map = twin.normalizeMap(JSON.parse(readFileSync(path.join(ROOT, 'twin', 'maps', 'ares-practica-7x7.json'), 'utf8')));
    const sim = new twin.Simulation(map, { seed: 2027, maxTime: 180 });
    const driver = createAresDriver(sim.robot, (request) => kernel.evaluate(request), { policy: 'ares', timeLimit: 180, moveTime: 4.2 });
    sim.rawSensorsOnly = false;
    sim.tickFn = driver.tick;
    sim.run();

    // La frontera JSON normaliza el cero negativo del chasis (-0 → 0).
    assert.deepEqual(JSON.parse(JSON.stringify(sim.summary())), reference.summary);
    assert.equal(driver.decisions, reference.pilot.decisions);
    assert.equal(driver.steps, reference.pilot.controlTicks);
    assert.equal(driver.stoppedAtExit, reference.pilot.stoppedAtExit);
    assert.deepEqual(driver.visitedOrder, reference.pilot.visitedOrder);
    assert.deepEqual(driver.pathLog, reference.pilot.pathLog);
    assert.deepEqual(driver.trace, reference.pilot.trace);
    assert.deepEqual(driver.cells, reference.pilot.finalObservedCells);
  } finally {
    rmSync(temp, { recursive: true, force: true });
  }
});
