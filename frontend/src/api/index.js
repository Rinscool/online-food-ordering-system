import { USE_MOCK } from '../config';
import { request, storeAuth } from './client';
import * as mock from './mock';

/**
 * Lớp gọi API dùng chung cho cả 2 chế độ (pattern tái dùng từ iBanking).
 *
 * - Mock (VITE_USE_MOCK=true): dùng dữ liệu giả trong mock.js.
 * - API thật (VITE_USE_MOCK=false): gọi qua API Gateway (VITE_API_BASE_URL).
 *
 * API thật trả JSON camelCase (accessToken, isOpen, orderId, paymentUrl...),
 * còn các trang trong src/pages dùng snake_case (access_token, is_open,
 * order_id, payment_url...). Các hàm dưới đây chuyển đổi về đúng dạng
 * các trang đang dùng, nên KHÔNG cần sửa các trang.
 *
 * Lưu ý hợp đồng: body gửi lên Restaurant Service ghi theo đúng hợp đồng
 * (is_open, is_available, image_url dạng snake_case), còn response trả về
 * là camelCase nên vẫn cần map.
 */

const mapUser = (u) => ({
  id: u.userId ?? u.id,
  username: u.username,
  full_name: u.fullName ?? u.full_name,
  phone: u.phone,
  email: u.email,
  address: u.address,
  role: u.role,
});

const mapRestaurant = (r) => ({
  id: r.id,
  owner_id: r.ownerId ?? r.owner_id,
  name: r.name,
  address: r.address,
  phone: r.phone,
  description: r.description,
  latitude: r.latitude,
  longitude: r.longitude,
  is_open: r.isOpen ?? r.is_open,
  item_count: r.itemCount ?? r.item_count ?? 0,
});

const mapMenuItem = (m) => ({
  id: m.id,
  restaurant_id: m.restaurantId ?? m.restaurant_id,
  name: m.name,
  description: m.description,
  price: m.price,
  category: m.category,
  image_url: m.imageUrl ?? m.image_url ?? '',
  is_available: m.isAvailable ?? m.is_available,
});

const mapOrder = (o) => ({
  order_id: o.orderId ?? o.id,
  restaurant_id: o.restaurantId ?? o.restaurant_id,
  restaurant_name: o.restaurantName ?? o.restaurant_name,
  delivery_address: o.deliveryAddress ?? o.delivery_address,
  note: o.note,
  subtotal: o.subtotal,
  delivery_fee: o.deliveryFee ?? o.delivery_fee,
  total: o.total,
  status: o.status,
  payment_id: o.paymentId ?? o.payment_id,
  failure_reason: o.failureReason ?? o.failure_reason ?? null,
  items: (o.items || []).map((i) => ({
    menu_item_id: i.menuItemId ?? i.menu_item_id,
    item_name: i.itemName ?? i.item_name,
    unit_price: i.unitPrice ?? i.unit_price,
    quantity: i.quantity,
    line_total: i.lineTotal ?? i.line_total,
  })),
  created_at: o.createdAt ?? o.created_at,
});

const mapPayment = (p) => ({
  transaction_id: p.transactionId ?? p.transaction_id,
  order_id: p.orderId ?? p.order_id,
  amount: p.amount,
  status: p.status,
  payment_url: p.paymentUrl ?? p.payment_url ?? '',
  method: p.method,
});

const mapDelivery = (d) => ({
  delivery_id: d.deliveryId ?? d.id,
  order_id: d.orderId ?? d.order_id,
  status: d.status,
  fee: d.fee,
  courier_name: d.courierName ?? d.courier_name,
  estimated_minutes: d.estimatedMinutes ?? d.estimated_minutes,
  distance_km: d.distanceKm ?? d.distance_km,
});

/* ---------------- Auth ---------------- */

// Đăng nhập: API thật trả {accessToken, ..., userId, username, role},
// không trả object user. Gọi thêm /auth/verify để lấy hồ sơ.
export const login = async (username, password) => {
  if (USE_MOCK) return mock.login(username, password);
  const data = await request('/api/v1/auth/login', {
    method: 'POST',
    body: { username, password },
    auth: false,
  });
  // Lưu token tạm để request() gắn header Bearer cho lần gọi /auth/verify
  storeAuth({ token: data.accessToken, user: null });
  const me = await verify();
  return { access_token: data.accessToken, user: me };
};

