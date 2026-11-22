import assert from 'node:assert/strict';
import { test } from 'node:test';

import { captureActiveTab, extractJobPageContent, isManualOnlyUrl, MAX_CAPTURE_CHARS } from '../lib/page_capture.js';

const AD_TEXT = 'Software Engineer AWS Big Data (remoto). Requisitos: Python, Spark, AWS, 3 años de experiencia. ' + 'Ofrecemos teletrabajo, formación y salario competitivo. '.repeat(5);

function fakePage({ jsonLd = [], mainText = AD_TEXT, href = 'https://www.infojobs.net/madrid/x/of-id1', title = 'Oferta' } = {}) {
  const scripts = jsonLd.map((data) => ({ textContent: typeof data === 'string' ? data : JSON.stringify(data) }));
  globalThis.document = {
    title,
    body: { innerText: 'nav menu ' + mainText },
    querySelectorAll: (selector) => (selector.includes('ld+json') ? scripts : []),
    querySelector: () => ({ innerText: mainText }),
  };
  globalThis.location = { href };
}

test('manual-only sites (LinkedIn) are recognised', () => {
  assert.equal(isManualOnlyUrl('https://www.linkedin.com/jobs/view/1/'), true);
  assert.equal(isManualOnlyUrl('https://de.linkedin.com/jobs/view/1/'), true);
  assert.equal(isManualOnlyUrl('https://www.infojobs.net/x'), false);
  assert.equal(isManualOnlyUrl('https://notlinkedin.com/x'), false);
  assert.equal(isManualOnlyUrl('not a url'), false);
});

test('page extraction puts JSON-LD JobPosting first, then the main visible text', () => {
  fakePage({
    jsonLd: [
      'not json',
      { '@type': 'Organization', name: 'Ignored' },
      {
        '@type': 'JobPosting',
        title: 'Software Engineer AWS',
        hiringOrganization: { name: 'Acme S.L.' },
        jobLocation: { address: { addressLocality: 'Madrid', addressCountry: 'ES' } },
        employmentType: ['FULL_TIME'],
        datePosted: '2026-11-01',
        description: '<p>Build <b>data</b> pipelines&nbsp;on AWS.</p>',
      },
    ],
  });
  const page = extractJobPageContent();
  assert.equal(page.url, 'https://www.infojobs.net/madrid/x/of-id1');
  assert.ok(page.text.startsWith('Software Engineer AWS\nAcme S.L.\nMadrid, ES\nEmployment type: FULL_TIME\nPosted: 2026-11-01\nBuild data pipelines on AWS.'));
  assert.ok(page.text.includes('Requisitos: Python'), 'short JSON-LD: visible text is added');
  assert.ok(!page.text.includes('<p>'));

  // A full JSON-LD description is sent alone (no menus or page clutter: fewer LLM tokens)
  fakePage({ jsonLd: [{ '@type': 'JobPosting', title: 'Data Engineer', description: `<p>${'Build pipelines. '.repeat(40)}</p>` }], mainText: 'MENU Inicio Empresas ' + AD_TEXT });
  const rich = extractJobPageContent();
  assert.ok(rich.text.startsWith('Data Engineer\nBuild pipelines.'));
  assert.ok(!rich.text.includes('MENU'));
  fakePage({ mainText: 'x'.repeat(50000) });
  assert.equal(extractJobPageContent().text.length, 30000);
});

function mockChrome({ tab, result, throws } = {}) {
  return {
    tabs: { query: async () => (tab === null ? [] : [tab || { id: 7, url: 'https://www.infojobs.net/madrid/x/of-id1' }]) },
    scripting: {
      executeScript: async () => {
        if (throws) throw new Error('Cannot access contents of the page');
        return [{ result: result || { url: 'https://www.infojobs.net/madrid/x/of-id1', title: 'Oferta', text: AD_TEXT } }];
      },
    },
  };
}

test('captureActiveTab returns the page text, or a clear reason it cannot', async () => {
  const ok = await captureActiveTab(mockChrome());
  assert.deepEqual([ok.ok, ok.url], [true, 'https://www.infojobs.net/madrid/x/of-id1']);
  assert.ok(ok.text.length <= MAX_CAPTURE_CHARS);

  assert.equal((await captureActiveTab(mockChrome({ tab: null }))).code, 'NO_TAB');
  assert.equal((await captureActiveTab(mockChrome({ tab: { id: 1, url: 'chrome://extensions/' } }))).code, 'NOT_A_WEB_PAGE');
  const noAccess = await captureActiveTab(mockChrome({ tab: { id: 1 }, throws: true }));
  assert.equal(noAccess.code, 'NO_ACCESS');
  assert.match(noAccess.message, /toolbar icon/);
  assert.equal((await captureActiveTab(mockChrome({ result: { url: 'https://x.example/a', text: 'Sign in' } }))).code, 'TOO_LITTLE_TEXT');
});

test('LinkedIn is never read, even when the tab URL is only known after injection', async () => {
  let injected = false;
  const linkedInTab = mockChrome({ tab: { id: 3, url: 'https://www.linkedin.com/jobs/view/4487841532/' } });
  linkedInTab.scripting.executeScript = async () => {
    injected = true;
    return [];
  };
  assert.equal((await captureActiveTab(linkedInTab)).code, 'MANUAL_ONLY');
  assert.equal(injected, false);
  const hiddenUrl = mockChrome({ tab: { id: 3 }, result: { url: 'https://de.linkedin.com/jobs/view/1/', text: AD_TEXT } });
  assert.equal((await captureActiveTab(hiddenUrl)).code, 'MANUAL_ONLY');
});
