// Unified API Client for PromptPulse
// Handles localStorage auth token persistence, standard headers, BYOK key forwarding,
// central 401 interception (token eviction & 'pp-auth-expired' event), and complete endpoint surface.

const API_BASE = (import.meta.env?.VITE_API_BASE_URL || '/api').replace(/\/$/, '');

// ── Token Management ──────────────────────────────────────────────────────────

export function getToken() {
  try {
    return localStorage.getItem('promptpulse_token') || '';
  } catch {
    return '';
  }
}

export function setToken(value) {
  try {
    if (value) {
      localStorage.setItem('promptpulse_token', value);
    } else {
      localStorage.removeItem('promptpulse_token');
    }
  } catch (e) {
    console.warn('Failed to access localStorage for auth token:', e);
  }
}

// Aliases for compatibility
export const getAuthToken = getToken;
export const setAuthToken = setToken;

// ── BYOK Management ───────────────────────────────────────────────────────────

let inMemoryProviderKeys = {};

export function getByokKeys() {
  try {
    const raw = localStorage.getItem('promptpulse_byok_keys');
    const stored = raw ? JSON.parse(raw) : {};
    return { ...stored, ...inMemoryProviderKeys };
  } catch {
    return { ...inMemoryProviderKeys };
  }
}

export function saveByokKeys(keys) {
  inMemoryProviderKeys = { ...(keys || {}) };
  try {
    localStorage.setItem('promptpulse_byok_keys', JSON.stringify(keys || {}));
  } catch (e) {
    console.warn('Failed to save BYOK keys to localStorage:', e);
  }
}

export function setProviderKeys(keys) {
  inMemoryProviderKeys = { ...(keys || {}) };
  saveByokKeys(keys);
}

// ── Core Fetch Interceptor ────────────────────────────────────────────────────

export async function api(path, options = {}) {
  const headers = new Headers(options.headers || {});
  const token = getToken();

  if (token && !headers.has('Authorization')) {
    headers.set('Authorization', `Bearer ${token}`);
  }

  if (options.body && !(options.body instanceof FormData) && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json');
  }

  const byok = getByokKeys();
  if (byok.openrouter && !headers.has('X-OpenRouter-Key')) headers.set('X-OpenRouter-Key', byok.openrouter);
  if (byok.groq && !headers.has('X-Groq-Key')) headers.set('X-Groq-Key', byok.groq);
  if (byok.deepseek && !headers.has('X-DeepSeek-Key')) headers.set('X-DeepSeek-Key', byok.deepseek);
  if (byok.openai && !headers.has('X-OpenAI-Key')) headers.set('X-OpenAI-Key', byok.openai);
  if (byok.tavily && !headers.has('X-Tavily-Key')) headers.set('X-Tavily-Key', byok.tavily);

  const url = path.startsWith('http') ? path : `${API_BASE}${path.startsWith('/') ? path : `/${path}`}`;
  const response = await fetch(url, { ...options, headers });

  if (response.status === 401) {
    // Evict credentials and signal auth expiration
    setToken('');
    if (typeof window !== 'undefined') {
      window.dispatchEvent(new CustomEvent('pp-auth-expired', { detail: { path, status: 401 } }));
    }
  }

  if (response.status === 204) {
    return null;
  }

  const contentType = response.headers.get('content-type') || '';
  const payload = contentType.includes('application/json')
    ? await response.json().catch(() => ({}))
    : await response.text();

  if (!response.ok) {
    const detail = payload?.detail;
    const message = typeof detail === 'string'
      ? detail
      : detail?.message || payload?.message || `Request failed (${response.status})`;
    const error = new Error(message);
    error.status = response.status;
    error.payload = payload;
    error.isAuthExpired = response.status === 401;
    throw error;
  }

  return payload;
}

// ── Auth Endpoints ────────────────────────────────────────────────────────────

export async function apiLogin(username, password) {
  const data = await api('/auth/login', {
    method: 'POST',
    body: JSON.stringify({ username, password }),
  });
  if (data?.access_token) setToken(data.access_token);
  return data;
}

