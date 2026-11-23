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

test('MCP: highest tier, Pro upgrades to MCP access, usage and client config', async () => {
  const { isUpgrade, planSummary, mcpUsageText, mcpClientConfig, keyActivity } = await import('../lib/plan.js');
  assert.equal(isUpgrade('pro', 'mcp'), true);
  assert.equal(isUpgrade('mcp', 'pro'), false);
  const pro = { id: 'pro', label: 'Pro', daily_limit: null, used_today: 3, remaining_today: null, upgrade_available: true, upgrade_label: 'MCP', upgrade_price_eur_month: 14.99, upgrade_daily_limit: null };
  assert.equal(planSummary(pro).upgrade, 'AI agent access (MCP) with MCP · €14.99/month');
  const mcp = { id: 'mcp', label: 'MCP', daily_limit: null, used_today: 0, remaining_today: null, upgrade_available: false };
  assert.deepEqual(planSummary(mcp), { label: 'MCP', usage: 'MCP plan · unlimited analyses', exhausted: false, upgrade: null });

  assert.equal(mcpUsageText({ mcp_access: true, units_today: 3, daily_units: 100, units_month: 40, monthly_units: 2000 }), 'MCP investigations: 3 of 100 today · 40 of 2000 this month');
  assert.equal(mcpUsageText({ mcp_access: false }), '');
  const config = JSON.parse(mcpClientConfig('https://worthjob.onrender.com'));
  assert.deepEqual(config, { mcpServers: { worthjob: { url: 'https://worthjob.onrender.com/mcp', headers: { Authorization: 'Bearer <your WorthJob API key>' } } } });
  assert.match(keyActivity({ created_at: '2026-11-23T10:00:00Z', last_used_at: null }, 'en-GB'), /^created 23 Nov 2026, not used yet$/);
  assert.match(keyActivity({ created_at: '2026-11-23T10:00:00Z', last_used_at: '2026-11-24T10:00:00Z' }, 'en-GB'), /^last used 24 Nov 2026$/);
});
