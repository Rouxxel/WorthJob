/**
 * Validate the extension manifest and pages (run in CI and scripts/ci_local).
 *
 * Usage: node scripts/check_manifest.mjs [extensionDir]
 *   EXTRA_HOST_PERMISSIONS="https://api.example.com/*"  allow additional backend origins (release builds)
 *
 * Fails (exit 1) when:
 * - manifest_version is not 3, or the name/version are wrong (version must equal the repo VERSION file)
 * - permissions go beyond the allowlist (storage, sidePanel), or forbidden permissions/hosts appear
 * - host_permissions include anything except the configured backend origins
 * - content scripts, remote code, unsafe CSP, inline scripts or remote <script src> are present
 * - referenced files (side panel, service worker, icons) are missing
 */
import { existsSync, readdirSync, readFileSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const extDir = resolve(process.argv[2] || join(here, '..'));
const repoVersionFile = resolve(here, '..', '..', 'VERSION');

// "Analyze this page" (GAPS G-120): activeTab grants temporary access ONLY to the tab where the
// user invokes WorthJob (toolbar icon or right-click menu); scripting reads that tab's visible text;
// contextMenus adds the right-click entry. No host access to other sites, no content scripts.
const ALLOWED_PERMISSIONS = new Set(['storage', 'sidePanel', 'activeTab', 'scripting', 'contextMenus']);
const FORBIDDEN_PERMISSIONS = new Set([
  'tabs', 'cookies', 'history', 'webRequest', 'webRequestBlocking',
  'debugger', 'management', 'downloads', 'clipboardRead', 'nativeMessaging',
]);
const ALLOWED_HOSTS = new Set([
  'http://localhost:8000/*',
  'http://127.0.0.1:8000/*',
  ...(process.env.EXTRA_HOST_PERMISSIONS || '').split(',').map((h) => h.trim()).filter(Boolean),
]);

const errors = [];
const fail = (message) => errors.push(message);

const manifest = JSON.parse(readFileSync(join(extDir, 'manifest.json'), 'utf8'));

if (manifest.manifest_version !== 3) fail('manifest_version must be 3');
if (manifest.name !== 'WorthJob') fail('name must be "WorthJob"');
if (existsSync(repoVersionFile)) {
  const version = readFileSync(repoVersionFile, 'utf8').trim();
  if (manifest.version !== version) fail(`version ${manifest.version} must match VERSION file (${version})`);
  const packageFile = join(extDir, 'package.json');
  if (existsSync(packageFile)) {
    const pkgVersion = JSON.parse(readFileSync(packageFile, 'utf8')).version;
    if (pkgVersion !== version) fail(`package.json version ${pkgVersion} must match VERSION file (${version})`);
  }
}

for (const permission of manifest.permissions || []) {
  if (FORBIDDEN_PERMISSIONS.has(permission)) fail(`forbidden permission: ${permission}`);
  else if (!ALLOWED_PERMISSIONS.has(permission)) fail(`permission not in allowlist: ${permission}`);
}
for (const host of [...(manifest.host_permissions || []), ...(manifest.optional_host_permissions || [])]) {
  if (host === '<all_urls>' || host.includes('*://*')) fail(`broad host permission: ${host}`);
  else if (!ALLOWED_HOSTS.has(host)) fail(`host permission not allowed: ${host}`);
}
if (manifest.optional_permissions?.length) fail('optional_permissions are not allowed');
if (manifest.content_scripts?.length) fail('content scripts are not allowed in the MVP (PRD §15.3)');
if (manifest.externally_connectable) fail('externally_connectable is not allowed');

const csp = JSON.stringify(manifest.content_security_policy || '');
if (/unsafe-eval|unsafe-inline|https?:\/\//.test(csp)) fail('content_security_policy must not allow eval, inline or remote scripts');

const referenced = [
  manifest.side_panel?.default_path,
  manifest.background?.service_worker,
  manifest.options_page,
  ...Object.values(manifest.icons || {}),
  ...Object.values(manifest.action?.default_icon || {}),
].filter(Boolean);
if (!manifest.side_panel?.default_path) fail('side_panel.default_path is required');
if (!manifest.background?.service_worker) fail('background.service_worker is required');
for (const file of referenced) {
  if (!existsSync(join(extDir, file))) fail(`referenced file missing: ${file}`);
}

for (const file of readdirSync(extDir).filter((name) => name.endsWith('.html'))) {
  const html = readFileSync(join(extDir, file), 'utf8');
  for (const match of html.matchAll(/<script\b([^>]*)>([\s\S]*?)<\/script>/gi)) {
    const [, attrs, body] = match;
    if (!/\bsrc=/.test(attrs) && body.trim()) fail(`${file}: inline <script> is not allowed (MV3 CSP)`);
    if (/\bsrc=["']?(https?:)?\/\//i.test(attrs)) fail(`${file}: remote <script src> is not allowed`);
  }
  if (/\son[a-z]+=/i.test(html)) fail(`${file}: inline event handlers (onclick=...) are not allowed`);
}

if (errors.length) {
  console.error(`Manifest check failed (${extDir}):\n- ${errors.join('\n- ')}`);
  process.exit(1);
}
console.log(`Manifest check passed: ${manifest.name} ${manifest.version} (${extDir})`);
