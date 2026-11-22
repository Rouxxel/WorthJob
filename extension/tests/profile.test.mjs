import assert from 'node:assert/strict';
import { test } from 'node:test';

import {
  addSkill,
  answersFromPreferences,
  buildPreferences,
  completenessHint,
  markLacking,
  parseTextList,
  removeSkill,
  toggleMulti,
  toggleRanked,
  unmarkLacking,
} from '../lib/profile.js';

const CATALOGUE = {
  sections: [
    {
      id: 'career',
      fields: [
        { id: 'desired_titles', type: 'text_list', max_items: 10 },
        { id: 'work_modes', type: 'multi', options: [{ id: 'remote' }, { id: 'hybrid' }] },
        { id: 'relocation', type: 'single', options: [{ id: 'yes' }, { id: 'no' }] },
      ],
    },
    {
      id: 'conditions',
      fields: [{ id: 'salary', type: 'salary', defaults: { currency: 'EUR', period: 'annual_gross' } }],
    },
    { id: 'values', fields: [{ id: 'values', type: 'ranked', max_items: 2, options: [] }] },
  ],
};

test('multi-select toggles respect the exclusive option', () => {
  assert.deepEqual(toggleMulti([], 'agile'), ['agile']);
  assert.deepEqual(toggleMulti(['agile'], 'agile'), []);
  assert.deepEqual(toggleMulti(['agile', 'scrum'], 'no_preference', 'no_preference'), ['no_preference']);
  assert.deepEqual(toggleMulti(['no_preference'], 'kanban', 'no_preference'), ['kanban']);
  assert.deepEqual(toggleMulti(undefined, 'x'), ['x']);
});

test('ranked selection keeps click order and the maximum', () => {
  let values = toggleRanked([], 'autonomy', 2);
  values = toggleRanked(values, 'stability', 2);
  assert.deepEqual(toggleRanked(values, 'innovation', 2), ['autonomy', 'stability']);
  assert.deepEqual(toggleRanked(values, 'autonomy', 2), ['stability']);
});

test('text lists are split, trimmed, deduplicated and capped', () => {
  assert.deepEqual(parseTextList(' Data Engineer, data engineer ,\nAnalytics Engineer,, '), ['Data Engineer', 'Analytics Engineer']);
  assert.equal(parseTextList(Array.from({ length: 20 }, (_, i) => `t${i}`).join(','), 10).length, 10);
  assert.equal(parseTextList('x'.repeat(100))[0].length, 80);
  assert.deepEqual(parseTextList(''), []);
});

test('preferences payload drops skipped answers and fills salary defaults', () => {
  const body = buildPreferences(
    {
      desired_titles: ['Data Engineer'],
      work_modes: [],
      relocation: null,
      salary: { minimum: '55 000', preferred: '', currency: '', period: '' },
      values: ['autonomy'],
      unknown_field: ['x'],
    },
    CATALOGUE,
  );
  assert.deepEqual(body, {
    desired_titles: ['Data Engineer'],
    salary: { minimum: 55000, preferred: null, currency: 'EUR', period: 'annual_gross' },
    values: ['autonomy'],
  });
  assert.deepEqual(buildPreferences({ salary: { minimum: 'abc' } }, CATALOGUE), {});
  assert.deepEqual(buildPreferences({ relocation: 'yes' }, CATALOGUE), { relocation: 'yes' });
});

test('answers are copied from saved preferences (no shared references)', () => {
  const saved = { work_modes: ['remote'] };
  const answers = answersFromPreferences(saved);
  answers.work_modes.push('hybrid');
  assert.deepEqual(saved.work_modes, ['remote']);
  assert.deepEqual(answersFromPreferences(null), {});
});

test('skill editing: remove, mark as not had, undo, add', () => {
  let profile = { skills: [{ name: 'Python', source: 'cv' }, { name: 'Kubernetes', source: 'cv' }], explicitly_lacking_skills: [] };
  profile = markLacking(profile, 'kubernetes');
  assert.deepEqual(profile.skills.map((s) => s.name), ['Python']);
  assert.deepEqual(profile.explicitly_lacking_skills, ['kubernetes']);
  profile = addSkill(profile, ' Kubernetes ');
  assert.deepEqual(profile.explicitly_lacking_skills, []);
  assert.deepEqual(profile.skills.at(-1), { name: 'Kubernetes', source: 'user', level: null });
  assert.equal(addSkill(profile, 'python').skills.length, 2);
  assert.equal(addSkill(profile, '   '), profile);
  profile = removeSkill(profile, 'PYTHON');
  assert.deepEqual(profile.skills.map((s) => s.name), ['Kubernetes']);
  assert.deepEqual(unmarkLacking({ explicitly_lacking_skills: ['Go'] }, 'go').explicitly_lacking_skills, []);
});

test('completeness hint', () => {
  assert.equal(completenessHint({ has_cv: true, profile_reviewed: true, preferences_completed: true, percent: 100 }), null);
  assert.match(completenessHint({ has_cv: false, profile_reviewed: false, preferences_completed: false, percent: 0 }), /upload your CV and answer/);
  assert.match(completenessHint({ has_cv: true, profile_reviewed: false, preferences_completed: true, percent: 80 }), /80% complete.*review your extracted profile/);
  assert.equal(completenessHint(null), null);
});
