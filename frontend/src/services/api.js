// PromptPulse API client.
// The auth token lives in localStorage so sessions survive a refresh. Provider API keys
// (BYOK) live only in memory: they are cleared on refresh and logout, as the Profile
// page promises, and are never written to browser storage.

const API_BASE = (import.meta.env?.VITE_API_BASE_URL || '/api').replace(/\/$/, '');
const TOKEN_KEY = 'promptpulse_token';
const LEGACY_BYOK_KEY = 'promptpulse_byok_keys';

// Earlier builds persisted provider keys to localStorage. Remove any left behind.
try {
  localStorage.removeItem(LEGACY_BYOK_KEY);
} catch {
  /* storage unavailable */
}

// ── Token ─────────────────────────────────────────────────────────────────────

export function getToken() {
  try {
    return localStorage.getItem(TOKEN_KEY) || '';
  } catch {
    return '';
  }
}

export function setToken(value) {
  clearApiCache();
  try {
    if (value) localStorage.setItem(TOKEN_KEY, value);
    else localStorage.removeItem(TOKEN_KEY);
  } catch {
    /* storage unavailable: the session simply won't persist */
  }
}

export const getAuthToken = getToken;
export const setAuthToken = setToken;

// ── Provider keys (memory only) ───────────────────────────────────────────────

export const PROVIDER_KEY_HEADERS = {
  openrouter: 'X-OpenRouter-Key',
  groq: 'X-Groq-Key',
  deepseek: 'X-DeepSeek-Key',
  gemini: 'X-Gemini-Key',
  tavily: 'X-Tavily-Key',
};

let providerKeys = {};

export function getByokKeys() {
  return { ...providerKeys };
}

export function setProviderKeys(keys) {
  providerKeys = Object.fromEntries(
    Object.entries(keys || {})
      .map(([k, v]) => [k, typeof v === 'string' ? v.trim() : ''])
      .filter(([k, v]) => v && k in PROVIDER_KEY_HEADERS)
  );
}

export const saveByokKeys = setProviderKeys;

// ── Fetch wrapper ─────────────────────────────────────────────────────────────

function errorMessage(payload, status) {
  const detail = payload?.detail;
  if (typeof detail === 'string') return detail;
  if (Array.isArray(detail)) {
    const joined = detail.map((d) => d?.msg).filter(Boolean).join('; ');
    if (joined) return joined;
  }
  return detail?.message || payload?.message || `Request failed (${status})`;
}

// ── Response cache ────────────────────────────────────────────────────────────
// GET responses are kept in memory for the signed-in session: the key carries the
// token, and signing in or out clears everything. Identical requests already in
// flight share one fetch, so switching projects or tabs back and forth reuses what
// was read before instead of calling the API again.
//
// Entries don't expire on a timer. Instead:
// - a change made here drops exactly the collections it touches (its `invalidate`
//   list), and the next read refetches each collection whole, in one call;
// - new answers from runs are noticed by the run check in useWorkspace, which drops
//   that project's readings;
// - an entry older than STALE_MS is still served at once, but read again quietly in
//   the background; if the new copy differs, a 'pp-cache-refreshed' event names the
//   path so the open page can redraw.
// Live status (cycles, notifications), auth and admin readings are never cached.

