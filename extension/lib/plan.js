/**
 * Plan display helpers (pure, unit-tested). Tiers (config_file.json → plans):
 *   Free: 5 analyses/day, Trust only · Plus €1.99/month: 25/day, Trust + Fit + Alignment ·
 *   Pro €3.99/month: unlimited, everything in Plus · MCP €14.99/month: everything in Pro plus
 *   MCP / API access with its own quota. No payment yet: upgrades say "coming soon".
 */

export const PLAN_ORDER = ['free', 'plus', 'pro', 'mcp'];

/** Price text such as "€1.99/month". */
export function priceText(amount) {
  return typeof amount === 'number' ? `€${amount.toFixed(2)}/month` : '';
}

/**
 * Summary of the user's plan from GET /users/me → plan.
 * @returns {{ label: string, usage: string, exhausted: boolean, upgrade: string | null }}
 */
export function planSummary(plan) {
  if (!plan) return { label: '', usage: '', exhausted: false, upgrade: null };
  const unlimited = plan.daily_limit === null || plan.daily_limit === undefined;
  const more = unlimited
    ? 'AI agent access (MCP)'
    : plan.upgrade_daily_limit === null || plan.upgrade_daily_limit === undefined
      ? 'Unlimited'
      : `${plan.upgrade_daily_limit} a day`;
  const upgrade = plan.upgrade_available ? `${more} with ${plan.upgrade_label} · ${priceText(plan.upgrade_price_eur_month)}` : null;
  if (unlimited) {
    return { label: plan.label, usage: `${plan.label} plan · unlimited analyses`, exhausted: false, upgrade };
  }
  const remaining = Math.max(0, plan.remaining_today ?? plan.daily_limit - plan.used_today);
  const usage =
    remaining === 0
      ? `No analyses left today on ${plan.label} (${plan.daily_limit}/day). They reset at midnight UTC.`
      : `${plan.label}: ${remaining} of ${plan.daily_limit} analyses left today`;
  return { label: plan.label, usage, exhausted: remaining === 0, upgrade };
}

/** True when `target` is a higher tier than `current` (only higher tiers show an upgrade button). */
export function isUpgrade(current, target) {
  return PLAN_ORDER.indexOf(target) > PLAN_ORDER.indexOf(current);
}

export const UPGRADE_COMING_SOON = 'Payments aren’t available yet — paid plans are coming soon. Thanks for your interest!';

/** MCP usage line from GET /api-keys/usage. */
export function mcpUsageText(usage) {
  if (!usage || !usage.mcp_access) return '';
  const part = (used, limit, period) => (limit === null || limit === undefined ? `${used} ${period}` : `${used} of ${limit} ${period}`);
  return `MCP investigations: ${part(usage.units_today, usage.daily_units, 'today')} · ${part(usage.units_month, usage.monthly_units, 'this month')}`;
}

/** "Created …" / "last used …" for a key (dates only, local format). */
export function keyActivity(key, locale) {
  const day = (iso) => new Date(iso).toLocaleDateString(locale, { year: 'numeric', month: 'short', day: 'numeric' });
  return key.last_used_at ? `last used ${day(key.last_used_at)}` : `created ${day(key.created_at)}, not used yet`;
}

/** MCP client configuration snippet (Streamable HTTP, bearer API key). */
export function mcpClientConfig(baseUrl) {
  const config = { mcpServers: { worthjob: { url: `${baseUrl}/mcp`, headers: { Authorization: 'Bearer <your WorthJob API key>' } } } };
  return JSON.stringify(config, null, 2);
}
