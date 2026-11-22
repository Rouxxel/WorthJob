/**
 * Fail if template/example/demo leftovers appear in the given folders
 * (IMPLEMENTATION_PLAN.md §4.10). Runs in CI, scripts/ci_local and pre-commit.
 *
 * Usage: node scripts/check_no_template_refs.mjs [folder ...]   (default: backend extension)
 *
 * Exceptions live in scripts/template_refs_allowlist.txt, one per line:
 *   <path glob> :: <line regex> :: <justification>
 * Every entry needs a justification (reviewed in the pull request).
 */
import { readdirSync, readFileSync, statSync } from 'node:fs';
import { dirname, join, relative, resolve, sep } from 'node:path';
import { fileURLToPath } from 'node:url';

const repoRoot = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const targets = process.argv.slice(2).length ? process.argv.slice(2) : ['backend', 'extension'];

const PATTERNS = [
  /template/i,
  /example_/i,
  /Example[A-Z]/,
  /\bdemo/i,
  /specific_router_group/i,
  /subsection/i,
  /tag_name/i,
  /endpoint_name/i,
  /x_bcknd/i,
  /rest_api_/i,
  /click ?counter/i,
  /clickCount/,
  /countBtn/,
];
const SKIP_DIRS = new Set([
  '.venv', 'venv', 'node_modules', 'dist', 'logs', 'data', '__pycache__',
  '.pytest_cache', '.pytest_tmp', '.ruff_cache', '.mypy_cache', 'htmlcov',
]);
const SKIP_FILES = new Set(['.env', '.coverage']);
const BINARY = /\.(png|jpe?g|gif|ico|pdf|zip|pyc|woff2?)$/i;

function globToRegex(glob) {
  const escaped = glob.replace(/[.+^${}()|[\]\\]/g, '\\$&');
  return new RegExp('^' + escaped.replace(/\*\*\//g, '(?:.*/)?').replace(/\*\*/g, '.*').replace(/\*/g, '[^/]*') + '$');
}

function loadAllowlist() {
  const file = join(repoRoot, 'scripts', 'template_refs_allowlist.txt');
  return readFileSync(file, 'utf8')
    .split(/\r?\n/)
    .map((line) => line.trim())
    .filter((line) => line && !line.startsWith('#'))
    .map((line, index) => {
      const parts = line.split('::').map((p) => p.trim());
      if (parts.length !== 3 || !parts[2]) {
        throw new Error(`allowlist line ${index + 1}: expected "<glob> :: <regex> :: <justification>"`);
      }
      return { path: globToRegex(parts[0]), line: new RegExp(parts[1]) };
    });
}

function walk(dir) {
  return readdirSync(dir).flatMap((name) => {
    const full = join(dir, name);
    if (statSync(full).isDirectory()) return SKIP_DIRS.has(name) ? [] : walk(full);
    return SKIP_FILES.has(name) || BINARY.test(name) ? [] : [full];
  });
}

const allowlist = loadAllowlist();
const findings = [];
for (const target of targets) {
  for (const file of walk(join(repoRoot, target))) {
    const rel = relative(repoRoot, file).split(sep).join('/');
    const lines = readFileSync(file, 'utf8').split(/\r?\n/);
    lines.forEach((text, i) => {
      const hit = PATTERNS.find((pattern) => pattern.test(text));
      if (!hit) return;
      if (allowlist.some((entry) => entry.path.test(rel) && entry.line.test(text))) return;
      findings.push(`${rel}:${i + 1}: matches ${hit} -> ${text.trim().slice(0, 120)}`);
    });
    const name = rel.split('/').pop();
    const pathHit = PATTERNS.find((pattern) => pattern.test(name));
    if (pathHit && !allowlist.some((entry) => entry.path.test(rel) && entry.line.test('<filename>'))) {
      findings.push(`${rel}: file name matches ${pathHit}`);
    }
  }
}

if (findings.length) {
  console.error(`Template leftovers found (${findings.length}). Remove them or add a justified allowlist entry:\n${findings.join('\n')}`);
  process.exit(1);
}
console.log(`No template leftovers in: ${targets.join(', ')}`);