export const register = (data) =>
  USE_MOCK
    ? mock.register(data)
    : request('/api/v1/auth/register', { method: 'POST', body: data, auth: false });

export const verify = async () => {
  if (USE_MOCK) return mock.verify();
  const data = await request('/api/v1/auth/verify');
  return { user_id: data.userId, username: data.username, role: data.role };
};

/* ---------------- Restaurants ---------------- */

export const getRestaurants = async ({ search, is_open } = {}) => {
  if (USE_MOCK) return mock.getRestaurants({ search, is_open });
  const params = new URLSearchParams();
  if (search) params.set('search', search);
  if (is_open !== undefined && is_open !== '' && is_open !== null) params.set('is_open', is_open);
  const query = params.toString();
  const data = await request(`/api/v1/restaurants${query ? `?${query}` : ''}`);
  return (Array.isArray(data) ? data : []).map(mapRestaurant);
};

export const getRestaurant = async (id) => {
  if (USE_MOCK) return mock.getRestaurant(id);
  const data = await request(`/api/v1/restaurants/${id}`);
  const out = mapRestaurant(data);
  out.menu = (data.menu || []).map(mapMenuItem);
  return out;
};

export const getMenu = async (restaurantId) => {
  if (USE_MOCK) return mock.getMenu(restaurantId);
  const data = await request(`/api/v1/restaurants/${restaurantId}/menu`);
  return (Array.isArray(data) ? data : []).map(mapMenuItem);
};

export const createRestaurant = async (data) => {
  if (USE_MOCK) return mock.createRestaurant(data);
  const res = await request('/api/v1/restaurants', { method: 'POST', body: data });
  return mapRestaurant(res);
};

export const updateRestaurant = async (id, data) => {
  if (USE_MOCK) return mock.updateRestaurant(id, data);
  const res = await request(`/api/v1/restaurants/${id}`, { method: 'PUT', body: data });
  return mapRestaurant(res);
};

export const createMenuItem = async (restaurantId, data) => {
  if (USE_MOCK) return mock.createMenuItem(restaurantId, data);
  const res = await request(`/api/v1/restaurants/${restaurantId}/menu`, { method: 'POST', body: data });
  return mapMenuItem(res);
};

export const updateMenuItem = async (itemId, data) => {
  if (USE_MOCK) return mock.updateMenuItem(itemId, data);
  const res = await request(`/api/v1/menu-items/${itemId}`, { method: 'PUT', body: data });
  return mapMenuItem(res);
};

/* ---------------- Orders ---------------- */

export const createOrder = async (data) => {
  if (USE_MOCK) return mock.createOrder(data);
  const res = await request('/api/v1/orders', { method: 'POST', body: data });
  return {
    order_id: res.orderId,
    restaurant_id: res.restaurantId,
    items: res.items || [],
    subtotal: res.subtotal,
    delivery_fee: res.deliveryFee,
    total: res.total,
    status: res.status,
    payment_id: res.paymentId,
    payment_url: res.paymentUrl ?? '',
    method: res.method,
  };
};

export const getOrders = async () => {
  if (USE_MOCK) return mock.getOrders();
  const data = await request('/api/v1/orders');
  return (Array.isArray(data) ? data : []).map(mapOrder);
};

export const getOrder = async (id) => {
  if (USE_MOCK) return mock.getOrder(id);
  const data = await request(`/api/v1/orders/${id}`);
  return mapOrder(data);
};

export const cancelOrder = async (id) => {
  if (USE_MOCK) return mock.cancelOrder(id);
  return request(`/api/v1/orders/${id}/cancel`, { method: 'POST' });
};

/* ---------------- Payments & Delivery ---------------- */

export const getPaymentByOrder = async (orderId) => {
  if (USE_MOCK) return mock.getPaymentByOrder(orderId);
  const data = await request(`/api/v1/payments/order/${orderId}`);
  return mapPayment(data);
};

export const mockPay = async (transactionId) => {
  if (USE_MOCK) return mock.mockPay(transactionId);
  return request(`/api/v1/payments/mock-pay/${transactionId}`, { method: 'POST' });
};

export const getDeliveryByOrder = async (orderId) => {
  if (USE_MOCK) return mock.getDeliveryByOrder(orderId);
  const data = await request(`/api/v1/deliveries/order/${orderId}`);
  return mapDelivery(data);
};
