/**
 * Mock cho toàn bộ API đồ án (chạy khi VITE_USE_MOCK=true).
 * Dữ liệu khớp seed trong hợp đồng (00-kien-truc-va-hop-dong-api.md mục 3, 5):
 * 3 nhà hàng, mỗi quán 4 món, 1 món is_available=0 để test.
 * Lưu trong localStorage, xoá bằng: localStorage.removeItem('foodorder_mock_db')
 */
import { ApiError, getStoredAuth } from './client';

const DB_KEY = 'foodorder_mock_db';
const sleep = (ms = 300) => new Promise((r) => setTimeout(r, ms));
const fail = (status, code, message) => {
  throw new ApiError(status, code, message);
};
const uid = () => crypto.randomUUID();

const seed = () => ({
  users: {
    admin: { id: 'u-admin', username: 'admin', password: 'admin123', full_name: 'Quản trị viên', phone: '0900000000', email: 'admin@tdtu.edu.vn', address: '', role: 'ADMIN' },
    owner1: { id: 'u-owner1', username: 'owner1', password: '123456', full_name: 'Chủ quán 1', phone: '0900000001', email: 'owner1@tdtu.edu.vn', address: '', role: 'RESTAURANT_OWNER' },
    customer1: { id: 'u-customer1', username: 'customer1', password: '123456', full_name: 'Khách hàng 1', phone: '0900000002', email: 'customer1@tdtu.edu.vn', address: '123 Nguyễn Trãi', role: 'CUSTOMER' },
  },
  restaurants: [
    { id: 'r1', owner_id: 'u-owner1', name: 'Cơm Gà Bà Buội', address: '12 Trần Phú, Nha Trang', phone: '0901111111', description: 'Cơm gà xối mỡ, nước mắm gừng.', latitude: 12.24, longitude: 109.19, is_open: 1 },
    { id: 'r2', owner_id: 'u-owner1', name: 'Bún Chả Hà Nội', address: '45 Lê Thánh Tôn, Nha Trang', phone: '0902222222', description: 'Bún chả thịt nướng than hoa.', latitude: 12.24, longitude: 109.19, is_open: 1 },
    { id: 'r3', owner_id: 'u-owner1', name: 'Trà Sữa Toco', address: '8 Hùng Vương, Nha Trang', phone: '0903333333', description: 'Trà sữa trân châu đường đen.', latitude: 12.24, longitude: 109.19, is_open: 0 },
  ],
  menuItems: [
    { id: 'm1', restaurant_id: 'r1', name: 'Cơm gà xối mỡ', description: 'Đùi gà chiên giòn, cơm thơm.', price: 35000, category: 'Món chính', image_url: '', is_available: 1 },
    { id: 'm2', restaurant_id: 'r1', name: 'Cơm gà luộc', description: 'Gà luộc chấm mắm gừng.', price: 30000, category: 'Món chính', image_url: '', is_available: 1 },
    { id: 'm3', restaurant_id: 'r1', name: 'Canh rong biển', description: 'Canh rong biển thịt bằm.', price: 15000, category: 'Món phụ', image_url: '', is_available: 1 },
    { id: 'm4', restaurant_id: 'r1', name: 'Trà đá', description: 'Trà đá mát lạnh.', price: 5000, category: 'Đồ uống', image_url: '', is_available: 0 },
    { id: 'm5', restaurant_id: 'r2', name: 'Bún chả đặc biệt', description: 'Chả nướng + nem rán.', price: 45000, category: 'Món chính', image_url: '', is_available: 1 },
    { id: 'm6', restaurant_id: 'r2', name: 'Bún chả thường', description: 'Chả nướng than hoa.', price: 35000, category: 'Món chính', image_url: '', is_available: 1 },
    { id: 'm7', restaurant_id: 'r2', name: 'Nem rán', description: 'Nem rán giòn 2 cái.', price: 20000, category: 'Món phụ', image_url: '', is_available: 1 },
    { id: 'm8', restaurant_id: 'r2', name: 'Nước sấu', description: 'Nước sấu đá chua ngọt.', price: 15000, category: 'Đồ uống', image_url: '', is_available: 1 },
    { id: 'm9', restaurant_id: 'r3', name: 'Trà sữa trân châu đường đen', description: 'Best-seller của quán.', price: 65000, category: 'Trà sữa', image_url: '', is_available: 1 },
    { id: 'm10', restaurant_id: 'r3', name: 'Trà sữa ô long', description: 'Ô long rang, ít ngọt.', price: 55000, category: 'Trà sữa', image_url: '', is_available: 1 },
    { id: 'm11', restaurant_id: 'r3', name: 'Trà đào cam sả', description: 'Trà đào tươi mát.', price: 45000, category: 'Trà trái cây', image_url: '', is_available: 1 },
    { id: 'm12', restaurant_id: 'r3', name: 'Bánh flan', description: 'Flan trứng sữa.', price: 15000, category: 'Ăn vặt', image_url: '', is_available: 1 },
  ],
  orders: [],
  payments: [],
  deliveries: [],
});

