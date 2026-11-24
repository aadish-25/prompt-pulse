import { createContext, useContext, useEffect, useState, useCallback } from 'react';
import {
  getToken,
  setToken,
  apiLogin,
  apiDemoLogin,
  apiRegister,
  apiGetMe,
  apiUpdateMe,
  apiChangePassword,
  apiResetPassword,
  apiLogout,
  setProviderKeys,
} from '../services/api';

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [tokenReady, setTokenReady] = useState(false);
  const [isAuthenticated, setIsAuthenticated] = useState(false);
  const [profile, setProfile] = useState({ username: '', role: '', is_demo: false, is_admin: false });
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [authMessage, setAuthMessage] = useState('');

  const logout = useCallback(() => {
    apiLogout();
    setIsAuthenticated(false);
    setProfile({ username: '', role: '', is_demo: false, is_admin: false });
    sessionStorage.removeItem('promptpulse_project');
    if (typeof window !== 'undefined') {
      window.history.replaceState({}, '', '/');
    }
  }, []);

  const loadUserProfile = useCallback(async () => {
    const currentToken = getToken();
    if (!currentToken) {
      setIsAuthenticated(false);
      setLoading(false);
      setTokenReady(true);
      return false;
    }
    try {
      const me = await apiGetMe();
      setProfile(me);
      setIsAuthenticated(true);
      return true;
    } catch (e) {
      setToken('');
      setIsAuthenticated(false);
      return false;
    } finally {
      setLoading(false);
      setTokenReady(true);
    }
  }, []);

  useEffect(() => {
    loadUserProfile();

    // Central 401 interception listener
    const onAuthExpired = () => {
      logout();
      setError('Your session has expired. Please log in again.');
    };

    window.addEventListener('pp-auth-expired', onAuthExpired);
    return () => window.removeEventListener('pp-auth-expired', onAuthExpired);
  }, [loadUserProfile, logout]);

  const login = async (username, password) => {
    setError('');
    const data = await apiLogin(username, password);
    setProfile(data.user);
    setIsAuthenticated(true);
    return data;
  };

  const demoLogin = async () => {
    setError('');
    const data = await apiDemoLogin();
    setProfile(data.user || { username: 'demo', is_demo: true, role: 'demo' });
    setIsAuthenticated(true);
    return data;
  };

  const register = async (userData) => {
    setError('');
    const data = await apiRegister(userData);
    if (data?.access_token) {
      setProfile(data.user || { username: userData.username });
      setIsAuthenticated(true);
    }
    return data;
  };

  const updateProfile = async (data) => {
    const updated = await apiUpdateMe(data);
    setProfile((prev) => ({ ...prev, ...updated }));
    return updated;
  };

  const changePassword = async (passwords) => {
    return apiChangePassword(passwords);
  };

  const resetPassword = async (email) => {
    return apiResetPassword(email);
  };

  return (
    <AuthContext.Provider
      value={{
        tokenReady,
        isAuthenticated,
        profile,
        loading,
        error,
        authMessage,
        setError,
        setAuthMessage,
        login,
        demoLogin,
        register,
        logout,
        updateProfile,
        changePassword,
        resetPassword,
        loadUserProfile,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error('useAuth must be used within an AuthProvider');
  }
  return context;
}
