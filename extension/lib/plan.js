/**
 * Plan display helpers (Free: daily limit; Plus: unlimited). Pure, unit-tested.
 * There's no payment yet: the upgrade button only explains that Plus is coming soon.
 */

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
  const upgrade = plan.upgrade_available ? `Unlimited with ${plan.upgrade_label} · ${priceText(plan.upgrade_price_eur_month)}` : null;
  if (plan.daily_limit === null || plan.daily_limit === undefined) {
    return { label: plan.label, usage: `${plan.label} plan · unlimited analyses`, exhausted: false, upgrade };
  }
  const remaining = Math.max(0, plan.remaining_today ?? plan.daily_limit - plan.used_today);
  const usage =
    remaining === 0
      ? `No free analyses left today (${plan.daily_limit}/day). They reset at midnight UTC.`
      : `${remaining} of ${plan.daily_limit} free analyses left today`;
  return { label: plan.label, usage, exhausted: remaining === 0, upgrade };
}

export const UPGRADE_COMING_SOON = 'Payments aren’t available yet — WorthJob Plus is coming soon. Thanks for your interest!';
