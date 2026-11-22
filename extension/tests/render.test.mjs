import assert from 'node:assert/strict';
import { readFileSync, readdirSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { test } from 'node:test';
import { fileURLToPath } from 'node:url';

import { isSafeHref, labelText, link, renderReport, reportViewModel } from '../lib/render.js';
import { checkJobUrl } from '../lib/url.js';
import { createDocument } from './mocks/dom.js';

const extDir = join(dirname(fileURLToPath(import.meta.url)), '..');

const PLACEHOLDER = {
  investigation_id: 'i1',
  status: 'completed',
  is_placeholder: true,
  job: {
    title: null,
    company: null,
    domain: 'jobs.example.com',
    original_url: 'https://jobs.example.com/1',
    retrieval_method: 'fetch',
    investigation_date: '2026-11-22T01:00:00Z',
  },
  recommendation: { availability: 'not_implemented', label: null, explanation: 'Not analysed yet.' },
  trust: { availability: 'not_implemented', trust_score: null },
  fit: { availability: 'not_implemented' },
  alignment: { availability: 'not_implemented' },
  next_steps: [],
  evidence: [],
  disclosures: ['Placeholder report: engines not implemented.'],
};

test('view model of a placeholder report', () => {
  const vm = reportViewModel(PLACEHOLDER);
  assert.equal(vm.isPlaceholder, true);
  assert.equal(vm.title, 'Untitled job advertisement');
  assert.equal(vm.subtitle, 'jobs.example.com');
  assert.equal(vm.label, 'No recommendation yet');
  assert.deepEqual(vm.sections.map((s) => s.title), ['Trust', 'Candidate Fit', 'Personal Alignment']);
  assert.match(vm.sections[0].note, /still being built/);
  assert.deepEqual(vm.sections[0].rows[0], ['Trust score', 'Not available']);
});

test('labels and scores', () => {
  assert.equal(labelText('do_not_apply'), 'Do Not Apply');
  const vm = reportViewModel({
    ...PLACEHOLDER,
    is_placeholder: false,
    job: { ...PLACEHOLDER.job, title: 'Data Engineer', company: 'Acme', location: 'Berlin', work_mode: 'hybrid' },
    trust: { availability: 'available', trust_score: 82 },
  });
  assert.equal(vm.subtitle, 'Acme · Berlin · hybrid');
  assert.deepEqual(vm.sections[0].rows[0], ['Trust score', '82 / 100']);
  assert.equal(vm.sections[0].note, '');
});

test('untrusted text is rendered as text, never as HTML', () => {
  const doc = createDocument();
  const container = doc.createElement('main');
  const evil = '<img src=x onerror="alert(1)">';
  renderReport(doc, container, {
    ...PLACEHOLDER,
    job: { ...PLACEHOLDER.job, title: evil },
    disclosures: [evil],
    evidence: [{ title: evil, url: 'javascript:alert(1)', reliability: 'anecdotal' }],
  });
  const nodes = container.all();
  assert.ok(container.textContent.includes(evil));
  assert.ok(nodes.every((n) => n.tagName !== 'IMG' && n.tagName !== 'SCRIPT'));
  assert.ok(nodes.every((n) => !(n.tagName === 'A' && n.attributes.href?.startsWith('javascript:'))));
  assert.ok(container.textContent.includes('Placeholder report.'));
});

test('links are http(s) only and open safely', () => {
  const doc = createDocument();
  assert.equal(isSafeHref('https://a.example/x'), true);
  assert.equal(isSafeHref('javascript:alert(1)'), false);
  assert.equal(isSafeHref('data:text/html,x'), false);
  const a = link(doc, 'https://a.example/x', 'Open');
  assert.equal(a.tagName, 'A');
  assert.equal(a.attributes.rel, 'noopener noreferrer');
  assert.equal(a.attributes.target, '_blank');
  assert.equal(link(doc, 'javascript:alert(1)', 'x').tagName, 'SPAN');
});

test('no extension source uses HTML-parsing APIs', () => {
  const files = [
    ...readdirSync(extDir).filter((f) => f.endsWith('.js')),
    ...readdirSync(join(extDir, 'lib')).map((f) => `lib/${f}`),
  ];
  for (const file of files) {
    const source = readFileSync(join(extDir, file), 'utf8');
    assert.doesNotMatch(source, /innerHTML|outerHTML|insertAdjacentHTML|document\.write|eval\(/, file);
  }
});

test('job URL check', () => {
  assert.deepEqual(checkJobUrl('  https://jobs.example.com/1 '), { ok: true, url: 'https://jobs.example.com/1' });
  for (const bad of ['', 'not a url', 'ftp://x.example', 'https://u:p@x.example', 'javascript:alert(1)']) {
    assert.equal(checkJobUrl(bad).ok, false, bad);
  }
});
