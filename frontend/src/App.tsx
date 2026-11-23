import { useState } from 'react';
import InstallButton from './components/InstallButton';

const DONATION_URL: string = import.meta.env.VITE_DONATION_URL ?? '';
const EARLY_ACCESS_URL: string = import.meta.env.VITE_EARLY_ACCESS_URL ?? '';
// Remembers that the visitor hid the beta notice (the "Beta" badge always stays). Local storage
// on this device only, set only when the visitor asks (see documentation/legal/COOKIES.md).
const BETA_NOTICE_KEY = 'worthjob.betaNoticeDismissed';

function betaNoticeDismissed(): boolean {
  try {
    return window.localStorage.getItem(BETA_NOTICE_KEY) === '1';
  } catch {
    return false;
  }
}

const MCP_GUIDE_URL = 'https://github.com/Rouxxel/WorthJob/blob/main/documentation/MCP.md';
// Drafts until reviewed (documentation/legal/README.md); swap for website pages once published
const LEGAL_BASE = 'https://github.com/Rouxxel/WorthJob/blob/main/documentation/legal';
const LEGAL_LINKS: [string, string][] = [
  ['Privacy', 'PRIVACY_POLICY.md'],
  ['Terms', 'TERMS_OF_SERVICE.md'],
  ['Cookies', 'COOKIES.md'],
  ['Imprint', 'IMPRINT.md'],
];

const QUESTIONS = [
  {
    title: 'Can I trust it?',
    score: 'Trust',
    text: 'Spots scam signs (fees, WhatsApp-only contact, requests for bank or ID details) and ghost jobs (stale or closed listings), and checks the employer independently.',
  },
  {
    title: 'Am I a good fit?',
    score: 'Candidate Fit',
    text: 'Compares the requirements with your CV. Anything your profile doesn’t mention is marked “unverified”, never assumed missing.',
  },
  {
    title: 'Is it right for me?',
    score: 'Personal Alignment',
    text: 'Matches salary, remote work, culture and your dealbreakers. If the ad doesn’t say, WorthJob tells you it’s unknown instead of guessing.',
  },
];

const STEPS = [
  { title: 'Open a job ad', text: 'On InfoJobs, StepStone, a company careers page — anywhere you browse jobs.' },
  { title: 'Click “Analyze this page”', text: 'WorthJob reads the ad you’re looking at and researches the employer.' },
  { title: 'Get one clear answer', text: 'A recommendation with three scores, the evidence behind them and what to ask before applying.' },
];

const USPS = [
  { title: 'Evidence, not vibes', text: 'Every verified fact links to its source. Interpretations and unknowns are labelled as such.' },
  { title: 'Safety first', text: 'A request for money means “Do Not Apply” — no matter how good the job looks otherwise.' },
  { title: 'Fair by design', text: 'Age, gender, nationality and other protected characteristics are never used. Your name is removed before AI analysis.' },
  { title: 'Your data, your call', text: 'Your CV is optional and stored privately. Delete your CV, reports or whole account anytime.' },
];

const LABELS = [
  { name: 'Strong Opportunity', tone: 'text-success border-success/40' },
  { name: 'Worth Considering', tone: 'text-success border-success/40' },
  { name: 'Proceed With Caution', tone: 'text-amber-200 border-amber-200/40' },
  { name: 'Low Priority', tone: 'text-orange-300 border-orange-300/40' },
  { name: 'Do Not Apply', tone: 'text-danger border-danger/50' },
];

