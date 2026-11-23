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

test('trust section: bands, grouped findings, evidence links, critical banner', async () => {
  const { bandText, groupFindings } = await import('../lib/render.js');
  assert.equal(bandText(10), 'Low risk');
  assert.equal(bandText(50), 'Moderate risk');
  assert.equal(bandText(80), 'High risk');
  assert.equal(bandText(80, false), 'Good');
  assert.equal(bandText(null), 'Not available');

  const findings = [
    { type: 'unknown', statement: 'No salary stated.', direction: 'neutral', evidence_ids: [] },
    { type: 'verified_fact', statement: 'Asks for a fee.', direction: 'risk', evidence_ids: ['ev_0'] },
    { type: 'ai_interpretation', statement: 'Vague company.', direction: 'risk', evidence_ids: ['ev_9'] },
  ];
  assert.deepEqual(groupFindings(findings).map((g) => g.title), ['Verified facts', 'AI interpretation', 'Unknowns']);

  const doc = createDocument();
  const container = doc.createElement('main');
  renderReport(doc, container, {
    ...PLACEHOLDER,
    is_placeholder: false,
    recommendation: { availability: 'limited', label: 'do_not_apply', explanation: 'Trust-only assessment.' },
    trust: {
      availability: 'available',
      trust_score: 30,
      scam_risk: 82,
      ghost_job_risk: 10,
      transparency: 0,
      confidence: 'high',
      critical_flags: ['The advertisement asks candidates to pay money.'],
      findings,
      verification_steps: ["Don't pay any fee or deposit."],
    },
    evidence: [{ id: 'ev_0', url: 'https://jobs.example.com/1', title: 'Ad', reliability: 'independent' }],
  });
  const text = container.textContent;
  assert.ok(text.includes('82 / 100 · High risk'));
  assert.ok(text.includes('Critical warning:'));
  assert.ok(text.includes('Verify before you apply'));
  assert.ok(text.includes('Do Not Apply'));
  const links = container.all().filter((n) => n.tagName === 'A');
  assert.ok(links.some((a) => a.attributes.href === 'https://jobs.example.com/1' && a.textContent === 'job ad'));
  // ids never appear; an unknown evidence id is shown as plain "source" text, not a link
  assert.ok(!text.includes('ev_'));
  assert.ok(!links.some((a) => a.textContent === 'source'));
  assert.ok(text.includes('source'));
  assert.ok(!text.includes('Placeholder report.'));
});

test('fit and alignment: groups, explicit unknowns, dealbreaker badges', async () => {
  const { fitGroups, alignmentRows, dealbreakerBadges } = await import('../lib/render.js');
  const groups = fitGroups([
    { requirement: 'Python', importance: 'must', state: 'confirmed_by_cv' },
    { requirement: 'Terraform', importance: 'nice', state: 'confirmed_by_user' },
    { requirement: 'Spark', importance: 'nice', state: 'not_mentioned' },
    { requirement: 'Kubernetes', importance: 'must', state: 'explicitly_lacking' },
    { requirement: 'Go', importance: 'must', state: 'something_new' },
  ]);
  assert.deepEqual(groups.matched.map((g) => g.text), ['Python', 'Terraform']);
  assert.deepEqual(groups.unverified.map((g) => g.text), ['Spark', 'Go']);
  assert.deepEqual(groups.gap.map((g) => g.text), ['Kubernetes']);

  const rows = alignmentRows([
    { dimension: 'salary', label: 'Salary', status: 'conflict', detail: 'Below your minimum.' },
    { dimension: 'culture', label: 'Culture', status: null, detail: '' },
  ]);
  assert.deepEqual(rows.map((r) => [r.statusText, r.detail]), [['Conflict', 'Below your minimum.'], ['Unknown', 'Unknown']]);
  assert.deepEqual(dealbreakerBadges([{ id: 'x', status: 'weird' }]).map((b) => b.statusText), ['Unknown']);

  const doc = createDocument();
  const container = doc.createElement('main');
  renderReport(doc, container, {
    ...PLACEHOLDER,
    is_placeholder: false,
    fit: {
      availability: 'available',
      fit_score: 72,
      confidence: 'medium',
      requirements: [
        { requirement: 'Python', importance: 'must', state: 'confirmed_by_cv' },
        { requirement: 'Spark', importance: 'nice', state: 'not_mentioned' },
      ],
      relevant_experience: ['Data Engineer at Acme'],
      explanation: 'A high fit score is not a prediction of hiring success.',
    },
    alignment: {
      availability: 'available',
      alignment_score: 40,
      confidence: 'low',
      dimensions: [{ dimension: 'salary', label: 'Salary', status: 'conflict', detail: 'Below your minimum.' }],
      dealbreakers: [{ id: 'salary_below_minimum', label: 'Salary below your minimum', status: 'triggered', detail: 'x' }],
      explanation: '0 of 1 checked preferences match.',
    },
  });
  const text = container.textContent;
  for (const expected of ['Matched', 'Unverified (not counted as missing)', 'Relevant experience', 'not a prediction of hiring success', 'Conflict', 'Salary below your minimum: Triggered', 'Your dealbreakers']) {
    assert.ok(text.includes(expected), expected);
  }
  assert.ok(container.all().some((n) => n.tagName === 'TABLE'));
});