export async function apiDemoLogin() {
  const data = await api('/auth/demo-login', {
    method: 'POST',
  });
  if (data?.access_token) setToken(data.access_token);
  return data;
}

export async function apiRegister(userData) {
  const data = await api('/auth/register', {
    method: 'POST',
    body: JSON.stringify(userData),
  });
  if (data?.access_token) setToken(data.access_token);
  return data;
}

export async function apiGetMe() {
  return api('/auth/me');
}

export async function apiUpdateMe(profileData) {
  return api('/auth/me', {
    method: 'PATCH',
    body: JSON.stringify(profileData),
  });
}

export async function apiChangePassword(passwordData) {
  return api('/auth/change-password', {
    method: 'POST',
    body: JSON.stringify(passwordData),
  });
}

export async function apiResetPassword(email) {
  return api('/auth/password-reset', {
    method: 'POST',
    body: JSON.stringify({ email }),
  });
}

export function apiLogout() {
  setToken('');
  setProviderKeys({});
}

// ── Models & Presets ──────────────────────────────────────────────────────────

export async function apiGetModels() {
  return api('/models');
}

// ── Project Endpoints ─────────────────────────────────────────────────────────

export async function apiGetProjects() {
  return api('/projects');
}

export async function apiGetProject(id) {
  return api(`/projects/${id}`);
}

export async function apiCreateProject(projectData) {
  return api('/projects', {
    method: 'POST',
    body: JSON.stringify(projectData),
  });
}

export async function apiUpdateProject(id, projectData) {
  return api(`/projects/${id}`, {
    method: 'PATCH',
    body: JSON.stringify(projectData),
  });
}

export async function apiDeleteProject(id) {
  return api(`/projects/${id}`, {
    method: 'DELETE',
  });
}

export async function apiGetProjectSettings(id) {
  return api(`/projects/${id}/settings`);
}

export async function apiUpdateProjectSettings(id, settings) {
  return api(`/projects/${id}/settings`, {
    method: 'PUT',
    body: JSON.stringify(settings),
  });
}

// ── Prompt Endpoints ──────────────────────────────────────────────────────────

export async function apiGetPrompts(projectId) {
  return api(`/projects/${projectId}/prompts`);
}

export async function apiCreatePrompt(projectId, text) {
  return api(`/projects/${projectId}/prompts`, {
    method: 'POST',
    body: JSON.stringify({ text }),
  });
}

export async function apiBulkCreatePrompts(projectId, texts) {
  return api(`/projects/${projectId}/prompts/bulk`, {
    method: 'POST',
    body: JSON.stringify({ texts }),
  });
}

export async function apiUpdatePrompt(promptId, data) {
  return api(`/prompts/${promptId}`, {
    method: 'PATCH',
    body: JSON.stringify(data),
  });
}

export async function apiUpdatePromptContent(promptId, text) {
  return api(`/prompts/${promptId}/content`, {
    method: 'PATCH',
    body: JSON.stringify({ text }),
  });
}

export async function apiDeletePrompt(promptId) {
  return api(`/prompts/${promptId}`, {
    method: 'DELETE',
  });
}

export async function apiRunPromptOnce(promptId, model) {
  const query = model ? `?model=${encodeURIComponent(model)}` : '';
  return api(`/prompts/${promptId}/run-once${query}`, {
    method: 'POST',
  });
}

export async function apiGenerateVariants(projectId, count, seedTopic, model) {
  return api(`/projects/${projectId}/prompts/generate-variants`, {
    method: 'POST',
    body: JSON.stringify({
      count: Number(count),
      seed_topic: seedTopic || null,
      model: model || undefined,
    }),
  });
}

// ── Execution, Batches & Multi-Model Cycles ───────────────────────────────────

export async function apiStartBatchRun(projectId, rounds = 1, model = '') {
  return api(`/projects/${projectId}/runs`, {
    method: 'POST',
    body: JSON.stringify({ rounds: Number(rounds), model }),
  });
}