const load = () => {
  try {
    return JSON.parse(localStorage.getItem(DB_KEY)) || seed();
  } catch {
    return seed();
  }
};
const save = (db) => localStorage.setItem(DB_KEY, JSON.stringify(db));
const publicUser = ({ password, ...u }) => ({ id: u.id, username: u.username, full_name: u.full_name, phone: u.phone, email: u.email, address: u.address, role: u.role });

function currentUser(db) {
  const token = getStoredAuth()?.token || '';
  const user = db.users[token.replace('mock-token-', '')];
  if (!user) fail(401, 'UNAUTHORIZED', 'Phiên đăng nhập không hợp lệ');
  return user;
}

const distanceFor = (orderId) => 2 + (Math.abs([...orderId].reduce((a, c) => a + c.charCodeAt(0), 0)) % 8);
const couriers = ['Anh Tuấn', 'Chị Lan', 'Anh Minh'];

/* ---------------- Auth ---------------- */

export async function login(username, password) {
  await sleep();
  const db = load();
  const user = db.users[username];
  if (!user || user.password !== password) fail(401, 'INVALID_CREDENTIALS', 'Sai tên đăng nhập hoặc mật khẩu');
  return { access_token: `mock-token-${username}`, user: publicUser(user) };
}

export async function register({ username, password, full_name, email, phone, address, role }) {
  await sleep();
  const db = load();
  if (db.users[username]) fail(409, 'USERNAME_EXISTS', 'Tên đăng nhập đã tồn tại');
  const user = { id: uid(), username, password, full_name, phone, email, address: address || '', role: role || 'CUSTOMER' };
  db.users[username] = user;
  save(db);
  return { user_id: user.id, username: user.username, role: user.role };
}

export async function verify() {
  await sleep(150);
  const user = currentUser(load());
  return { user_id: user.id, username: user.username, role: user.role };
}

/* ---------------- Restaurants ---------------- */

const publicRestaurant = (db, r) => ({
  ...r,
  item_count: db.menuItems.filter((m) => m.restaurant_id === r.id).length,
});

export async function getRestaurants({ search, is_open } = {}) {
  await sleep(200);
  const db = load();
  let list = db.restaurants.map((r) => publicRestaurant(db, r));
  if (search) {
    const q = search.toLowerCase();
    list = list.filter((r) => r.name.toLowerCase().includes(q) || r.address.toLowerCase().includes(q));
  }
  if (is_open !== undefined && is_open !== '' && is_open !== null) {
    list = list.filter((r) => r.is_open === Number(is_open));
  }
  return list;
}

export async function getRestaurant(id) {
  await sleep(200);
  const db = load();
  const r = db.restaurants.find((x) => x.id === id);
  if (!r) fail(404, 'RESTAURANT_NOT_FOUND', 'Không tìm thấy nhà hàng');
  return { ...publicRestaurant(db, r), menu: db.menuItems.filter((m) => m.restaurant_id === id) };
}

