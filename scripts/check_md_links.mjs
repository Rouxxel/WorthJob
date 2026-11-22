/**
 * Check that relative links in Markdown files point to files that exist.
 * External links (http, https, mailto) and pure in-page anchors are skipped.
 *
 * Usage: node scripts/check_md_links.mjs
 */
import { existsSync, readdirSync, readFileSync, statSync } from 'node:fs';
import { dirname, join, relative, resolve, sep } from 'node:path';
import { fileURLToPath } from 'node:url';

const repoRoot = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const SKIP_DIRS = new Set(['.git', '.venv', 'node_modules', 'dist', '.pytest_cache', '.pytest_tmp', 'logs']);

function walk(dir) {
  return readdirSync(dir).flatMap((name) => {
    const full = join(dir, name);
    if (statSync(full).isDirectory()) return SKIP_DIRS.has(name) ? [] : walk(full);
    return name.endsWith('.md') ? [full] : [];
  });
}

const broken = [];
for (const file of walk(repoRoot)) {
  // Ignore fenced code blocks and inline code spans (they are not links)
  const text = readFileSync(file, 'utf8').replace(/```[\s\S]*?```/g, '').replace(/`[^`\n]*`/g, '');
  for (const match of text.matchAll(/\[[^\]]*\]\(([^)\s]+)(?:\s+"[^"]*")?\)/g)) {
    const target = match[1];
    if (/^(https?:|mailto:|#)/i.test(target)) continue;
    const path = decodeURIComponent(target.split('#')[0]);
    if (!path) continue;
    if (!existsSync(resolve(dirname(file), path))) {
      broken.push(`${relative(repoRoot, file).split(sep).join('/')}: ${target}`);
    }
  }
}

if (broken.length) {
  console.error(`Broken relative links (${broken.length}):\n${broken.join('\n')}`);
  process.exit(1);
}
console.log('All relative Markdown links resolve.');