export async function apiStartMultiModelRun(projectId, { rounds = 1, models = [], prompt_scope = 'active' } = {}) {
  return api(`/projects/${projectId}/runs/multi-model`, {
    method: 'POST',
    body: JSON.stringify({
      rounds: Number(rounds),
      models,
      execution_mode: 'parallel',
      prompt_scope,
    }),
  });
}

export async function apiGetBatch(id) {
  return api(`/batches/${id}`);
}

export async function apiGetCycle(id) {
  return api(`/cycles/${id}`);
}

export async function apiGetResults(projectId) {
  return api(`/projects/${projectId}/results`);
}

export async function apiDeleteExecution(id) {
  return api(`/executions/${id}`, {
    method: 'DELETE',
  });
}

export async function apiClearProjectResults(projectId) {
  return api(`/projects/${projectId}/results`, {
    method: 'DELETE',
  });
}

// ── Analytics & Intelligence ──────────────────────────────────────────────────

export async function apiGetSummary(projectId) {
  return api(`/projects/${projectId}/summary`);
}

export async function apiGetCitations(projectId) {
  return api(`/projects/${projectId}/citations`);
}

export async function apiGetQuota(projectId) {
  return api(`/auth/quota/${projectId}`);
}

export async function apiCompareModels(projectId, promptText) {
  return api(`/projects/${projectId}/compare-models`, {
    method: 'POST',
    body: JSON.stringify({ prompt_text: promptText }),
  });
}

export async function apiClassifyIntent(text) {
  return api('/intent/classify', {
    method: 'POST',
    body: JSON.stringify({ text }),
  });
}

// ── Notifications ─────────────────────────────────────────────────────────────

export async function apiGetNotifications() {
  return api('/notifications');
}

export async function apiMarkNotificationRead(id) {
  return api(`/notifications/${id}/read`, {
    method: 'PATCH',
  });
}

export async function apiMarkAllNotificationsRead() {
  return api('/notifications/bulk-read', {
    method: 'PATCH',
  });
}

export async function apiDeleteNotification(id) {
  return api(`/notifications/${id}`, {
    method: 'DELETE',
  });
}

export async function apiSaveNotificationPreferences(preferences) {
  return api('/notification-preferences', {
    method: 'PUT',
    body: JSON.stringify(preferences),
  });
}

// ── Diagnostics & Telemetry ───────────────────────────────────────────────────

export async function apiGetCacheStats() {
  return api('/cache/stats');
}

export async function apiGetHealth() {
  return api('/health');
}

export default {
  api,
  getToken,
  setToken,
  getAuthToken,
  setAuthToken,
  getByokKeys,
  saveByokKeys,
  setProviderKeys,
  apiLogin,
  apiDemoLogin,
  apiRegister,
  apiGetMe,
  apiUpdateMe,
  apiChangePassword,
  apiResetPassword,
  apiLogout,
  apiGetModels,
  apiGetProjects,
  apiGetProject,
  apiCreateProject,
  apiUpdateProject,
  apiDeleteProject,
  apiGetProjectSettings,
  apiUpdateProjectSettings,
  apiGetPrompts,
  apiCreatePrompt,
  apiBulkCreatePrompts,
  apiUpdatePrompt,
  apiUpdatePromptContent,
  apiDeletePrompt,
  apiRunPromptOnce,
  apiGenerateVariants,
  apiStartBatchRun,
  apiStartMultiModelRun,
  apiGetBatch,
  apiGetCycle,
  apiGetResults,
  apiDeleteExecution,
  apiClearProjectResults,
  apiGetSummary,
  apiGetCitations,
  apiGetQuota,
  apiCompareModels,
  apiClassifyIntent,
  apiGetNotifications,
  apiMarkNotificationRead,
  apiMarkAllNotificationsRead,
  apiDeleteNotification,
  apiSaveNotificationPreferences,
  apiGetCacheStats,
  apiGetHealth,
};
