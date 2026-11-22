/**
 * Plan display helpers (pure, unit-tested). Tiers (config_file.json → plans):
 *   Free: 5 analyses/day, Trust only · Plus €1.99/month: 25/day, Trust + Fit + Alignment ·
 *   Pro €3.99/month: unlimited, everything in Plus. No payment yet: upgrades say "coming soon".
 */

export const PLAN_ORDER = ['free', 'plus', 'pro'];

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
  const more = plan.upgrade_daily_limit === null || plan.upgrade_daily_limit === undefined ? 'Unlimited' : `${plan.upgrade_daily_limit} a day`;
  const upgrade = plan.upgrade_available ? `${more} with ${plan.upgrade_label} · ${priceText(plan.upgrade_price_eur_month)}` : null;
  if (plan.daily_limit === null || plan.daily_limit === undefined) {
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