export default function App() {
  const [showBetaNotice, setShowBetaNotice] = useState(() => !betaNoticeDismissed());
  const hideBetaNotice = () => {
    setShowBetaNotice(false);
    try {
      window.localStorage.setItem(BETA_NOTICE_KEY, '1');
    } catch {
      // Storage unavailable (private mode): hidden for this visit only
    }
  };
  return (
    <div className="min-h-screen">
      {showBetaNotice && (
        <div role="note" className="flex items-start justify-center gap-3 border-b border-warning/40 bg-warning/10 px-6 py-2 text-sm text-text">
          <p className="text-center">
            <strong className="text-warning">Beta:</strong> WorthJob is an early test version. Results can be wrong or incomplete, features and plans may change, and our privacy policy and terms are drafts under review. Please treat it as a work in progress.
          </p>
          <button type="button" onClick={hideBetaNotice} aria-label="Hide this notice" title="Hide this notice (the Beta label stays)" className="shrink-0 px-1 text-lg leading-none text-muted hover:text-text">
            ×
          </button>
        </div>
      )}
      <header className="mx-auto flex max-w-6xl items-center justify-between px-6 py-5">
        <a href="#top" className="flex items-center gap-3">
          <img src="/icon-48.png" alt="" width={36} height={36} className="rounded-lg" />
          <span className="font-display text-2xl tracking-wide text-ivory-strong">WorthJob</span>
          <span title="Early test version" className="rounded-full border border-warning px-2 py-0.5 text-[10px] font-bold uppercase tracking-widest text-warning">Beta</span>
        </a>
        <nav className="hidden gap-8 text-sm text-muted md:flex">
          <a href="#how" className="hover:text-ivory">How it works</a>
          <a href="#why" className="hover:text-ivory">Why WorthJob</a>
          <a href="#pricing" className="hover:text-ivory">Pricing</a>
          <a href="#soon" className="hover:text-ivory">Coming soon</a>
          <a href="#developers" className="hover:text-ivory">Developers</a>
          <a href="#donate" className="hover:text-ivory">Donate</a>
        </nav>
      </header>

      <main id="top">
        {/* Hero */}
        <section className="mx-auto grid max-w-6xl items-center gap-12 px-6 pb-20 pt-10 md:grid-cols-2 md:pt-20">
          <div className="text-center md:text-left">
            <p className="mb-4 inline-block rounded-full border border-ivory/25 px-3 py-1 text-xs uppercase tracking-widest text-ivory/80">
              Chrome extension · Early access
            </p>
            <h1 className="font-display text-5xl leading-[1.05] text-ivory-strong sm:text-6xl lg:text-7xl">Jobs worth your while</h1>
            <p className="mx-auto mt-6 max-w-xl text-lg leading-relaxed text-text/90 md:mx-0">
              Before you spend an evening on an application, WorthJob tells you if the job is real, if you fit, and if it’s actually what you want.
            </p>
            <div className="mt-8 flex justify-center md:justify-start">
              <InstallButton />
            </div>
            <p className="mt-4 text-sm text-muted">Free plan: 5 analyses a day · Works on Chrome, Edge and Brave</p>
          </div>
          <ReportPreview />
        </section>

        {/* Three questions */}
        <section className="border-y border-line/60 bg-ink/60 py-20">
          <div className="mx-auto max-w-6xl px-6">
            <h2 className="text-center text-3xl font-semibold text-ivory sm:text-4xl">Three questions. One honest answer.</h2>
            <div className="mt-12 grid gap-6 md:grid-cols-3">
              {QUESTIONS.map((q) => (
                <article key={q.title} className="rounded-2xl border border-line bg-surface p-6">
                  <p className="text-xs uppercase tracking-widest text-success">{q.score}</p>
                  <h3 className="mt-2 text-xl font-semibold text-ivory">{q.title}</h3>
                  <p className="mt-3 leading-relaxed text-text/85">{q.text}</p>
                </article>
              ))}
            </div>
          </div>
        </section>

        {/* How it works */}
        <section id="how" className="mx-auto max-w-6xl px-6 py-20">
          <h2 className="text-3xl font-semibold text-ivory sm:text-4xl">How it works</h2>
          <ol className="mt-10 grid gap-6 md:grid-cols-3">
            {STEPS.map((step, index) => (
              <li key={step.title} className="relative rounded-2xl border border-line p-6">
                <span className="font-display text-4xl text-brand">{String(index + 1).padStart(2, '0')}</span>
                <h3 className="mt-3 text-lg font-semibold text-ivory">{step.title}</h3>
                <p className="mt-2 leading-relaxed text-text/85">{step.text}</p>
              </li>
            ))}
          </ol>
          <div className="mt-10 flex flex-wrap gap-3">
            {LABELS.map((label) => (
              <span key={label.name} className={`rounded-full border px-4 py-1.5 text-sm ${label.tone}`}>
                {label.name}
              </span>
            ))}
          </div>
        </section>

        {/* Why WorthJob */}
        <section id="why" className="bg-ink/60 py-20">
          <div className="mx-auto max-w-6xl px-6">
            <h2 className="text-3xl font-semibold text-ivory sm:text-4xl">Why WorthJob</h2>
            <p className="mt-4 max-w-2xl text-lg text-text/85">
              Job boards are full of scams, ghost jobs and ads that hide the details that matter. WorthJob does the checking for you — and shows its work.
            </p>
            <div className="mt-10 grid gap-6 sm:grid-cols-2">
              {USPS.map((usp) => (
                <article key={usp.title} className="rounded-2xl border border-ivory/15 bg-surface/70 p-6">
                  <h3 className="text-lg font-semibold text-ivory">{usp.title}</h3>
                  <p className="mt-2 leading-relaxed text-text/85">{usp.text}</p>
                </article>
              ))}
            </div>
          </div>
        </section>

        {/* Pricing */}
        <section id="pricing" className="mx-auto max-w-6xl px-6 py-20">
          <h2 className="text-center text-3xl font-semibold text-ivory sm:text-4xl">Simple pricing</h2>
          <div className="mt-10 grid gap-6 md:grid-cols-3">
            <PlanCard name="Free" price="€0" items={['5 job analyses per day', 'Trust score (scams and ghost jobs)', 'Report history and feedback']} />
            <PlanCard name="Plus" price="€1.99" suffix="/month" highlight note="Coming soon" items={['25 job analyses per day', 'Trust, Fit and Alignment scores', 'Everything in Free', 'Support the project']} />
            <PlanCard name="Pro" price="€3.99" suffix="/month" note="Coming soon" items={['Unlimited job analyses', 'Everything in Plus']} />
          </div>
        </section>

        {/* Coming soon */}
        <section id="soon" className="border-t border-line/60 bg-ink/60 py-20">
          <div className="mx-auto max-w-6xl px-6">
            <h2 className="text-3xl font-semibold text-ivory sm:text-4xl">Coming soon</h2>
            <p className="mt-4 max-w-2xl text-lg text-text/85">What we're building next.</p>
            <div className="mt-10 grid gap-6 md:grid-cols-3">
              <article className="rounded-2xl border border-ivory/40 bg-ivory/[0.06] p-6">
                <div className="flex items-center justify-between">
                  <h3 className="text-lg font-semibold text-ivory">MCP plan</h3>
                  <span className="font-display text-2xl text-ivory-strong">€14.99<span className="font-sans text-sm text-muted">/month</span></span>
                </div>
                <p className="mt-3 leading-relaxed text-text/85">
                  Our highest plan: everything in Pro, plus WorthJob's job investigation inside your own AI agents and automated job-search flows through MCP, with its own quota. Your agents skip the jobs that aren't worth applying to.
                </p>
              </article>
              <article className="rounded-2xl border border-line bg-surface p-6">
                <h3 className="text-lg font-semibold text-ivory">Secure payments</h3>
                <p className="mt-3 leading-relaxed text-text/85">Upgrade to Plus, Pro or MCP in a couple of clicks with Stripe. Cancel or change your plan anytime.</p>
              </article>
              <article className="rounded-2xl border border-line bg-surface p-6">
                <h3 className="text-lg font-semibold text-ivory">One-click install</h3>
                <p className="mt-3 leading-relaxed text-text/85">WorthJob on the Chrome Web Store, so you can add it straight from your browser.</p>
              </article>
            </div>
          </div>
        </section>

        {/* For developers */}
        <section id="developers" className="border-t border-line/60 py-20">
          <div className="mx-auto grid max-w-6xl items-center gap-10 px-6 md:grid-cols-2">
            <div>
              <p className="text-xs uppercase tracking-widest text-success">For developers · MCP plan</p>
              <h2 className="mt-2 text-3xl font-semibold text-ivory sm:text-4xl">Give your AI agents a job filter</h2>
              <p className="mt-4 text-lg leading-relaxed text-text/85">
                Connect WorthJob to your own agents over MCP, or to automations like n8n and Zapier with the REST API. Your agent sends a job link; WorthJob reads the ad, researches the employer and returns trust scores with evidence, so your agent skips scams and ghost jobs before it spends a single token on them.
              </p>
              <ul className="mt-6 space-y-2 text-text/90">
                <li className="flex gap-2"><span className="text-success">✓</span>Tools: check a link, investigate a job, read the evidence</li>
                <li className="flex gap-2"><span className="text-success">✓</span>Structured results: scores, risk bands, critical flags, next steps</li>
                <li className="flex gap-2"><span className="text-success">✓</span>Your own LLM decides: WorthJob adds no AI cost of its own</li>
                <li className="flex gap-2"><span className="text-success">✓</span>A filter, never a mass-apply tool</li>
              </ul>
              <p className="mt-6 text-sm text-muted">Early access: included in the MCP plan (€14.99/month, coming soon).</p>
              <div className="mt-4 flex flex-wrap gap-3">
                {EARLY_ACCESS_URL && (
                  <a href={EARLY_ACCESS_URL} target="_blank" rel="noopener noreferrer" className="inline-flex items-center rounded-xl bg-brand px-5 py-3 font-semibold text-white transition hover:bg-brand-hover">
                    Request early access
                  </a>
                )}
                <a href={MCP_GUIDE_URL} target="_blank" rel="noopener noreferrer" className="inline-flex items-center rounded-xl border border-ivory/40 px-5 py-3 font-semibold text-ivory transition hover:bg-ivory/10">
                  Read the MCP guide
                </a>
              </div>
            </div>
            <pre aria-label="Example MCP tool call" className="overflow-x-auto rounded-2xl border border-ivory/15 bg-ink p-6 text-sm leading-relaxed text-ivory/90">
{`investigate_job(url="https://careers.acme.com/jobs/123")

→ trust_score   82  (good)
  scam_risk     12  (low)
  ghost_job     41  (moderate)
  critical_flags  none
  next: confirm the role on careers.acme.com`}
            </pre>
          </div>
        </section>

        {/* Donate */}
        <section id="donate" className="mx-auto max-w-3xl px-6 py-20 text-center">
          <h2 className="text-3xl font-semibold text-ivory sm:text-4xl">Support WorthJob</h2>
          <p className="mt-4 text-lg text-text/85">
            WorthJob is built independently. If it saved you from a scam or a wasted application, a small donation keeps it running and free for everyone.
          </p>
          <div className="mt-8">
            {DONATION_URL ? (
              <a href={DONATION_URL} target="_blank" rel="noopener noreferrer" className="inline-flex items-center rounded-xl border border-ivory/40 px-6 py-3 font-semibold text-ivory transition hover:bg-ivory/10">
                Donate
              </a>
            ) : (
              <span className="inline-flex items-center rounded-xl border border-line px-6 py-3 text-muted">Donations coming soon</span>
            )}
          </div>
        </section>

        {/* Final CTA */}
        <section className="border-t border-line/60 py-20">
          <div className="mx-auto flex max-w-3xl flex-col items-center px-6 text-center">
            <h2 className="font-display text-4xl text-ivory-strong sm:text-5xl">Jobs worth your while</h2>
            <p className="mt-4 text-lg text-text/85">Stop applying blind. Add WorthJob and know before you apply.</p>
            <div className="mt-8">
              <InstallButton size="md" />
            </div>
          </div>
        </section>
      </main>

      <footer className="border-t border-line/60 py-8 text-center text-sm text-muted">
        <p>© {new Date().getFullYear()} WorthJob (beta) · Guidance, not a guarantee: always confirm important details with the employer.</p>
        <p className="mt-2">LinkedIn ads: paste the description (LinkedIn’s terms don’t allow extensions to read its pages).</p>
        <nav aria-label="Legal" className="mt-3 flex flex-wrap justify-center gap-4">
          {LEGAL_LINKS.map(([label, file]) => (
            <a key={file} href={`${LEGAL_BASE}/${file}`} target="_blank" rel="noopener noreferrer" className="hover:text-ivory">
              {label}
            </a>
          ))}
        </nav>
      </footer>
    </div>
  );
}

