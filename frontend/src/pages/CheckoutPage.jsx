import { useState } from 'react';
import { Navigate, useLocation, useNavigate } from 'react-router-dom';
import { createOrder, mockPay } from '../api';
import { formatVND } from '../utils/format';

export default function CheckoutPage() {
  const { state } = useLocation();
  const navigate = useNavigate();
  const [address, setAddress] = useState('');
  const [note, setNote] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [created, setCreated] = useState(null); // kết quả tạo đơn
  const [paying, setPaying] = useState(false);

  if (!state?.restaurant || !state?.items?.length) {
    return <Navigate to="/" replace />;
  }
  const { restaurant, items, subtotal } = state;

  const handleCreate = async (e) => {
    e.preventDefault();
    setBusy(true);
    setError('');
    try {
      const order = await createOrder({
        restaurant_id: restaurant.id,
        items: items.map((i) => ({ menu_item_id: i.menu_item_id, quantity: i.quantity })),
        delivery_address: address.trim(),
        note: note.trim() || undefined,
      });
      setCreated(order);
    } catch (err) {
      setError(err.message);
      setBusy(false);
    }
  };

  const handleMockPay = async () => {
    setPaying(true);
    setError('');
    try {
      await mockPay(created.payment_id);
      navigate('/orders');
    } catch (err) {
      setError(err.message);
      setPaying(false);
    }
  };

  return (
    <div className="container py-4" style={{ maxWidth: 720 }}>
      <h4 className="fw-bold mb-3">Thanh toán — {restaurant.name}</h4>

      <div className="card mb-3">
        <div className="card-body">
          <h6 className="fw-bold">Đơn của bạn</h6>
          <ul className="list-group list-group-flush">
            {items.map((i) => (
              <li key={i.menu_item_id} className="list-group-item d-flex justify-content-between px-0">
                <span>{i.item_name} × {i.quantity}</span>
                <span>{formatVND(i.unit_price * i.quantity)}</span>
              </li>
            ))}
          </ul>
          <div className="d-flex justify-content-between mt-2">
            <span className="text-muted">Tạm tính</span>
            <strong>{formatVND(subtotal)}</strong>
          </div>
          <p className="text-muted small mb-0">Phí giao hàng sẽ được tính khi tạo đơn.</p>
        </div>
      </div>

      {!created && (
        <form onSubmit={handleCreate}>
          <div className="mb-3">
            <label className="form-label" htmlFor="address">Địa chỉ giao hàng</label>
            <input
              id="address"
              className="form-control"
              value={address}
              onChange={(e) => setAddress(e.target.value)}
              placeholder="Số nhà, đường, phường..."
              required
            />
          </div>
          <div className="mb-3">
            <label className="form-label" htmlFor="note">Ghi chú cho quán (không bắt buộc)</label>
            <input id="note" className="form-control" value={note} onChange={(e) => setNote(e.target.value)} placeholder="VD: ít cay, không hành..." />
          </div>
          {error && <div className="alert alert-danger py-2">{error}</div>}
          <button className="btn btn-primary w-100" disabled={busy}>
            {busy ? 'Đang tạo đơn…' : 'Tạo đơn hàng'}
          </button>
        </form>
      )}

      {created && (
        <div className="card">
          <div className="card-body">
            <h6 className="fw-bold">Đơn đã tạo — chờ thanh toán</h6>
            <p className="mb-1">Mã đơn: <code>{created.order_id}</code></p>
            <p className="mb-1">Phí giao hàng: {formatVND(created.delivery_fee)}</p>
            <p className="mb-3">Tổng cộng: <strong style={{ color: 'var(--ink-gold)' }}>{formatVND(created.total)}</strong></p>
            {error && <div className="alert alert-danger py-2">{error}</div>}
            {created.method === 'MOCK' || created.payment_url?.includes('/mock-pay/') ? (
              <button className="btn btn-primary w-100" onClick={handleMockPay} disabled={paying}>
                {paying ? 'Đang xử lý…' : 'Thanh toán ngay (demo MOCK)'}
              </button>
            ) : (
              <a className="btn btn-primary w-100" href={created.payment_url} target="_blank" rel="noreferrer">
                Mở trang thanh toán
              </a>
            )}
            <button className="btn btn-outline-primary w-100 mt-2" onClick={() => navigate('/orders')}>
              Xem đơn của tôi
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