const STALE_MS = 10 * 60_000;
const UNCACHED = [/^\/cycles\//, /^\/notifications/, /^\/notification-preferences/, /^\/auth\//, /^\/admin\//, /^\/health/, /^\/cache\//, /^\/config/];
const responseCache = new Map();
export const CACHE_REFRESHED_EVENT = 'pp-cache-refreshed';

export function clearApiCache() {
  responseCache.clear();
}

/** The paths that hold one project's readings: the project itself and everything under it. */
export const projectPaths = (id) => [`/projects/${id}`, `/projects/${id}/*`, `/projects/${id}?*`];

const matches = (path, pattern) => (pattern.endsWith('*') ? path.startsWith(pattern.slice(0, -1)) : path === pattern);

/** Drops cached readings whose path is one of `patterns` ("/x" exact, "/x/*" prefix). */
export function invalidateApiCache(patterns) {
  for (const key of [...responseCache.keys()]) {
    const path = key.slice(key.indexOf('|') + 1);
    if (patterns.some((p) => matches(path, p))) responseCache.delete(key);
  }
}

export const invalidateProjectCache = (id) => invalidateApiCache(projectPaths(id));

function cacheable(path, options) {
  const method = (options.method || 'GET').toUpperCase();
  return method === 'GET' && !options.fresh && !UNCACHED.some((re) => re.test(path));
}

function revalidate(key, path, options, entry) {
  entry.refreshing = true;
  request(path, options)
    .then(async (data) => {
      const old = await entry.promise.catch(() => undefined);
      if (responseCache.get(key) !== entry) return; // dropped or replaced meanwhile
      responseCache.set(key, { at: Date.now(), promise: Promise.resolve(data) });
      if (JSON.stringify(old) !== JSON.stringify(data)) {
        window.dispatchEvent(new CustomEvent(CACHE_REFRESHED_EVENT, { detail: { path } }));
      }
    })
    .catch(() => {
      entry.refreshing = false;
    });
}

/**
 * `options.invalidate` (changes only): the cached paths this change makes out of
 * date. Leave it out and every cached reading is dropped, which is always safe.
 */
export async function api(path, options = {}) {
  const { invalidate, ...rest } = options;
  if (!cacheable(path, rest)) {
    const result = await request(path, rest);
    if ((rest.method || 'GET').toUpperCase() !== 'GET') {
      if (invalidate) invalidateApiCache(invalidate);
      else clearApiCache();
    }
    return result;
  }
  const key = `${getToken()}|${path}`;
  const hit = responseCache.get(key);
  if (hit) {
    if (!hit.refreshing && Date.now() - hit.at > STALE_MS) revalidate(key, path, rest, hit);
    return hit.promise;
  }
  const promise = request(path, rest);
  const entry = { at: Date.now(), promise };
  responseCache.set(key, entry);
  promise.catch(() => {
    if (responseCache.get(key) === entry) responseCache.delete(key);
  });
  return promise;
}

async function request(path, options = {}) {
  const { fresh: _fresh, ...fetchOptions } = options;
  options = fetchOptions;
  const headers = new Headers(options.headers || {});
  const token = getToken();
  if (token && !headers.has('Authorization')) headers.set('Authorization', `Bearer ${token}`);
  if (options.body && !(options.body instanceof FormData) && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json');
  }
  for (const [provider, header] of Object.entries(PROVIDER_KEY_HEADERS)) {
    if (providerKeys[provider] && !headers.has(header)) headers.set(header, providerKeys[provider]);
  }

  const url = path.startsWith('http') ? path : `${API_BASE}${path.startsWith('/') ? path : `/${path}`}`;
  const response = await fetch(url, { ...options, headers });

  // Only a request that carried a session can mean "the session expired";
  // a 401 from the login form is just a wrong password.
  if (response.status === 401 && token && headers.get('Authorization') === `Bearer ${token}`) {
    setToken('');
    window.dispatchEvent(new CustomEvent('pp-auth-expired', { detail: { path, status: 401 } }));
  }
  if (response.status === 204) return null;

  const contentType = response.headers.get('content-type') || '';
  const payload = contentType.includes('application/json')
    ? await response.json().catch(() => ({}))
    : await response.text();

  if (!response.ok) {
    const error = new Error(errorMessage(payload, response.status));
    error.status = response.status;
    error.payload = payload;
    error.isAuthExpired = response.status === 401;
    throw error;
  }
  return payload;
}

const send = (method, body, invalidate) => ({ method, body: body === undefined ? undefined : JSON.stringify(body), invalidate });
// Changes that leave every cached reading valid.
const NONE = [];

// ── Auth ──────────────────────────────────────────────────────────────────────

async function storeToken(promise) {
  const data = await promise;
  if (data?.access_token) setToken(data.access_token);
  return data;
}

export const apiLogin = (username, password) => storeToken(api('/auth/login', send('POST', { username, password })));
export const apiRegister = (userData) => storeToken(api('/auth/register', send('POST', userData)));
export const apiGetMe = () => api('/auth/me');
// Returns a fresh token too: sessions carry the username, so a rename needs one.
export const apiUpdateMe = (data) => storeToken(api('/auth/me', send('PATCH', data)));
// Returns a fresh session token: the server ends every other session on a password change.
export const apiChangePassword = (data) => storeToken(api('/auth/change-password', send('POST', data)));
export const apiRequestPasswordReset = (email) => api('/auth/password-reset', send('POST', { email }, NONE));
export const apiConfirmPasswordReset = (token, newPassword) =>
  storeToken(api('/auth/password-reset/confirm', send('POST', { token, new_password: newPassword })));

/** Which optional features this server has on: email, saved keys, queue, schedules. */
export const apiGetConfig = () => api('/config');
/** `{ storage_enabled, keys: [{ provider, last4, updated_at }] }`; never the keys themselves. */
export const apiListKeys = () => api('/auth/keys');
export const apiSaveKey = (provider, key) => api(`/auth/keys/${provider}`, send('PUT', { key }, NONE));
export const apiDeleteKey = (provider) => api(`/auth/keys/${provider}`, { method: 'DELETE', invalidate: NONE });
export const apiGetAdminUsage = () => api('/admin/usage');
/** Latency, success rate, rate-limit failover and cache hit rate; `range` is 24h, 7d, 30d, 90d or all. */
export const apiGetObservability = (range = '7d') => api(`/admin/observability?range=${encodeURIComponent(range)}`);
export const apiGetAdminUsers = ({ page = 1, size = 25, q = '' } = {}) =>
  api(`/admin/users?page=${page}&size=${size}&q=${encodeURIComponent(q)}`);
/** Free-trial runs and prompt suggestions used and left for this account. */
export const apiGetTrial = () => api('/auth/trial');

export function apiLogout() {
  setToken('');
  setProviderKeys({});
}

// ── Projects ──────────────────────────────────────────────────────────────────

export const apiGetModels = () => api('/models');
export const apiGetProjects = () => api('/projects');
export const apiGetProject = (id) => api(`/projects/${id}`);
export const apiCreateProject = (data) => api('/projects', send('POST', data, ['/projects']));
// Brand, aliases and competitors feed every reading of the project.
export const apiUpdateProject = (id, data) => api(`/projects/${id}`, send('PATCH', data, ['/projects', ...projectPaths(id)]));
export const apiDeleteProject = (id) => api(`/projects/${id}`, { method: 'DELETE', invalidate: ['/projects', ...projectPaths(id)] });
export const apiGetProjectSettings = (id) => api(`/projects/${id}/settings`);
export const apiUpdateProjectSettings = (id, settings) => api(`/projects/${id}/settings`, send('PUT', settings, [`/projects/${id}/settings`]));

// ── Prompts ───────────────────────────────────────────────────────────────────

export const apiGetPrompts = (projectId) => api(`/projects/${projectId}/prompts`);
export const apiBulkCreatePrompts = (projectId, texts) =>
  api(`/projects/${projectId}/prompts/bulk`, send('POST', { texts }, [`/projects/${projectId}/prompts`]));
// Pass the prompt's project so only its prompt list (one call to refetch) is dropped.
const promptLists = (projectId) => (projectId ? [`/projects/${projectId}/prompts`, `/projects/${projectId}/runs/by-prompt`] : undefined);
export const apiUpdatePrompt = (id, data, projectId) => api(`/prompts/${id}`, send('PATCH', data, promptLists(projectId)));
export const apiUpdatePromptContent = (id, text, projectId) =>
  api(`/prompts/${id}/content`, send('PATCH', { text }, promptLists(projectId)));
// Deleting a prompt deletes its answers, so every reading of the project changes.
export const apiDeletePrompt = (id, projectId) =>
  api(`/prompts/${id}`, { method: 'DELETE', invalidate: projectId ? projectPaths(projectId) : undefined });

export function apiRunPromptOnce(promptId, model, projectId) {
  const query = model ? `?model=${encodeURIComponent(model)}` : '';
  return api(`/prompts/${promptId}/run-once${query}`, { method: 'POST', invalidate: projectId ? projectPaths(projectId) : undefined });
}

export const apiGenerateVariants = (projectId, count, seedTopic, model) =>
  api(
    `/projects/${projectId}/prompts/generate-variants`,
    send('POST', { count: Number(count), seed_topic: seedTopic || null, model: model || undefined }, NONE)
  );

// ── Runs ──────────────────────────────────────────────────────────────────────

export const apiStartMultiModelRun = (projectId, { rounds = 1, models = [], promptIds = null } = {}) =>
  api(
    `/projects/${projectId}/runs/multi-model`,
    // The cycle's own polling drops the project's readings as answers arrive.
    send('POST', { rounds: Number(rounds), models, prompt_scope: 'active', ...(promptIds?.length ? { prompt_ids: promptIds } : {}) }, NONE)
  );

/** `{ total, by_engine }`: failed prompt-and-engine pairs that haven't succeeded since. */
export const apiGetFailedPairs = (projectId) => api(`/projects/${projectId}/runs/failed-pairs`);
/** Runs each failed prompt again on the engine it failed on, as one cycle. */
export const apiRetryFailed = (projectId) =>
  api(`/projects/${projectId}/runs/retry-failed`, send('POST', {}, [`/projects/${projectId}/runs/failed-pairs`]));

export const apiGetCycle = (id) => api(`/cycles/${id}`);
const query = (params) => {
  const search = new URLSearchParams();
  Object.entries(params).forEach(([k, v]) => {
    if (v !== undefined && v !== null && v !== '') search.set(k, v);
  });
  const s = search.toString();
  return s ? `?${s}` : '';
};

/** One page of answers, newest first, without sources: `{ items, next_cursor }`. */
export const apiListRuns = (projectId, { limit = 50, cursor, status, model, promptId, q, from, to } = {}) =>
  api(`/projects/${projectId}/runs${query({ limit, cursor, status, model, prompt_id: promptId, q, date_from: from, date_to: to })}`);
/** `{ total, by_status, by_model }` */
export const apiGetRunStats = (projectId, options) => api(`/projects/${projectId}/runs/stats`, options);
/** One row per prompt with runs: counts of runs, completed and mentioned. */
export const apiGetRunsByPrompt = (projectId) => api(`/projects/${projectId}/runs/by-prompt`);
/** Mention rate per day: `[{ date, total, mentioned }]`. */
export const apiGetVisibilityTrend = (projectId) => api(`/projects/${projectId}/visibility-trend`);
/** 0-100 GEO visibility score, weekly trend, competitor rates and overtake alerts. */
export const apiGetVisibilityScore = (projectId, weeks = 8) => api(`/projects/${projectId}/visibility-score?weeks=${weeks}`);
export const apiGetEnginePerformance = (projectId, days = 30) => api(`/projects/${projectId}/engine-performance?days=${days}`);
/** One row per web page the engines read. */
export const apiGetSourcePages = (projectId) => api(`/projects/${projectId}/sources`);
/** One answer with its searches, pages, mentions and analysis. */
export const apiGetExecution = (id) => api(`/executions/${id}`);
export const apiDeleteExecution = (id, projectId) =>
  api(`/executions/${id}`, { method: 'DELETE', invalidate: projectId ? [`/executions/${id}`, ...projectPaths(projectId)] : undefined });
export const apiClearProjectResults = (projectId) =>
  api(`/projects/${projectId}/results`, { method: 'DELETE', invalidate: ['/executions/*', ...projectPaths(projectId)] });

// ── Analytics ─────────────────────────────────────────────────────────────────

export const apiGetSummary = (projectId) => api(`/projects/${projectId}/summary`);
export const apiGetCitations = (projectId) => api(`/projects/${projectId}/citations`);
export const apiCompareModels = (projectId, promptText) =>
  api(`/projects/${projectId}/compare-models`, send('POST', { prompt_text: promptText }, NONE));
export const apiClassifyIntent = (text) => api('/intent/classify', send('POST', { text }, NONE));

// ── Notifications ─────────────────────────────────────────────────────────────

export const apiGetNotifications = () => api('/notifications');
export const apiMarkNotificationRead = (id) => api(`/notifications/${id}/read`, { method: 'PATCH', invalidate: NONE });
export const apiMarkAllNotificationsRead = () => api('/notifications/bulk-read', { method: 'PATCH', invalidate: NONE });
export const apiDeleteNotification = (id) => api(`/notifications/${id}`, { method: 'DELETE', invalidate: NONE });
export const apiGetNotificationPreferences = () => api('/notification-preferences');
export const apiUpdateNotificationPreferences = (changes) =>
  api('/notification-preferences', send('PUT', changes, NONE));

// ── Diagnostics ───────────────────────────────────────────────────────────────

export const apiGetCacheStats = () => api('/cache/stats');
export const apiGetHealth = () => api('/health');