test('full report: score cards always visible, summary, explainability, disclaimer', async () => {
  const { scoreCards, reportSummary } = await import('../lib/render.js');
  const report = {
    ...PLACEHOLDER,
    is_placeholder: false,
    recommendation: { availability: 'available', label: 'do_not_apply', confidence: 'high', explanation: 'x', key_concerns: ['Asks for a fee.'] },
    trust: { availability: 'available', trust_score: 30, confidence: 'high' },
    fit: { availability: 'available', fit_score: 88, confidence: 'medium' },
    alignment: { availability: 'unavailable' },
    explainability: {
      attractive: [{ text: 'You have: Python', source: 'fit', type: 'verified_fact', evidence_ids: [] }],
      unsuitable: [],
      risks: [{ text: 'Asks for a fee.', source: 'trust', type: 'verified_fact', evidence_ids: ['ev_0'] }],
      unknowns: [{ text: 'Salary: Not stated.', source: 'alignment', type: 'unknown', evidence_ids: [] }],
      counts_by_type: { verified_fact: 1, ai_interpretation: 0, community_opinion: 0, unknown: 1 },
    },
    evidence: [{ id: 'ev_0', url: 'https://jobs.example.com/1', reliability: 'independent' }],
  };
  assert.deepEqual(scoreCards(report).map((c) => [c.title, c.value, c.note]), [
    ['Trust', '30', 'Confidence: high'],
    ['Candidate Fit', '88', 'Confidence: medium'],
    ['Personal Alignment', '—', 'Not available'],
  ]);
  assert.deepEqual(reportSummary(report), {
    label: 'Do Not Apply',
    labelId: 'do_not_apply',
    confidence: 'high',
    scores: 'Trust 30 · Fit 88 · Alignment —',
    topConcern: 'Asks for a fee.',
  });
  const doc = createDocument();
  const container = doc.createElement('main');
  renderReport(doc, container, report);
  const text = container.textContent;
  for (const expected of ['Why this recommendation', 'What looks good (1)', 'Risks (1)', 'Unknowns (1)', '1 verified', 'not a prediction of hiring success']) {
    assert.ok(text.includes(expected), expected);
  }
  assert.equal(container.all().filter((n) => String(n.className || '').split(' ').includes('score-card')).length, 3);
  assert.ok(container.all().some((n) => n.tagName === 'A' && n.textContent === 'job ad'));
});


test('source labels are readable for non-technical users', async () => {
  const { sourceLabel, reliabilityText } = await import('../lib/render.js');
  assert.equal(sourceLabel({ id: 'ev_0', url: 'https://www.infojobs.net/x' }), 'job ad');
  assert.equal(sourceLabel({ id: 'ev_3', url: 'https://www.worldsoftware.com/about' }), 'worldsoftware.com');
  assert.equal(sourceLabel({ id: 'ev_4', url: 'not a url' }), 'source');
  assert.equal(reliabilityText('independent'), 'independent source');
  assert.equal(reliabilityText('official'), 'official company source');
  assert.equal(reliabilityText('???'), 'source');
});

test('side-panel results: Trust, Candidate Fit and Personal Alignment with one-line notes', async () => {
  const { sidePanelResults } = await import('../lib/render.js');
  const rows = sidePanelResults({
    trust: { availability: 'available', trust_score: 82, scam_risk: 10, ghost_job_risk: 50, critical_flags: [] },
    fit: { availability: 'available', fit_score: 71, matching_skills: ['Python', 'SQL'], missing_or_unverified: ['Kafka'] },
    alignment: { availability: 'available', alignment_score: 64, matches: ['Remote'], conflicts: ['Salary', 'Hours'], dealbreakers: [] },
  });
  assert.deepEqual(rows.map((r) => [r.title, r.value, r.note, r.warning]), [
    ['Trust', '82', 'Scam: low risk · Ghost job: moderate risk', false],
    ['Candidate Fit', '71', '2 matching skills · 1 unverified', false],
    ['Personal Alignment', '64', '1 match · 2 conflicts', false],
  ]);
});

test('side-panel results: warnings, locked and unavailable engines', async () => {
  const { sidePanelResults, renderSidePanelResults } = await import('../lib/render.js');
  const rows = sidePanelResults({
    trust: { availability: 'available', trust_score: 12, scam_risk: 95, ghost_job_risk: 20, critical_flags: ['Fee request'] },
    fit: { availability: 'locked' },
    alignment: { availability: 'unavailable' },
  });
  assert.deepEqual(rows.map((r) => [r.value, r.note, r.warning]), [
    ['12', '1 critical warning — see the full report', true],
    ['—', 'Included in Plus and Pro', false],
    ['—', 'Answer the preferences questionnaire to see this', false],
  ]);
  const dealbreaker = sidePanelResults({ alignment: { availability: 'available', alignment_score: 20, dealbreakers: [{}, {}] } })[2];
  assert.equal(dealbreaker.note, '2 dealbreakers triggered');
  assert.equal(dealbreaker.warning, true);
  assert.equal(sidePanelResults({ fit: { availability: 'unavailable' } })[1].note, 'Upload your CV to see this');
  assert.equal(typeof renderSidePanelResults, 'function');
});
