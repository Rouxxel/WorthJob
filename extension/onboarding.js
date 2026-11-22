/**
 * WorthJob onboarding (PRD §4.1 steps 2–3, §12.3): privacy disclosure → CV upload
 * (optional) → review the extracted profile → preferences questionnaire.
 *
 * Opened after registration and from Settings; `?step=cv|profile|preferences`
 * jumps to a step. Every step is skippable. All DOM is built with textContent.
 */

import { createApiClient } from './lib/api.js';
import { createAuth } from './lib/auth.js';
import { getBackendBaseUrl } from './lib/config.js';
import { createPoller } from './lib/poller.js';
import {
  addSkill,
  answersFromPreferences,
  buildPreferences,
  markLacking,
  parseTextList,
  removeSkill,
  toggleMulti,
  toggleRanked,
  unmarkLacking,
} from './lib/profile.js';
import { el } from './lib/render.js';
import { createStorage } from './lib/storage.js';
import { attachSilentHealthPing, createSilentHealthPing } from './lib/health_ping.js';

const storage = createStorage();
attachSilentHealthPing(document, createSilentHealthPing({ getBaseUrl: () => getBackendBaseUrl(storage) }));
let auth;
const api = createApiClient({
  getBaseUrl: () => getBackendBaseUrl(storage),
  getToken: () => auth.getToken(),
  onUnauthorized: () => auth.logout().then(() => showSignedOut()),
});
auth = createAuth({ api, storage });

const content = document.getElementById('content');
const stepsNav = document.getElementById('steps');
const PRIVACY_KEY = 'privacyAcknowledgedAt';

const state = { profile: null, catalogue: null, answers: {}, candidate: null, step: 0, steps: [] };

const cvPoller = createPoller({
  fetchStatus: async () => {
    const cv = await api.get('/profile/cv');
    return { ...cv, status: cv.status === 'uploaded' ? 'parsing' : 'completed' };
  },
  initialMs: 1500,
  maxMs: 4000,
});

function card(children) {
  return el(document, 'section', { className: 'card' }, children);
}

function status(text, kind) {
  return el(document, 'p', { className: `status${kind ? ' ' + kind : ''}`, text });
}

function button(text, onClick, className = 'btn btn-primary') {
  const node = el(document, 'button', { className, text, attrs: { type: 'button' } });
  node.addEventListener('click', onClick);
  return node;
}

function actions(...buttons) {
  return el(document, 'div', { className: 'actions' }, buttons);
}

function showSignedOut() {
  stepsNav.replaceChildren();
  content.replaceChildren(card([status('Please sign in from the WorthJob side panel first, then reopen this page.', 'error')]));
}

function go(index) {
  state.step = Math.max(0, Math.min(index, state.steps.length - 1));
  stepsNav.replaceChildren(
    ...state.steps.map((step, i) => {
      const node = button(step.title, () => go(i), `step${i === state.step ? ' active' : ''}`);
      node.setAttribute('aria-current', i === state.step ? 'step' : 'false');
      return node;
    }),
  );
  content.replaceChildren(state.steps[state.step].render());
  window.scrollTo(0, 0);
}

const next = () => go(state.step + 1);

// --- Step: privacy -------------------------------------------------------------------------

function renderPrivacy() {
  const points = [
    'WorthJob analyses job advertisements you submit and researches the employer on the public web (Tavily).',
    'Job text and, if you upload one, your CV are processed by Google Gemini to extract structured information. Contact details are removed from your CV before it is sent.',
    'Your CV is stored privately and is never shared. You can replace or delete it at any time; deleting it also deletes the profile extracted from it.',
    'We never use protected characteristics (such as age, gender or nationality) in your profile or analysis.',
    'Reports are guidance, not hiring predictions. Always verify important information yourself.',
  ];
  return card([
    el(document, 'h2', { className: 'card-title', text: 'How WorthJob uses your data' }),
    el(document, 'ul', { className: 'disclosure' }, points.map((text) => el(document, 'li', { text }))),
    actions(
      button('I understand, continue', async () => {
        await storage.set(PRIVACY_KEY, new Date().toISOString());
        next();
      }),
    ),
  ]);
}

