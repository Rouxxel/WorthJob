#!/usr/bin/env node
/**
 * Fails when tracked text files contain ASCII control characters (other than tab,
 * newline and carriage return). These appear when escapes such as "\b" or "\e" are
 * interpreted by a shell or a non-raw string, and they silently break regexes and
 * paths (gap G-904).
 *
 * Usage: node scripts/check_control_chars.mjs
 */
import { execFileSync } from 'node:child_process';
import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const root = join(dirname(fileURLToPath(import.meta.url)), '..');
const TEXT = /\.(py|js|mjs|json|md|html|css|ya?ml|toml|sql|ps1|sh|txt|ini|cfg)$|(^|\/)(Dockerfile|DOCKERFILE|\.gitignore|\.dockerignore)$/;
// eslint-disable-next-line no-control-regex
const CONTROL = /[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]/;

const files = execFileSync('git', ['ls-files', '--cached', '--others', '--exclude-standard'], { cwd: root, encoding: 'utf8' })
  .split('\n')
  .filter((file) => file && TEXT.test(file));

const problems = [];
for (const file of files) {
  let text;
  try {
    text = readFileSync(join(root, file), 'utf8');
  } catch {
    continue;
  }
  text.split('\n').forEach((line, index) => {
    const match = line.match(CONTROL);
    if (match) problems.push(`${file}:${index + 1}: control character 0x${match[0].charCodeAt(0).toString(16).padStart(2, '0')}`);
  });
}

if (problems.length) {
  console.error(`Control characters found (${problems.length}):\n${problems.join('\n')}`);
  process.exit(1);
}
console.log(`No control characters in ${files.length} text files.`);
