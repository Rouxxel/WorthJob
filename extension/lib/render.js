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
  limited: 'Limited: based on part of the analysis only.',
  unavailable: 'Not available for this job.',
  not_implemented: 'Not analysed yet: this engine is still being built.',
  locked: 'Included in the Plus and Pro plans — upgrade in Settings to see this for new reports.',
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
const RELIABILITY_TEXT = {
  official: 'official company source',
  independent: 'independent source',
  advertisement: 'the job ad itself',
};

/** Human label for a source: "job ad" for the advertisement (ev_0), otherwise its website. */
export function sourceLabel(item) {
  if (!item) return 'source';
  if (item.id === 'ev_0' || item.source_type === 'job_page_self') return 'job ad';
  try {
    return new URL(item.url).hostname.replace(/^www\./, '');
  } catch {
    return 'source';
  }
}

/** Plain-language reliability ("independent source", …). */
export function reliabilityText(reliability) {
  return RELIABILITY_TEXT[reliability] || 'source';
}

export function link(doc, href, text, className) {
  const cls = className ? { className } : {};
  if (!isSafeHref(href)) return el(doc, 'span', { ...cls, text: text || href });
  return el(doc, 'a', { ...cls, text: text || href, attrs: { href: String(href), target: '_blank', rel: 'noopener noreferrer' } });
}

/** Human-readable label for a recommendation id. */
export function labelText(label) {
  return LABELS[label] || 'No recommendation yet';
}

function scoreText(value) {
  return value === null || value === undefined ? 'Not available' : `${value} / 100`;
}

/** Plain-language band for a 0–100 score (bands: low < 35, medium 35–64, high ≥ 65). */
export function bandText(value, higherIsWorse = true) {
  if (value === null || value === undefined) return 'Not available';
  const level = value >= 65 ? 'high' : value >= 35 ? 'medium' : 'low';
  if (higherIsWorse) return { low: 'Low risk', medium: 'Moderate risk', high: 'High risk' }[level];
  return { low: 'Limited', medium: 'Moderate', high: 'Good' }[level];
}

export const REQUIREMENT_STATES = {
  confirmed_by_cv: { group: 'matched', text: 'Confirmed by your CV' },
  confirmed_by_user: { group: 'matched', text: 'Confirmed by you' },
  partially_met: { group: 'gap', text: 'Partially met' },
  explicitly_lacking: { group: 'gap', text: "You don't have this" },
  not_mentioned: { group: 'unverified', text: 'Unverified: not in your profile' },
};

const STATUS_TEXT = { match: 'Match', conflict: 'Conflict', unknown: 'Unknown' };
const DEALBREAKER_TEXT = { triggered: 'Triggered', possible: 'Possible', clear: 'Clear', unknown: 'Unknown' };

/** Fit requirement chips grouped as matched / unverified / gaps. */
export function fitGroups(requirements = []) {
  const groups = { matched: [], unverified: [], gap: [] };
  for (const req of requirements) {
    const state = REQUIREMENT_STATES[req.state] || REQUIREMENT_STATES.not_mentioned;
    groups[state.group].push({ text: req.requirement, state: req.state, label: state.text, importance: req.importance, evidence: req.evidence || null });
  }
  return groups;
}

/** Alignment rows; a missing status is always shown as "Unknown", never blank. */
export function alignmentRows(dimensions = []) {
  return dimensions.map((d) => ({
    label: d.label || d.dimension,
    status: STATUS_TEXT[d.status] ? d.status : 'unknown',
    statusText: STATUS_TEXT[d.status] || 'Unknown',
    detail: d.detail || 'Unknown',
  }));
}

/** Dealbreaker badges. */
export function dealbreakerBadges(dealbreakers = []) {
  return dealbreakers.map((d) => ({
    label: d.label || d.id,
    status: DEALBREAKER_TEXT[d.status] ? d.status : 'unknown',
    statusText: DEALBREAKER_TEXT[d.status] || 'Unknown',
    detail: d.detail || '',
  }));
}