export async function getMenu(restaurantId) {
  await sleep(200);
  const db = load();
  return db.menuItems.filter((m) => m.restaurant_id === restaurantId);
}

export async function createRestaurant(data) {
  await sleep();
  const db = load();
  const user = currentUser(db);
  const r = { id: uid(), owner_id: user.id, is_open: 1, ...data };
  db.restaurants.push(r);
  save(db);
  return publicRestaurant(db, r);
}

export async function updateRestaurant(id, data) {
  await sleep();
  const db = load();
  const r = db.restaurants.find((x) => x.id === id);
  if (!r) fail(404, 'RESTAURANT_NOT_FOUND', 'Không tìm thấy nhà hàng');
  Object.assign(r, data);
  save(db);
  return publicRestaurant(db, r);
}

export async function createMenuItem(restaurantId, data) {
  await sleep();
  const db = load();
  if (!db.restaurants.find((x) => x.id === restaurantId)) fail(404, 'RESTAURANT_NOT_FOUND', 'Không tìm thấy nhà hàng');
  const item = { id: uid(), restaurant_id: restaurantId, is_available: 1, image_url: '', ...data };
  db.menuItems.push(item);
  save(db);
  return item;
}

export async function updateMenuItem(itemId, data) {
  await sleep();
  const db = load();
  const item = db.menuItems.find((x) => x.id === itemId);
  if (!item) fail(404, 'MENU_ITEM_NOT_FOUND', 'Không tìm thấy món');
  Object.assign(item, data);
  save(db);
  return item;
}

/* ---------------- Orders / Payment / Delivery ---------------- */

export async function createOrder({ restaurant_id, items, delivery_address, note }) {
  await sleep(400);
  const db = load();
  const user = currentUser(db);
  const restaurant = db.restaurants.find((x) => x.id === restaurant_id);
  if (!restaurant) fail(404, 'RESTAURANT_NOT_FOUND', 'Không tìm thấy nhà hàng');

  let subtotal = 0;
  const orderItems = items.map(({ menu_item_id, quantity }) => {
    const menu = db.menuItems.find((m) => m.id === menu_item_id);
    if (!menu) fail(404, 'MENU_ITEM_NOT_FOUND', `Không tìm thấy món ${menu_item_id}`);
    if (!menu.is_available) fail(400, 'ITEM_UNAVAILABLE', `Món ${menu.name} hiện không phục vụ`);
    const lineTotal = menu.price * quantity;
    subtotal += lineTotal;
    return { menu_item_id: menu.id, item_name: menu.name, unit_price: menu.price, quantity, line_total: lineTotal };
  });

  const distanceKm = distanceFor(`${user.id}-${Date.now()}`);
  const deliveryFee = 15000 + 5000 * distanceKm;
  const order = {
    id: uid(),
    user_id: user.id,
    restaurant_id,
    restaurant_name: restaurant.name,
    delivery_address,
    note: note || '',
    subtotal,
    delivery_fee: deliveryFee,
    total: subtotal + deliveryFee,
    status: 'PENDING_PAYMENT',
    payment_id: null,
    failure_reason: null,
    items: orderItems,
    created_at: new Date().toISOString(),
  };
  const payment = {
    transaction_id: `txn_${uid().slice(0, 16)}`,
    order_id: order.id,
    user_id: user.id,
    amount: order.total,
    status: 'PENDING',
    method: 'MOCK',
    payment_url: '',
    created_at: new Date().toISOString(),
  };
  order.payment_id = payment.transaction_id;
  db.orders.push(order);
  db.payments.push(payment);
  save(db);
  return {
    order_id: order.id,
    restaurant_id: order.restaurant_id,
    items: orderItems,
    subtotal: order.subtotal,
    delivery_fee: order.delivery_fee,
    total: order.total,
    status: order.status,
    payment_id: payment.transaction_id,
    payment_url: '',
    method: 'MOCK',
  };
}

