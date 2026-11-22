/**
 * Pure helpers for onboarding and settings (no DOM, unit-tested in Node).
 *
 * - Questionnaire answers: multi-select toggles (with an exclusive option such as
 *   "no_preference"), ranked selections, free-text lists, salary, payload building.
 * - Candidate-profile editing: remove a skill, mark it as "don't have",
 *   add a skill, undo "don't have" (PRD §6.2 skill states).
 */

/** Toggle an option in a multi-select; an `exclusive` option clears the others (and vice versa). */
export function toggleMulti(values, id, exclusive) {
  const current = Array.isArray(values) ? values : [];
  if (current.includes(id)) return current.filter((v) => v !== id);
  if (exclusive && id === exclusive) return [id];
  return [...current.filter((v) => v !== exclusive), id];
}

/** Toggle an option in a ranked list (order = click order), up to `max` entries. */
export function toggleRanked(values, id, max = 5) {
  const current = Array.isArray(values) ? values : [];
  if (current.includes(id)) return current.filter((v) => v !== id);
  return current.length >= max ? current : [...current, id];
}

/** Parse comma- or newline-separated text into unique trimmed entries (max items, 80 chars each). */
export function parseTextList(text, max = 10) {
  const seen = new Set();
  const out = [];
  for (const raw of String(text || '').split(/[,\n]/)) {
    const item = raw.trim().slice(0, 80);
    const key = item.toLowerCase();
    if (item && !seen.has(key)) {
      seen.add(key);
      out.push(item);
    }
  }
  return out.slice(0, max);
}

function toNumber(value) {
  if (value === '' || value === null || value === undefined) return null;
  const number = Number(String(value).replace(/[\s,]/g, ''));
  return Number.isFinite(number) && number >= 0 ? number : null;
}

/**
 * Build the PUT /profile/preferences body from the answers, keeping only fields
 * in the catalogue and dropping empty answers (skipped questions).
 */
export function buildPreferences(answers, catalogue) {
  const body = {};
  for (const section of catalogue.sections || []) {
    for (const field of section.fields) {
      const value = answers[field.id];
      if (field.type === 'salary') {
        const minimum = toNumber(value?.minimum);
        const preferred = toNumber(value?.preferred);
        if (minimum !== null || preferred !== null) {
          body.salary = {
            minimum,
            preferred,
            currency: value?.currency || field.defaults.currency,
            period: value?.period || field.defaults.period,
          };
        }
      } else if (field.type === 'single') {
        if (value) body[field.id] = value;
      } else if (Array.isArray(value) && value.length) {
        body[field.id] = value;
      }
    }
  }
  return body;
}

/** Answers object initialised from saved preferences (for editing later). */
export function answersFromPreferences(preferences) {
  return preferences ? JSON.parse(JSON.stringify(preferences)) : {};
}

const sameSkill = (a, b) => a.trim().toLowerCase() === b.trim().toLowerCase();

/** Remove a skill from the profile (it becomes "not mentioned"). */
export function removeSkill(profile, name) {
  return { ...profile, skills: (profile.skills || []).filter((s) => !sameSkill(s.name, name)) };
}

/** Mark a skill as one the user explicitly doesn't have. */
export function markLacking(profile, name) {
  const lacking = (profile.explicitly_lacking_skills || []).filter((s) => !sameSkill(s, name));
  return { ...removeSkill(profile, name), explicitly_lacking_skills: [...lacking, name.trim()] };
}

/** Undo "don't have". */
export function unmarkLacking(profile, name) {
  return {
    ...profile,
    explicitly_lacking_skills: (profile.explicitly_lacking_skills || []).filter((s) => !sameSkill(s, name)),
  };
}

/** Add a skill the user has (source "user"); ignores duplicates and clears "don't have". */
export function addSkill(profile, name) {
  const trimmed = String(name || '').trim().slice(0, 80);
  if (!trimmed) return profile;
  const base = unmarkLacking(profile, trimmed);
  if ((base.skills || []).some((s) => sameSkill(s.name, trimmed))) return base;
  return { ...base, skills: [...(base.skills || []), { name: trimmed, source: 'user', level: null }] };
}

/** Short hint for the side panel, or null when the profile is complete. */
export function completenessHint(completeness) {
  if (!completeness) return null;
  const missing = [];
  if (!completeness.has_cv) missing.push('upload your CV');
  else if (!completeness.profile_reviewed) missing.push('review your extracted profile');
  if (!completeness.preferences_completed) missing.push('answer the preferences questionnaire');
  if (!missing.length) return null;
  return `Your profile is ${completeness.percent}% complete. To get Fit and Alignment insights, ${missing.join(' and ')}.`;
}