// --- Step: CV ----------------------------------------------------------------------------------

function renderCv() {
  const cv = state.profile?.cv;
  const message = status(
    cv
      ? cv.status === 'parsed'
        ? `Current CV: ${cv.original_filename} (analysed).`
        : cv.status === 'failed'
          ? cv.parse_error || 'We couldn\u2019t analyse this CV.'
          : `Current CV: ${cv.original_filename} (analysing…).`
      : 'Optional. Without a CV, Candidate Fit will be limited.',
    cv?.status === 'failed' ? 'error' : '',
  );
  const input = el(document, 'input', { attrs: { type: 'file', accept: 'application/pdf,.pdf', id: 'cvFile' } });
  const upload = button(cv ? 'Replace CV' : 'Upload CV', async () => {
    const file = input.files && input.files[0];
    if (!file) return setMessage('Choose a PDF file first.', 'error');
    const form = new FormData();
    form.append('file', file, file.name);
    upload.disabled = true;
    setMessage('Uploading…');
    try {
      await api.upload('/profile/cv', form);
      setMessage('Analysing your CV…');
      await cvPoller.start('cv');
      await reload();
      const parsed = state.profile.cv?.status === 'parsed';
      setMessage(parsed ? 'Done! Review the extracted profile next.' : state.profile.cv?.parse_error || 'Analysis failed.', parsed ? 'success' : 'error');
      if (parsed) next();
    } catch (error) {
      setMessage(error.message || 'Upload failed.', 'error');
    } finally {
      upload.disabled = false;
    }
  });
  function setMessage(text, kind) {
    message.textContent = text;
    message.className = `status${kind ? ' ' + kind : ''}`;
  }
  return card([
    el(document, 'h2', { className: 'card-title', text: 'Your CV (PDF)' }),
    el(document, 'p', { className: 'muted small', text: 'PDF only, up to 5 MB. Scanned images can\u2019t be read; use a text-based PDF.' }),
    el(document, 'label', { className: 'field' }, [el(document, 'span', { text: 'Choose file' }), input]),
    message,
    actions(upload, button('Skip for now', next, 'btn btn-secondary')),
  ]);
}

// --- Step: profile review ------------------------------------------------------------------------

function renderReview() {
  if (!state.candidate) {
    return card([
      el(document, 'h2', { className: 'card-title', text: 'Review your profile' }),
      el(document, 'p', { className: 'muted', text: 'Upload a CV first to see your extracted profile. You can still add skills you have:' }),
      skillEditor(),
      saveProfileActions(),
    ]);
  }
  return card([
    el(document, 'h2', { className: 'card-title', text: 'Review your extracted profile' }),
    el(document, 'p', { className: 'muted small', text: 'Remove anything wrong, add missing skills, and mark skills you don\u2019t have so WorthJob never assumes them.' }),
    skillEditor(),
    careerGoals(),
    saveProfileActions(),
  ]);
}

