import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react';
import {
  apiChangePassword,
  apiConfirmPasswordReset,
  apiGetMe,
  apiLogin,
  apiLogout,
  apiRegister,
  apiUpdateMe,
  getToken,
  setToken,
} from '../services/api';

const AuthContext = createContext(null);

const SIGNED_OUT = { username: '', role: '', is_admin: false };

export function AuthProvider({ children }) {
  const [isAuthenticated, setIsAuthenticated] = useState(false);
  const [profile, setProfile] = useState(SIGNED_OUT);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  // Mirrors isAuthenticated for the expiry listener: a stale token found on
  // boot is cleared quietly instead of greeting a visitor with "expired".
  const signedInRef = useRef(false);
  useEffect(() => {
    signedInRef.current = isAuthenticated;
  }, [isAuthenticated]);

  const logout = useCallback(() => {
    apiLogout();
    setIsAuthenticated(false);
    setProfile(SIGNED_OUT);
    try {
      sessionStorage.removeItem('promptpulse_project');
    } catch {
      /* storage unavailable */
    }
    window.history.replaceState({}, '', '/');
  }, []);

  // Restore a stored session once on boot.
  useEffect(() => {
    let cancelled = false;
    (async () => {
      if (!getToken()) {
        setLoading(false);
        return;
      }
      try {
        const me = await apiGetMe();
        if (cancelled) return;
        setProfile(me);
        setIsAuthenticated(true);
      } catch {
        if (!cancelled) setToken('');
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    const onAuthExpired = () => {
      const wasSignedIn = signedInRef.current;
      logout();
      if (wasSignedIn) setError('Your session expired. Log in again to continue.');
    };
    window.addEventListener('pp-auth-expired', onAuthExpired);
    return () => window.removeEventListener('pp-auth-expired', onAuthExpired);
  }, [logout]);

  const startSession = useCallback((user) => {
    setError('');
    setProfile(user);
    setIsAuthenticated(true);
  }, []);

  const login = useCallback(
    async (username, password) => {
      const data = await apiLogin(username, password);
      startSession(data.user);
    },
    [startSession]
  );

  const register = useCallback(
    async (form) => {
      const data = await apiRegister(form);
      if (data?.access_token) startSession(data.user || { username: form.username });
    },
    [startSession]
  );

  const resetPassword = useCallback(
    async (token, newPassword) => {
      const data = await apiConfirmPasswordReset(token, newPassword);
      startSession(data.user);
    },
    [startSession]
  );

  const updateProfile = useCallback(async (data) => {
    const { access_token: _token, ...updated } = await apiUpdateMe(data);
    setProfile((prev) => ({ ...prev, ...updated }));
  }, []);

  const value = useMemo(
    () => ({
      isAuthenticated,
      profile,
      loading,
      error,
      setError,
      login,
      register,
      logout,
      updateProfile,
      resetPassword,
      // Stores the fresh token the server returns; other sessions end.
      changePassword: apiChangePassword,
    }),
    [isAuthenticated, profile, loading, error, login, register, logout, updateProfile, resetPassword]
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const context = useContext(AuthContext);
  if (!context) throw new Error('useAuth must be used within an AuthProvider');
  return context;
}