const TYPE_GROUPS = [
  ['verified_fact', 'Verified facts'],
  ['ai_interpretation', 'AI interpretation'],
  ['community_opinion', 'Community opinions'],
  ['unknown', 'Unknowns'],
];

/** Group findings by type, in display order, dropping empty groups. */
export function groupFindings(findings = []) {
  return TYPE_GROUPS.map(([type, title]) => ({ type, title, items: findings.filter((f) => f.type === type) })).filter(
    (group) => group.items.length,
  );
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
        ['Scam risk', `${scoreText(report.trust?.scam_risk)} · ${bandText(report.trust?.scam_risk)}`],
        ['Ghost-job risk', `${scoreText(report.trust?.ghost_job_risk)} · ${bandText(report.trust?.ghost_job_risk)}`],
        ['Employer transparency', `${scoreText(report.trust?.transparency)} · ${bandText(report.trust?.transparency, false)}`],
      ]),
      section('Candidate Fit', report.fit || {}, [['Fit score', scoreText(report.fit?.fit_score)]]),
      section('Personal Alignment', report.alignment || {}, [
        ['Alignment score', scoreText(report.alignment?.alignment_score)],
      ]),
    ],
    fit: {
      confidence: report.fit?.confidence || null,
      explanation: report.fit?.explanation || '',
      groups: fitGroups(report.fit?.requirements || []),
      relevantExperience: report.fit?.relevant_experience || [],
    },
    alignment: {
      confidence: report.alignment?.confidence || null,
      explanation: report.alignment?.explanation || '',
      rows: alignmentRows(report.alignment?.dimensions || []),
      dealbreakers: dealbreakerBadges(report.alignment?.dealbreakers || []),
    },
    trust: {
      confidence: report.trust?.confidence || null,
      criticalFlags: report.trust?.critical_flags || [],
      groups: groupFindings(report.trust?.findings || []),
      verificationSteps: report.trust?.verification_steps || [],
    },
    keyConcerns: report.recommendation?.key_concerns || [],
    keyPositives: report.recommendation?.key_positives || [],
    scores: scoreCards(report),
    explainability: report.explainability || null,
    nextSteps: report.next_steps || [],
    disclosures: report.disclosures || [],
    evidence: (report.evidence || []).map((item) => ({ title: item.title || item.url, url: item.url, reliability: item.reliability, label: sourceLabel(item) })),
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
    el(doc, 'section', { className: `card recommendation label-${report.recommendation?.label || 'none'}` }, [
      el(doc, 'h2', { text: 'Recommendation' }),
      el(doc, 'p', { className: 'label', text: vm.label }),
      el(doc, 'p', { text: vm.explanation }),
      vm.confidence ? el(doc, 'p', { className: 'muted small', text: `Confidence: ${vm.confidence}` }) : null,
    ]),
  );

  container.appendChild(
    el(
      doc,
      'div',
      { className: 'score-cards', attrs: { role: 'list' } },
      vm.scores.map((card) =>
        el(doc, 'div', { className: `score-card score-${card.key}`, attrs: { role: 'listitem' } }, [
          el(doc, 'span', { className: 'score-title', text: card.title }),
          el(doc, 'span', { className: 'score-value', text: card.value }),
          el(doc, 'span', { className: 'muted small', text: card.note }),
        ]),
      ),
    ),
  );

  const evidenceById = new Map((report.evidence || []).map((item) => [item.id, item]));
  const citation = (id) => {
    const item = evidenceById.get(id);
    return item
      ? link(doc, item.url, sourceLabel(item), 'source-chip')
      : el(doc, 'span', { className: 'source-chip muted', text: 'source' });
  };

  for (const sectionVm of vm.sections) {
    const rows = sectionVm.rows.map(([name, value]) =>
      el(doc, 'div', { className: 'row' }, [el(doc, 'span', { text: name }), el(doc, 'span', { className: 'value', text: value })]),
    );
    const extra = [];
    if (sectionVm.title === 'Trust' && sectionVm.availability === 'available') {
      if (vm.trust.confidence) extra.push(el(doc, 'p', { className: 'muted small', text: `Confidence: ${vm.trust.confidence}` }));
      if (vm.trust.criticalFlags.length) {
        extra.push(
          el(doc, 'div', { className: 'banner danger' }, [
            el(doc, 'strong', { text: 'Critical warning: ' }),
            el(doc, 'span', { text: vm.trust.criticalFlags.join(' ') }),
          ]),
        );
      }
      for (const group of vm.trust.groups) {
        extra.push(el(doc, 'h3', { text: group.title }));
        extra.push(
          el(
            doc,
            'ul',
            {},
            group.items.map((finding) =>
              el(doc, 'li', { className: `finding ${finding.direction}` }, [
                el(doc, 'span', { text: finding.statement }),
                ...(finding.evidence_ids || []).flatMap((id) => [el(doc, 'span', { text: ' ' }), citation(id)]),
                finding.why_it_matters ? el(doc, 'div', { className: 'muted small', text: finding.why_it_matters }) : null,
              ]),
            ),
          ),
        );
      }
      if (vm.trust.verificationSteps.length) {
        extra.push(el(doc, 'h3', { text: 'Verify before you apply' }));
        extra.push(el(doc, 'ol', {}, vm.trust.verificationSteps.map((step) => el(doc, 'li', { text: step }))));
      }
    }
    const usable = sectionVm.availability === 'available' || sectionVm.availability === 'limited';
    if (sectionVm.title === 'Candidate Fit' && usable) extra.push(...renderFit(doc, vm.fit));
    if (sectionVm.title === 'Personal Alignment' && usable) extra.push(...renderAlignment(doc, vm.alignment));
    container.appendChild(
      el(doc, 'section', { className: 'card' }, [
        el(doc, 'h2', { text: sectionVm.title }),
        sectionVm.note ? el(doc, 'p', { className: 'muted small', text: sectionVm.note }) : null,
        ...rows,
        ...extra,
      ]),
    );
  }

  const list = (title, items, map = (item) => el(doc, 'li', { text: item })) =>
    items.length ? el(doc, 'section', { className: 'card' }, [el(doc, 'h2', { text: title }), el(doc, 'ul', {}, items.map(map))]) : null;

  for (const block of [
    list('Suggested next steps', vm.nextSteps),
    list('Sources checked', vm.evidence, (item) =>
      el(doc, 'li', {}, [
        link(doc, item.url, item.title),
        el(doc, 'span', { className: 'muted small', text: ` · ${item.label} · ${reliabilityText(item.reliability)}` }),
      ]),
    ),
    list('What we could not check', vm.disclosures),
  ]) {
    if (block) container.appendChild(block);
  }
  const explain = renderExplainability(doc, vm.explainability, evidenceById);
  if (explain) container.appendChild(explain);
  container.appendChild(
    el(doc, 'p', {
      className: 'muted small disclaimer',
      text: 'WorthJob gives guidance, not a guarantee: scores are not a prediction of hiring success, and important information should be confirmed with the employer.',
    }),
  );
  return vm;
}