function PlanCard(props: { name: string; price: string; suffix?: string; items: string[]; highlight?: boolean; note?: string }) {
  return (
    <article className={`rounded-2xl border p-7 ${props.highlight ? 'border-ivory/40 bg-ivory/[0.06]' : 'border-line bg-surface'}`}>
      <div className="flex items-center justify-between">
        <h3 className="text-xl font-semibold text-ivory">{props.name}</h3>
        {props.note && <span className="rounded-full bg-brand/30 px-3 py-1 text-xs text-success">{props.note}</span>}
      </div>
      <p className="mt-3 font-display text-5xl text-ivory-strong">
        {props.price}
        {props.suffix && <span className="font-sans text-base text-muted">{props.suffix}</span>}
      </p>
      <ul className="mt-5 space-y-2 text-text/90">
        {props.items.map((item) => (
          <li key={item} className="flex gap-2">
            <span className="text-success">✓</span>
            {item}
          </li>
        ))}
      </ul>
    </article>
  );
}

/** A static mock of a WorthJob report card (illustration only). */
function ReportPreview() {
  const scores = [
    { name: 'Trust', value: 91 },
    { name: 'Fit', value: 77 },
    { name: 'Alignment', value: 84 },
  ];
  return (
    <div aria-hidden="true" className="mx-auto w-full max-w-md rounded-3xl border border-ivory/15 bg-surface p-6 shadow-2xl shadow-black/40">
      <p className="text-xs uppercase tracking-widest text-muted">Recommendation</p>
      <p className="mt-1 text-3xl font-bold text-success">Worth Considering</p>
      <p className="mt-1 text-sm text-muted">Confidence: high · Senior Data Engineer, Berlin</p>
      <div className="mt-6 grid grid-cols-3 gap-3">
        {scores.map((score) => (
          <div key={score.name} className="rounded-xl border border-ivory/15 p-3">
            <p className="text-xs text-ivory/80">{score.name}</p>
            <p className="font-display text-3xl text-ivory-strong">{score.value}</p>
          </div>
        ))}
      </div>
      <ul className="mt-6 space-y-3 text-sm">
        <li className="flex gap-2">
          <span className="text-success">●</span>
          <span>
            Official company website found <span className="ml-1 rounded-full border border-ivory/30 px-2 text-xs text-ivory">acme.com</span>
          </span>
        </li>
        <li className="flex gap-2">
          <span className="text-amber-200">●</span>
          <span>Kafka is required — unverified in your profile</span>
        </li>
        <li className="flex gap-2">
          <span className="text-muted">●</span>
          <span>Working hours: the ad doesn’t say</span>
        </li>
      </ul>
    </div>
  );
}
