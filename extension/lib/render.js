/**
 * Safe rendering helpers (ADR-011).
 *
 * Report content comes from job pages, research and LLM output, so it is
 * untrusted. Every string is written with `textContent`; this module never uses an
 * HTML-parsing DOM API. Links are only created for http(s)
 * URLs and always open with rel="noopener noreferrer".
 */

const LABELS = {
  strong_opportunity: 'Strong Opportunity',
  worth_considering: 'Worth Considering',
  proceed_with_caution: 'Proceed With Caution',
  low_priority: 'Low Priority',
  do_not_apply: 'Do Not Apply',
};

const AVAILABILITY_TEXT = {
  available: '',
  limited: 'Limited: some information was missing.',
  unavailable: 'Not available for this job.',
  not_implemented: 'Not analysed yet: this engine is still being built.',
};

/**
 * Create an element with text and children, never parsing HTML.
 * @param {Document} doc
 * @param {string} tag
 * @param {{ className?: string, text?: unknown, attrs?: Record<string, string> }} [options]
 * @param {Node[]} [children]
 */
export function el(doc, tag, { className, text, attrs } = {}, children = []) {
  const node = doc.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined && text !== null) node.textContent = String(text);
  for (const [name, value] of Object.entries(attrs || {})) node.setAttribute(name, value);
  for (const child of children) if (child) node.appendChild(child);
  return node;
}

/** @returns {boolean} True for absolute http(s) URLs. */
export function isSafeHref(value) {
  try {
    const url = new URL(String(value));
    return url.protocol === 'https:' || url.protocol === 'http:';
  } catch {
    return false;
  }
}

/** External link (http/https only), otherwise plain text. */
export function link(doc, href, text) {
  if (!isSafeHref(href)) return el(doc, 'span', { text: text || href });
  return el(doc, 'a', { text: text || href, attrs: { href: String(href), target: '_blank', rel: 'noopener noreferrer' } });
}

/** Human-readable label for a recommendation id. */
export function labelText(label) {
  return LABELS[label] || 'No recommendation yet';
}

function scoreText(value) {
  return value === null || value === undefined ? 'Not available' : `${value} / 100`;
}

/**
 * Turn a report payload into plain data for display (pure, unit-tested).
 * @param {object} report GET /reports/{id} payload.
 */
export function reportViewModel(report) {
  const job = report.job || {};
  const section = (name, value, rows) => ({
    title: name,
    availability: value.availability,
    note: AVAILABILITY_TEXT[value.availability] ?? '',
    rows,
  });
  return {
    isPlaceholder: Boolean(report.is_placeholder),
    title: job.title || 'Untitled job advertisement',
    subtitle: [job.company, job.location, job.work_mode].filter(Boolean).join(' · ') || job.domain || '',
    url: job.original_url,
    investigated: job.investigation_date,
    retrievalMethod: job.retrieval_method,
    label: labelText(report.recommendation?.label),
    explanation: report.recommendation?.explanation || '',
    confidence: report.recommendation?.confidence || null,
    sections: [
      section('Trust', report.trust || {}, [
        ['Trust score', scoreText(report.trust?.trust_score)],
        ['Scam risk', scoreText(report.trust?.scam_risk)],
        ['Ghost-job risk', scoreText(report.trust?.ghost_job_risk)],
        ['Employer transparency', scoreText(report.trust?.transparency)],
      ]),
      section('Candidate Fit', report.fit || {}, [['Fit score', scoreText(report.fit?.fit_score)]]),
      section('Personal Alignment', report.alignment || {}, [
        ['Alignment score', scoreText(report.alignment?.alignment_score)],
      ]),
    ],
    nextSteps: report.next_steps || [],
    disclosures: report.disclosures || [],
    evidence: (report.evidence || []).map((item) => ({ title: item.title || item.url, url: item.url, reliability: item.reliability })),
  };
}

/**
 * Render the report into `container` (replacing its content).
 * @param {Document} doc
 * @param {HTMLElement} container
 * @param {object} report
 */
export function renderReport(doc, container, report) {
  const vm = reportViewModel(report);
  container.replaceChildren();

  if (vm.isPlaceholder) {
    container.appendChild(
      el(doc, 'div', { className: 'banner' }, [
        el(doc, 'strong', { text: 'Placeholder report. ' }),
        el(doc, 'span', { text: 'The analysis engines are not implemented yet, so no scores or recommendation are shown.' }),
      ]),
    );
  }

  container.appendChild(
    el(doc, 'section', { className: 'card' }, [
      el(doc, 'h2', { text: vm.title }),
      el(doc, 'p', { className: 'muted', text: vm.subtitle }),
      el(doc, 'p', { className: 'small' }, [link(doc, vm.url, 'Open the original advertisement')]),
      el(doc, 'p', { className: 'muted small', text: `Investigated ${new Date(vm.investigated).toLocaleString()} · source: ${vm.retrievalMethod}` }),
    ]),
  );

  container.appendChild(
    el(doc, 'section', { className: 'card' }, [
      el(doc, 'h2', { text: 'Recommendation' }),
      el(doc, 'p', { className: 'label', text: vm.label }),
      el(doc, 'p', { text: vm.explanation }),
      vm.confidence ? el(doc, 'p', { className: 'muted small', text: `Confidence: ${vm.confidence}` }) : null,
    ]),
  );

  for (const sectionVm of vm.sections) {
    const rows = sectionVm.rows.map(([name, value]) =>
      el(doc, 'div', { className: 'row' }, [el(doc, 'span', { text: name }), el(doc, 'span', { className: 'value', text: value })]),
    );
    container.appendChild(
      el(doc, 'section', { className: 'card' }, [
        el(doc, 'h2', { text: sectionVm.title }),
        sectionVm.note ? el(doc, 'p', { className: 'muted small', text: sectionVm.note }) : null,
        ...rows,
      ]),
    );
  }

  const list = (title, items, map = (item) => el(doc, 'li', { text: item })) =>
    items.length ? el(doc, 'section', { className: 'card' }, [el(doc, 'h2', { text: title }), el(doc, 'ul', {}, items.map(map))]) : null;

  for (const block of [
    list('Suggested next steps', vm.nextSteps),
    list('Evidence', vm.evidence, (item) => el(doc, 'li', {}, [link(doc, item.url, item.title), el(doc, 'span', { className: 'muted small', text: ` (${item.reliability})` })])),
    list('What we could not check', vm.disclosures),
  ]) {
    if (block) container.appendChild(block);
  }
  return vm;
}