function chips(doc, title, items, className) {
  if (!items.length) return [];
  return [
    el(doc, 'h3', { text: title }),
    el(
      doc,
      'div',
      { className: 'chips' },
      items.map((item) =>
        el(doc, 'span', { className: `chip ${className}`, attrs: { title: item.label } }, [
          el(doc, 'span', { text: item.text }),
          item.importance === 'must' ? el(doc, 'span', { className: 'rank', text: 'required' }) : null,
        ]),
      ),
    ),
  ];
}

/** Fit details: confidence, matched / unverified / gap chips, relevant experience, explanation. */
export function renderFit(doc, fit) {
  const nodes = [];
  if (fit.confidence) nodes.push(el(doc, 'p', { className: 'muted small', text: `Confidence: ${fit.confidence}` }));
  nodes.push(...chips(doc, 'Matched', fit.groups.matched, 'selected'));
  nodes.push(...chips(doc, 'Unverified (not counted as missing)', fit.groups.unverified, ''));
  nodes.push(...chips(doc, 'Gaps', fit.groups.gap, 'lacking'));
  if (fit.relevantExperience.length) {
    nodes.push(el(doc, 'h3', { text: 'Relevant experience' }));
    nodes.push(el(doc, 'ul', {}, fit.relevantExperience.map((item) => el(doc, 'li', { text: item }))));
  }
  if (fit.explanation) nodes.push(el(doc, 'p', { className: 'muted small', text: fit.explanation }));
  return nodes;
}

