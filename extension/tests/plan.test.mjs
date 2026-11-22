import assert from 'node:assert/strict';
import { test } from 'node:test';

import { planSummary, priceText } from '../lib/plan.js';

const FREE = { id: 'free', label: 'Free', daily_limit: 5, used_today: 2, remaining_today: 3, upgrade_available: true, upgrade_label: 'Plus', upgrade_price_eur_month: 1.99 };

test('free plan usage and upgrade offer', () => {
  assert.deepEqual(planSummary(FREE), { label: 'Free', usage: '3 of 5 free analyses left today', exhausted: false, upgrade: 'Unlimited with Plus · €1.99/month' });
  const out = planSummary({ ...FREE, used_today: 5, remaining_today: 0 });
  assert.equal(out.exhausted, true);
  assert.match(out.usage, /No free analyses left today \(5\/day\)/);
});

test('plus plan is unlimited and has no upgrade', () => {
  const out = planSummary({ id: 'plus', label: 'Plus', daily_limit: null, used_today: 12, remaining_today: null, upgrade_available: false });
  assert.deepEqual(out, { label: 'Plus', usage: 'Plus plan · unlimited analyses', exhausted: false, upgrade: null });
  assert.equal(planSummary(null).usage, '');
  assert.equal(priceText(1.99), '€1.99/month');
  assert.equal(priceText(undefined), '');
});
