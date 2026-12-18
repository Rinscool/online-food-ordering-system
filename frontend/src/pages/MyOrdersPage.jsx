import { useCallback, useEffect, useState } from 'react';
import { cancelOrder, getDeliveryByOrder, getOrder, getOrders, getPaymentByOrder, mockPay } from '../api';
import { deliveryStatusBadge, deliveryStatusLabel, formatDateTime, formatVND, orderStatusBadge, orderStatusLabel } from '../utils/format';

export default function MyOrdersPage() {
  const [orders, setOrders] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [expandedId, setExpandedId] = useState(null);
  const [detail, setDetail] = useState(null); // {order, payment, delivery}
  const [detailLoading, setDetailLoading] = useState(false);
  const [busyId, setBusyId] = useState(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      setOrders(await getOrders());
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { load(); }, [load]);

  const toggleDetail = async (orderId) => {
    if (expandedId === orderId) {
      setExpandedId(null);
      setDetail(null);
      return;
    }
    setExpandedId(orderId);
    setDetailLoading(true);
    try {
      const order = await getOrder(orderId);
      let payment = null;
      let delivery = null;
      try { payment = await getPaymentByOrder(orderId); } catch { /* chưa có giao dịch */ }
      try { delivery = await getDeliveryByOrder(orderId); } catch { /* chưa có shipment */ }
      setDetail({ order, payment, delivery });
    } catch (err) {
      setError(err.message);
    } finally {
      setDetailLoading(false);
    }
  };

  const handleCancel = async (orderId) => {
    setBusyId(orderId);
    try {
      await cancelOrder(orderId);
      setExpandedId(null);
      setDetail(null);
      await load();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusyId(null);
    }
  };

  const handleMockPay = async (paymentId) => {
    setBusyId(paymentId);
    try {
      await mockPay(paymentId);
      await load();
      setExpandedId(null);
      setDetail(null);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusyId(null);
    }
  };

  return (
    <div className="container py-4" style={{ maxWidth: 860 }}>
      <h4 className="fw-bold mb-3">Đơn của tôi</h4>
      {error && <div className="alert alert-danger">{error}</div>}
      {loading && <p className="text-muted">Đang tải...</p>}
      {!loading && orders.length === 0 && <p className="text-muted">Bạn chưa có đơn hàng nào.</p>}

      <div className="d-flex flex-column gap-3">
        {orders.map((o) => (
          <div className="card" key={o.order_id}>
            <div className="card-body">
              <div className="d-flex justify-content-between align-items-start flex-wrap gap-2">
                <div>
                  <div className="fw-bold">{o.restaurant_name || 'Nhà hàng'}</div>
                  <div className="small text-muted">{formatDateTime(o.created_at)} · {o.delivery_address}</div>
                </div>
                <span className={`badge ${orderStatusBadge(o.status)}`}>{orderStatusLabel(o.status)}</span>
              </div>
              <div className="d-flex justify-content-between align-items-center mt-2">
                <strong style={{ color: 'var(--ink-gold)' }}>{formatVND(o.total)}</strong>
                <div className="d-flex gap-2">
                  {o.status === 'PENDING_PAYMENT' && (
                    <button className="btn btn-sm btn-primary" disabled={busyId === o.payment_id} onClick={async () => {
                      // Lấy giao dịch để biết phương thức rồi thanh toán demo (MOCK)
                      try {
                        const p = await getPaymentByOrder(o.order_id);
                        if (p.method === 'MOCK') await handleMockPay(p.transaction_id);
                        else if (p.payment_url) window.open(p.payment_url, '_blank');
                      } catch (err) { setError(err.message); }
                    }}>
                      Thanh toán
                    </button>
                  )}
                  {['PENDING_PAYMENT', 'PAID'].includes(o.status) && (
                    <button className="btn btn-sm btn-outline-danger" disabled={busyId === o.order_id} onClick={() => handleCancel(o.order_id)}>
                      Hủy đơn
                    </button>
                  )}
                  <button className="btn btn-sm btn-outline-primary" onClick={() => toggleDetail(o.order_id)}>
                    {expandedId === o.order_id ? 'Thu gọn' : 'Chi tiết'}
                  </button>
                </div>
              </div>

              {expandedId === o.order_id && (
                <div className="mt-3">
                  {detailLoading && <p className="text-muted">Đang tải chi tiết...</p>}
                  {detail && (
                    <>
                      <h6 className="fw-bold">Món đã đặt</h6>
                      <ul className="list-group mb-3">
                        {detail.order.items.map((i, idx) => (
                          <li key={idx} className="list-group-item d-flex justify-content-between px-2">
                            <span>{i.item_name} × {i.quantity}</span>
                            <span>{formatVND(i.line_total)}</span>
                          </li>
                        ))}
                      </ul>
                      <p className="small mb-1">Tạm tính: {formatVND(detail.order.subtotal)} · Phí giao: {formatVND(detail.order.delivery_fee)}</p>
                      {detail.payment && (
                        <p className="small mb-1">
                          Thanh toán: <span className="badge bg-secondary">{detail.payment.status}</span>{' '}
                          <span className="text-muted">({detail.payment.method} · {detail.payment.transaction_id})</span>
                        </p>
                      )}
                      {detail.delivery ? (
                        <div className="small">
                          <span className={`badge ${deliveryStatusBadge(detail.delivery.status)}`}>
                            Giao hàng: {deliveryStatusLabel(detail.delivery.status)}
                          </span>
                          <span className="text-muted">
                            {' '}· {detail.delivery.courier_name} · {detail.delivery.distance_km} km · dự kiến {detail.delivery.estimated_minutes} phút
                          </span>
                        </div>
                      ) : (
                        <p className="small text-muted mb-0">Chưa có thông tin giao hàng (đơn sẽ có shipment sau khi thanh toán).</p>
                      )}
                    </>
                  )}
                </div>
              )}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
