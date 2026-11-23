import { createClient, type SupabaseClient } from '@supabase/supabase-js';
import { useEffect, useMemo, useState } from 'react';

/**
 * OAuth consent page for MCP clients (MCP plan phase M7, ADR-0026).
 *
 * Supabase Auth is the OAuth 2.1 authorization server; it redirects here with `authorization_id`.
 * The user proves their email with a one-time code (Supabase email OTP), sees which app asks for
 * access, and approves or denies. WorthJob's MCP server then maps the token's email to the
 * WorthJob account with the same email (MCP plan required).
 */

const SUPABASE_URL: string = import.meta.env.VITE_SUPABASE_URL ?? '';
const SUPABASE_KEY: string = import.meta.env.VITE_SUPABASE_PUBLISHABLE_KEY ?? '';

interface AuthorizationDetails {
  authorization_id?: string;
  redirect_url?: string;
  redirect_uri?: string;
  scope?: string;
  client?: { name?: string };
}

type Step = 'email' | 'code' | 'consent' | 'done';

export default function OAuthConsent() {
  const authorizationId = useMemo(() => new URLSearchParams(window.location.search).get('authorization_id') ?? '', []);
  const supabase: SupabaseClient | null = useMemo(
    () => (SUPABASE_URL && SUPABASE_KEY ? createClient(SUPABASE_URL, SUPABASE_KEY) : null),
    [],
  );
  const [step, setStep] = useState<Step>('email');
  const [email, setEmail] = useState('');
  const [code, setCode] = useState('');
  const [details, setDetails] = useState<AuthorizationDetails | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const loadDetails = async (client: SupabaseClient) => {
    const { data, error } = await client.auth.oauth.getAuthorizationDetails(authorizationId);
    if (error || !data) {
      setMessage('This connection request has expired or is invalid. Start again from your AI app.');
      return;
    }
    const found = data as AuthorizationDetails;
    if (!found.authorization_id && found.redirect_url) {
      window.location.assign(found.redirect_url); // already approved before
      return;
    }
    setDetails(found);
    setStep('consent');
  };

  useEffect(() => {
    if (!supabase || !authorizationId) return;
    supabase.auth.getSession().then(({ data }) => {
      if (data.session) void loadDetails(supabase);
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [supabase, authorizationId]);

  if (!supabase || !authorizationId) {
    return (
      <Shell>
        <p className="text-text/85">
          {!authorizationId ? 'Open this page from your AI app when it asks to connect to WorthJob.' : 'Connecting AI apps isn’t available right now.'}
        </p>
      </Shell>
    );
  }

  const sendCode = async (event: React.FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setMessage(null);
    const { error } = await supabase.auth.signInWithOtp({ email: email.trim(), options: { shouldCreateUser: true } });
    setBusy(false);
    if (error) setMessage('We couldn’t send the code. Check the email address and try again.');
    else setStep('code');
  };

  const verifyCode = async (event: React.FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setMessage(null);
    const { error } = await supabase.auth.verifyOtp({ email: email.trim(), token: code.trim(), type: 'email' });
    setBusy(false);
    if (error) setMessage('That code isn’t valid or has expired. Try again.');
    else await loadDetails(supabase);
  };

  const decide = async (approve: boolean) => {
    setBusy(true);
    const { data, error } = approve
      ? await supabase.auth.oauth.approveAuthorization(authorizationId)
      : await supabase.auth.oauth.denyAuthorization(authorizationId);
    setBusy(false);
    if (error || !data) {
      setMessage('Something went wrong. Please try again.');
      return;
    }
    setStep('done');
    window.location.assign((data as { redirect_url: string }).redirect_url);
  };

  const input = 'w-full rounded-lg border border-line bg-ink px-4 py-3 text-text focus:border-ivory';
  const primary = 'rounded-xl bg-brand px-5 py-3 font-semibold text-white transition hover:bg-brand-hover disabled:opacity-50';

  return (
    <Shell>
      {step === 'email' && (
        <form onSubmit={sendCode} className="space-y-4">
          <p className="text-text/85">Sign in with the email address of your WorthJob account. We’ll email you a one-time code.</p>
          <input type="email" required autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} placeholder="you@company.com" className={input} />
          <button type="submit" disabled={busy} className={primary}>Send code</button>
        </form>
      )}
      {step === 'code' && (
        <form onSubmit={verifyCode} className="space-y-4">
          <p className="text-text/85">Enter the code we sent to {email}.</p>
          <input inputMode="numeric" required autoComplete="one-time-code" value={code} onChange={(e) => setCode(e.target.value)} placeholder="123456" className={input} />
          <button type="submit" disabled={busy} className={primary}>Continue</button>
        </form>
      )}
      {step === 'consent' && details && (
        <div className="space-y-5">
          <p className="text-lg text-ivory">
            <strong>{details.client?.name || 'An AI app'}</strong> wants to use WorthJob on your behalf.
          </p>
          <ul className="space-y-2 text-text/90">
            <li className="flex gap-2"><span className="text-success">✓</span>Check job links and investigate job ads with your MCP plan quota</li>
            <li className="flex gap-2"><span className="text-success">✓</span>Read the results of those investigations</li>
            <li className="flex gap-2"><span className="text-muted">✗</span>No access to your CV, preferences or extension reports</li>
          </ul>
          {details.redirect_uri && <p className="text-xs text-muted">You’ll return to: {details.redirect_uri}</p>}
          <div className="flex gap-3">
            <button type="button" disabled={busy} onClick={() => decide(true)} className={primary}>Allow</button>
            <button type="button" disabled={busy} onClick={() => decide(false)} className="rounded-xl border border-line px-5 py-3 text-text hover:border-ivory">Deny</button>
          </div>
        </div>
      )}
      {step === 'done' && <p className="text-text/85">Done. You can return to your AI app.</p>}
      {message && <p className="mt-4 text-sm text-danger">{message}</p>}
    </Shell>
  );
}

function Shell({ children }: { children: React.ReactNode }) {
  return (
    <main className="mx-auto flex min-h-screen max-w-md flex-col justify-center px-6">
      <div className="mb-8 flex items-center gap-3">
        <img src="/icon-48.png" alt="" width={36} height={36} className="rounded-lg" />
        <span className="font-display text-2xl text-ivory-strong">WorthJob</span>
      </div>
      <h1 className="mb-4 text-2xl font-semibold text-ivory">Connect an AI app</h1>
      {children}
    </main>
  );
}
