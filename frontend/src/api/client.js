import { API_BASE_URL } from '../config';

const STORAGE_KEY = 'foodorder_auth';

export class ApiError extends Error {
  constructor(status, code, message) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

export function getStoredAuth() {
  try {
    return JSON.parse(localStorage.getItem(STORAGE_KEY));
  } catch {
    return null;
  }
}
export const storeAuth = (auth) => localStorage.setItem(STORAGE_KEY, JSON.stringify(auth));
export const clearAuth = () => localStorage.removeItem(STORAGE_KEY);

let onUnauthorized = () => {};
export const setUnauthorizedHandler = (fn) => {
  onUnauthorized = fn;
};

/** Gọi API, mọi lỗi được chuẩn hoá thành ApiError {status, code, message}. */
export async function request(path, { method = 'GET', body, auth = true } = {}) {
  const headers = { 'Content-Type': 'application/json' };
  const stored = getStoredAuth();
  if (auth && stored?.token) headers.Authorization = `Bearer ${stored.token}`;

  let res;
  try {
    res = await fetch(`${API_BASE_URL}${path}`, {
      method,
      headers,
      body: body ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw new ApiError(0, 'NETWORK_ERROR', 'Không kết nối được máy chủ. Vui lòng thử lại.');
  }

  let data = null;
  try {
    data = await res.json();
  } catch {
    /* response không có body JSON */
  }

  if (!res.ok) {
    if (res.status === 401 && auth) onUnauthorized();
    throw new ApiError(res.status, data?.code || 'UNKNOWN_ERROR', data?.message || `Lỗi ${res.status}`);
  }
  return data;
}
