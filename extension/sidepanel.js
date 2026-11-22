/**
 * WorthJob side panel.
 *
 * Phase 1: sign in / create account, signed-in home view, sign out, and the
 * connection diagnostic. A 401 from any API call signs the user out locally.
 * All server text is rendered with textContent (never innerHTML).
 */

import { createApiClient } from './lib/api.js';
import { createAuth } from './lib/auth.js';
import { getBackendBaseUrl } from './lib/config.js';
import { createStorage } from './lib/storage.js';

const storage = createStorage();
let auth;
const api = createApiClient({
  getBaseUrl: () => getBackendBaseUrl(storage),
  getToken: () => auth.getToken(),
  onUnauthorized: () => {
    auth.logout().then(() => render(null, 'Your session ended. Please sign in again.'));
  },
});
auth = createAuth({ api, storage });

const $ = (id) => document.getElementById(id);
const els = {
  authView: $('authView'),
  homeView: $('homeView'),
  logoutBtn: $('logoutBtn'),
  tabLogin: $('tabLogin'),
  tabRegister: $('tabRegister'),
  authForm: $('authForm'),
  nameField: $('nameField'),
  displayName: $('displayName'),
  email: $('email'),
  password: $('password'),
  passwordHint: $('passwordHint'),
  authSubmit: $('authSubmit'),
  authStatus: $('authStatus'),
  userName: $('userName'),
  userEmail: $('userEmail'),
  backendUrl: $('backendUrl'),
  checkBtn: $('checkBtn'),
  checkStatus: $('checkStatus'),
};

let mode = 'login';

function setStatus(el, text, kind) {
  el.textContent = text || '';
  el.className = 'status' + (kind ? ' ' + kind : '');
}

function setMode(next) {
  mode = next;
  const register = mode === 'register';
  els.tabLogin.classList.toggle('active', !register);
  els.tabRegister.classList.toggle('active', register);
  els.tabLogin.setAttribute('aria-selected', String(!register));
  els.tabRegister.setAttribute('aria-selected', String(register));
  els.nameField.hidden = !register;
  els.passwordHint.hidden = !register;
  els.password.autocomplete = register ? 'new-password' : 'current-password';
  els.authSubmit.textContent = register ? 'Create account' : 'Sign in';
  setStatus(els.authStatus, '');
}

function render(user, message) {
  const signedIn = Boolean(user);
  els.authView.hidden = signedIn;
  els.homeView.hidden = !signedIn;
  els.logoutBtn.hidden = !signedIn;
  if (signedIn) {
    els.userName.textContent = user.display_name || user.email.split('@')[0];
    els.userEmail.textContent = user.email;
  } else {
    els.password.value = '';
    setStatus(els.authStatus, message || '', message ? 'error' : '');
  }
}

async function onSubmit(event) {
  event.preventDefault();
  const email = els.email.value.trim();
  const password = els.password.value;
  if (!email || !password) {
    setStatus(els.authStatus, 'Please enter your email and password.', 'error');
    return;
  }
  els.authSubmit.disabled = true;
  setStatus(els.authStatus, mode === 'register' ? 'Creating your account…' : 'Signing in…');
  try {
    const user =
      mode === 'register'
        ? await auth.register({ email, password, displayName: els.displayName.value })
        : await auth.login({ email, password });
    render(user);
  } catch (error) {
    setStatus(els.authStatus, error.message || 'Something went wrong.', 'error');
  } finally {
    els.authSubmit.disabled = false;
    els.password.value = '';
  }
}

async function checkConnection() {
  els.checkBtn.disabled = true;
  setStatus(els.checkStatus, 'Checking…');
  try {
    const health = await api.get('/health');
    const db = health.db === 'ok' ? 'database ok' : `database ${health.db}`;
    setStatus(els.checkStatus, `Connected · ${db} · v${health.version}`, health.status === 'ok' ? 'success' : 'error');
  } catch (error) {
    setStatus(els.checkStatus, error.message || 'Request failed', 'error');
  } finally {
    els.checkBtn.disabled = false;
  }
}

async function init() {
  els.backendUrl.textContent = await getBackendBaseUrl(storage);
  const cached = await auth.getUser();
  render(cached);
  if (cached) {
    // Refresh the profile in the background; a 401 signs the user out via onUnauthorized.
    auth.refreshUser().then(render).catch(() => {});
  }
}

els.tabLogin.addEventListener('click', () => setMode('login'));
els.tabRegister.addEventListener('click', () => setMode('register'));
els.authForm.addEventListener('submit', onSubmit);
els.logoutBtn.addEventListener('click', async () => {
  await auth.logout();
  render(null);
});
els.checkBtn.addEventListener('click', checkConnection);
init();
