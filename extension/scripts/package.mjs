/**
 * Package the extension into dist/worthjob-extension-<version>.zip.
 *
 * Usage:
 *   node scripts/package.mjs                                # local build (http://localhost:8000)
 *   node scripts/package.mjs --backend https://api.example.com
 *
 * With --backend, the packaged copy gets that URL as DEFAULT_BACKEND_BASE_URL
 * and as its only host permission. Tests, scripts and docs are not packaged.
 */
import { mkdirSync, readFileSync, readdirSync, statSync, writeFileSync } from 'node:fs';
import { dirname, join, relative, resolve, sep } from 'node:path';
import { fileURLToPath } from 'node:url';

import { buildZip } from './zip.mjs';

const extDir = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const INCLUDE_DIRS = ['lib', 'assets'];
const INCLUDE_ROOT = /\.(html|css|js|json)$/;
const EXCLUDE_ROOT = new Set(['package.json', 'package-lock.json']);

function parseBackend(argv) {
  const index = argv.indexOf('--backend');
  if (index === -1) return null;
  const url = new URL(argv[index + 1]);
  if (url.protocol !== 'https:' && url.hostname !== 'localhost' && url.hostname !== '127.0.0.1') {
    throw new Error('--backend must use https (http is only allowed for localhost)');
  }
  return url.origin;
}

function walk(dir) {
  return readdirSync(dir).flatMap((name) => {
    const full = join(dir, name);
    return statSync(full).isDirectory() ? walk(full) : [full];
  });
}

const backend = parseBackend(process.argv.slice(2));
const manifest = JSON.parse(readFileSync(join(extDir, 'manifest.json'), 'utf8'));

const files = [
  ...readdirSync(extDir).filter((n) => INCLUDE_ROOT.test(n) && !EXCLUDE_ROOT.has(n)).map((n) => join(extDir, n)),
  ...INCLUDE_DIRS.flatMap((d) => walk(join(extDir, d))),
].sort();

const entries = files.map((full) => {
  const name = relative(extDir, full).split(sep).join('/');
  let data = readFileSync(full);
  if (backend && name === 'manifest.json') {
    // Keep the local backend reachable so admins can switch to it (Settings → Developer mode)
    const hosts = [...new Set([`${backend}/*`, 'http://localhost:8000/*', 'http://127.0.0.1:8000/*'])];
    data = Buffer.from(JSON.stringify({ ...manifest, host_permissions: hosts }, null, 2) + '\n');
  }
  if (backend && name === 'lib/config.js') {
    const source = data.toString('utf8');
    const replaced = source.replace(
      /export const DEFAULT_BACKEND_BASE_URL = '[^']*';/,
      `export const DEFAULT_BACKEND_BASE_URL = '${backend}';`,
    );
    if (replaced === source) throw new Error('DEFAULT_BACKEND_BASE_URL not found in lib/config.js');
    data = Buffer.from(replaced);
  }
  return { name, data };
});

const outDir = join(extDir, 'dist');
mkdirSync(outDir, { recursive: true });
const outFile = join(outDir, `worthjob-extension-${manifest.version}.zip`);
writeFileSync(outFile, buildZip(entries));
console.log(`Packaged ${entries.length} files -> ${relative(process.cwd(), outFile)}${backend ? ` (backend ${backend})` : ''}`);