function skillEditor() {
  const profile = state.candidate || { skills: [], explicitly_lacking_skills: [] };
  state.candidate = profile;
  const wrap = el(document, 'div');
  const draw = () => {
    const skills = el(
      document,
      'div',
      { className: 'chips' },
      (state.candidate.skills || []).map((skill) => {
        const chip = el(document, 'span', { className: 'chip selected' }, [el(document, 'span', { text: skill.name })]);
        const lacking = button("don't have", () => {
          state.candidate = markLacking(state.candidate, skill.name);
          draw();
        }, 'chip-action');
        const remove = button('\u00d7', () => {
          state.candidate = removeSkill(state.candidate, skill.name);
          draw();
        }, 'chip-action');
        remove.setAttribute('aria-label', `Remove ${skill.name}`);
        chip.append(lacking, remove);
        return chip;
      }),
    );
    const lackingChips = el(
      document,
      'div',
      { className: 'chips' },
      (state.candidate.explicitly_lacking_skills || []).map((name) => {
        const chip = el(document, 'span', { className: 'chip lacking' }, [el(document, 'span', { text: name })]);
        chip.append(button('undo', () => {
          state.candidate = unmarkLacking(state.candidate, name);
          draw();
        }, 'chip-action'));
        return chip;
      }),
    );
    const input = el(document, 'input', { attrs: { type: 'text', maxlength: '80', placeholder: 'Add a skill, then press Enter' } });
    input.addEventListener('keydown', (event) => {
      if (event.key === 'Enter') {
        event.preventDefault();
        state.candidate = addSkill(state.candidate, input.value);
        draw();
      }
    });
    wrap.replaceChildren(
      el(document, 'h3', { text: 'Skills you have' }),
      skills,
      el(document, 'label', { className: 'field' }, [el(document, 'span', { text: 'Add a skill' }), input]),
      el(document, 'h3', { text: 'Skills you don\u2019t have' }),
      (state.candidate.explicitly_lacking_skills || []).length
        ? lackingChips
        : el(document, 'p', { className: 'muted small', text: 'None marked.' }),
    );
  };
  draw();
  return wrap;
}

function careerGoals() {
  const area = el(document, 'textarea', { attrs: { id: 'careerGoals', rows: '3', maxlength: '2000' } });
  area.value = state.profile?.career_goals || '';
  return el(document, 'label', { className: 'field' }, [el(document, 'span', { text: 'Career goals (optional)' }), area]);
}

function saveProfileActions() {
  const message = status('');
  const save = button('Save and continue', async () => {
    save.disabled = true;
    try {
      const goals = document.getElementById('careerGoals');
      const body = { candidate_profile: state.candidate };
      if (goals) body.career_goals = goals.value.trim() || null;
      state.profile = await api.put('/profile', body);
      state.candidate = state.profile.candidate_profile;
      next();
    } catch (error) {
      message.textContent = error.message || 'Could not save.';
      message.className = 'status error';
    } finally {
      save.disabled = false;
    }
  });
  return el(document, 'div', {}, [message, actions(save, button('Skip', next, 'btn btn-secondary'))]);
}

// --- Steps: questionnaire sections ---------------------------------------------------------------

function renderField(field) {
  const value = state.answers[field.id];
  const label = el(document, 'h3', { text: field.label });
  if (field.type === 'multi' || field.type === 'ranked' || field.type === 'single') {
    const chips = el(document, 'div', { className: 'chips', attrs: { role: field.type === 'single' ? 'radiogroup' : 'group' } });
    const draw = () => {
      const current = state.answers[field.id];
      chips.replaceChildren(
        ...field.options.map((option) => {
          const selected = field.type === 'single' ? current === option.id : (current || []).includes(option.id);
          const rank = field.type === 'ranked' && selected ? (current || []).indexOf(option.id) + 1 : null;
          const chip = button(option.label, () => {
            if (field.type === 'single') state.answers[field.id] = current === option.id ? null : option.id;
            else if (field.type === 'ranked') state.answers[field.id] = toggleRanked(current, option.id, field.max_items);
            else state.answers[field.id] = toggleMulti(current, option.id, field.exclusive);
            draw();
          }, `chip${selected ? ' selected' : ''}`);
          chip.setAttribute('aria-pressed', String(selected));
          if (rank) chip.append(el(document, 'span', { className: 'rank', text: `#${rank}` }));
          return chip;
        }),
      );
    };
    draw();
    const hint = field.type === 'ranked' ? el(document, 'p', { className: 'muted small', text: `Pick up to ${field.max_items}, most important first.` }) : null;
    return el(document, 'div', {}, [label, hint, chips]);
  }
  if (field.type === 'text_list') {
    const input = el(document, 'input', { attrs: { type: 'text', placeholder: 'Separate entries with commas' } });
    input.value = (value || []).join(', ');
    input.addEventListener('input', () => {
      state.answers[field.id] = parseTextList(input.value, field.max_items);
    });
    return el(document, 'label', { className: 'field' }, [el(document, 'span', { text: field.label }), input]);
  }
  if (field.type === 'salary') {
    const salary = { currency: field.defaults.currency, period: field.defaults.period, ...(value || {}) };
    state.answers.salary = salary;
    const number = (key, text) => {
      const input = el(document, 'input', { attrs: { type: 'number', min: '0', step: '1000', inputmode: 'numeric' } });
      input.value = salary[key] ?? '';
      input.addEventListener('input', () => {
        salary[key] = input.value;
      });
      return el(document, 'label', { className: 'field' }, [el(document, 'span', { text }), input]);
    };
    const select = (key, options, text) => {
      const node = el(document, 'select', {}, options.map((o) => el(document, 'option', { text: o.label, attrs: { value: o.id } })));
      node.value = salary[key];
      node.addEventListener('change', () => {
        salary[key] = node.value;
      });
      return el(document, 'label', { className: 'field' }, [el(document, 'span', { text }), node]);
    };
    return el(document, 'div', {}, [
      label,
      el(document, 'div', { className: 'row-inputs' }, [
        number('minimum', 'Minimum acceptable'),
        number('preferred', 'Preferred'),
        select('currency', field.currencies.map((c) => ({ id: c, label: c })), 'Currency'),
        select('period', field.periods, 'Period'),
      ]),
    ]);
  }
  return el(document, 'p', { className: 'muted', text: field.label });
}