/** Alignment details: confidence, matches/conflicts/unknowns table, dealbreaker badges, explanation. */
export function renderAlignment(doc, alignment) {
  const nodes = [];
  if (alignment.confidence) nodes.push(el(doc, 'p', { className: 'muted small', text: `Confidence: ${alignment.confidence}` }));
  if (alignment.rows.length) {
    nodes.push(
      el(doc, 'table', { className: 'alignment' }, [
        el(doc, 'tbody', {}, alignment.rows.map((row) =>
          el(doc, 'tr', { className: `status-${row.status}` }, [
            el(doc, 'th', { text: row.label, attrs: { scope: 'row' } }),
            el(doc, 'td', { className: 'status', text: row.statusText }),
            el(doc, 'td', { text: row.detail }),
          ]),
        )),
      ]),
    );
  }
  if (alignment.dealbreakers.length) {
    nodes.push(el(doc, 'h3', { text: 'Your dealbreakers' }));
    nodes.push(
      el(
        doc,
        'div',
        { className: 'chips' },
        alignment.dealbreakers.map((d) =>
          el(doc, 'span', { className: `badge badge-${d.status}`, attrs: { title: d.detail } }, [
            el(doc, 'span', { text: `${d.label}: ${d.statusText}` }),
          ]),
        ),
      ),
    );
  }
  if (alignment.explanation) nodes.push(el(doc, 'p', { className: 'muted small', text: alignment.explanation }));
  return nodes;
}


const AVAILABILITY_SHORT = { limited: 'Limited', unavailable: 'Not available', not_implemented: 'Not analysed', locked: 'Plus & Pro' };

/** The three independent score cards (PRD §10.1): always shown, even when unavailable. */
export function scoreCards(report) {
  const card = (key, title, score) => {
    const section = report[key] || {};
    const value = section[score];
    return {
      key,
      title,
      value: value === null || value === undefined ? '—' : String(value),
      note: value === null || value === undefined ? AVAILABILITY_SHORT[section.availability] || 'Not available' : section.confidence ? `Confidence: ${section.confidence}` : '',
    };
  };
  return [card('trust', 'Trust', 'trust_score'), card('fit', 'Candidate Fit', 'fit_score'), card('alignment', 'Personal Alignment', 'alignment_score')];
}

/** Compact summary for the side-panel result card. */
export function reportSummary(report) {
  const scores = scoreCards(report);
  return {
    label: labelText(report.recommendation?.label),
    labelId: report.recommendation?.label || null,
    confidence: report.recommendation?.confidence || null,
    scores: scores.map((s) => `${s.title.split(' ').at(-1)} ${s.value}`).join(' · '),
    topConcern: (report.recommendation?.key_concerns || [])[0] || null,
  };
}

const NOT_SHOWN = {
  fit: { unavailable: 'Upload your CV to see this', locked: 'Included in Plus and Pro' },
  alignment: { unavailable: 'Answer the preferences questionnaire to see this', locked: 'Included in Plus and Pro' },
};
const plural = (n, word, many = `${word}s`) => `${n} ${n === 1 ? word : many}`;

/**
 * Side-panel results: Trust, Candidate Fit and Personal Alignment, each with a one-line takeaway.
 * @returns {{ key: string, title: string, value: string, note: string, warning: boolean }[]}
 */
