import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import { clearAuth, getStoredAuth, setUnauthorizedHandler, storeAuth } from '../api/client';
import { login, register, verify } from '../api';

const AuthContext = createContext(null);
export const useAuth = () => useContext(AuthContext);

export function AuthProvider({ children }) {
  const [auth, setAuth] = useState(() => getStoredAuth()); // { token, user: {id, username, role, ...} }

  const logout = useCallback(() => {
    clearAuth();
    setAuth(null);
  }, []);

  // API trả 401 (hết phiên) -> tự đăng xuất
  useEffect(() => setUnauthorizedHandler(logout), [logout]);

  const signIn = useCallback(async (username, password) => {
    const data = await login(username, password);
    const next = { token: data.access_token, user: data.user };
    storeAuth(next);
    setAuth(next);
  }, []);

  const signUp = useCallback(async (form) => {
    await register(form);
    await signIn(form.username, form.password);
  }, [signIn]);

  // Lấy lại hồ sơ từ /auth/verify (token còn hạn thì còn user)
  const refreshUser = useCallback(async () => {
    const me = await verify();
    setAuth((prev) => {
      if (!prev) return prev;
      const next = { ...prev, user: me };
      storeAuth(next);
      return next;
    });
  }, []);

  const value = useMemo(
    () => ({ user: auth?.user ?? null, signIn, signUp, logout, refreshUser }),
    [auth, signIn, signUp, logout, refreshUser],
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}