function renderSection(section, isLast) {
  return () => {
    const message = status('');
    const save = async (advance) => {
      try {
        state.profile = await api.put('/profile/preferences', buildPreferences(state.answers, state.catalogue));
        if (advance) next();
        else message.textContent = 'Saved.';
      } catch (error) {
        message.textContent = error.message || 'Could not save your answers.';
        message.className = 'status error';
      }
    };
    return card([
      el(document, 'h2', { className: 'card-title', text: section.title }),
      ...section.fields.map(renderField),
      message,
      actions(
        button(isLast ? 'Save and finish' : 'Save and continue', () => save(true)),
        button('Skip this section', next, 'btn btn-secondary'),
      ),
    ]);
  };
}

function renderDone() {
  const c = state.profile?.completeness;
  return card([
    el(document, 'h2', { className: 'card-title', text: 'All set' }),
    el(document, 'p', { text: c ? `Your profile is ${c.percent}% complete.` : 'Your profile is saved.' }),
    el(document, 'p', { className: 'muted', text: 'You can change your CV, profile and preferences anytime from Settings. Your saved preferences are never changed automatically.' }),
    actions(button('Close', () => window.close())),
  ]);
}

// --- Boot ------------------------------------------------------------------------------------------

async function reload() {
  state.profile = await api.get('/profile');
  state.candidate = state.profile.candidate_profile;
  state.answers = answersFromPreferences(state.profile.preferences);
}

async function init() {
  if (!(await auth.getToken())) return showSignedOut();
  try {
    [state.catalogue] = await Promise.all([api.get('/profile/questionnaire'), reload()]);
  } catch (error) {
    content.replaceChildren(card([status(error.message || 'Could not load your profile.', 'error')]));
    return;
  }
  const sections = state.catalogue.sections;
  state.steps = [
    { id: 'privacy', title: 'Privacy', render: renderPrivacy },
    { id: 'cv', title: 'CV', render: renderCv },
    { id: 'profile', title: 'Review', render: renderReview },
    ...sections.map((section, i) => ({ id: section.id, title: section.title, render: renderSection(section, i === sections.length - 1) })),
    { id: 'done', title: 'Done', render: renderDone },
  ];
  const requested = new URLSearchParams(window.location.search).get('step');
  const acknowledged = await storage.get(PRIVACY_KEY);
  const target =
    requested === 'preferences'
      ? state.steps.findIndex((s) => s.id === sections[0].id)
      : state.steps.findIndex((s) => s.id === requested);
  go(target > 0 && acknowledged ? target : acknowledged ? 1 : 0);
}

init();
