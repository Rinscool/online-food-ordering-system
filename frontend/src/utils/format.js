export const formatVND = (n) => `${new Intl.NumberFormat('vi-VN').format(Number(n) || 0)} ₫`;

export const formatDateTime = (iso) => {
  if (!iso) return '';
  // API trả giờ UTC không kèm múi giờ -> thêm Z để hiển thị đúng giờ Việt Nam
  const s = /Z$|[+-]\d{2}:?\d{2}$/.test(iso) ? iso : `${iso}Z`;
  return new Date(s).toLocaleString('vi-VN', { hour12: false });
};

export const ORDER_STATUS = {
  PENDING_PAYMENT: { label: 'Chờ thanh toán', badge: 'bg-warning text-dark' },
  PAID: { label: 'Đã thanh toán', badge: 'bg-info text-dark' },
  PREPARING: { label: 'Đang chuẩn bị', badge: 'badge-gold' },
  DELIVERING: { label: 'Đang giao', badge: 'bg-info text-dark' },
  DELIVERED: { label: 'Đã giao', badge: 'badge-gold' },
  CANCELLED: { label: 'Đã hủy', badge: 'bg-danger' },
};

export const DELIVERY_STATUS = {
  CREATED: { label: 'Đã tạo đơn giao', badge: 'bg-secondary' },
  PICKED_UP: { label: 'Đã lấy món', badge: 'badge-gold' },
  DELIVERING: { label: 'Đang giao', badge: 'bg-info text-dark' },
  DELIVERED: { label: 'Đã giao', badge: 'badge-gold' },
  CANCELLED: { label: 'Đã hủy', badge: 'bg-danger' },
};

export const orderStatusLabel = (s) => ORDER_STATUS[s]?.label || s;
export const orderStatusBadge = (s) => ORDER_STATUS[s]?.badge || 'bg-secondary';
export const deliveryStatusLabel = (s) => DELIVERY_STATUS[s]?.label || s;
export const deliveryStatusBadge = (s) => DELIVERY_STATUS[s]?.badge || 'bg-secondary';
