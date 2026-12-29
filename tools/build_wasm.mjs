#!/usr/bin/env node
// Compila el mismo kernel C++17 que usa ares_host.exe a un reactor WASI.
// El artefacto queda en build/ (regenerable); el gemelo conserva una copia
// versionada en vendor/ares/ares.wasm para servirse sin compilador.
import { createHash } from 'node:crypto';
import { existsSync, mkdirSync, readFileSync, statSync } from 'node:fs';
import path from 'node:path';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const args = Object.fromEntries(process.argv.slice(2).map((x) => {
  const m = /^--([^=]+)=(.*)$/.exec(x);
  if (!m) throw new Error(`Argumento no reconocido: ${x}`);
  return [m[1], m[2]];
}));
const out = path.resolve(args.out || path.join(ROOT, 'build', 'ares.wasm'));
const candidates = [
  process.env.ZIG_EXE,
  path.resolve(ROOT, '..', '.deps', 'ziglang', 'zig.exe'),
  'zig',
].filter(Boolean);
const zig = candidates.find((candidate) => candidate === 'zig' || existsSync(candidate));
if (!zig) {
  console.error('Falta Zig. Instala el compilador o indica ZIG_EXE=/ruta/a/zig.');
  process.exit(1);
}
mkdirSync(path.dirname(out), { recursive: true });
const cache = path.join(ROOT, 'build');
mkdirSync(path.join(cache, 'zig-global'), { recursive: true });
mkdirSync(path.join(cache, 'zig-local'), { recursive: true });
const relativeOut = path.relative(ROOT, out);
const result = spawnSync(zig, [
  'c++', '-target', 'wasm32-wasi', '-std=c++17', '-O2', '-fno-rtti',
  '-I', 'firmware\\include', 'firmware\\src\\kernel.cpp', 'firmware\\wasm\\ares_bridge.cpp',
  '-mexec-model=reactor', '-o', relativeOut,
], {
  cwd: ROOT, stdio: 'inherit',
  env: { ...process.env, ZIG_GLOBAL_CACHE_DIR: path.join(cache, 'zig-global'), ZIG_LOCAL_CACHE_DIR: path.join(cache, 'zig-local') },
});
if (result.error) {
  if (result.error.code === 'ENOENT') console.error(`No se pudo ejecutar Zig (${zig}). Indica ZIG_EXE con la ruta completa.`);
  else console.error(result.error.message);
  process.exit(1);
}
if (result.status !== 0) process.exit(result.status ?? 1);
const bytes = readFileSync(out);
const digest = createHash('sha256').update(bytes).digest('hex');
console.log(`ARES WASM reactor: ${out} · ${statSync(out).size} B · sha256 ${digest}`);