export async function getOrders() {
  await sleep(200);
  const db = load();
  const user = currentUser(db);
  const list = user.role === 'ADMIN' ? db.orders : db.orders.filter((o) => o.user_id === user.id);
  return list.map((o) => ({
    order_id: o.id, restaurant_id: o.restaurant_id, restaurant_name: o.restaurant_name,
    delivery_address: o.delivery_address, subtotal: o.subtotal, delivery_fee: o.delivery_fee,
    total: o.total, status: o.status, payment_id: o.payment_id, created_at: o.created_at,
  })).sort((a, b) => b.created_at.localeCompare(a.created_at));
}

export async function getOrder(id) {
  await sleep(200);
  const db = load();
  const user = currentUser(db);
  const o = db.orders.find((x) => x.id === id);
  if (!o) fail(404, 'ORDER_NOT_FOUND', 'Không tìm thấy đơn hàng');
  if (user.role !== 'ADMIN' && o.user_id !== user.id) fail(403, 'FORBIDDEN', 'Không có quyền xem đơn này');
  return {
    order_id: o.id, restaurant_id: o.restaurant_id, restaurant_name: o.restaurant_name,
    delivery_address: o.delivery_address, note: o.note, subtotal: o.subtotal,
    delivery_fee: o.delivery_fee, total: o.total, status: o.status,
    payment_id: o.payment_id, items: o.items, created_at: o.created_at,
  };
}

export async function cancelOrder(id) {
  await sleep();
  const db = load();
  const o = db.orders.find((x) => x.id === id);
  if (!o) fail(404, 'ORDER_NOT_FOUND', 'Không tìm thấy đơn hàng');
  if (!['PENDING_PAYMENT', 'PAID'].includes(o.status)) fail(409, 'INVALID_ORDER_STATUS', 'Đơn ở trạng thái này không thể hủy');
  o.status = 'CANCELLED';
  save(db);
  return { status: 'CANCELLED' };
}

export async function getPaymentByOrder(orderId) {
  await sleep(150);
  const db = load();
  const p = db.payments.find((x) => x.order_id === orderId);
  if (!p) fail(404, 'PAYMENT_NOT_FOUND', 'Không tìm thấy giao dịch');
  return { transaction_id: p.transaction_id, order_id: p.order_id, amount: p.amount, status: p.status, payment_url: p.payment_url, method: p.method };
}

export async function mockPay(transactionId) {
  await sleep(400);
  const db = load();
  const p = db.payments.find((x) => x.transaction_id === transactionId);
  if (!p) fail(404, 'PAYMENT_NOT_FOUND', 'Không tìm thấy giao dịch');
  if (p.method !== 'MOCK') fail(400, 'NOT_MOCK_PAYMENT', 'Giao dịch này không dùng phương thức MOCK');
  p.status = 'SUCCESS';
  const order = db.orders.find((x) => x.id === p.order_id);
  if (order) order.status = 'PAID';
  const distanceKm = distanceFor(p.order_id);
  db.deliveries.push({
    id: uid(), order_id: p.order_id, restaurant_id: order?.restaurant_id || '',
    delivery_address: order?.delivery_address || '',
    courier_name: couriers[db.deliveries.length % couriers.length],
    fee: order?.delivery_fee || 0, distance_km: distanceKm,
    estimated_minutes: 15 + 5 * distanceKm, status: 'CREATED',
    created_at: new Date().toISOString(),
  });
  save(db);
  return { transaction_id: p.transaction_id, status: 'SUCCESS' };
}

export async function getDeliveryByOrder(orderId) {
  await sleep(150);
  const db = load();
  const d = db.deliveries.find((x) => x.order_id === orderId);
  if (!d) fail(404, 'DELIVERY_NOT_FOUND', 'Đơn này chưa có thông tin giao hàng');
  return {
    delivery_id: d.id, order_id: d.order_id, status: d.status, fee: d.fee,
    courier_name: d.courier_name, estimated_minutes: d.estimated_minutes,
    distance_km: d.distance_km,
  };
}
