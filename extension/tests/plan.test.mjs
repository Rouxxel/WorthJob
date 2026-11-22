import assert from 'node:assert/strict';
import { test } from 'node:test';

import { isUpgrade, planSummary, priceText } from '../lib/plan.js';

const FREE = { id: 'free', label: 'Free', daily_limit: 5, used_today: 2, remaining_today: 3, upgrade_available: true, upgrade_label: 'Plus', upgrade_price_eur_month: 1.99, upgrade_daily_limit: 25 };

test('free: usage and the Plus offer', () => {
  assert.deepEqual(planSummary(FREE), { label: 'Free', usage: 'Free: 3 of 5 analyses left today', exhausted: false, upgrade: '25 a day with Plus · €1.99/month' });
  const out = planSummary({ ...FREE, used_today: 5, remaining_today: 0 });
  assert.equal(out.exhausted, true);
  assert.match(out.usage, /No analyses left today on Free \(5\/day\)/);
});

test('plus offers Pro (unlimited); pro has no upgrade', () => {
  const plus = { id: 'plus', label: 'Plus', daily_limit: 25, used_today: 1, remaining_today: 24, upgrade_available: true, upgrade_label: 'Pro', upgrade_price_eur_month: 3.99, upgrade_daily_limit: null };
  assert.equal(planSummary(plus).upgrade, 'Unlimited with Pro · €3.99/month');
  const pro = { id: 'pro', label: 'Pro', daily_limit: null, used_today: 40, remaining_today: null, upgrade_available: false };
  assert.deepEqual(planSummary(pro), { label: 'Pro', usage: 'Pro plan · unlimited analyses', exhausted: false, upgrade: null });
  assert.equal(planSummary(null).usage, '');
  assert.equal(priceText(3.99), '€3.99/month');
  assert.equal(isUpgrade('free', 'pro'), true);
  assert.equal(isUpgrade('pro', 'plus'), false);
  assert.equal(isUpgrade('plus', 'plus'), false);
});