export function sidePanelResults(report) {
  const trust = report.trust || {};
  const fit = report.fit || {};
  const alignment = report.alignment || {};
  const has = (v) => v !== null && v !== undefined;
  const missing = (key, section) => NOT_SHOWN[key]?.[section.availability] || AVAILABILITY_SHORT[section.availability] || 'Not available';
  const flags = (trust.critical_flags || []).length;
  const dealbreakers = (alignment.dealbreakers || []).length;
  return [
    {
      key: 'trust',
      title: 'Trust',
      value: has(trust.trust_score) ? String(trust.trust_score) : '—',
      note: !has(trust.trust_score)
        ? missing('trust', trust)
        : flags
          ? `${plural(flags, 'critical warning')} — see the full report`
          : `Scam: ${bandText(trust.scam_risk).toLowerCase()} · Ghost job: ${bandText(trust.ghost_job_risk).toLowerCase()}`,
      warning: flags > 0,
    },
    {
      key: 'fit',
      title: 'Candidate Fit',
      value: has(fit.fit_score) ? String(fit.fit_score) : '—',
      note: has(fit.fit_score)
        ? `${plural((fit.matching_skills || []).length, 'matching skill')} · ${(fit.missing_or_unverified || []).length} unverified`
        : missing('fit', fit),
      warning: false,
    },
    {
      key: 'alignment',
      title: 'Personal Alignment',
      value: has(alignment.alignment_score) ? String(alignment.alignment_score) : '—',
      note: !has(alignment.alignment_score)
        ? missing('alignment', alignment)
        : dealbreakers
          ? `${plural(dealbreakers, 'dealbreaker')} triggered`
          : `${plural((alignment.matches || []).length, 'match', 'matches')} · ${plural((alignment.conflicts || []).length, 'conflict')}`,
      warning: dealbreakers > 0,
    },
  ];
}

/** DOM for sidePanelResults(): one row per engine (score on the right). */
export function renderSidePanelResults(doc, rows) {
  return el(
    doc,
    'div',
    { className: 'mini-results' },
    rows.map((row) =>
      el(doc, 'div', { className: `mini-result${row.warning ? ' warning' : ''}`, attrs: { 'data-engine': row.key } }, [
        el(doc, 'div', { className: 'mini-text' }, [
          el(doc, 'span', { className: 'mini-title', text: row.title }),
          el(doc, 'span', { className: 'mini-note', text: row.note }),
        ]),
        el(doc, 'span', { className: 'score-value mini-score', text: row.value }),
      ]),
    ),
  );
}

const EXPLAIN_GROUPS = [
  ['attractive', 'What looks good'],
  ['unsuitable', 'What may not suit you'],
  ['risks', 'Risks'],
  ['unknowns', 'Unknowns'],
];
const TYPE_TEXT = { verified_fact: 'verified', ai_interpretation: 'interpretation', community_opinion: 'community', unknown: 'unknown' };

/** Explainability block (PRD §10.4). */
export function renderExplainability(doc, block, evidenceById) {
  if (!block) return null;
  const children = [el(doc, 'h2', { text: 'Why this recommendation' })];
  const counts = block.counts_by_type || {};
  children.push(
    el(doc, 'p', {
      className: 'muted small',
      text: `Trust findings: ${counts.verified_fact || 0} verified, ${counts.ai_interpretation || 0} interpretation, ${counts.community_opinion || 0} community, ${counts.unknown || 0} unknown.`,
    }),
  );
  for (const [key, title] of EXPLAIN_GROUPS) {
    const items = block[key] || [];
    if (!items.length) continue;
    const details = el(doc, 'details', { attrs: key === 'unknowns' ? {} : { open: '' } }, [
      el(doc, 'summary', { text: `${title} (${items.length})` }),
      el(
        doc,
        'ul',
        {},
        items.map((item) =>
          el(doc, 'li', {}, [
            el(doc, 'span', { text: item.text }),
            el(doc, 'span', { className: 'muted small', text: ` · ${item.source}, ${TYPE_TEXT[item.type] || 'interpretation'}` }),
            ...(item.evidence_ids || []).flatMap((id) => {
              const evidence = evidenceById.get(id);
              return [el(doc, 'span', { text: ' ' }), evidence ? link(doc, evidence.url, sourceLabel(evidence), 'source-chip') : el(doc, 'span', { className: 'source-chip muted', text: 'source' })];
            }),
          ]),
        ),
      ),
    ]);
    children.push(details);
  }
  return el(doc, 'section', { className: 'card' }, children);
}
