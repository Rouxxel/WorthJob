import { useMemo, useState } from 'react';

import { detectBrowser, installAction } from '../lib/install';
import { wakeBackend } from '../lib/wake';

const LABELS = {
  store: 'Add to Chrome — it’s free',
  download: 'Add to Chrome — it’s free',
  'get-chrome': 'Get Chrome to use WorthJob',
  'desktop-only': 'Available for Chrome on desktop',
} as const;

/** Primary call to action. Shows the "Load unpacked" steps when no store listing exists yet. */
export default function InstallButton({ size = 'lg' }: { size?: 'lg' | 'md' }) {
  const action = useMemo(() => installAction(detectBrowser()), []);
  const [message, setMessage] = useState<string | null>(null);
  const [showSteps, setShowSteps] = useState(false);

  const onClick = () => {
    // Installing leads to sign-up: start waking the sleeping API now (silent, no UI)
    if (action.kind === 'store' || action.kind === 'download') wakeBackend();
    if (action.kind === 'store' || action.kind === 'get-chrome') {
      if (action.kind === 'get-chrome') setMessage('WorthJob is a Chrome extension. Opening the Chrome download page…');
      window.setTimeout(() => window.location.assign(action.url), action.kind === 'get-chrome' ? 1200 : 0);
      return;
    }
    if (action.kind === 'download') {
      const link = document.createElement('a');
      link.href = action.url;
      link.download = 'worthjob-extension.zip';
      document.body.appendChild(link);
      link.click();
      link.remove();
      setShowSteps(true);
      return;
    }
    setMessage('Open this page in Chrome on your computer to add WorthJob.');
  };

  const sizes = size === 'lg' ? 'px-7 py-4 text-lg' : 'px-5 py-3 text-base';
  return (
    <div className="flex flex-col items-center gap-3 sm:items-start">
      <button
        type="button"
        onClick={onClick}
        className={`${sizes} inline-flex items-center gap-3 rounded-xl bg-brand font-semibold text-white shadow-lg shadow-black/30 transition hover:bg-brand-hover`}
      >
        <ChromeIcon />
        {LABELS[action.kind]}
      </button>
      {message && <p className="text-sm text-ivory">{message}</p>}
      {showSteps && <LoadUnpackedSteps onClose={() => setShowSteps(false)} />}
    </div>
  );
}

function LoadUnpackedSteps({ onClose }: { onClose: () => void }) {
  const steps = [
    'Unzip the file you just downloaded (worthjob-extension.zip) into a folder you’ll keep.',
    'Open chrome://extensions in a new tab and switch on “Developer mode” (top right).',
    'Click “Load unpacked”, choose the unzipped folder, then pin WorthJob from the puzzle icon.',
  ];
  return (
    <div role="dialog" aria-label="Install steps" className="w-full max-w-md rounded-xl border border-ivory/25 bg-surface p-5 text-left">
      <div className="mb-3 flex items-center justify-between">
        <p className="font-semibold text-ivory">Early access: 3 quick steps</p>
        <button type="button" onClick={onClose} className="text-sm text-muted hover:text-ivory" aria-label="Close install steps">
          Close
        </button>
      </div>
      <ol className="space-y-2 text-sm leading-relaxed">
        {steps.map((step, index) => (
          <li key={step} className="flex gap-3">
            <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-brand text-xs font-bold text-white">{index + 1}</span>
            <span>{step}</span>
          </li>
        ))}
      </ol>
      <p className="mt-3 text-xs text-muted">One-click install arrives as soon as WorthJob is approved on the Chrome Web Store.</p>
    </div>
  );
}

function ChromeIcon() {
  return (
    <svg aria-hidden="true" viewBox="0 0 24 24" className="h-6 w-6">
      <circle cx="12" cy="12" r="10" fill="#fff" opacity="0.18" />
      <circle cx="12" cy="12" r="4" fill="#fff" />
      <path d="M12 8h8.5M8.5 14L4.2 6.6M15.5 14l-4.3 7.4" stroke="#fff" strokeWidth="2" strokeLinecap="round" />
    </svg>
  );
}
