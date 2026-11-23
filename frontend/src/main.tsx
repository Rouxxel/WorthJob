import { lazy, StrictMode, Suspense } from 'react';
import { createRoot } from 'react-dom/client';

import App from './App';
// The consent page (and the Supabase client) loads only on /oauth/consent
const OAuthConsent = lazy(() => import('./OAuthConsent'));
import './index.css';

const root = document.getElementById('root');
if (!root) throw new Error('Missing #root element');

createRoot(root).render(
  <StrictMode>
    {window.location.pathname.startsWith('/oauth/consent') ? (
      <Suspense fallback={null}>
        <OAuthConsent />
      </Suspense>
    ) : (
      <App />
    )}
  </StrictMode>,
);
