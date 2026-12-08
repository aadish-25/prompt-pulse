import { describe, it, expect, beforeEach, vi, afterEach } from 'vitest';
import {
  api,
  getToken,
  setToken,
  getAuthToken,
  setAuthToken,
  getByokKeys,
  saveByokKeys,
  setProviderKeys,
  apiLogin,
  apiStartMultiModelRun,
} from '../services/api';

describe('Unified API Client & Storage Contract', () => {
  beforeEach(() => {
    localStorage.clear();
    vi.restoreAllMocks();
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('manages auth tokens in localStorage', () => {
    expect(getToken()).toBe('');
    setToken('test-token-123');
    expect(getToken()).toBe('test-token-123');
    expect(localStorage.getItem('promptpulse_token')).toBe('test-token-123');

    // Compatibility alias
    expect(getAuthToken()).toBe('test-token-123');
    setAuthToken('');
    expect(getToken()).toBe('');
    expect(localStorage.getItem('promptpulse_token')).toBeNull();
  });

  it('manages BYOK keys correctly', () => {
    saveByokKeys({ openrouter: 'sk-or-test', groq: 'gsk-test' });
    const keys = getByokKeys();
    expect(keys.openrouter).toBe('sk-or-test');
    expect(keys.groq).toBe('gsk-test');

    setProviderKeys({ deepseek: 'sk-ds-test', tavily: 'tvly-test' });
    const updated = getByokKeys();
    expect(updated.deepseek).toBe('sk-ds-test');
    expect(updated.tavily).toBe('tvly-test');

    // Keys are session-only: nothing about them may reach persistent storage.
    const stored = JSON.stringify({ ...localStorage }) + JSON.stringify({ ...sessionStorage });
    expect(stored).not.toContain('sk-ds-test');
    expect(stored).not.toContain('tvly-test');
  });

  it('automatically injects Authorization and BYOK headers into fetch requests', async () => {
    setToken('valid-jwt-token');
    saveByokKeys({
      openrouter: 'or-key-val',
      groq: 'groq-key-val',
      deepseek: 'ds-key-val',
      tavily: 'tavily-key-val',
    });

    const mockFetch = vi.fn().mockResolvedValue({
      status: 200,
      ok: true,
      headers: new Headers({ 'content-type': 'application/json' }),
      json: async () => ({ success: true }),
    });
    global.fetch = mockFetch;

    const result = await api('/test-endpoint', {
      method: 'POST',
      body: JSON.stringify({ hello: 'world' }),
    });

    expect(result).toEqual({ success: true });
    expect(mockFetch).toHaveBeenCalledTimes(1);

    const [url, requestInit] = mockFetch.mock.calls[0];
    expect(url).toBe('/api/test-endpoint');

    const headers = requestInit.headers;
    expect(headers.get('Authorization')).toBe('Bearer valid-jwt-token');
    expect(headers.get('Content-Type')).toBe('application/json');
    expect(headers.get('X-OpenRouter-Key')).toBe('or-key-val');
    expect(headers.get('X-Groq-Key')).toBe('groq-key-val');
    expect(headers.get('X-DeepSeek-Key')).toBe('ds-key-val');
    expect(headers.get('X-Tavily-Key')).toBe('tavily-key-val');
  });

  it('handles 204 No Content returning null', async () => {
    global.fetch = vi.fn().mockResolvedValue({
      status: 204,
      ok: true,
      headers: new Headers(),
    });

    const res = await api('/delete-item', { method: 'DELETE' });
    expect(res).toBeNull();
  });

  it('intercepts 401 Unauthorized: evicts token, dispatches pp-auth-expired, and throws error', async () => {
    setToken('expired-token');
    expect(getToken()).toBe('expired-token');

    let eventFired = false;
    let eventDetail = null;
    const authListener = (e) => {
      eventFired = true;
      eventDetail = e.detail;
    };
    window.addEventListener('pp-auth-expired', authListener);

    global.fetch = vi.fn().mockResolvedValue({
      status: 401,
      ok: false,
      headers: new Headers({ 'content-type': 'application/json' }),
      json: async () => ({ detail: 'Token has expired' }),
    });

    await expect(api('/protected')).rejects.toThrow('Token has expired');

    // Token must be cleared immediately
    expect(getToken()).toBe('');
    expect(localStorage.getItem('promptpulse_token')).toBeNull();

    // Event must be dispatched
    expect(eventFired).toBe(true);
    expect(eventDetail?.status).toBe(401);

    window.removeEventListener('pp-auth-expired', authListener);
  });

  it('a 401 on a request without a session (e.g. wrong password) is not reported as expiry', async () => {
    setToken('');
    const authListener = vi.fn();
    window.addEventListener('pp-auth-expired', authListener);
    global.fetch = vi.fn().mockResolvedValue({
      status: 401,
      ok: false,
      headers: new Headers({ 'content-type': 'application/json' }),
      json: async () => ({ detail: 'Invalid username or password' }),
    });

    await expect(api('/auth/login', { method: 'POST', body: '{}' })).rejects.toThrow('Invalid username or password');
    expect(authListener).not.toHaveBeenCalled();
    window.removeEventListener('pp-auth-expired', authListener);
  });

  it('apiLogin stores the access_token in localStorage on success', async () => {
    global.fetch = vi.fn().mockResolvedValue({
      status: 200,
      ok: true,
      headers: new Headers({ 'content-type': 'application/json' }),
      json: async () => ({ access_token: 'login-token-xyz', user: { username: 'testuser' } }),
    });

    const res = await apiLogin('testuser', 'password123');
    expect(res.access_token).toBe('login-token-xyz');
    expect(getToken()).toBe('login-token-xyz');
  });

  it('apiStartMultiModelRun sends the chosen prompt ids for a free-trial run', async () => {
    global.fetch = vi.fn().mockResolvedValue({
      status: 200,
      ok: true,
      headers: new Headers({ 'content-type': 'application/json' }),
      json: async () => ({ id: 1 }),
    });

    await apiStartMultiModelRun(7, { models: ['OR: openai/gpt-4o-mini'], promptIds: [3, 4] });
    expect(JSON.parse(global.fetch.mock.calls[0][1].body)).toMatchObject({ prompt_ids: [3, 4], rounds: 1 });

    await apiStartMultiModelRun(7, { models: ['OR: openai/gpt-4o-mini'] });
    expect(JSON.parse(global.fetch.mock.calls[1][1].body)).not.toHaveProperty('prompt_ids');
  });

});

describe('response cache', () => {
  it('shares one GET within a minute and clears on any change', async () => {
    const { api, clearApiCache } = await import('../services/api');
    clearApiCache();
    const fetchMock = vi.spyOn(global, 'fetch').mockImplementation(async () => ({
      status: 200,
      ok: true,
      headers: new Headers({ 'content-type': 'application/json' }),
      json: async () => ({ ok: true }),
    }));
    await Promise.all([api('/projects'), api('/projects')]);
    await api('/projects');
    expect(fetchMock).toHaveBeenCalledTimes(1);
    await api('/projects', { method: 'POST', body: '{}' });
    await api('/projects');
    expect(fetchMock).toHaveBeenCalledTimes(3);
    await api('/cycles/5');
    await api('/cycles/5');
    expect(fetchMock).toHaveBeenCalledTimes(5);
    fetchMock.mockRestore();
  });
});
