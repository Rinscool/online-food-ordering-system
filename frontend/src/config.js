// Gateway của đồ án (xem 00-kien-truc-va-hop-dong-api.md mục 1, 4).
export const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000').replace(/\/$/, '');

// Mặc định dùng mock (dữ liệu giả trong src/api/mock.js). Đặt VITE_USE_MOCK=false để gọi API thật.
export const USE_MOCK = import.meta.env.VITE_USE_MOCK !== 'false';
